from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

DATA_INPUT = "data/contributions.json"
SVG_OUTPUT = "contrib-pulse.svg"
IST = timezone(timedelta(hours=5, minutes=30))

LEVEL_COLORS = {
    0: "#161b22",
    1: "#0e4429" if False else "#16335b",
    2: "#1f6feb",
    3: "#388bfd",
    4: "#79c0ff",
}


def render_pulse_svg(days: list[dict]) -> str:
    width = 860
    height = 290

    today = datetime.now(IST).date()
    nonzero = [datetime.strptime(d["date"], "%Y-%m-%d").date() for d in days if d["count"] > 0]
    cutoff = max([today] + nonzero) if nonzero else today

    filtered = [d for d in days if datetime.strptime(d["date"], "%Y-%m-%d").date() <= cutoff]
    total = sum(d["count"] for d in filtered)
    active_days = sum(1 for d in filtered if d["count"] > 0)
    peak = max(filtered, key=lambda d: d["count"], default={"date": "—", "count": 0})

    first_dt = datetime.strptime(filtered[0]["date"], "%Y-%m-%d").date()
    sun_offset = (first_dt.weekday() + 1) % 7
    grid_start = first_dt - timedelta(days=sun_offset)

    # Grid geometry
    cell_size = 11.5
    gap = 3.2
    step = cell_size + gap
    grid_x = 34.0
    grid_y = 66.0

    cells_svg = []
    weekly_totals: dict[int, int] = {}
    month_labels: dict[int, str] = {}

    for d in filtered:
        dt = datetime.strptime(d["date"], "%Y-%m-%d").date()
        delta_days = (dt - grid_start).days
        week = delta_days // 7
        dow = (dt.weekday() + 1) % 7

        weekly_totals[week] = weekly_totals.get(week, 0) + d["count"]
        if dt.day <= 7 and dow == 0:
            month_labels[week] = dt.strftime("%b")

        x = grid_x + week * step
        y = grid_y + dow * step
        count = d["count"]
        level = min(4, max(0, d["level"]))
        fill = LEVEL_COLORS[level] if count > 0 else LEVEL_COLORS[0]

        if count >= 5:
            cells_svg.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell_size}" height="{cell_size}" rx="2.5" '
                f'fill="{fill}" stroke="#a5f3fc" stroke-width="0.7" filter="url(#cell-glow)">'
                f'<animate attributeName="opacity" values="0.78;1;0.78" dur="2.2s" repeatCount="indefinite"/>'
                f'</rect>'
            )
        elif count > 0:
            delay = (week * 0.08) % 3.0
            cells_svg.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell_size}" height="{cell_size}" rx="2.5" '
                f'fill="{fill}">'
                f'<animate attributeName="opacity" values="0.72;1;0.72" dur="3.4s" begin="{delay:.2f}s" repeatCount="indefinite"/>'
                f'</rect>'
            )
        else:
            cells_svg.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell_size}" height="{cell_size}" rx="2.5" '
                f'fill="{fill}" stroke="#21262d" stroke-width="0.5" opacity="0.85"/>'
            )

    num_weeks = max(weekly_totals.keys(), default=52) + 1
    grid_w = num_weeks * step

    months_svg = []
    for wk, m_name in sorted(month_labels.items()):
        mx = grid_x + wk * step
        months_svg.append(f'<text x="{mx:.1f}" y="56" class="axis-lbl">{m_name}</text>')

    # Weekly waveform along bottom (y: 196..256)
    wave_base_y = 252.0
    wave_max_h = 48.0
    max_wk = max(weekly_totals.values(), default=1) or 1

    wave_pts = []
    eq_bars = []
    for wk in range(num_weeks):
        wx = grid_x + wk * step + cell_size / 2
        wk_val = weekly_totals.get(wk, 0)
        wh = (wk_val / max_wk) * wave_max_h if wk_val > 0 else 2.0
        wy = wave_base_y - wh
        wave_pts.append(f"{wx:.1f},{wy:.1f}")
        bar_c = "#58a6ff" if wk_val > 0 else "#21262d"
        bar_op = "0.45" if wk_val > 0 else "0.4"
        eq_bars.append(
            f'<rect x="{wx - 2.5:.1f}" y="{wy:.1f}" width="5" height="{wh:.1f}" rx="2" '
            f'fill="{bar_c}" opacity="{bar_op}"/>'
        )

    polyline_pts = " ".join(wave_pts)
    area_pts = f"{grid_x + cell_size / 2:.1f},{wave_base_y:.1f} {polyline_pts} {grid_x + (num_weeks - 1) * step + cell_size / 2:.1f},{wave_base_y:.1f}"
    motion_path = "M " + " L ".join(wave_pts)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
    <linearGradient id="pulse-bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0d1117"/>
      <stop offset="100%" stop-color="#0b1220"/>
    </linearGradient>
    <linearGradient id="scanner-grad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#58a6ff" stop-opacity="0"/>
      <stop offset="50%" stop-color="#79c0ff" stop-opacity="0.32"/>
      <stop offset="85%" stop-color="#a5f3fc" stop-opacity="0.65"/>
      <stop offset="100%" stop-color="#58a6ff" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="wave-fill" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#58a6ff" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="#58a6ff" stop-opacity="0.02"/>
    </linearGradient>
    <filter id="cell-glow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="2.2" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <clipPath id="grid-clip">
      <rect x="{grid_x:.1f}" y="{grid_y - 4:.1f}" width="{grid_w:.1f}" height="110" rx="6"/>
    </clipPath>
    <style>
      .hud {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 13px; font-weight: 700; fill: #58a6ff; }}
      .meta {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; font-size: 11px; fill: #8b949e; }}
      .axis-lbl {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 10px; fill: #8b949e; }}
    </style>
  </defs>

  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="14" fill="url(#pulse-bg)" stroke="#30363d"/>

  <!-- HUD Header -->
  <text x="24" y="30" class="hud">shivang@github ~ $ ./contributions.sh --radar</text>
  <text x="836" y="30" text-anchor="end" class="meta">{total} contributions · {active_days} active days · Peak: {peak['count']} ({peak['date'][5:]})</text>

  <!-- Month labels -->
  {"".join(months_svg)}

  <!-- Contribution Matrix -->
  <g>
    {"".join(cells_svg)}
  </g>

  <!-- Sweeping Cyber Laser Scanner -->
  <g clip-path="url(#grid-clip)">
    <rect x="{grid_x - 40:.1f}" y="{grid_y - 4:.1f}" width="44" height="110" fill="url(#scanner-grad)">
      <animateTransform attributeName="transform" type="translate" from="0 0" to="{grid_w + 45:.1f} 0" dur="5.5s" repeatCount="indefinite"/>
    </rect>
  </g>

  <!-- Weekly Activity Waveform -->
  <text x="34" y="196" class="axis-lbl">WEEKLY VELOCITY PULSE</text>
  <line x1="34" y1="{wave_base_y:.1f}" x2="{grid_x + grid_w - gap:.1f}" y2="{wave_base_y:.1f}" stroke="#21262d" stroke-width="1"/>
  {"".join(eq_bars)}
  <polygon points="{area_pts}" fill="url(#wave-fill)"/>
  <polyline points="{polyline_pts}" fill="none" stroke="#58a6ff" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>

  <!-- Signal Tracer Dot -->
  <circle r="3.5" fill="#a5f3fc" filter="url(#cell-glow)">
    <animateMotion path="{motion_path}" dur="5.5s" repeatCount="indefinite"/>
  </circle>

  <text x="34" y="274" class="meta">Live Matrix Scan + Weekly Velocity</text>
  <text x="826" y="274" text-anchor="end" class="meta">Auto-synced via GitHub Actions</text>
</svg>
"""


def main():
    with open(DATA_INPUT, "r", encoding="utf-8") as f:
        data = json.load(f)
    svg = render_pulse_svg(data["days"])
    with open(SVG_OUTPUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Generated {SVG_OUTPUT}")


if __name__ == "__main__":
    main()
