#!/usr/bin/env python3
"""Create an annual activity card from the GitHub GraphQL API."""

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import urllib.request
import urllib.error

USERNAME = "xxvw"
YEAR = 2027
START = dt.date(YEAR, 1, 1)
END = dt.date(YEAR, 12, 31)
OUT = Path(__file__).resolve().parents[1] / "assets/contributions-2027.svg"
TZ = dt.timezone.utc

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalPullRequestContributions
      totalRepositoryContributions
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""

COLORS = {
    "NONE": "#24303a",
    "FIRST_QUARTILE": "#0e4429",
    "SECOND_QUARTILE": "#006d32",
    "THIRD_QUARTILE": "#26a641",
    "FOURTH_QUARTILE": "#39d353",
}
FUTURE = "#18212a"


def fetch(now):
    start = dt.datetime.combine(START, dt.time(), TZ)
    end = min(now, dt.datetime.combine(END, dt.time(23, 59, 59), TZ))
    if end < start:
        return None, None
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN is required.")
    def stamp(value):
        return value.isoformat(timespec="seconds").replace("+00:00", "Z")
    body = json.dumps({
        "query": QUERY,
        "variables": {"login": USERNAME, "from": stamp(start), "to": stamp(end)},
    }).encode()
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "annual-contribution-board",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"GitHub API returned HTTP {exc.code}.") from exc
    if data.get("errors") or not data.get("data", {}).get("user"):
        raise SystemExit("GitHub API did not return contribution data: " +
                         json.dumps(data.get("errors", [])))
    return data["data"]["user"]["contributionsCollection"], end.date()


def render(collection, through):
    days = {}
    values = ["—", "—", "—"]
    if collection is not None:
        calendar = collection["contributionCalendar"]
        values = [
            f'{calendar["totalContributions"]:,}',
            f'{collection["totalPullRequestContributions"]:,}',
            f'{collection["totalRepositoryContributions"]:,}',
        ]
        for week in calendar["weeks"]:
            for item in week["contributionDays"]:
                date = dt.date.fromisoformat(item["date"])
                if START <= date <= through:
                    days[date] = item
    items = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="840" height="252" viewBox="0 0 840 252" role="img" aria-label="GitHub contribution activity for xxvw in 2027">',
        '<rect x="1" y="1" width="838" height="250" rx="15" fill="#0d1117" stroke="#30363d" stroke-width="2"/>',
        '<g font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, sans-serif">',
        '<text x="24" y="32" font-size="18" font-weight="700" fill="#e6edf3">2027 GitHub Activity</text>',
        '<text x="816" y="32" text-anchor="end" font-size="11" fill="#8b949e">@xxvw</text>',
    ]
    labels = ["CONTRIBUTIONS", "PULL REQUESTS", "NEW REPOSITORIES"]
    for index, (label, value) in enumerate(zip(labels, values)):
        x = 24 + index * 267
        items.extend([
            f'<rect x="{x}" y="47" width="258" height="65" rx="8" fill="#161b22" stroke="#30363d"/>',
            f'<text x="{x+13}" y="66" font-size="10" letter-spacing=".65" fill="#8b949e">{label}</text>',
            f'<text x="{x+13}" y="98" font-size="26" font-weight="700" fill="#3fb950">{value}</text>',
        ])

    # Week columns run Sunday–Saturday, including the partial first week.
    origin = START - dt.timedelta(days=(START.weekday() + 1) % 7)
    x0, y0, step = 47, 142, 14
    month_names = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    for month in range(1, 13):
        day = dt.date(YEAR, month, 1)
        week = (day - origin).days // 7
        items.append(f'<text x="{x0+week*step}" y="134" font-size="10" fill="#8b949e">{month_names[month-1]}</text>')
    for label, index in (("M", 1), ("W", 3), ("F", 5)):
        items.append(f'<text x="26" y="{y0+index*step+10}" font-size="10" fill="#8b949e">{label}</text>')

    for offset in range((END - START).days + 1):
        date = START + dt.timedelta(days=offset)
        week, weekday = divmod((date - origin).days, 7)
        item = days.get(date)
        if item is not None:
            color = COLORS.get(item["contributionLevel"], COLORS["NONE"])
            description = f'{date}: {item["contributionCount"]} contributions'
        elif through is not None and date <= through:
            color = COLORS["NONE"]
            description = f'{date}: 0 contributions'
        else:
            color = FUTURE
            description = f'{date}: no data yet'
        items.append(f'<rect x="{x0+week*step}" y="{y0+weekday*step}" width="11" height="11" rx="2" fill="{color}"><title>{description}</title></rect>')
    # Legend and status sit in the bottom margin.
    # The calendar occupies y=142..237, so put these at the title level
    # only in the footer after extending the card height.
    status = f"Data through {through.isoformat()} UTC" if through else "Awaiting first update"
    items.append(f'<text x="24" y="260" font-size="10" fill="#8b949e">{status}</text>')
    items.append('<text x="661" y="260" font-size="10" fill="#8b949e">Less</text>')
    for i, color in enumerate(COLORS.values()):
        items.append(f'<rect x="{689+i*16}" y="251" width="11" height="11" rx="2" fill="{color}"/>')
    items.append('<text x="777" y="260" font-size="10" fill="#8b949e">More</text>')
    items.append('</g></svg>')
    items[0] = items[0].replace('height="252" viewBox="0 0 840 252"', 'height="276" viewBox="0 0 840 276"')
    items[1] = items[1].replace('height="250"', 'height="274"')
    return "\n".join(items) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--placeholder", action="store_true", help="Generate the initial empty card without accessing GitHub.")
    args = parser.parse_args()
    collection, through = (None, None) if args.placeholder else fetch(dt.datetime.now(TZ))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(collection, through), encoding="utf-8")


if __name__ == "__main__":
    main()
