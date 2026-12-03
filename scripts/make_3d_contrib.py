from __future__ import annotations

import json
import os
import re
import urllib.request
from datetime import date, datetime, timedelta, timezone

USERNAME = os.getenv("GITHUB_USERNAME", "shivangdidthat")
SVG_OUTPUT = "contrib-3d.svg"
DATA_OUTPUT = "data/contributions.json"
IST = timezone(timedelta(hours=5, minutes=30))


def fetch_contributions(username: str) -> list[dict]:
    """Fetch rolling 1-year contribution calendar with exact counts and levels."""
    url = f"https://github.com/users/{username}/contributions"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        html = resp.read().decode("utf-8")

    tooltips = dict(
        re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]+)</tool-tip>', html)
    )

    days = []
    for match in re.finditer(r"<td\b([^>]+)>", html):
        attrs = match.group(1)
        if "ContributionCalendar-day" not in attrs:
            continue
        date_m = re.search(r'data-date="([^"]+)"', attrs)
        id_m = re.search(r'id="([^"]+)"', attrs)
        level_m = re.search(r'data-level="([^"]+)"', attrs)
        if not date_m or not id_m:
            continue

        tip = tooltips.get(id_m.group(1), "").strip()
        cnt_m = re.match(r"^(\d+)\s+contribution", tip)
        count = int(cnt_m.group(1)) if cnt_m else 0
        level = int(level_m.group(1)) if level_m else 0
        days.append({"date": date_m.group(1), "count": count, "level": level})

    days.sort(key=lambda d: d["date"])
    return days


def save_json(days: list[dict], username: str) -> None:
    os.makedirs(os.path.dirname(DATA_OUTPUT), exist_ok=True)
    payload = {
        "username": username,
        "updated": datetime.now(IST).isoformat(),
        "days": days,
    }
    with open(DATA_OUTPUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)


def _shade_palette(level: int, count: int) -> tuple[str, str, str]:
    """Return (top, left, right) colors for an isometric prism."""
    if count == 0 or level == 0:
        return ("#161b22", "#10151c", "#0b0f14")
    if level == 1:
        return ("#1f6feb", "#164e9e", "#0e356d")
    if level == 2:
        return ("#388bfd", "#2563eb", "#1d4ed8")
    if level == 3:
        return ("#58a6ff", "#3b82f6", "#2563eb")
    return ("#79c0ff", "#58a6ff", "#1f6feb")


