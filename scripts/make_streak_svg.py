from __future__ import annotations

import json
import os
import re
import urllib.request
from datetime import date, datetime, timedelta, timezone

USERNAME = os.getenv("GITHUB_USERNAME", "shivangdidthat")
OUTPUT = "streak-stats.svg"
IST = timezone(timedelta(hours=5, minutes=30))


def _headers():
    headers = {"User-Agent": "Mozilla/5.0"}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def fetch_created_date(username: str) -> date:
    url = f"https://api.github.com/users/{username}"
    req = urllib.request.Request(url, headers=_headers())
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            created_at = data.get("created_at")
            if created_at:
                return datetime.strptime(created_at[:10], "%Y-%m-%d").date()
    except Exception:
        pass
    return date(2024, 1, 1)


def fetch_year_contributions(username: str, year: int) -> dict[date, int]:
    url = f"https://github.com/users/{username}/contributions?from={year}-01-01&to={year}-12-31"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        html = resp.read().decode("utf-8")

    tooltips = dict(
        re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]+)</tool-tip>', html)
    )

    days: dict[date, int] = {}
    for match in re.finditer(r"<td\b([^>]+)>", html):
        attrs = match.group(1)
        if "ContributionCalendar-day" not in attrs:
            continue
        date_m = re.search(r'data-date="([^"]+)"', attrs)
        id_m = re.search(r'id="([^"]+)"', attrs)
        if not date_m or not id_m:
            continue

        day_date = datetime.strptime(date_m.group(1), "%Y-%m-%d").date()
        tip = tooltips.get(id_m.group(1), "").strip()
        cnt_m = re.match(r"^(\d+)\s+contribution", tip)
        days[day_date] = int(cnt_m.group(1)) if cnt_m else 0

    return days


def compute_stats(days: dict[date, int], today: date) -> dict:
    # Include up to today (or any later date if GitHub already recorded a contribution in a ahead timezone)
    nonzero_dates = [d for d, c in days.items() if c > 0]
    cutoff = max([today] + nonzero_dates) if nonzero_dates else today

    valid_days = sorted((d, c) for d, c in days.items() if d <= cutoff)
    total = sum(c for _, c in valid_days)

    # Longest streak
    longest_len = 0
    longest_start = None
    longest_end = None
    run_len = 0
    run_start = None
    prev_date = None

    for d, c in valid_days:
        if c > 0:
            if prev_date is not None and (d - prev_date).days == 1 and run_len > 0:
                run_len += 1
            else:
                run_len = 1
                run_start = d
            if run_len >= longest_len:
                longest_len = run_len
                longest_start = run_start
                longest_end = d
        else:
            run_len = 0
            run_start = None
        prev_date = d

    # Current streak: if today has 0 contributions so far, allow streak ending yesterday
    day_map = dict(valid_days)
    anchor = cutoff
    if day_map.get(anchor, 0) == 0:
        yesterday = anchor - timedelta(days=1)
        if day_map.get(yesterday, 0) > 0:
            anchor = yesterday

    curr_len = 0
    curr_end = None
    curr_start = None
    cursor = anchor
    while day_map.get(cursor, 0) > 0:
        if curr_end is None:
            curr_end = cursor
        curr_start = cursor
        curr_len += 1
        cursor -= timedelta(days=1)

    return {
        "total": total,
        "current": curr_len,
        "current_start": curr_start,
        "current_end": curr_end,
        "longest": longest_len,
        "longest_start": longest_start,
        "longest_end": longest_end,
        "cutoff": cutoff,
    }


def fmt_date(d: date | None, include_year: bool = False) -> str:
    if d is None:
        return "—"
    if include_year:
        return d.strftime("%b %-d, %Y") if os.name != "nt" else d.strftime("%b %#d, %Y")
    return d.strftime("%b %-d") if os.name != "nt" else d.strftime("%b %#d")


