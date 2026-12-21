"""Proportional Chassis Sheet Generator (SVG, printable HTML, TikZ/PDF, and PNG).

Triangle and Square mats use A3 landscape (420mm x 297mm).
Wide mats use Half-A2 (594mm x 210mm, equivalent to 2x A4 landscape).
All mats share an exact isotropic scale of 1 arena board unit = 140mm.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from playtest.engine.field import get_mat_board_grid, get_mat_sheet_spec
from .data import (
    A3_HEIGHT_MM,
    A3_WIDTH_MM,
    CARD_HEIGHT_MM,
    CARD_WIDTH_MM,
    CHASSIS_TEMPLATES,
    WORKSPACE_DIR,
    get_chassis_definitions,
    sanitize_filename,
)

ICONS_DIR = WORKSPACE_DIR / "pictures" / "icons"


def tex_escape(s: Any) -> str:
    """Escapes special LaTeX characters in plain text strings."""
    s = str(s)
    s = s.replace("\\", r"\textbackslash{}")
    s = s.replace("&", r"\&")
    s = s.replace("%", r"\%")
    s = s.replace("$", r"\$")
    s = s.replace("#", r"\#")
    s = s.replace("_", r"\_")
    s = s.replace("{", r"\{")
    s = s.replace("}", r"\}")
    s = s.replace("~", r"\textasciitilde{}")
    s = s.replace("^", r"\textasciicircum{}")
    return s


def generate_chassis_svg(chassis: Dict[str, Any]) -> str:
    """Generates an SVG string sized proportionally to the chassis template.

    - Square & Triangle: A3 landscape (420mm x 297mm)
    - Wide: Half-A2 (594mm x 210mm, 2x A4 landscape)
    Uses a clean engineering grid background and card-design-coherent styling
    matching the automata sheets.
    """
    name = chassis.get("name", "Chassis")
    weight = chassis.get("weight", 0)
    cost = chassis.get("cost", 0)
    flip = chassis.get("flip_strength", 0)
    tpl_name = chassis.get("template", "Square")
    keywords = (chassis.get("keywords") or "").strip()
    text = (chassis.get("text") or "").strip()
    pic_url = chassis.get("picture_url") or (f"/{chassis.get('picture')}" if chassis.get("picture") else "")

    spec = get_mat_sheet_spec(tpl_name)
    sheet_w = float(spec["sheet_w"])
    sheet_h = float(spec["sheet_h"])
    origin_x = float(spec["origin_x"])
    origin_y = float(spec["origin_y"])
    paper_label = str(spec["paper_label"])
    is_wide = tpl_name.lower() == "wide"

    geom = CHASSIS_TEMPLATES.get(tpl_name, CHASSIS_TEMPLATES["Square"])
    points = geom.get("points", [])
    pts_str = " ".join(f"{p[0]},{p[1]}" for p in points)
    p0 = points[0] if points else [81.2, 21.2]

    # Arena board-unit grid projected isotropically (1.0u = 140mm) onto this mat
    board_grid = get_mat_board_grid(tpl_name, sheet_w=sheet_w, sheet_h=sheet_h)
    board_grid_svg_parts: List[str] = ['  <g class="board-unit-grid">']
    for tile in board_grid["occupied_tiles"]:
        board_grid_svg_parts.append(
            f'    <rect x="{tile["x"]:.2f}" y="{tile["y"]:.2f}" width="{tile["w"]:.2f}" height="{tile["h"]:.2f}" '
            f'fill="rgba(59, 130, 246, 0.06)" stroke="#64748b" stroke-width="0.9"/>'
        )
    for mx in board_grid["minor_x"]:
        board_grid_svg_parts.append(
            f'    <line x1="{mx:.2f}" y1="0" x2="{mx:.2f}" y2="{sheet_h}" '
            f'stroke="#94a3b8" stroke-width="0.45" stroke-dasharray="2.5,2.5" opacity="0.55"/>'
        )
    for my in board_grid["minor_y"]:
        board_grid_svg_parts.append(
            f'    <line x1="0" y1="{my:.2f}" x2="{sheet_w}" y2="{my:.2f}" '
            f'stroke="#94a3b8" stroke-width="0.45" stroke-dasharray="2.5,2.5" opacity="0.55"/>'
        )
    for mx in board_grid["major_x"]:
        board_grid_svg_parts.append(
            f'    <line x1="{mx:.2f}" y1="0" x2="{mx:.2f}" y2="{sheet_h}" '
            f'stroke="#475569" stroke-width="0.95" opacity="0.75"/>'
        )
    for my in board_grid["major_y"]:
        board_grid_svg_parts.append(
            f'    <line x1="0" y1="{my:.2f}" x2="{sheet_w}" y2="{my:.2f}" '
            f'stroke="#475569" stroke-width="0.95" opacity="0.75"/>'
        )
    # Intersection dots at board-unit corners
    for mx in board_grid["major_x"]:
        for my in board_grid["major_y"]:
            board_grid_svg_parts.append(
                f'    <circle cx="{mx:.2f}" cy="{my:.2f}" r="1.1" fill="#475569" opacity="0.8"/>'
            )
    board_grid_svg_parts.append("  </g>")
    board_grid_svg = "\n".join(board_grid_svg_parts)

    # Chassis boundary label placement (cleanly inside each template outline)
    if tpl_name == "Square":
        lbl_x, lbl_y, lbl_anchor = 334.8, 27.5, "end"
    elif tpl_name == "Triangle":
        lbl_x, lbl_y, lbl_anchor = 402.0, 175.5, "end"
    elif tpl_name == "Wide":
        lbl_x, lbl_y, lbl_anchor = 561.8, 77.5, "end"
    else:
        lbl_x, lbl_y, lbl_anchor = p0[0] + 3.0, p0[1] + 6.0, "start"

    # Info plate layout: compact horizontal plate above boundary for Wide, vertical corner plate for A3 mats
    if is_wide:
        kw_svg = ""
        if keywords:
            badges = []
            kw_list = [k.strip() for k in keywords.split(";") if k.strip()]
            for idx, kw in enumerate(kw_list):
                kw_x = 4 + (idx * 22)
                badges.append(
                    f'<rect x="{kw_x}" y="0" width="20" height="5.5" rx="1.5" fill="#1565c0"/>'
                    f'<text x="{kw_x + 10}" y="4" fill="#ffffff" font-family="sans-serif" font-size="2.6" font-weight="bold" text-anchor="middle">{kw}</text>'
                )
            kw_svg = f'<g transform="translate(0, 31)">{"".join(badges)}</g>'
        text_svg = (
            f'<text x="4" y="42" fill="#334155" font-family="sans-serif" font-size="2.8">{text}</text>'
            if text else ""
        )
        plate_svg = f"""  <g class="chassis-corner-plate" transform="translate(12, 8)">
    <rect x="0" y="0" width="136" height="48" rx="3" fill="#ffffff" stroke="#cbd5e1" stroke-width="0.8"/>
    <text x="4" y="8" fill="#0f172a" font-family="system-ui, -apple-system, sans-serif" font-size="5.0" font-weight="bold">{name}</text>
    <text x="4" y="13" fill="#64748b" font-family="system-ui, -apple-system, sans-serif" font-size="3.3">Template: {tpl_name} (4x1)</text>
    <g transform="translate(4, 16.5)">
      <rect x="0" y="0" width="84" height="11" rx="2" fill="#f8fafc" stroke="#e2e8f0" stroke-width="0.5"/>
      <text x="14" y="4" fill="#64748b" font-family="sans-serif" font-size="2.5" font-weight="bold" text-anchor="middle">WEIGHT</text>
      <text x="14" y="9" fill="#0f172a" font-family="sans-serif" font-size="4.0" font-weight="bold" text-anchor="middle">{weight}</text>
      <line x1="28" y1="1.5" x2="28" y2="9.5" stroke="#e2e8f0" stroke-width="0.5"/>
      <text x="42" y="4" fill="#64748b" font-family="sans-serif" font-size="2.5" font-weight="bold" text-anchor="middle">COST</text>
      <text x="42" y="9" fill="#008014" font-family="sans-serif" font-size="4.0" font-weight="bold" text-anchor="middle">${cost}</text>
      <line x1="56" y1="1.5" x2="56" y2="9.5" stroke="#e2e8f0" stroke-width="0.5"/>
      <text x="70" y="4" fill="#64748b" font-family="sans-serif" font-size="2.5" font-weight="bold" text-anchor="middle">FLIP STR</text>
      <text x="70" y="9" fill="#b91c1c" font-family="sans-serif" font-size="4.0" font-weight="bold" text-anchor="middle">{flip}</text>
    </g>
    {f'<image href="{pic_url}" x="92" y="6" width="40" height="36" preserveAspectRatio="xMidYMid meet"/>' if pic_url else ''}
    {kw_svg}
    {text_svg}
  </g>"""
    else:
        plate_w = 72 if tpl_name == "Square" else 88
        plate_x = 6 if tpl_name == "Square" else 12
        inner_w = plate_w - 8
        kw_svg = ""
        if keywords:
            badges = []
            kw_list = [k.strip() for k in keywords.split(";") if k.strip()]
            for idx, kw in enumerate(kw_list):
                kw_x = 4 + (idx * 22)
                badges.append(
                    f'<rect x="{kw_x}" y="0" width="20" height="5.5" rx="1.5" fill="#1565c0"/>'
                    f'<text x="{kw_x + 10}" y="4" fill="#ffffff" font-family="sans-serif" font-size="2.6" font-weight="bold" text-anchor="middle">{kw}</text>'
                )
            kw_svg = f'<g transform="translate(0, 52)">{"".join(badges)}</g>'
        text_svg = ""
        if text:
            text_svg = f'<text x="4" y="61" fill="#334155" font-family="sans-serif" font-size="2.8">{text}</text>'
        plate_h = 66 if (keywords or text) else 54
        c1 = inner_w / 6.0
        c2 = inner_w / 2.0
        c3 = inner_w * 5.0 / 6.0
        d1 = inner_w / 3.0
        d2 = inner_w * 2.0 / 3.0
        plate_svg = f"""  <g class="chassis-corner-plate" transform="translate({plate_x}, 10)">
    <rect x="0" y="0" width="{plate_w}" height="{plate_h}" rx="3" fill="#ffffff" stroke="#cbd5e1" stroke-width="0.8"/>
    <text x="{plate_w/2:.1f}" y="7.5" fill="#0f172a" font-family="system-ui, -apple-system, sans-serif" font-size="{4.6 if tpl_name == 'Square' else 5.2}" font-weight="bold" text-anchor="middle">{name}</text>
    <text x="{plate_w/2:.1f}" y="12.5" fill="#64748b" font-family="system-ui, -apple-system, sans-serif" font-size="3.5" text-anchor="middle">Template: {tpl_name}</text>
    {f'<image href="{pic_url}" x="4" y="15" width="{inner_w}" height="23" preserveAspectRatio="xMidYMid meet"/>' if pic_url else ''}
    <g transform="translate(4, 39.5)">
      <rect x="0" y="0" width="{inner_w}" height="11" rx="2" fill="#f8fafc" stroke="#e2e8f0" stroke-width="0.5"/>
      <text x="{c1:.1f}" y="4" fill="#64748b" font-family="sans-serif" font-size="2.4" font-weight="bold" text-anchor="middle">WEIGHT</text>
      <text x="{c1:.1f}" y="9" fill="#0f172a" font-family="sans-serif" font-size="4.0" font-weight="bold" text-anchor="middle">{weight}</text>
      <line x1="{d1:.1f}" y1="1.5" x2="{d1:.1f}" y2="9.5" stroke="#e2e8f0" stroke-width="0.5"/>
      <text x="{c2:.1f}" y="4" fill="#64748b" font-family="sans-serif" font-size="2.4" font-weight="bold" text-anchor="middle">COST</text>
      <text x="{c2:.1f}" y="9" fill="#008014" font-family="sans-serif" font-size="4.0" font-weight="bold" text-anchor="middle">${cost}</text>
      <line x1="{d2:.1f}" y1="1.5" x2="{d2:.1f}" y2="9.5" stroke="#e2e8f0" stroke-width="0.5"/>
      <text x="{c3:.1f}" y="4" fill="#64748b" font-family="sans-serif" font-size="2.4" font-weight="bold" text-anchor="middle">FLIP STR</text>
      <text x="{c3:.1f}" y="9" fill="#b91c1c" font-family="sans-serif" font-size="4.0" font-weight="bold" text-anchor="middle">{flip}</text>
    </g>
    {kw_svg}
    {text_svg}
  </g>"""

    heading_y = 16.0 if is_wide else 13.0
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {sheet_w} {sheet_h}" width="{sheet_w}mm" height="{sheet_h}mm" class="chassis-sheet-svg">
  <defs>
    <pattern id="grid-10" width="10" height="10" patternUnits="userSpaceOnUse">
      <path d="M 10 0 L 0 0 0 10" fill="none" stroke="#f1f5f9" stroke-width="0.3"/>
    </pattern>
    <pattern id="grid-50" width="50" height="50" patternUnits="userSpaceOnUse">
      <rect width="50" height="50" fill="url(#grid-10)"/>
      <path d="M 50 0 L 0 0 0 50" fill="none" stroke="#e2e8f0" stroke-width="0.45"/>
    </pattern>
    <marker id="arrow" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#15803d"/>
    </marker>
  </defs>

  <!-- Sheet Background (Clean Light Engineering Grid) -->
  <rect x="0" y="0" width="{sheet_w}" height="{sheet_h}" fill="#ffffff" stroke="#cbd5e1" stroke-width="1"/>

  <!-- Subtle 10mm Snap Grid Layer -->
  <rect x="0" y="0" width="{sheet_w}" height="{sheet_h}" fill="url(#grid-50)"/>

  <!-- Arena Board-Unit Grid Layer (1.0u = 140mm isotropic, tile-center aligned) -->
{board_grid_svg}

  <!-- Centerlines (through chassis center pin) -->
  <line x1="{origin_x}" y1="24" x2="{origin_x}" y2="{sheet_h - 16}" stroke="#93c5fd" stroke-width="0.4" stroke-dasharray="4,4" opacity="0.5"/>
  <line x1="20" y1="{origin_y}" x2="{sheet_w - 20}" y2="{origin_y}" stroke="#93c5fd" stroke-width="0.4" stroke-dasharray="4,4" opacity="0.5"/>
  <circle cx="{origin_x}" cy="{origin_y}" r="2.2" fill="#0f172a" opacity="0.75"/>

  <!-- Chassis Boundary Shape -->
  <polygon points="{pts_str}" fill="rgba(2, 132, 199, 0.03)" stroke="#0284c7" stroke-width="2.0" stroke-dasharray="6,4" stroke-linejoin="round" class="chassis-boundary-shape"/>
  <text x="{lbl_x:.1f}" y="{lbl_y:.1f}" fill="#0284c7" font-family="sans-serif" font-size="3.8" font-weight="bold" text-anchor="{lbl_anchor}">Chassis Boundary ({tpl_name})</text>

  <!-- Forward / Facing Indicator -->
  <g class="facing-indicator" transform="translate({origin_x}, {heading_y})">
    <line x1="0" y1="7" x2="0" y2="0" stroke="#15803d" stroke-width="1.8" marker-end="url(#arrow)"/>
    <text x="0" y="-2" fill="#15803d" font-family="sans-serif" font-size="4.8" font-weight="bold" text-anchor="middle" letter-spacing="1">FRONT / HEADING</text>
  </g>

  <!-- Chassis Corner Information Plate (Card-Coherent Styling) -->
{plate_svg}

  <!-- Rules Note on Sheet -->
  <g class="sheet-rules-note" transform="translate({sheet_w - 150}, {8 if is_wide else 8})">
    <text x="142" y="6" fill="#64748b" font-family="sans-serif" font-size="3.4" text-anchor="end">{paper_label} - 1 Tile = 140mm - Cards: 44mm x 64mm</text>
    <text x="142" y="10.5" fill="#64748b" font-family="sans-serif" font-size="3.4" text-anchor="end">All installed robot cards must sit on or within the chassis boundary</text>
  </g>

  <!-- Scale Bar (Bottom Right) -->
  <g class="scale-bar" transform="translate({sheet_w - 60}, {sheet_h - 9})">
    <line x1="0" y1="0" x2="44" y2="0" stroke="#64748b" stroke-width="0.8"/>
    <line x1="0" y1="-2" x2="0" y2="2" stroke="#64748b" stroke-width="0.8"/>
    <line x1="44" y1="-2" x2="44" y2="2" stroke="#64748b" stroke-width="0.8"/>
    <text x="22" y="5" fill="#64748b" font-family="sans-serif" font-size="3.5" text-anchor="middle">Card Width (44mm)</text>
  </g>
</svg>
"""
    return svg