def render_isometric_svg(days: list[dict]) -> str:
    width = 860
    height = 420

    today = datetime.now(IST).date()
    nonzero = [datetime.strptime(d["date"], "%Y-%m-%d").date() for d in days if d["count"] > 0]
    cutoff = max([today] + nonzero) if nonzero else today

    filtered = [
        d for d in days if datetime.strptime(d["date"], "%Y-%m-%d").date() <= cutoff
    ]
    total = sum(d["count"] for d in filtered)
    max_count = max((d["count"] for d in filtered), default=1) or 1

    # Organize into week columns (Sun=0 .. Sat=6)
    if not filtered:
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"></svg>'

    first_dt = datetime.strptime(filtered[0]["date"], "%Y-%m-%d").date()
    # Align Sunday-based week index
    sunday_offset = (first_dt.weekday() + 1) % 7
    grid_start = first_dt - timedelta(days=sunday_offset)

    cells = []
    month_positions: dict[str, int] = {}
    for d in filtered:
        dt = datetime.strptime(d["date"], "%Y-%m-%d").date()
        delta_days = (dt - grid_start).days
        week = delta_days // 7
        dow = (dt.weekday() + 1) % 7  # 0=Sun .. 6=Sat
        cells.append((week, dow, dt, d["count"], d["level"]))
        if dt.day <= 7 and dow == 0:
            month_positions[dt.strftime("%b")] = week

    num_weeks = max(c[0] for c in cells) + 1

    # Isometric projection parameters
    # x_screen = origin_x + (week - dow) * dx
    # y_screen = origin_y + (week + dow) * dy
    dx = 7.2
    dy = 3.7
    tile_r = 6.2
    origin_x = 120.0
    origin_y = 205.0

    # Painter's algorithm: back-to-front by (week + dow)
    cells.sort(key=lambda c: (c[0] + c[1], c[0]))

    bars_svg = []
    for week, dow, dt, count, level in cells:
        cx = origin_x + (week - dow) * dx + (dow * 1.1)
        cy = origin_y + (week + dow) * dy - (week * 0.45)

        if count == 0:
            h = 3.0
        else:
            # Smooth non-linear height so 1-3 contribs are visible and 20 contribs towers nicely
            ratio = (count / max_count) ** 0.65
            h = 10.0 + ratio * 76.0

        top_c, left_c, right_c = _shade_palette(level, count)

        # Isometric diamond corners at base (cy) and top (cy - h)
        # Top diamond: N(cx, y-dy), E(cx+dx, y), S(cx, y+dy), W(cx-dx, y)
        tw = tile_r
        th = tile_r * 0.52

        y_top = cy - h
        top_pts = f"{cx:.1f},{y_top - th:.1f} {cx + tw:.1f},{y_top:.1f} {cx:.1f},{y_top + th:.1f} {cx - tw:.1f},{y_top:.1f}"
        left_pts = f"{cx - tw:.1f},{y_top:.1f} {cx:.1f},{y_top + th:.1f} {cx:.1f},{cy + th:.1f} {cx - tw:.1f},{cy:.1f}"
        right_pts = f"{cx:.1f},{y_top + th:.1f} {cx + tw:.1f},{y_top:.1f} {cx + tw:.1f},{cy:.1f} {cx:.1f},{cy + th:.1f}"

        glow_attr = ' filter="url(#neon-glow)"' if count >= 5 else ""
        stroke_top = "#a5f3fc" if count >= 5 else ("#30363d" if count == 0 else "none")
        stroke_w = "0.6" if count >= 5 else ("0.4" if count == 0 else "0")

        # Subtle wave animation on active bars
        if count > 0:
            delay = (week * 0.04) % 2.4
            dur = 2.8 if count >= 5 else 3.6
            anim = (
                f'<animateTransform attributeName="transform" type="translate" '
                f'values="0,0; 0,-3.5; 0,0" dur="{dur:.1f}s" begin="{delay:.2f}s" '
                f'repeatCount="indefinite"/>'
            )
            bars_svg.append(
                f'<g{glow_attr}>{anim}'
                f'<polygon points="{left_pts}" fill="{left_c}"/>'
                f'<polygon points="{right_pts}" fill="{right_c}"/>'
                f'<polygon points="{top_pts}" fill="{top_c}" stroke="{stroke_top}" stroke-width="{stroke_w}"/>'
                f'</g>'
            )
        else:
            bars_svg.append(
                f'<g opacity="0.85">'
                f'<polygon points="{left_pts}" fill="{left_c}"/>'
                f'<polygon points="{right_pts}" fill="{right_c}"/>'
                f'<polygon points="{top_pts}" fill="{top_c}" stroke="{stroke_top}" stroke-width="{stroke_w}"/>'
                f'</g>'
            )

    bars_joined = "\n    ".join(bars_svg)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
    <linearGradient id="bg-grad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0d1117"/>
      <stop offset="55%" stop-color="#0f172a"/>
      <stop offset="100%" stop-color="#0d1117"/>
    </linearGradient>
    <radialGradient id="ambient-glow" cx="55%" cy="55%" r="50%">
      <stop offset="0%" stop-color="#58a6ff" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="#0d1117" stop-opacity="0"/>
    </radialGradient>
    <filter id="neon-glow" x="-30%" y="-30%" width="160%" height="160%">
      <feGaussianBlur stdDeviation="2.5" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <style>
      .hud-title {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 13px; font-weight: 700; fill: #58a6ff; }}
      .hud-sub {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; font-size: 11px; fill: #8b949e; }}
      .pill-text {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; font-size: 11.5px; font-weight: 600; fill: #79c0ff; }}
      .stat-badge {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; fill: #c9d1d9; }}
    </style>
  </defs>

  <!-- Card frame -->
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="14" fill="url(#bg-grad)" stroke="#30363d"/>
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="14" fill="url(#ambient-glow)"/>

  <!-- Header HUD -->
  <text x="24" y="34" class="hud-title">shivang@github ~ $ ./contributions_3d.sh</text>
  <text x="24" y="53" class="hud-sub">{total} contributions in the last year · 3D Isometric Skyline</text>

  <!-- Interactive CTA Pill -->
  <g>
    <rect x="614" y="18" width="224" height="28" rx="14" fill="#161b22" stroke="#58a6ff" stroke-opacity="0.6"/>
    <circle cx="630" cy="32" r="4" fill="#58a6ff">
      <animate attributeName="opacity" values="1;0.35;1" dur="1.8s" repeatCount="indefinite"/>
    </circle>
    <text x="642" y="36" class="pill-text">Explore Interactive 3D ↗</text>
  </g>

  <!-- Isometric 3D Bars -->
  <g>
    {bars_joined}
  </g>

  <!-- Legend -->
  <g transform="translate(24, 388)">
    <text x="0" y="10" class="stat-badge">Less</text>
    <rect x="34" y="1" width="10" height="10" rx="2" fill="#161b22" stroke="#30363d"/>
    <rect x="48" y="1" width="10" height="10" rx="2" fill="#1f6feb"/>
    <rect x="62" y="1" width="10" height="10" rx="2" fill="#388bfd"/>
    <rect x="76" y="1" width="10" height="10" rx="2" fill="#58a6ff"/>
    <rect x="90" y="1" width="10" height="10" rx="2" fill="#79c0ff"/>
    <text x="108" y="10" class="stat-badge">More</text>
  </g>
  <text x="836" y="398" text-anchor="end" class="hud-sub">Click anywhere to rotate, zoom &amp; inspect in WebGL</text>
</svg>
"""


def main():
    days = fetch_contributions(USERNAME)
    save_json(days, USERNAME)
    svg = render_isometric_svg(days)
    with open(SVG_OUTPUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Generated {SVG_OUTPUT} and {DATA_OUTPUT} ({len(days)} days)")


if __name__ == "__main__":
    main()
