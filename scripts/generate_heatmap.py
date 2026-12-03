#!/usr/bin/env python3
"""Generate GitHub Light and Dark contribution heatmap SVGs from public profile data."""

from __future__ import annotations

from datetime import date
from pathlib import Path
import os
import re
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "AnuragBhaskarya")
CONTRIB_URL = f"https://github.com/users/{USERNAME}/contributions"

THEMES = {
    "dark": {
        "levels": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
        "stroke": "#ffffff",
        "stroke_opacity": "0.06",
        "text": "#8b949e",
    },
    "light": {
        "levels": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
        "stroke": "#1b1f23",
        "stroke_opacity": "0.06",
        "text": "#57606a",
    },
}

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DAY_LABELS = {1: "Mon", 3: "Wed", 5: "Fri"}


def fetch_contributions(url: str) -> dict[date, int]:
    """Fetch public GitHub contributions calendar HTML and return {date: level}."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; heatmap-svg-generator/1.0)",
            "Accept": "text/html",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        html = resp.read().decode("utf-8", errors="replace")

    matches = re.findall(
        r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d)"'
        r'|data-level="(\d)"[^>]*data-date="(\d{4}-\d{2}-\d{2})"',
        html,
    )
    days: dict[date, int] = {}
    for d1, l1, l2, d2 in matches:
        d_str = d1 or d2
        lvl = int(l1 or l2)
        days[date.fromisoformat(d_str)] = max(0, min(4, lvl))

    if not days:
        raise RuntimeError(f"No contribution cells found at {url}")
    return days


def group_into_weeks(days: dict[date, int]) -> list[list[tuple[date, int]]]:
    """Group sorted days into Sunday-first columns matching GitHub's grid."""
    weeks: list[list[tuple[date, int]]] = []
    current_week: list[tuple[date, int]] = []
    for d in sorted(days):
        # Python weekday(): Mon=0..Sun=6 -> Sunday-first index: Sun=0..Sat=6
        gh_weekday = (d.weekday() + 1) % 7
        if gh_weekday == 0 and current_week:
            weeks.append(current_week)
            current_week = []
        current_week.append((d, days[d]))
    if current_week:
        weeks.append(current_week)
    return weeks


def build_svg(weeks: list[list[tuple[date, int]]], theme_name: str) -> str:
    """Render a transparent-background SVG contribution grid for a theme."""
    theme = THEMES[theme_name]
    left_pad = 32
    top_pad = 22
    cell = 11
    gap = 3
    step = cell + gap

    width = left_pad + len(weeks) * step + 4
    grid_bottom = top_pad + 7 * step
    height = grid_bottom + 24

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{USERNAME} GitHub contribution heatmap">',
        '  <style>',
        f'    .label {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 10px; fill: {theme["text"]}; }}',
        '  </style>',
    ]

    # Month labels along top (avoid overlapping adjacent labels)
    last_month = None
    last_label_x = -40
    for col, week in enumerate(weeks):
        first_day = week[0][0]
        if first_day.month != last_month:
            x = left_pad + col * step
            # Skip squeezed edge label on first narrow week when month changes immediately
            if col == 0 and len(weeks) > 1 and weeks[1][0][0].month != first_day.month:
                last_month = first_day.month
                continue
            if x - last_label_x >= 28:
                parts.append(f'  <text x="{x}" y="12" class="label">{MONTH_NAMES[first_day.month - 1]}</text>')
                last_label_x = x
            last_month = first_day.month

    # Weekday labels (Mon, Wed, Fri)
    for row, name in DAY_LABELS.items():
        y = top_pad + row * step + cell - 2
        parts.append(f'  <text x="0" y="{y}" class="label">{name}</text>')

    # Contribution squares
    for col, week in enumerate(weeks):
        x = left_pad + col * step
        for d, level in week:
            row = (d.weekday() + 1) % 7
            y = top_pad + row * step
            fill = theme["levels"][level]
            parts.append(
                f'  <rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" ry="2.5" '
                f'fill="{fill}" stroke="{theme["stroke"]}" stroke-opacity="{theme["stroke_opacity"]}" '
                f'stroke-width="1"><title>{d.isoformat()}</title></rect>'
            )

    # Bottom-right Less ... More legend
    legend_y = grid_bottom + 7
    legend_start_x = width - 4 - (5 * step) - 34
    parts.append(f'  <text x="{legend_start_x - 28}" y="{legend_y + cell - 2}" class="label">Less</text>')
    for idx, fill in enumerate(theme["levels"]):
        lx = legend_start_x + idx * step
        parts.append(
            f'  <rect x="{lx}" y="{legend_y}" width="{cell}" height="{cell}" rx="2.5" ry="2.5" '
            f'fill="{fill}" stroke="{theme["stroke"]}" stroke-opacity="{theme["stroke_opacity"]}" stroke-width="1" />'
        )
    parts.append(f'  <text x="{legend_start_x + 5 * step + 4}" y="{legend_y + cell - 2}" class="label">More</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    assets_dir = repo_root / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    days = fetch_contributions(CONTRIB_URL)
    weeks = group_into_weeks(days)

    for theme_name in ("dark", "light"):
        svg = build_svg(weeks, theme_name)
        (assets_dir / f"heatmap-{theme_name}.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