def generate_printable_html(chassis: Dict[str, Any]) -> str:
    """Generates a standalone printable HTML page sized to the chassis mat."""
    svg_content = generate_chassis_svg(chassis)
    name = chassis.get("name", "Chassis")
    tpl_name = chassis.get("template", "Square")
    spec = get_mat_sheet_spec(tpl_name)
    sheet_w = float(spec["sheet_w"])
    sheet_h = float(spec["sheet_h"])
    css_page_size = str(spec["css_page_size"])
    paper_label = str(spec["paper_label"])
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>{name} - {paper_label}</title>
  <style>
    @page {{
      size: {css_page_size};
      margin: 0;
    }}
    body {{
      margin: 0;
      padding: 0;
      background: #f1f5f9;
      display: flex;
      justify-content: center;
      align-items: center;
      min-height: 100vh;
      font-family: system-ui, -apple-system, sans-serif;
    }}
    .sheet-wrapper {{
      width: {sheet_w:g}mm;
      height: {sheet_h:g}mm;
      box-sizing: border-box;
      box-shadow: 0 10px 30px rgba(0,0,0,0.15);
      background: #ffffff;
    }}
    svg {{
      width: 100%;
      height: 100%;
      display: block;
    }}
    @media print {{
      body {{
        background: none;
      }}
      .sheet-wrapper {{
        box-shadow: none;
      }}
    }}
  </style>
