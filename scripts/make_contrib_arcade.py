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

    # Collect inactive background cells and active target blocks
    inactive_svg = []
    active_blocks = []  # (week, dow, x, y, count, level)

    for d in filtered:
        dt = datetime.strptime(d["date"], "%Y-%m-%d").date()
        delta_days = (dt - grid_start).days
        week = delta_days // 7
        dow = (dt.weekday() + 1) % 7
        x = grid_x + week * step
        y = grid_y + dow * step
        count = d["count"]
        level = min(4, max(0, d["level"]))

        if count > 0:
            active_blocks.append((week, dow, x, y, count, level))
        else:
            fill, stroke = ARCADE_COLORS[0]
            inactive_svg.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="2" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="0.45" opacity="0.45"/>'
            )

    # Order targets left-to-right, bottom-to-top (closest to starfighter first)
    active_blocks.sort(key=lambda b: (b[0], -b[1]))

    n_targets = max(1, len(active_blocks))
    cycle_dur = max(10.0, n_targets * 0.36)
    attack_window = 0.92  # First 92% destroys all blocks; last 8% respawns wave
    slot = attack_window / n_targets

    ship_y = 262.0
    blocks_svg = []
    lasers_svg = []
    bursts_svg = []

    ship_positions = []
    ship_keytimes = []

    for i, (week, dow, x, y, count, level) in enumerate(active_blocks):
        cx = x + cell / 2
        cy = y + cell / 2
        fill, stroke = ARCADE_COLORS[level]
        glow = ' filter="url(#neon)"' if count >= 5 else ""

        t_start = i * slot
        t_arrive = t_start + 0.25 * slot
        t_hit = t_start + 0.60 * slot
        t_vanish = min(0.935, t_hit + 0.004)
        t_end = t_start + 0.96 * slot

        ship_positions.append(f"{cx:.1f},{ship_y:.1f}")
        ship_keytimes.append(f"{t_arrive:.4f}")

        # Block stays visible until t_hit, vanishes until 0.94, respawns at 0.98..1
        blocks_svg.append(
            f'<g{glow}>'
            f'<animate attributeName="opacity" values="1;1;0;0;1;1" '
            f'keyTimes="0;{t_hit:.4f};{t_vanish:.4f};0.9450;0.9850;1" '
            f'dur="{cycle_dur:.2f}s" repeatCount="indefinite"/>'
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="2" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="0.9"/>'
            f'<rect x="{x + 3.5:.1f}" y="{y + 3.5:.1f}" width="4.5" height="4.5" rx="1" fill="#ffffff" opacity="0.55"/>'
            f'</g>'
        )

        # Laser bolt travels from ship to (cx, cy) between t_arrive and t_hit
        lasers_svg.append(
            f'<rect x="{cx - 1.8:.1f}" y="{ship_y - 16:.1f}" width="3.6" height="15" rx="1.8" '
            f'fill="#22d3ee" filter="url(#neon)" opacity="0">'
            f'<animate attributeName="y" values="{ship_y - 16:.1f};{ship_y - 16:.1f};{cy:.1f};{cy:.1f}" '
            f'keyTimes="0;{t_arrive:.4f};{t_hit:.4f};1" dur="{cycle_dur:.2f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;0;1;1;0;0" '
            f'keyTimes="0;{t_arrive:.4f};{min(t_hit - 0.001, t_arrive + 0.003):.4f};{t_hit:.4f};{t_vanish:.4f};1" '
            f'dur="{cycle_dur:.2f}s" repeatCount="indefinite"/>'
            f'</rect>'
        )

        # Impact flash + 4 shattering sparks at (cx, cy)
        bursts_svg.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3" fill="#ffffff" filter="url(#neon)" opacity="0">'
            f'<animate attributeName="r" values="2;2;13;2;2" '
            f'keyTimes="0;{t_hit:.4f};{min(0.94, t_hit + 0.25 * slot):.4f};{min(0.945, t_end):.4f};1" '
            f'dur="{cycle_dur:.2f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;0;0.95;0;0" '
            f'keyTimes="0;{t_hit:.4f};{min(0.94, t_hit + 0.12 * slot):.4f};{min(0.945, t_end):.4f};1" '
            f'dur="{cycle_dur:.2f}s" repeatCount="indefinite"/>'
            f'</circle>'
        )
        for dx_s, dy_s, col_s in [(-11, -11, "#22d3ee"), (11, -11, "#c084fc"), (-13, 9, "#79c0ff"), (13, 9, "#f472b6")]:
            bursts_svg.append(
                f'<rect x="{cx - 2:.1f}" y="{cy - 2:.1f}" width="4" height="4" rx="1" fill="{col_s}" opacity="0">'
                f'<animateTransform attributeName="transform" type="translate" '
                f'values="0,0;0,0;{dx_s},{dy_s};{dx_s},{dy_s}" '
                f'keyTimes="0;{t_hit:.4f};{min(0.945, t_end):.4f};1" '
                f'dur="{cycle_dur:.2f}s" repeatCount="indefinite"/>'
                f'<animate attributeName="opacity" values="0;0;1;0;0" '
                f'keyTimes="0;{t_hit:.4f};{min(0.94, t_hit + 0.1 * slot):.4f};{min(0.945, t_end):.4f};1" '
                f'dur="{cycle_dur:.2f}s" repeatCount="indefinite"/>'
                f'</rect>'
            )

    if active_blocks:
        first_pos = ship_positions[0]
        ship_values = f"{first_pos};" + ";".join(ship_positions) + f";{first_pos}"
        ship_times = "0;" + ";".join(ship_keytimes) + ";1"
    else:
        ship_values = f"430.0,{ship_y:.1f};430.0,{ship_y:.1f}"
        ship_times = "0;1"
        first_pos = f"430.0,{ship_y:.1f}"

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

  <!-- Contribution Grid -->
  <g>
    {"".join(inactive_svg)}
    {"".join(blocks_svg)}
  </g>

  <!-- Laser Bolts & Shatter Bursts -->
  <g>
    {"".join(lasers_svg)}
    {"".join(bursts_svg)}
  </g>

  <!-- Neon Starfighter -->
  <g transform="translate({first_pos})">
    <animateTransform attributeName="transform" type="translate"
      values="{ship_values}" keyTimes="{ship_times}"
      dur="{cycle_dur:.2f}s" repeatCount="indefinite"/>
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
