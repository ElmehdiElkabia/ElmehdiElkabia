"""Render the profile's SVGs from public GitHub data."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from html import escape
from html.parser import HTMLParser
import json
import re
from pathlib import Path
import subprocess
from urllib.request import urlopen

LOGIN = "ElmehdiElkabia"
ASSETS = Path("assets")
ACCENTS = ("#58A6FF", "#79C0FF", "#3FB950", "#56D364", "#D29922")
LEVELS = ("#161B22", "#0E4429", "#006D32", "#26A641", "#39D353")

LIGHT_COLORS = {
    "#0D1117": "#FFFFFF",
    "#161B22": "#EFF2F5",
    "#30363D": "#D0D7DE",
    "#79C0FF": "#0969DA",
    "#3FB950": "#1A7F37",
    "#8B949E": "#57606A",
    "#56D364": "#1A7F37",
    "#58A6FF": "#0969DA",
    "#E6EDF3": "#1F2328",
    "#D29922": "#9A6700",
    "#0E4429": "#9BE9A8",
    "#006D32": "#40C463",
    "#26A641": "#30A14E",
    "#39D353": "#216E39",
    "#26A641": "#30A14E",
    "#39D353": "#216E39",
}


def api(endpoint, paginate=False):
    command = ["gh", "api", endpoint]
    if paginate:
        command.extend(("--paginate", "--jq", ".[]"))
        return [json.loads(line) for line in subprocess.check_output(command).splitlines()]
    return json.loads(subprocess.check_output(command))


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "td" and {"data-date", "data-level"} <= attributes.keys():
            self.days[date.fromisoformat(attributes["data-date"])] = int(attributes["data-level"])


def text(x, y, value, size=15, color="#E6EDF3", weight=400, anchor="start"):
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
        f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>'
    )


def card(title, description, width, height, contents):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <title>{escape(title)}</title>
  <desc>{escape(description)}</desc>
  <rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="14" fill="#0D1117" stroke="#30363D"/>
  <g font-family="system-ui, sans-serif">
    {text(18, 30, title, 18, "#58A6FF", 650)}
    {chr(10).join(contents)}
  </g>
</svg>
'''


def render_stats(repos, profile):
    metrics = (
        ("Public repos", len(repos)),
        ("Repo stars", sum(repo["stargazers_count"] for repo in repos)),
        ("Followers", profile["followers"]),
    )
    contents = []
    for index, (label, count) in enumerate(metrics):
        y = 69 + index * 37
        contents.extend((text(18, y, label, 15, "#8B949E"),
                         text(318, y, count, 23, weight=650, anchor="end")))
        if index < len(metrics) - 1:
            contents.append(f'<path d="M18 {y + 13}h300" stroke="#30363D"/>')
    description = "; ".join(f"{label}: {count}" for label, count in metrics)
    return card("GitHub statistics", description, 336, 176, contents)


def render_languages(repos):
    totals = Counter()
    original = [repo for repo in repos if not repo["fork"]]
    with ThreadPoolExecutor(max_workers=5) as pool:
        for sizes in pool.map(lambda repo: api(f'repos/{repo["full_name"]}/languages'), original):
            totals.update(sizes)

    ranked = totals.most_common(len(ACCENTS))
    total = sum(totals.values())
    contents = []
    summary = []
    for index, ((language, size), color) in enumerate(zip(ranked, ACCENTS)):
        percent = f"{size / total:.1%}"
        summary.append(f"{language}: {percent}")
        y = 60 + index * 22
        contents.extend((
            f'<circle cx="22" cy="{y - 5}" r="4" fill="{color}"/>',
            text(34, y, language),
            text(318, y, percent, 14, "#8B949E", anchor="end"),
        ))
    description = "By GitHub Linguist bytes in public, non-fork repositories. " + "; ".join(summary)
    return card("Most-used languages", description, 336, 176, contents)


def render_contributions():
    calendar = Calendar()
    with urlopen(f"https://github.com/users/{LOGIN}/contributions", timeout=20) as response:
        calendar.feed(response.read().decode())
    days = sorted(calendar.days)
    if len(days) < 350 or not set(calendar.days.values()) <= set(range(len(LEVELS))):
        raise ValueError("GitHub's public contributions calendar was incomplete")

    latest = days[-1]
    origin = days[0]
    column_count = (latest - origin).days // 7 + 1
    description = (
        f"GitHub contribution calendar from {origin.isoformat()} to {latest.isoformat()}. "
        "Brighter cells represent more activity."
    )
    return (
        draw_calendar(calendar.days, origin, column_count, column_count, description),
        draw_calendar(calendar.days, origin, column_count, (column_count + 1) // 2, description),
    )


def draw_calendar(days, origin, column_count, columns, description):
    width = 34 + 12 * columns
    rows = (column_count + columns - 1) // columns
    height = 180 + 112 * (rows - 1)
    contents = []
    last_label_column = -9
    for day, level in sorted(days.items()):
        week, weekday = divmod((day - origin).days, 7)
        row, column = divmod(week, columns)
        x, y = 18 + column * 12, 58 + row * 112 + weekday * 12
        if day.day == 1 and week - last_label_column >= 4 and column < columns - 3:
            contents.append(text(x, y - weekday * 12 - 9, day.strftime("%b"), 11, "#8B949E"))
            last_label_column = week
        contents.append(f'<rect x="{x}" y="{y}" width="10" height="10" rx="2" fill="{LEVELS[level]}"/>')
    for index, color in enumerate(LEVELS):
        x = width - 136 + index * 12
        contents.append(f'<rect x="{x}" y="{height - 25}" width="10" height="10" rx="2" fill="{color}"/>')
    contents.extend((
        text(width - 146, height - 16, "Less", 12, "#8B949E", anchor="end"),
        text(width - 70, height - 16, "More", 12, "#8B949E"),
    ))
    return card("Contribution activity", description, width, height, contents)


def main():
    public_repos = api(f"users/{LOGIN}/repos?type=owner&per_page=100", paginate=True)
    repos = [repo for repo in public_repos if not repo["private"]]
    profile = api(f"users/{LOGIN}")
    calendar, mobile_calendar = render_contributions()
    cards = {
        "github-stats": render_stats(repos, profile),
        "github-languages": render_languages(repos),
        "github-contributions": calendar,
        "github-contributions-mobile": mobile_calendar,
    }
    for name, svg in cards.items():
        (ASSETS / f"{name}.svg").write_text(svg, encoding="utf-8")
        light_svg = re.sub(r"#[0-9A-F]{6}\b", lambda match: LIGHT_COLORS[match[0]], svg)
        (ASSETS / f"{name}-light.svg").write_text(light_svg, encoding="utf-8")


if __name__ == "__main__":
    main()