def fmt_range(start: date | None, end: date | None) -> str:
    if start is None or end is None:
        return "No active streak"
    if start == end:
        return fmt_date(start, include_year=True)
    if start.year == end.year:
        return f"{fmt_date(start)} - {fmt_date(end)}"
    return f"{fmt_date(start, include_year=True)} - {fmt_date(end, include_year=True)}"


def render_svg(stats: dict, created_date: date) -> str:
    width = 490
    height = 250

    total_str = f"{stats['total']:,}"
    total_range = f"{fmt_date(created_date, include_year=True)} - Present"
    curr_str = str(stats["current"])
    curr_range = fmt_range(stats["current_start"], stats["current_end"])
    long_str = str(stats["longest"])
    long_range = fmt_range(stats["longest_start"], stats["longest_end"])

    # Column centers: 3 equal columns across 490px
    c1 = 82
    c2 = 245
    c3 = 408

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
    <style>
      .stat-num {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-weight: 700; font-size: 30px; fill: #ffffff; }}
      .curr-num {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-weight: 700; font-size: 30px; fill: #ffffff; }}
      .stat-label {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-weight: 600; font-size: 13px; fill: #c9d1d9; }}
      .curr-label {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-weight: 700; font-size: 13px; fill: #79c0ff; }}
      .stat-date {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; font-weight: 400; font-size: 11px; fill: #8b949e; }}
    </style>
  </defs>

  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="14" fill="#0d1117" stroke="#30363d"/>

  <!-- Column dividers -->
  <line x1="163" y1="36" x2="163" y2="214" stroke="#21262d" stroke-width="1.5"/>
  <line x1="327" y1="36" x2="327" y2="214" stroke="#21262d" stroke-width="1.5"/>

  <!-- Total Contributions -->
  <text x="{c1}" y="112" text-anchor="middle" class="stat-num">{total_str}</text>
  <text x="{c1}" y="148" text-anchor="middle" class="stat-label">Total Contributions</text>
  <text x="{c1}" y="172" text-anchor="middle" class="stat-date">{total_range}</text>

  <!-- Current Streak Ring & Flame -->
  <circle cx="{c2}" cy="100" r="42" fill="none" stroke="#58a6ff" stroke-width="4.5"/>
  <rect x="{c2 - 12}" y="48" width="24" height="22" fill="#0d1117"/>
  <path d="M {c2} 45 C {c2 - 5} 52 {c2 - 8} 56 {c2 - 8} 60 A 8 8 0 0 0 {c2 + 8} 60 C {c2 + 8} 55 {c2 + 4} 51 {c2 + 1} 45 Z M {c2} 55 C {c2 + 2.5} 57.5 {c2 + 3.5} 59.5 {c2 + 3.5} 61.5 A 3.5 3.5 0 0 1 {c2 - 3.5} 61.5 C {c2 - 3.5} 59.5 {c2 - 2} 57.5 {c2} 55 Z" fill="#58a6ff"/>
  <text x="{c2}" y="110" text-anchor="middle" class="curr-num">{curr_str}</text>
  <text x="{c2}" y="168" text-anchor="middle" class="curr-label">Current Streak</text>
  <text x="{c2}" y="190" text-anchor="middle" class="stat-date">{curr_range}</text>

  <!-- Longest Streak -->
  <text x="{c3}" y="112" text-anchor="middle" class="stat-num">{long_str}</text>
  <text x="{c3}" y="148" text-anchor="middle" class="stat-label">Longest Streak</text>
  <text x="{c3}" y="172" text-anchor="middle" class="stat-date">{long_range}</text>
</svg>
"""


def main():
    today = datetime.now(IST).date()
    created_date = fetch_created_date(USERNAME)

    all_days: dict[date, int] = {}
    for year in range(created_date.year, today.year + 1):
        all_days.update(fetch_year_contributions(USERNAME, year))

    stats = compute_stats(all_days, today)
    svg = render_svg(stats, created_date)

    with open(OUTPUT, "w", encoding="utf-8") as f:
        f.write(svg)

    print(
        f"Updated {OUTPUT}: total={stats['total']}, "
        f"current={stats['current']}, longest={stats['longest']}"
    )


if __name__ == "__main__":
    main()