</head>
<body>
  <div class="sheet-wrapper">
    {svg_content}
  </div>
</body>
</html>
"""
    return html


def generate_chassis_tikz(chassis: Dict[str, Any]) -> str:
    """Generates TikZ code for a standalone chassis sheet page sized to the template."""
    name = chassis.get("name", "Chassis")
    weight = int(chassis.get("weight", 0) or 0)
    cost = int(chassis.get("cost", 0) or 0)
    flip = chassis.get("flip_strength", 0)
    tpl_name = chassis.get("template", "Square")
    keywords = (chassis.get("keywords") or "").strip()
    text = (chassis.get("text") or "").strip()
    pic_rel = chassis.get("picture", "").strip()

    spec = get_mat_sheet_spec(tpl_name)
    sheet_w = float(spec["sheet_w"])
    sheet_h = float(spec["sheet_h"])
    origin_x = float(spec["origin_x"])
    origin_y = float(spec["origin_y"])
    paper_label_tex = str(spec["paper_label_tex"])
    is_wide = tpl_name.lower() == "wide"

    geom = CHASSIS_TEMPLATES.get(tpl_name, CHASSIS_TEMPLATES["Square"])
    points = geom.get("points", [])
    pts_str = " -- ".join(f"({p[0]:.1f}, {p[1]:.1f})" for p in points)
    p0 = points[0] if points else [81.2, 21.2]

    # Coherent weight icons (0.45cm matches standard text line height)
    if weight > 0:
        weight_icons = r"\;".join([r"\raisebox{-0.15ex}{\weighticon[0.45cm]}"] * weight)
        weight_markup = rf"{weight_icons} \enspace ({weight})"
    else:
        weight_markup = "0"

    # Coherent cost (green dollar signs)
    if cost > 0:
        cost_signs = r"\$" * cost
        cost_markup = rf"\textcolor{{costgreen}}{{\textbf{{{cost_signs}}}}} \enspace (\${cost})"
    else:
        cost_markup = r"\$0"

    # Keywords badges
    kw_badges = []
    if keywords:
        for kw in keywords.split(";"):
            kw = kw.strip()
            if kw:
                kw_badges.append(rf"\keywordbadge{{kw_blue}}{{{tex_escape(kw)}}}")
    kw_markup = r"\enspace ".join(kw_badges)

    lines = []
    lines.append(r"\noindent\begin{tikzpicture}[remember picture, overlay, shift={(current page.north west)}, x=1mm, y=-1mm]")
    lines.append(rf"  \path (0,0) rectangle ({sheet_w:g}, {sheet_h:g});")

    # 1. Background Engineering Grid (10mm minor, 50mm light reference)
    lines.append(r"  % Background Engineering Grid")
    lines.append(rf"  \draw[black!4, step=10] (0,0) grid ({sheet_w:g}, {sheet_h:g});")
    lines.append(rf"  \draw[black!8, step=50] (0,0) grid ({sheet_w:g}, {sheet_h:g});")

    # 1b. Arena Board-Unit Grid (1.0u = 140mm isotropic, tile-center aligned)
    board_grid = get_mat_board_grid(tpl_name, sheet_w=sheet_w, sheet_h=sheet_h)
    lines.append(r"  % Arena Board-Unit Grid")
    for tile in board_grid["occupied_tiles"]:
        x0, y0 = tile["x"], tile["y"]
        x1, y1 = x0 + tile["w"], y0 + tile["h"]
        lines.append(
            rf"  \filldraw[fill=blue!4, draw=black!45, line width=0.8pt] ({x0:.2f}, {y0:.2f}) rectangle ({x1:.2f}, {y1:.2f});"
        )
    for mx in board_grid["minor_x"]:
        lines.append(
            rf"  \draw[black!28, line width=0.4pt, dash pattern=on 2mm off 2mm] ({mx:.2f}, 0) -- ({mx:.2f}, {sheet_h:g});"
        )
    for my in board_grid["minor_y"]:
        lines.append(
            rf"  \draw[black!28, line width=0.4pt, dash pattern=on 2mm off 2mm] (0, {my:.2f}) -- ({sheet_w:g}, {my:.2f});"
        )
    for mx in board_grid["major_x"]:
        lines.append(
            rf"  \draw[black!55, line width=0.85pt] ({mx:.2f}, 0) -- ({mx:.2f}, {sheet_h:g});"
        )
    for my in board_grid["major_y"]:
        lines.append(
            rf"  \draw[black!55, line width=0.85pt] (0, {my:.2f}) -- ({sheet_w:g}, {my:.2f});"
        )
    for mx in board_grid["major_x"]:
        for my in board_grid["major_y"]:
            lines.append(rf"  \fill[black!60] ({mx:.2f}, {my:.2f}) circle (1.0mm);")

    # 2. Centerlines & Center Pin
    lines.append(r"  % Centerlines")
    lines.append(rf"  \draw[cyan!40!black, line width=0.4pt, dash pattern=on 4mm off 4mm, opacity=0.3] ({origin_x:g}, 22) -- ({origin_x:g}, {sheet_h - 14:g});")
    lines.append(rf"  \draw[cyan!40!black, line width=0.4pt, dash pattern=on 4mm off 4mm, opacity=0.3] (16, {origin_y:g}) -- ({sheet_w - 16:g}, {origin_y:g});")
    lines.append(rf"  \fill[black!75] ({origin_x:g}, {origin_y:g}) circle (2.0mm);")

    # 3. Chassis Boundary Outline
    lines.append(r"  % Chassis Boundary Outline")
    lines.append(rf"  \draw[cyan!60!blue, line width=1.4pt, line join=round, dashed] {pts_str} -- cycle;")
    if tpl_name == "Square":
        label_pos = "at (335.8, 24.5) "
        label_anchor = "anchor=north east"
    elif tpl_name == "Triangle":
        label_pos = "at (402.0, 172.0) "
        label_anchor = "anchor=north east"
    elif tpl_name == "Wide":
        label_pos = "at (562.0, 74.0) "
        label_anchor = "anchor=north east"
    else:
        label_pos = f"at ({p0[0] + 2:.1f}, {p0[1] + 2:.1f}) "
        label_anchor = "anchor=north west"

    lines.append(
        rf"  \node[{label_anchor}, font=\sffamily\scriptsize\bfseries, text=cyan!60!blue] "
        rf"{label_pos}{{Chassis Boundary ({tex_escape(tpl_name)})}};"
    )

    # 4. Forward Heading Indicator
    lines.append(r"  % Forward Heading Indicator")
    if is_wide:
        lines.append(rf"  \draw[line width=1.6pt, -{{Triangle[length=2.8mm]}}, green!60!black] ({origin_x:g}, 22) -- ({origin_x:g}, 12);")
        lines.append(rf"  \node[anchor=south, font=\sffamily\bfseries\footnotesize, text=green!60!black] at ({origin_x:g}, 11) {{FRONT / HEADING}};")
    else:
        lines.append(rf"  \draw[line width=1.6pt, -{{Triangle[length=2.8mm]}}, green!60!black] ({origin_x:g}, 20) -- ({origin_x:g}, 11);")
        lines.append(rf"  \node[anchor=south, font=\sffamily\bfseries\footnotesize, text=green!60!black] at ({origin_x:g}, 10) {{FRONT / HEADING}};")

    # 5. Chassis Info Plate (Top-Left, sized cleanly outside boundary)
    lines.append(r"  % Chassis Information Plate")
    if is_wide:
        lines.append(r"  \node[anchor=north west, fill=white, draw=black!30, rounded corners=2.5mm, inner sep=2.5mm, line width=0.8pt] at (12, 6) {")
        lines.append(r"    \begin{minipage}{96mm}")
        lines.append(rf"      {{\Large\bfseries\sffamily {tex_escape(name)}}} \par\vspace{{0.8mm}}")
        lines.append(rf"      {{\footnotesize\sffamily\textbf{{Template:}} {tex_escape(tpl_name)} (4$\times$1) \quad \textbf{{FLIP STRENGTH:}} \textcolor{{durabilityred}}{{\textbf{{{flip}}}}}}} \par\vspace{{1.0mm}}")
        lines.append(r"      {\sffamily\footnotesize")
        lines.append(rf"        \textbf{{WEIGHT:}}\enspace {weight_markup} \quad \textbf{{COST:}}\enspace {cost_markup}")
        lines.append(r"      } \par\vspace{0.8mm}")
        if kw_markup:
            lines.append(rf"      {kw_markup} \par\vspace{{0.8mm}}")
        if text:
            lines.append(rf"      {{\sffamily\footnotesize {tex_escape(text)}}}")
        lines.append(r"    \end{minipage}")
        if pic_rel and (WORKSPACE_DIR / pic_rel).is_file():
            lines.append(r"    \hspace{2mm}")
            lines.append(rf"    \raisebox{{-0.45\height}}{{\includegraphics[width=34mm, max height=30mm, keepaspectratio]{{{pic_rel}}}}}")
        lines.append(r"  };")
    else:
        plate_pos = "(6, 8)" if tpl_name == "Square" else "(10, 8)"
        plate_w_mm = "64mm" if tpl_name == "Square" else "82mm"
        img_w_mm = "56mm" if tpl_name == "Square" else "72mm"
        title_size = r"\Large" if tpl_name == "Square" else r"\LARGE"
        lines.append(rf"  \node[anchor=north west, fill=white, draw=black!30, rounded corners=2.5mm, inner sep=2.5mm, line width=0.8pt] at {plate_pos} {{")
        lines.append(rf"    \begin{{minipage}}{{{plate_w_mm}}}")
        lines.append(rf"      {{{title_size}\bfseries\sffamily {tex_escape(name)}}} \par\vspace{{1.0mm}}")
        lines.append(rf"      {{\small\sffamily\textbf{{Template:}} {tex_escape(tpl_name)}}} \par\vspace{{1.6mm}}")
        lines.append(r"      {\sffamily\footnotesize")
        lines.append(rf"        \textbf{{WEIGHT:}}\enspace {weight_markup} \par\vspace{{0.8mm}}")
        lines.append(rf"        \textbf{{COST:}}\enspace {cost_markup} \par\vspace{{0.8mm}}")
        lines.append(rf"        \textbf{{FLIP STRENGTH:}}\enspace \textcolor{{durabilityred}}{{\textbf{{{flip}}}}}")
        lines.append(r"      } \par\vspace{1.2mm}")

        if kw_markup:
            lines.append(rf"      {kw_markup} \par\vspace{{1.2mm}}")
        if text:
            lines.append(rf"      {{\sffamily\footnotesize {tex_escape(text)}}} \par\vspace{{1.2mm}}")

        if pic_rel and (WORKSPACE_DIR / pic_rel).is_file():
            lines.append(r"      \vspace{0.5mm}")
            lines.append(rf"      {{\centering\includegraphics[width={img_w_mm}, max height=22mm, keepaspectratio]{{{pic_rel}}}\par}}")

        lines.append(r"    \end{minipage}")
        lines.append(r"  };")

    # 6. Rules Note & Scale Bar (Top-Right on Wide to stay clear of y=200 grid line; Bottom-Right on A3)
    lines.append(r"  % Rules Note & Scale Bar")
    if is_wide:
        lines.append(rf"  \node[anchor=north east, font=\sffamily\footnotesize, text=black!60] at ({sheet_w - 10:g}, 8) {{")
    else:
        lines.append(rf"  \node[anchor=south east, font=\sffamily\footnotesize, text=black!60] at ({sheet_w - 10:g}, {sheet_h - 4:g}) {{")
    lines.append(r"    \begin{tabular}{r}")
    lines.append(rf"      {paper_label_tex} --- 1 Tile = 140mm --- Cards: 44mm $\times$ 64mm \\")
    lines.append(r"      All installed robot cards must sit on or within the chassis boundary")
    lines.append(r"    \end{tabular}")
    lines.append(r"  };")

    lines.append(r"\end{tikzpicture}")
    return "\n".join(lines)


def generate_chassis_latex_document(
    pages_tikz: List[str],
    paper_width_mm: float = A3_WIDTH_MM,
    paper_height_mm: float = A3_HEIGHT_MM,
) -> str:
    """Wraps TikZ chassis pages in a complete standalone LaTeX document."""
    preamble = r"""\documentclass{article}
