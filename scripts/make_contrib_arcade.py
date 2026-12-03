from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

DATA_INPUT = "data/contributions.json"
SVG_OUTPUT = "contrib-arcade.svg"
IST = timezone(timedelta(hours=5, minutes=30))

# Arcade neon palette by contribution level
ARCADE_COLORS = {
    0: ("#111827", "#1f2937"),
    1: ("#1d4ed8", "#3b82f6"),
    2: ("#0284c7", "#38bdf8"),
    3: ("#7c3aed", "#c084fc"),
    4: ("#06b6d4", "#a5f3fc"),
}


def render_arcade_svg(days: list[dict]) -> str:
    width = 860
    height = 330

    today = datetime.now(IST).date()
    nonzero = [datetime.strptime(d["date"], "%Y-%m-%d").date() for d in days if d["count"] > 0]
    cutoff = max([today] + nonzero) if nonzero else today

    filtered = [d for d in days if datetime.strptime(d["date"], "%Y-%m-%d").date() <= cutoff]
    total = sum(d["count"] for d in filtered)
    active_days = sum(1 for d in filtered if d["count"] > 0)
    peak = max(filtered, key=lambda d: d["count"], default={"date": "—", "count": 0})

    # Current streak
    curr_streak = 0
    idx = len(filtered) - 1
    if idx >= 0 and filtered[idx]["count"] == 0 and idx > 0 and filtered[idx - 1]["count"] > 0:
        idx -= 1
    while idx >= 0 and filtered[idx]["count"] > 0:
        curr_streak += 1
        idx -= 1

    first_dt = datetime.strptime(filtered[0]["date"], "%Y-%m-%d").date()
    sun_offset = (first_dt.weekday() + 1) % 7
    grid_start = first_dt - timedelta(days=sun_offset)

    # Grid geometry
    cell = 11.5
    gap = 3.2
    step = cell + gap
    grid_x = 34.0
    grid_y = 66.0

    # Twinkling starfield
    stars_svg = []
    for i in range(42):
        sx = (i * 97 + 23) % (width - 40) + 20
        sy = (i * 53 + 41) % (height - 70) + 45
        sr = 0.9 if i % 3 else 1.5
        dur = 1.8 + (i % 5) * 0.6
        delay = (i * 0.27) % 3.0
        stars_svg.append(
            f'<circle cx="{sx}" cy="{sy}" r="{sr}" fill="#79c0ff" opacity="0.25">'
            f'<animate attributeName="opacity" values="0.12;0.75;0.12" dur="{dur:.1f}s" begin="{delay:.2f}s" repeatCount="indefinite"/>'
            f'</circle>'
        )

    # Active targets per week for laser hits
    week_targets: dict[int, tuple[float, float, int]] = {}
    blocks_svg = []

    for d in filtered:
        dt = datetime.strptime(d["date"], "%Y-%m-%d").date()
        delta_days = (dt - grid_start).days
        week = delta_days // 7
        dow = (dt.weekday() + 1) % 7
        x = grid_x + week * step
        y = grid_y + dow * step
        count = d["count"]
        level = min(4, max(0, d["level"]))
        fill, stroke = ARCADE_COLORS[level if count > 0 else 0]

        if count > 0:
            # Keep lowest (closest to ship) active block in each week as laser target
            if week not in week_targets or y > week_targets[week][1]:
                week_targets[week] = (x + cell / 2, y + cell / 2, count)

            glow = ' filter="url(#neon)"' if count >= 5 else ""
            # Invader-style notched pixel block + inner core
            blocks_svg.append(
                f'<g{glow}>'
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="2" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="0.9"/>'
                f'<rect x="{x + 3.5:.1f}" y="{y + 3.5:.1f}" width="4.5" height="4.5" rx="1" fill="#ffffff" opacity="0.55"/>'
                f'</g>'
            )
        else:
            blocks_svg.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="2" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="0.45" opacity="0.45"/>'
            )

    # Pick up to 8 evenly spaced active targets for the starfighter's attack patrol
    sorted_weeks = sorted(week_targets.keys())
    if sorted_weeks:
        stride = max(1, len(sorted_weeks) // 8)
        patrol_weeks = sorted_weeks[::stride][:8]
    else:
        patrol_weeks = [26]

    ship_y = 262.0
    cycle_dur = 8.0
    patrol_x = [week_targets[w][0] if w in week_targets else 430.0 for w in patrol_weeks]
    # Close the loop smoothly
    ship_values = ";".join(f"{px:.1f}" for px in (patrol_x + [patrol_x[0]]))

    # Build laser bolts & impact bursts synced to patrol stops
    lasers_svg = []
    bursts_svg = []
    n_stops = len(patrol_weeks)
    for i, wk in enumerate(patrol_weeks):
        tx, ty, cnt = week_targets.get(wk, (430.0, 120.0, 1))
        t_start = (i / n_stops) * cycle_dur
        laser_dur = cycle_dur / n_stops

        # KeyTimes for a crisp shot right when the ship arrives at (tx)
        lasers_svg.append(
            f'<rect x="{tx - 1.8:.1f}" y="{ship_y - 16:.1f}" width="3.6" height="16" rx="1.8" '
            f'fill="#22d3ee" filter="url(#neon)" opacity="0">'
            f'<animate attributeName="y" values="{ship_y - 16:.1f};{ty:.1f};{ty:.1f}" '
            f'keyTimes="0;0.45;1" dur="{laser_dur:.2f}s" begin="{t_start:.2f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;1;1;0;0" '
            f'keyTimes="0;0.08;0.45;0.55;1" dur="{laser_dur:.2f}s" begin="{t_start:.2f}s" repeatCount="indefinite"/>'
            f'</rect>'
        )

        # Impact flash + 4 shattering sparks at (tx, ty)
        bursts_svg.append(
            f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="3" fill="#ffffff" filter="url(#neon)" opacity="0">'
            f'<animate attributeName="r" values="2;13;2" keyTimes="0;0.5;1" '
            f'dur="{laser_dur:.2f}s" begin="{t_start + laser_dur * 0.4:.2f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;0.95;0" keyTimes="0;0.25;1" '
            f'dur="{laser_dur:.2f}s" begin="{t_start + laser_dur * 0.4:.2f}s" repeatCount="indefinite"/>'
            f'</circle>'
        )
        for dx_s, dy_s, col_s in [(-12, -12, "#22d3ee"), (12, -12, "#c084fc"), (-14, 10, "#79c0ff"), (14, 10, "#f472b6")]:
            bursts_svg.append(
                f'<rect x="{tx - 2:.1f}" y="{ty - 2:.1f}" width="4" height="4" rx="1" fill="{col_s}" opacity="0">'
                f'<animateTransform attributeName="transform" type="translate" '
                f'values="0,0; {dx_s},{dy_s}; {dx_s},{dy_s}" keyTimes="0;0.6;1" '
                f'dur="{laser_dur:.2f}s" begin="{t_start + laser_dur * 0.42:.2f}s" repeatCount="indefinite"/>'
                f'<animate attributeName="opacity" values="0;1;0" keyTimes="0;0.2;0.75" '
                f'dur="{laser_dur:.2f}s" begin="{t_start + laser_dur * 0.42:.2f}s" repeatCount="indefinite"/>'
                f'</rect>'
            )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
    <linearGradient id="space-bg" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#050810"/>
      <stop offset="60%" stop-color="#0b1020"/>
      <stop offset="100%" stop-color="#0d1117"/>
    </linearGradient>
    <linearGradient id="ship-grad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#a5f3fc"/>
      <stop offset="50%" stop-color="#38bdf8"/>
      <stop offset="100%" stop-color="#7c3aed"/>
    </linearGradient>
    <filter id="neon" x="-50%" y="-50%" width="200%" height="200%">
      <feGaussianBlur stdDeviation="2.6" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <style>
      .arcade-title {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 13px; font-weight: 800; fill: #22d3ee; letter-spacing: 2px; }}
      .hud-score {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 11.5px; font-weight: 700; fill: #e2e8f0; }}
      .hud-accent {{ fill: #c084fc; }}
      .footer-txt {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 10.5px; fill: #64748b; letter-spacing: 1px; }}
    </style>
  </defs>

  <!-- Arcade Cabinet Frame -->
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="14" fill="url(#space-bg)" stroke="#30363d"/>

  <!-- Starfield -->
  {"".join(stars_svg)}

  <!-- Top Arcade HUD -->
  <text x="24" y="30" class="hud-score">SCORE <tspan fill="#22d3ee">{total:05d}</tspan>   COMBO <tspan class="hud-accent">{curr_streak}x</tspan></text>
  <text x="430" y="30" text-anchor="middle" class="arcade-title" filter="url(#neon)">GITHUB INVADERS</text>
  <text x="836" y="30" text-anchor="end" class="hud-score">PEAK <tspan fill="#22d3ee">{peak['count']:03d}</tspan>   WAVES <tspan class="hud-accent">{active_days}</tspan></text>
  <line x1="20" y1="42" x2="840" y2="42" stroke="#1e293b" stroke-width="1"/>

  <!-- Contribution Invader Blocks -->
  <g>
    {"".join(blocks_svg)}
  </g>

  <!-- Laser Bolts & Shatter Bursts -->
  <g>
    {"".join(lasers_svg)}
    {"".join(bursts_svg)}
  </g>

  <!-- Neon Starfighter -->
  <g transform="translate({patrol_x[0]:.1f}, {ship_y:.1f})">
    <animateTransform attributeName="transform" type="translate"
      values="{';'.join(f'{px:.1f},{ship_y:.1f}' for px in (patrol_x + [patrol_x[0]]))}"
      dur="{cycle_dur:.1f}s" repeatCount="indefinite"/>
    <!-- Thruster glow -->
    <polygon points="-5,14 0,24 5,14" fill="#c084fc" filter="url(#neon)">
      <animate attributeName="opacity" values="0.6;1;0.6" dur="0.25s" repeatCount="indefinite"/>
    </polygon>
    <!-- Wing cannons -->
    <rect x="-15" y="-2" width="3" height="10" rx="1" fill="#22d3ee"/>
    <rect x="12" y="-2" width="3" height="10" rx="1" fill="#22d3ee"/>
    <!-- Ship hull -->
    <polygon points="0,-16 14,10 6,14 -6,14 -14,10" fill="url(#ship-grad)" stroke="#a5f3fc" stroke-width="1" filter="url(#neon)"/>
    <polygon points="0,-8 4,4 -4,4" fill="#0f172a"/>
  </g>

  <!-- Arcade Footer -->
  <line x1="20" y1="296" x2="840" y2="296" stroke="#1e293b" stroke-width="1"/>
  <text x="24" y="315" class="footer-txt">
    <tspan fill="#22d3ee">●</tspan> PLAYER 1 READY
    <animate attributeName="opacity" values="1;0.35;1" dur="1.4s" repeatCount="indefinite"/>
  </text>
  <text x="836" y="315" text-anchor="end" class="footer-txt">53 WEEKS · AUTO-SYNCED VIA GITHUB ACTIONS</text>
</svg>
"""


def main():
    with open(DATA_INPUT, "r", encoding="utf-8") as f:
        data = json.load(f)
    svg = render_arcade_svg(data["days"])
    with open(SVG_OUTPUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Generated {SVG_OUTPUT}")


if __name__ == "__main__":
    main()
