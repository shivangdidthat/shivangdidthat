from __future__ import annotations

import json
import math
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
    """Return (top, side_a, side_b) colors for a 3D prism."""
    if level == 1:
        return ("#1f6feb", "#164e9e", "#0e356d")
    if level == 2:
        return ("#388bfd", "#2563eb", "#1d4ed8")
    if level == 3:
        return ("#58a6ff", "#3b82f6", "#2563eb")
    return ("#79c0ff", "#58a6ff", "#1f6feb")


def _proj(wx: float, wz: float, cos_t: float, sin_t: float, cx: float, cy: float, scale: float) -> tuple[float, float, float]:
    rx = wx * cos_t - wz * sin_t
    rz = wx * sin_t + wz * cos_t
    sx = cx + rx * scale
    sy = cy + rz * scale * 0.45
    return sx, sy, rz


def render_orbit_svg(days: list[dict]) -> str:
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

    active_cells = []
    max_week = 0
    for d in filtered:
        dt = datetime.strptime(d["date"], "%Y-%m-%d").date()
        delta_days = (dt - grid_start).days
        week = delta_days // 7
        dow = (dt.weekday() + 1) % 7
        max_week = max(max_week, week)
        if d["count"] > 0:
            active_cells.append((week, dow, d["count"], d["level"]))

    num_weeks = max_week + 1
    mid_w = (num_weeks - 1) / 2.0
    mid_d = 3.0

    cx = 430.0
    cy = 248.0
    scale = 11.6
    half = 0.42

    # Baseplate bounds in world space
    bw = num_weeks / 2.0 + 0.4
    bd = 3.5 + 0.4

    # 120 frames over 6.0s = 20 fps (3 degrees per step)
    n_frames = 120
    dur = 6.0
    frames_svg = []

    for f_idx in range(n_frames):
        theta = math.radians(35.0 + f_idx * (360.0 / n_frames))
        cos_t = math.cos(theta)
        sin_t = math.sin(theta)

        # Single sleek 3D baseplate polygon
        b0 = _proj(-bw, -bd, cos_t, sin_t, cx, cy, scale)
        b1 = _proj(bw, -bd, cos_t, sin_t, cx, cy, scale)
        b2 = _proj(bw, bd, cos_t, sin_t, cx, cy, scale)
        b3 = _proj(-bw, bd, cos_t, sin_t, cx, cy, scale)
        base_pts = f"{b0[0]:.1f},{b0[1]:.1f} {b1[0]:.1f},{b1[1]:.1f} {b2[0]:.1f},{b2[1]:.1f} {b3[0]:.1f},{b3[1]:.1f}"
        elems = [f'<polygon points="{base_pts}" fill="#111827" stroke="#30363d" stroke-width="1"/>']

        # Sort active bars back-to-front by depth rz
        projected = []
        for week, dow, count, level in active_cells:
            wx = week - mid_w
            wz = dow - mid_d
            _, _, rz = _proj(wx, wz, cos_t, sin_t, cx, cy, scale)
            projected.append((rz, wx, wz, count, level))
        projected.sort(key=lambda item: item[0])

        for _, wx, wz, count, level in projected:
            c0 = _proj(wx - half, wz - half, cos_t, sin_t, cx, cy, scale)
            c1 = _proj(wx + half, wz - half, cos_t, sin_t, cx, cy, scale)
            c2 = _proj(wx + half, wz + half, cos_t, sin_t, cx, cy, scale)
            c3 = _proj(wx - half, wz + half, cos_t, sin_t, cx, cy, scale)

            ratio = (count / max_count) ** 0.65
            h = 12.0 + ratio * 84.0
            top_c, side_a, side_b = _shade_palette(level, count)

            top_pts = (
                f"{c0[0]:.1f},{c0[1] - h:.1f} {c1[0]:.1f},{c1[1] - h:.1f} "
                f"{c2[0]:.1f},{c2[1] - h:.1f} {c3[0]:.1f},{c3[1] - h:.1f}"
            )

            corners = [c0, c1, c2, c3]
            edges = []
            for e_i in range(4):
                p_a = corners[e_i]
                p_b = corners[(e_i + 1) % 4]
                edge_rz = (p_a[2] + p_b[2]) * 0.5
                edges.append((edge_rz, p_a, p_b))
            edges.sort(key=lambda e: e[0], reverse=True)

            for s_idx, (_, pa, pb) in enumerate(edges[:2]):
                s_col = side_a if s_idx == 0 else side_b
                s_pts = f"{pa[0]:.1f},{pa[1] - h:.1f} {pb[0]:.1f},{pb[1] - h:.1f} {pb[0]:.1f},{pb[1]:.1f} {pa[0]:.1f},{pa[1]:.1f}"
                elems.append(f'<polygon points="{s_pts}" fill="{s_col}"/>')

            stroke_attr = ' stroke="#a5f3fc" stroke-width="0.6"' if count >= 5 else ""
            elems.append(f'<polygon points="{top_pts}" fill="{top_c}"{stroke_attr}/>')

        t0 = f_idx / n_frames
        t1 = (f_idx + 1) / n_frames
        if f_idx == 0:
            vals = "1;0;0"
            kts = f"0;{t1:.4f};1"
            init_op = "1"
        elif f_idx == n_frames - 1:
            vals = "0;1;0"
            kts = f"0;{t0:.4f};1"
            init_op = "0"
        else:
            vals = "0;1;0;0"
            kts = f"0;{t0:.4f};{t1:.4f};1"
            init_op = "0"

        frames_svg.append(
            f'<g opacity="{init_op}">'
            f'<animate attributeName="opacity" values="{vals}" keyTimes="{kts}" calcMode="discrete" dur="{dur:.1f}s" repeatCount="indefinite"/>'
            + "".join(elems)
            + "</g>"
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
    <linearGradient id="bg-grad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0d1117"/>
      <stop offset="55%" stop-color="#0f172a"/>
      <stop offset="100%" stop-color="#0d1117"/>
    </linearGradient>
    <radialGradient id="ambient-glow" cx="50%" cy="56%" r="48%">
      <stop offset="0%" stop-color="#58a6ff" stop-opacity="0.18"/>
      <stop offset="100%" stop-color="#0d1117" stop-opacity="0"/>
    </radialGradient>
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
  <text x="24" y="34" class="hud-title">shivang@github ~ $ ./contributions_3d.sh --auto-orbit</text>
  <text x="24" y="53" class="hud-sub">{total} contributions in the last year · 360° Live 3D Orbit</text>

  <!-- Interactive CTA Pill -->
  <g>
    <rect x="614" y="18" width="224" height="28" rx="14" fill="#161b22" stroke="#58a6ff" stroke-opacity="0.6"/>
    <circle cx="630" cy="32" r="4" fill="#58a6ff">
      <animate attributeName="opacity" values="1;0.35;1" dur="1.8s" repeatCount="indefinite"/>
    </circle>
    <text x="642" y="36" class="pill-text">Explore Interactive 3D ↗</text>
  </g>

  <!-- 360° Auto-Orbiting 3D Skyline -->
  {"".join(frames_svg)}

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
  <text x="836" y="398" text-anchor="end" class="hud-sub">Auto-orbiting 3D · Click to control in WebGL ↗</text>
</svg>
"""


def main():
    days = fetch_contributions(USERNAME)
    save_json(days, USERNAME)
    svg = render_orbit_svg(days)
    with open(SVG_OUTPUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Generated {SVG_OUTPUT} ({len(svg) // 1024} KB) and {DATA_OUTPUT}")


if __name__ == "__main__":
    main()