\usepackage[paperwidth=""" + f"{paper_width_mm:g}mm,paperheight={paper_height_mm:g}mm" + r""",margin=0mm]{geometry}
\usepackage{tikz}
\usepackage{graphicx}
\usepackage{xcolor}
\usepackage[export]{adjustbox}
\usetikzlibrary{arrows.meta,calc}
\graphicspath{{""" + str(WORKSPACE_DIR) + r"""/}{./}}
\pagestyle{empty}

\definecolor{chevronpurple}{RGB}{40, 0, 70}
\definecolor{costgreen}{RGB}{0, 128, 20}
\definecolor{durabilityred}{RGB}{185, 0, 0}
\definecolor{textdark}{RGB}{20, 20, 20}
\definecolor{kw_blue}{RGB}{21, 101, 192}

\newcommand{\weighticon}[1][0.62cm]{\includegraphics[height=#1,keepaspectratio]{pictures/icons/weight.png}}
\newcommand{\keywordbadge}[2]{%
  \tikz[baseline=-0.6ex]\node[fill=#1, rounded corners=2.5pt, inner xsep=4.5pt, inner ysep=0pt, minimum height=0.48cm, text height=0.24cm, text depth=0.08cm, text=white]{\sffamily\bfseries\footnotesize #2};%
}

\begin{document}
"""
    body = "\n\\null\\newpage\n".join(pages_tikz)
    postamble = "\n\\null\n\\end{document}\n"
    return preamble + body + postamble


def compile_latex_to_pdf(doc_tex: str, output_pdf_path: Path) -> Path:
    """Compiles LaTeX string via pdflatex (2 passes) to an output PDF file."""
    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        tex_file = tmp_path / "document.tex"
        tex_file.write_text(doc_tex, encoding="utf-8")

        cmd = [
            "pdflatex",
            "-interaction=nonstopmode",
            "-halt-on-error",
            f"-output-directory={tmp_path}",
            str(tex_file),
        ]
        # Pass 1
        res1 = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=WORKSPACE_DIR, text=True)
        if res1.returncode != 0:
            print("LaTeX compilation pass 1 failed:")
            print(res1.stdout[-1500:])
            raise RuntimeError(f"pdflatex pass 1 failed for {output_pdf_path.name}")

        # Pass 2 to resolve TikZ remember picture overlay coordinates
        res2 = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=WORKSPACE_DIR, text=True)
        compiled_pdf = tmp_path / "document.pdf"
        if res2.returncode != 0 or not compiled_pdf.is_file():
            print("LaTeX compilation pass 2 failed:")
            print(res2.stdout[-1500:])
            raise RuntimeError(f"pdflatex pass 2 failed for {output_pdf_path.name}")

        shutil.copyfile(compiled_pdf, output_pdf_path)
    return output_pdf_path


def render_pdf_to_png(pdf_path: Path, output_png_path: Path, dpi: int = 150) -> Path:
    """Renders single-page PDF to PNG using pdftoppm."""
    output_png_path.parent.mkdir(parents=True, exist_ok=True)
    out_stem = output_png_path.with_suffix("")
    cmd = [
        "pdftoppm",
        "-png",
        "-r",
        str(dpi),
        "-singlefile",
        str(pdf_path),
        str(out_stem),
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=WORKSPACE_DIR, text=True)
    if res.returncode != 0 or not output_png_path.is_file():
        raise RuntimeError(f"pdftoppm failed to render {pdf_path.name} to {output_png_path.name}: {res.stderr}")
    return output_png_path


def export_all_chassis_sheets(output_dir: Path, tts_dir: Optional[Path] = None) -> List[Path]:
    """Generates SVGs, HTMLs, PDFs, and PNG images for all chassis in chassis.csv."""
    output_dir.mkdir(parents=True, exist_ok=True)
    chassis_list = get_chassis_definitions()
    generated = []

    for ch in chassis_list:
        name = ch["name"]
        slug = ch["name"].lower().replace(" ", "_").replace(".", "")
        safe_name = sanitize_filename(name)

        svg_file = output_dir / f"{slug}_sheet.svg"
        html_file = output_dir / f"{slug}_sheet.html"
        pdf_file = output_dir / f"{slug}_sheet.pdf"

        # 1. SVG
        with open(svg_file, "w", encoding="utf-8") as f:
            f.write(generate_chassis_svg(ch))
        # 2. HTML
        with open(html_file, "w", encoding="utf-8") as f:
            f.write(generate_printable_html(ch))

        generated.extend([svg_file, html_file])

        # 3. TikZ -> PDF (sized to template: A3 for Square/Triangle, Half-A2 for Wide)
        spec = get_mat_sheet_spec(ch.get("template", "Square"))
        tikz_page = generate_chassis_tikz(ch)
        doc_tex = generate_chassis_latex_document(
            [tikz_page],
            paper_width_mm=float(spec["sheet_w"]),
            paper_height_mm=float(spec["sheet_h"]),
        )
        compile_latex_to_pdf(doc_tex, pdf_file)
        generated.append(pdf_file)

        # 4. Render to PNG in tts_dir if provided
        if tts_dir:
            tts_dir.mkdir(parents=True, exist_ok=True)
            tts_png = tts_dir / f"{safe_name}_sheet.png"
            render_pdf_to_png(pdf_file, tts_png, dpi=150)
            generated.append(tts_png)

    return generated

