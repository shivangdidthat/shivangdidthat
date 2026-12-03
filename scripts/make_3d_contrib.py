from __future__ import annotations

import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone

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
    if count == 0 or level == 0:
        return ("#161b22", "#10151c", "#0b0f14")
    if level == 1:
        return ("#1f6feb", "#164e9e", "#0e356d")
    if level == 2:
        return ("#388bfd", "#2563eb", "#1d4ed8")
    if level == 3:
        return ("#58a6ff", "#3b82f6", "#2563eb")
    return ("#79c0ff", "#58a6ff", "#1f6feb")


def render_smooth_3d_svg(days: list[dict]) -> str:
    width = 860
    height = 420

    today = datetime.now(IST).date()
    nonzero = [datetime.strptime(d["date"], "%Y-%m-%d").date() for d in days if d["count"] > 0]
    cutoff = max([today] + nonzero) if nonzero else today

    filtered = [d for d in days if datetime.strptime(d["date"], "%Y-%m-%d").date() <= cutoff]
    total = sum(d["count"] for d in filtered)
    max_count = max((d["count"] for d in filtered), default=1) or 1

    if not filtered:
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"></svg>'

    first_dt = datetime.strptime(filtered[0]["date"], "%Y-%m-%d").date()
    sun_offset = (first_dt.weekday() + 1) % 7
    grid_start = first_dt - timedelta(days=sun_offset)

    cells = []
    for d in filtered:
        dt = datetime.strptime(d["date"], "%Y-%m-%d").date()
        delta_days = (dt - grid_start).days
        week = delta_days // 7
        dow = (dt.weekday() + 1) % 7
        cells.append((week, dow, d["count"], d["level"]))

    dx = 7.4
    dy = 3.8
    tile_r = 6.3
    origin_x = 112.0
    origin_y = 206.0

    # Painter's algorithm back-to-front
    cells.sort(key=lambda c: (c[0] + c[1], c[0]))

    bars_svg = []
    for week, dow, count, level in cells:
        cx = origin_x + (week - dow) * dx + (dow * 1.1)
        cy = origin_y + (week + dow) * dy - (week * 0.45)

        if count == 0:
            h = 3.0
        else:
            ratio = (count / max_count) ** 0.65
            h = 12.0 + ratio * 80.0

        top_c, left_c, right_c = _shade_palette(level, count)
        tw = tile_r
        th = tile_r * 0.52
        y_top = cy - h

        top_pts = f"{cx:.1f},{y_top - th:.1f} {cx + tw:.1f},{y_top:.1f} {cx:.1f},{y_top + th:.1f} {cx - tw:.1f},{y_top:.1f}"
        left_pts = f"{cx - tw:.1f},{y_top:.1f} {cx:.1f},{y_top + th:.1f} {cx:.1f},{cy + th:.1f} {cx - tw:.1f},{cy:.1f}"
        right_pts = f"{cx:.1f},{y_top + th:.1f} {cx + tw:.1f},{y_top:.1f} {cx + tw:.1f},{cy:.1f} {cx:.1f},{cy + th:.1f}"

        if count > 0:
            delay = (week * 0.055) % 3.2
            glow = ' filter="url(#neon-glow)"' if count >= 5 else ""
            stroke_top = "#a5f3fc" if count >= 5 else "none"
            stroke_w = "0.6" if count >= 5 else "0"
            bars_svg.append(
                f'<g{glow}>'
                f'<animateTransform attributeName="transform" type="translate" '
                f'values="0,0; 0,-6; 0,0" keyTimes="0;0.5;1" calcMode="spline" '
                f'keySplines="0.45 0 0.55 1; 0.45 0 0.55 1" '
                f'dur="3.2s" begin="{delay:.2f}s" repeatCount="indefinite"/>'
                f'<polygon points="{left_pts}" fill="{left_c}"/>'
                f'<polygon points="{right_pts}" fill="{right_c}"/>'
                f'<polygon points="{top_pts}" fill="{top_c}" stroke="{stroke_top}" stroke-width="{stroke_w}"/>'
                f'</g>'
            )
        else:
            bars_svg.append(
                f'<g opacity="0.82">'
                f'<polygon points="{left_pts}" fill="{left_c}"/>'
                f'<polygon points="{right_pts}" fill="{right_c}"/>'
                f'<polygon points="{top_pts}" fill="{top_c}" stroke="#21262d" stroke-width="0.35"/>'
                f'</g>'
            )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
    <linearGradient id="bg-grad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0d1117"/>
      <stop offset="55%" stop-color="#0f172a"/>
      <stop offset="100%" stop-color="#0d1117"/>
    </linearGradient>
    <radialGradient id="ambient-glow" cx="50%" cy="55%" r="50%">
      <stop offset="0%" stop-color="#58a6ff" stop-opacity="0.18"/>
      <stop offset="100%" stop-color="#0d1117" stop-opacity="0"/>
    </radialGradient>
    <filter id="neon-glow" x="-30%" y="-30%" width="160%" height="160%">
      <feGaussianBlur stdDeviation="2.4" result="blur"/>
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
  <text x="24" y="53" class="hud-sub">{total} contributions in the last year · Smooth 3D Isometric Skyline</text>

  <!-- Interactive CTA Pill -->
  <g>
    <rect x="614" y="18" width="224" height="28" rx="14" fill="#161b22" stroke="#58a6ff" stroke-opacity="0.6"/>
    <circle cx="630" cy="32" r="4" fill="#58a6ff">
      <animate attributeName="opacity" values="1;0.35;1" dur="1.8s" repeatCount="indefinite"/>
    </circle>
    <text x="642" y="36" class="pill-text">Explore Interactive 3D ↗</text>
  </g>

  <!-- Holographic Orbiting Ring Base -->
  <g transform="translate(430, 256) scale(1, 0.42)">
    <circle r="215" fill="none" stroke="#58a6ff" stroke-width="1.2" stroke-dasharray="14 10" opacity="0.28">
      <animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="18s" repeatCount="indefinite"/>
    </circle>
    <circle r="175" fill="none" stroke="#79c0ff" stroke-width="0.9" stroke-dasharray="6 14" opacity="0.22">
      <animateTransform attributeName="transform" type="rotate" from="360" to="0" dur="14s" repeatCount="indefinite"/>
    </circle>
  </g>

  <!-- Continuous 120fps Floating & Tilting 3D Isometric Skyline -->
  <g>
    <animateTransform attributeName="transform" type="translate"
      values="0,0; 0,-7; 0,0; 0,5; 0,0"
      keyTimes="0;0.25;0.5;0.75;1" calcMode="spline"
      keySplines="0.45 0 0.55 1; 0.45 0 0.55 1; 0.45 0 0.55 1; 0.45 0 0.55 1"
      dur="7s" repeatCount="indefinite"/>
    <g>
      <animateTransform attributeName="transform" type="rotate"
        values="-1.6 430 240; 1.6 430 240; -1.6 430 240"
        keyTimes="0;0.5;1" calcMode="spline"
        keySplines="0.45 0 0.55 1; 0.45 0 0.55 1"
        dur="9s" repeatCount="indefinite"/>
      {"".join(bars_svg)}
    </g>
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
  <text x="836" y="398" text-anchor="end" class="hud-sub">Click to rotate 360° &amp; inspect in WebGL ↗</text>
</svg>
"""


def main():
    days = fetch_contributions(USERNAME)
    save_json(days, USERNAME)
    svg = render_smooth_3d_svg(days)
    with open(SVG_OUTPUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Generated {SVG_OUTPUT} ({len(svg) // 1024} KB) and {DATA_OUTPUT}")


if __name__ == "__main__":
    main()
