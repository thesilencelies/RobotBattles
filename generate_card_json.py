#!/usr/bin/env python3
"""
generate_card_json.py

Writes json/cards.json: Tabletop Simulator metadata for all cards, tiles
(chassis and weapon templates), and tokens (movement templates) in one file.

The schema matches the TTS custom-object import format:

    {
      "Card": {
        "1": {
          "name":        "<Name>",
          "description": "<one clarifying line per keyword printed on the card>",
          "gm_notes":    "<every stat, then the card text, newline separated>",
          "tags":        {"1": "Card", "2": "Component"},
          "lua_script":  "",
          "face":        "<raw.githubusercontent URL of front image in CardImages>",
          "back":        "<raw.githubusercontent URL of card back in pictures/backs>",
          "type":        "0",
          "sideways":    "false"
        }, ...
      },
      "Tile": {
        "1": {
          "name":        "<Name>",
          "description": "<description of chassis or template>",
          "gm_notes":    "<stats and template details>",
          "tags":        {"1": "Tile", "2": "Chassis", "3": "Square"},
          "lua_script":  "",
          "face":        "<raw.githubusercontent URL of token/template image>",
          "back":        "<raw.githubusercontent URL of token/template image>",
          "type":        "0",
          "thickness":   "0.1",
          "stackable":   "true"
        }, ...
      },
      "Token": {
        "1": {
          "name":           "<Name>",
          "description":    "<description of movement template>",
          "gm_notes":       "<pairs and geometry>",
          "tags":           {"1": "Token", "2": "Template", "3": "Movement", "4": "Straight"},
          "lua_script":     "",
          "face":           "<raw.githubusercontent URL of token image in movement_templates>",
          "back":           "<raw.githubusercontent URL of token image in movement_templates>",
          "thickness":      "0.2",
          "merge_distance": "15.0",
          "stackable":      "false"
        }, ...
      },
      "Figurine": {}
    }

Sources:
    cardDefinitions/components.csv -> Card, Component
    cardDefinitions/weapons.csv    -> Card, Weapon, <Template>
    Chassis & Weapon templates     -> Tile (Template markers)
    movement_templates/*.png       -> Token (Movement templates)

Usage:
    python generate_card_json.py
    python generate_card_json.py --output json/cards.json --quiet
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote

from generate_movement_templates import build_all_movement_templates

WORKSPACE = Path(__file__).resolve().parent
CARD_DEFS_DIR = WORKSPACE / "cardDefinitions"
CARD_IMAGES_DIR = WORKSPACE / "CardImages"
TTS_ASSETS_DIR = WORKSPACE / "tts_assets"
PICTURES_DIR = WORKSPACE / "pictures"
ICONS_DIR = PICTURES_DIR / "icons"
COMPONENTS_DIR = WORKSPACE / "components"
MOVEMENT_TEMPLATES_DIR = WORKSPACE / "movement_templates"

GITHUB_REPO_RAW = (
    "https://raw.githubusercontent.com/thesilencelies/RobotBattles/"
    "refs/heads/main/"
)
CARD_IMAGES_URL = GITHUB_REPO_RAW + "CardImages/"
TTS_ASSETS_URL = GITHUB_REPO_RAW + "tts_assets/"
PICTURES_URL = GITHUB_REPO_RAW + "pictures/"
ICONS_URL = GITHUB_REPO_RAW + "pictures/icons/"
COMPONENTS_URL = GITHUB_REPO_RAW + "components/"
MOVEMENT_TEMPLATES_URL = GITHUB_REPO_RAW + "movement_templates/"

CARD_BACK_URL = PICTURES_URL + "backs/CardBack.png"

# --------------------------------------------------------------------------
# Keyword glossary (the `description` field)
# --------------------------------------------------------------------------

GLOSSARY: dict[str, tuple[tuple[str, ...], str]] = {
    "Fragile": (
        ("fragile",),
        "Fragile: if this component takes weapon damage it is destroyed as if it had a durability of 1",
    ),
    "Forks": (
        ("forks",),
        "Forks: if component with forks makes contact and the opponents forks do not make contact, the opponent becomes lifted",
    ),
    "Wedge": (
        ("wedge",),
        "Wedge: if this component is hit this robot is not thrown",
    ),
    "Invertible": (
        ("invertible",),
        "Invertible: this component works inverted",
    ),
    "Self-right": (
        ("self-right", "self right"),
        "Self-right: if a turn ends without contact and this robot is inverted, invert it",
    ),
    "Reset": (
        ("reset",),
        "Reset: this weapon is inactive the turn after it is used. (this does not cause the robot to be considered stuck if it is also a self righter)",
    ),
    "Throws": (
        ("throws",),
        "Throws (X): unless raised, add X to this attack's throw strength (if X is shown, use the weapon's current damage bar stage)",
    ),
    "Side": (
        ("side",),
        "Side: this component is considered to extend across the full side it is on",
    ),
}

# Weapon template metadata
WEAPON_TEMPLATE_INFO: dict[str, dict] = {
    "Circle": {
        "icon": "template_circle.png",
        "type": "2",  # Circle
        "description": "Circle weapon active area template: 360-degree radial contact",
        "active_area": "360-degree radial contact",
    },
    "Large Circle": {
        "icon": "template_large_circle.png",
        "type": "2",  # Circle
        "description": "Large circle weapon active area template: expanded 360-degree radial reach",
        "active_area": "expanded 360-degree radial reach",
    },
    "Line": {
        "icon": "template_line.png",
        "type": "0",  # Box
        "description": "Line weapon active area template: narrow frontal line contact",
        "active_area": "narrow frontal line contact",
    },
    "Bar": {
        "icon": "template_bar.png",
        "type": "0",  # Box
        "description": "Bar weapon active area template: wide frontal bar contact",
        "active_area": "wide frontal bar contact",
    },
    "Prongs": {
        "icon": "template_prongs.png",
        "type": "0",  # Box
        "description": "Prongs weapon active area template: dual forward prongs contact",
        "active_area": "dual forward prongs contact",
    },
}

# Chassis template metadata (isotropic 1 arena tile = 140mm)
CHASSIS_TEMPLATE_INFO: dict[str, dict] = {
    "Square": {
        "icon": "template_square.png",
        "description": "Square chassis boundary template (257.6mm x 257.6mm on A3 mat)",
        "bounds": "257.6x257.6mm",
    },
    "Triangle": {
        "icon": "template_triangle.png",
        "description": "Triangle wedge chassis boundary template (392.0mm x 261.8mm on A3 mat)",
        "bounds": "392.0x261.8mm",
    },
    "Wide": {
        "icon": "template_wide.png",
        "description": "Wide 4-tile chassis boundary template (537.6mm x 117.6mm on Half-A2 mat)",
        "bounds": "537.6x117.6mm",
    },
}

# Mat-scale weapon clearance template tokens (1 arena board unit = 140mm on all chassis mats)
MAT_WEAPON_TOKEN_SPECS: list[dict] = [
    {
        "template": "Circle",
        "name": "Circle Mat Weapon Template",
        "filename": "mat_weapon_template_circle.png",
        "width_mm": 280.0,
        "height_mm": 280.0,
        "dims_note": "radius:140mm (1.0u)\nsize:280x280mm",
        "description": "Mat-scale Circle weapon clearance token (r = 1 tile = 140mm, Dia 280mm). Center on weapon card to check template overlap and invertible-drive / self-right clearance.",
    },
    {
        "template": "Large Circle",
        "name": "Large Circle Mat Weapon Template",
        "filename": "mat_weapon_template_large_circle.png",
        "width_mm": 560.0,
        "height_mm": 560.0,
        "dims_note": "radius:280mm (2.0u)\nsize:560x560mm",
        "description": "Mat-scale Large Circle weapon clearance token (r = 2 tiles = 280mm, Dia 560mm). Center on weapon card to check template overlap and invertible-drive / self-right clearance.",
    },
    {
        "template": "Line",
        "name": "Line Mat Weapon Template",
        "filename": "mat_weapon_template_line.png",
        "width_mm": 28.0,
        "height_mm": 140.0,
        "dims_note": "dimensions:0.2u x 1.0u\nsize:28x140mm",
        "description": "Mat-scale Line weapon clearance token (28mm x 140mm = 0.2u x 1.0u). Center on weapon card to check template overlap and invertible-drive / self-right clearance.",
    },
    {
        "template": "Bar",
        "name": "Bar Mat Weapon Template",
        "filename": "mat_weapon_template_bar.png",
        "width_mm": 280.0,
        "height_mm": 28.0,
        "dims_note": "dimensions:2.0u x 0.2u\nsize:280x28mm",
        "description": "Mat-scale Bar weapon clearance token (280mm x 28mm = 2.0u x 0.2u). Center on weapon card to check template overlap and invertible-drive / self-right clearance.",
    },
    {
        "template": "Prongs",
        "name": "Prongs Mat Weapon Template",
        "filename": "mat_weapon_template_prongs.png",
        "width_mm": 168.0,
        "height_mm": 140.0,
        "dims_note": "dimensions:two 0.2u x 1.0u prongs spaced 1.0u (140mm) apart\nsize:168x140mm",
        "description": "Mat-scale Prongs weapon clearance token (168mm x 140mm: two 28x140mm prongs spaced 140mm apart). Center on weapon card to check template overlap and invertible-drive / self-right clearance.",
    },
]


def generate_mat_weapon_template_tokens(output_dir: Path = TTS_ASSETS_DIR, dpi: float = 90.0) -> list[Path]:
    """Renders transparent-window RGBA PNG tokens for all 5 mat-scale weapon templates.

    All tokens use a uniform pixel density (default 90 DPI -> Large Circle is 1984x1984 px,
    under TTS's 2048px GPU cap) with fully transparent exteriors and open transparent interior
    windows framed by opaque red borders, crosshairs, and alignment guides so cards on the
    chassis mat remain visible right through the template in Tabletop Simulator.
    """
    import math
    from PIL import Image, ImageDraw

    output_dir.mkdir(parents=True, exist_ok=True)
    ss = 2  # 2x supersampling for crisp anti-aliased edges
    px_per_mm = (dpi / 25.4) * ss

    def mm(v: float) -> float:
        return v * px_per_mm

    RED_ACTIVE = (210, 35, 35, 255)
    RED_RIM = (185, 28, 28, 255)
    RED_INNER = (220, 68, 68, 255)
    DARK = (26, 32, 44, 255)
    BLUE_GUIDE = (37, 99, 235, 255)
    GREEN_FRONT = (21, 128, 61, 255)
    WHITE = (255, 255, 255, 255)

    def draw_dashed_line(draw: ImageDraw.ImageDraw, x0: float, y0: float, x1: float, y1: float,
                         color: tuple, width: int, dash_mm: float = 4.0, gap_mm: float = 3.0) -> None:
        dist = math.hypot(x1 - x0, y1 - y0)
        if dist < 1e-3:
            return
        dx, dy = (x1 - x0) / dist, (y1 - y0) / dist
        dash_px, gap_px = mm(dash_mm), mm(gap_mm)
        pos = 0.0
        while pos < dist:
            seg_end = min(dist, pos + dash_px)
            draw.line(
                [(x0 + dx * pos, y0 + dy * pos), (x0 + dx * seg_end, y0 + dy * seg_end)],
                fill=color,
                width=width,
            )
            pos += dash_px + gap_px

    def draw_center_reticle(draw: ImageDraw.ImageDraw, cx: float, cy: float, arm_mm: float = 7.0) -> None:
        w_line = max(2, int(round(mm(1.3))))
        r_outer = mm(3.2)
        r_inner = mm(1.3)
        arm = mm(arm_mm)
        draw.line([(cx - arm, cy), (cx + arm, cy)], fill=DARK, width=w_line)
        draw.line([(cx, cy - arm), (cx, cy + arm)], fill=DARK, width=w_line)
        draw.ellipse([cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer], fill=WHITE, outline=DARK, width=w_line)
        draw.ellipse([cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner], fill=DARK)

    def draw_card_guide(draw: ImageDraw.ImageDraw, cx: float, cy: float) -> None:
        hw, hh = mm(22.0), mm(32.0)  # 44 x 64 mm Half-Poker card (solid so TTS mesh stays 1 connected piece)
        bw = max(2, int(round(mm(1.3))))
        draw.rectangle([cx - hw, cy - hh, cx + hw, cy + hh], outline=BLUE_GUIDE, width=bw)

    def draw_hollow_rect_prong(draw: ImageDraw.ImageDraw, x0: float, y0: float, x1: float, y1: float) -> None:
        # Bold outer frame; top half (y0..ymid) is red active front, bottom half dark-red inert rear
        ymid = (y0 + y1) / 2.0
        bw = max(3, int(round(mm(2.6))))
        # Rear frame (bottom half)
        draw.rectangle([x0, ymid, x1, y1], outline=DARK, width=bw)
        # Front active frame (top half) — thicker red bar along top & active edges
        draw.rectangle([x0, y0, x1, ymid], outline=RED_ACTIVE, width=bw)
        # Active front tip bar (4mm solid strip at front edge so active side is unmistakable)
        tip_h = mm(4.0)
        draw.rectangle([x0, y0, x1, min(ymid, y0 + tip_h)], fill=RED_ACTIVE)
        # Midline divider
        draw.line([(x0, ymid), (x1, ymid)], fill=RED_INNER, width=max(2, int(round(mm(1.2)))))

    generated: list[Path] = []
    for spec in MAT_WEAPON_TOKEN_SPECS:
        w_mm = spec["width_mm"]
        h_mm = spec["height_mm"]
        W = int(round(mm(w_mm)))
        H = int(round(mm(h_mm)))
        cx, cy = W / 2.0, H / 2.0

        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        tpl = spec["template"]

        if tpl in ("Circle", "Large Circle"):
            r_mm = w_mm / 2.0
            rim_w = max(4, int(round(mm(3.8 if tpl == "Circle" else 5.0))))
            spoke_w = max(2, int(round(mm(1.6 if tpl == "Circle" else 2.2))))
            pad = rim_w / 2.0 + 1.0
            # Crosshairs connecting rim to center (guarantees 1 connected TTS token mesh!)
            draw.line([(pad, cy), (W - pad, cy)], fill=DARK, width=spoke_w)
            draw.line([(cx, pad), (cx, H - pad)], fill=DARK, width=spoke_w)
            # Inner reference rings
            if tpl == "Circle":
                r_half = mm(70.0)
                draw.ellipse(
                    [cx - r_half, cy - r_half, cx + r_half, cy + r_half],
                    outline=RED_INNER,
                    width=max(2, int(round(mm(1.6)))),
                )
            else:
                for ring_mm, r_col, r_w in [
                    (70.0, RED_INNER, 1.8),
                    (140.0, RED_RIM, 3.0),
                    (210.0, RED_INNER, 1.8),
                ]:
                    rr = mm(ring_mm)
                    draw.ellipse(
                        [cx - rr, cy - rr, cx + rr, cy + rr],
                        outline=r_col,
                        width=max(2, int(round(mm(r_w)))),
                    )
            # Outer perimeter ring (full circle, with bright red forward top arc)
            draw.ellipse([1, 1, W - 2, H - 2], outline=DARK, width=rim_w)
            draw.arc([1, 1, W - 2, H - 2], start=180, end=360, fill=RED_ACTIVE, width=rim_w)
            draw.arc([1, 1, W - 2, H - 2], start=0, end=180, fill=RED_RIM, width=max(2, rim_w - 2))
            # Forward heading arrow near top of circle
            arr_tip_y = mm(8.0)
            arr_base_y = mm(20.0)
            arr_hw = mm(5.5)
            draw.polygon([(cx, arr_tip_y), (cx - arr_hw, arr_base_y), (cx + arr_hw, arr_base_y)], fill=GREEN_FRONT)
            # Blue dashed 44x64mm card alignment guide & center reticle
            draw_card_guide(draw, cx, cy)
            draw_center_reticle(draw, cx, cy, arm_mm=9.0)

        elif tpl == "Bar":
            bw = max(3, int(round(mm(2.4))))
            # Rear (bottom half) and active front (top half)
            draw.rectangle([1, cy, W - 2, H - 2], outline=DARK, width=bw)
            draw.rectangle([1, 1, W - 2, cy], outline=RED_ACTIVE, width=bw)
            # Solid active front strip (4mm along top edge)
            draw.rectangle([1, 1, W - 2, mm(4.2)], fill=RED_ACTIVE)
            # Midline and +/-0.5u (70mm) vertical cross-struts
            draw.line([(1, cy), (W - 2, cy)], fill=RED_INNER, width=max(2, int(round(mm(1.2)))))
            for dx_mm in (-70.0, 70.0):
                tx = cx + mm(dx_mm)
                draw.line([(tx, 1), (tx, H - 2)], fill=DARK, width=max(2, int(round(mm(1.4)))))
            draw_center_reticle(draw, cx, cy, arm_mm=7.0)

        elif tpl == "Line":
            draw_hollow_rect_prong(draw, 1, 1, W - 2, H - 2)
            draw_center_reticle(draw, cx, cy, arm_mm=7.0)

        elif tpl == "Prongs":
            # Left prong: x in [0, 28mm], Right prong: x in [140mm, 168mm], height 140mm
            p_w = mm(28.0)
            # Connecting opaque alignment bridge across center so TTS builds ONE rigid piece
            bridge_hh = mm(3.2)
            draw.rectangle([p_w - 2, cy - bridge_hh, W - p_w + 2, cy + bridge_hh], fill=DARK)
            draw.rectangle([p_w, cy - mm(1.6), W - p_w, cy + mm(1.6)], fill=WHITE)
            draw_hollow_rect_prong(draw, 1, 1, p_w, H - 2)
            draw_hollow_rect_prong(draw, W - p_w, 1, W - 2, H - 2)
            draw_center_reticle(draw, cx, cy, arm_mm=8.0)

        # Downsample 2x -> 1x with LANCZOS for crisp edges
        final_w = max(1, int(round(W / ss)))
        final_h = max(1, int(round(H / ss)))
        out_img = img.resize((final_w, final_h), Image.Resampling.LANCZOS)
        out_path = output_dir / spec["filename"]
        out_img.save(out_path, format="PNG", optimize=True)
        generated.append(out_path)

    return generated


def build_tags(*names: str) -> dict[str, str]:
    """TTS numbers its tags from '1'; a card/tile is tagged broadest-first."""
    return {str(number): name for number, name in enumerate(names, start=1)}


def sanitize_filename(name: str) -> str:
    s = name.strip().replace(" ", "_")
    return re.sub(r"[^A-Za-z0-9_.-]", "", s)


def _cell(row: dict, column: str) -> str:
    return (row.get(column) or "").strip()


def _int(row: dict, column: str) -> int:
    raw = _cell(row, column).replace("+", "").replace("$", "")
    try:
        return int(raw)
    except ValueError:
        return 0


def read_rows(path: Path) -> list[dict]:
    if not path.is_file():
        sys.exit(f"Error: expected CSV not found: {path}")
    with open(path, newline="", encoding="utf-8") as fh:
        return [row for row in csv.DictReader(fh) if (row.get("Name") or "").strip()]


def description_for(row: dict) -> str:
    """One clarifying line per keyword printed on the card."""
    kw_text = (_cell(row, "Keywords") + " " + _cell(row, "Text")).lower()
    found: list[tuple[int, str]] = []
    for _kw_name, (markers, clarification) in GLOSSARY.items():
        positions = [kw_text.find(m) for m in markers if kw_text.find(m) >= 0]
        if positions:
            found.append((min(positions), clarification))
    found.sort(key=lambda x: x[0])
    return "\n".join(clarification for _, clarification in found)


def component_gm_notes(row: dict) -> str:
    lines = []
    weight = _int(row, "Weight")
    if weight > 0:
        lines.append(f"weight:{weight}")
    cost = _int(row, "Cost")
    if cost > 0:
        lines.append(f"cost:${cost}")
    req = _cell(row, "Requirements")
    if req:
        lines.append(f"req:{req}")
    stages = [_cell(row, f"Damage Stage {i}") for i in range(1, 5)]
    stages = [s for s in stages if s != ""]
    if stages:
        lines.append(f"damage_bar:{'/'.join(stages)}")
    else:
        out = _cell(row, "Outputs")
        if out:
            lines.append(f"out:{out}")
    dur = _cell(row, "Durability")
    if dur and dur != "0":
        lines.append(f"durability:{dur}")
    abs_val = _cell(row, "Absorption")
    if abs_val and abs_val != "0":
        lines.append(f"absorption:{abs_val}")
    text = _cell(row, "Text")
    if text:
        lines.append(text)
    return "\n".join(lines)


def weapon_gm_notes(row: dict) -> str:
    lines = []
    weight = _int(row, "Weight")
    if weight > 0:
        lines.append(f"weight:{weight}")
    cost = _int(row, "Cost")
    if cost > 0:
        lines.append(f"cost:${cost}")
    tpl = _cell(row, "Template")
    if tpl:
        lines.append(f"template:{tpl}")
    req = _cell(row, "Requirements")
    if req:
        lines.append(f"req:{req}")
    stages = [_cell(row, f"Damage Stage {i}") for i in range(1, 5)]
    stages = [s for s in stages if s != ""]
    if stages:
        lines.append(f"damage_bar:{'/'.join(stages)}")
    else:
        out = _cell(row, "Outputs")
        if out:
            lines.append(f"out:{out}")
    dur = _cell(row, "Durability")
    if dur and dur != "0":
        lines.append(f"durability:{dur}")
    abs_val = _cell(row, "Absorption")
    if abs_val and abs_val != "0":
        lines.append(f"absorption:{abs_val}")
    text = _cell(row, "Text")
    if text:
        lines.append(text)
    return "\n".join(lines)


def chassis_gm_notes(row: dict) -> str:
    lines = []
    weight = _int(row, "Weight")
    if weight > 0:
        lines.append(f"weight:{weight}")
    cost = _int(row, "Cost")
    if cost > 0:
        lines.append(f"cost:${cost}")
    flip = _cell(row, "Flip strength")
    if flip:
        lines.append(f"flip:{flip}")
    tpl = _cell(row, "Template")
    if tpl:
        lines.append(f"template:{tpl}")
    text = _cell(row, "Text")
    if text:
        lines.append(text)
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Enumerations
# --------------------------------------------------------------------------

def enumerate_cards() -> list[dict]:
    cards = []

    # 1. Components
    for row in read_rows(CARD_DEFS_DIR / "components.csv"):
        name = _cell(row, "Name")
        gm = component_gm_notes(row)
        desc = description_for(row)
        image_name = f"{sanitize_filename(name)}.png"
        cards.append({
            "name": name,
            "description": desc,
            "gm_notes": gm,
            "tags": build_tags("Card", "Component"),
            "lua_script": "",
            "face": CARD_IMAGES_URL + quote(image_name),
            "back": CARD_BACK_URL,
            "type": "0",
            "sideways": "false",
            "_local_image": CARD_IMAGES_DIR / image_name,
        })

    # 2. Weapons
    for row in read_rows(CARD_DEFS_DIR / "weapons.csv"):
        name = _cell(row, "Name")
        gm = weapon_gm_notes(row)
        desc = description_for(row)
        tpl = _cell(row, "Template")
        image_name = f"{sanitize_filename(name)}.png"
        tags = build_tags("Card", "Weapon", tpl) if tpl else build_tags("Card", "Weapon")
        cards.append({
            "name": name,
            "description": desc,
            "gm_notes": gm,
            "tags": tags,
            "lua_script": "",
            "face": CARD_IMAGES_URL + quote(image_name),
            "back": CARD_BACK_URL,
            "type": "0",
            "sideways": "false",
            "_local_image": CARD_IMAGES_DIR / image_name,
        })

    return cards


def enumerate_tiles() -> list[dict]:
    tiles = []

    # 1. Chassis Template Boundary Tiles (Square, Triangle, Wide)
    for tpl_name, tpl_data in CHASSIS_TEMPLATE_INFO.items():
        icon_name = tpl_data["icon"]
        icon_path = ICONS_DIR / icon_name
        icon_url = ICONS_URL + quote(icon_name)
        tiles.append({
            "name": f"{tpl_name} Chassis Template",
            "description": tpl_data["description"],
            "gm_notes": f"template:{tpl_name}\nbounds:{tpl_data['bounds']}",
            "tags": build_tags("Tile", "Template", "Chassis", tpl_name),
            "lua_script": "",
            "face": icon_url,
            "back": icon_url,
            "type": "0",
            "thickness": "0.2",
            "stackable": "true",
            "_local_images": (icon_path,),
        })

    # 2. Weapon Template Tiles (Circle, Large Circle, Line, Bar, Prongs)
    weapon_rows = read_rows(CARD_DEFS_DIR / "weapons.csv")
    weapons_by_template: dict[str, list[str]] = {}
    for w in weapon_rows:
        tpl = _cell(w, "Template")
        if tpl:
            weapons_by_template.setdefault(tpl, []).append(_cell(w, "Name"))

    for tpl_name, tpl_data in WEAPON_TEMPLATE_INFO.items():
        icon_name = tpl_data["icon"]
        icon_path = ICONS_DIR / icon_name
        icon_url = ICONS_URL + quote(icon_name)
        w_list = ", ".join(weapons_by_template.get(tpl_name, []))
        gm_notes = f"template:{tpl_name}\nactive_area:{tpl_data['active_area']}"
        if w_list:
            gm_notes += f"\nweapons:{w_list}"

        tiles.append({
            "name": f"{tpl_name} Weapon Template",
            "description": tpl_data["description"],
            "gm_notes": gm_notes,
            "tags": build_tags("Tile", "Template", "Weapon", tpl_name),
            "lua_script": "",
            "face": icon_url,
            "back": icon_url,
            "type": tpl_data["type"],
            "thickness": "0.1",
            "stackable": "true",
            "_local_images": (icon_path,),
        })

    return tiles


def enumerate_tokens() -> list[dict]:
    tokens = []
    templates = build_all_movement_templates()

    for t in templates:
        image_name = f"{t.template_id}.png"
        image_path = MOVEMENT_TEMPLATES_DIR / image_name
        image_url = MOVEMENT_TEMPLATES_URL + quote(image_name)

        pairs_str = ", ".join(f"({l}, {r})" for l, r in t.pairs)
        if t.category == "straight":
            desc = f"Straight movement template for drive pairs: {pairs_str}"
        elif t.category == "spin":
            desc = f"Spin disc movement template (360-degree rotation) for drive pairs: {pairs_str}"
        elif t.category == "pivot":
            desc = f"Pivot fan movement template (180-degree semicircle) for drive pairs: {pairs_str}"
        else:
            desc = f"{t.name} for forward curved maneuvers: {pairs_str}"

        gm_lines = [
            f"template:{t.name.replace(' Template', '')}",
            f"category:{t.category}",
            f"pairs:{pairs_str}",
        ]
        if t.category == "curve_forward":
            gm_lines.append(f"radius:{t.nominal_rc:g}mm")

        tag_name = t.name.replace(" Template", "")
        token_name = f"{tag_name} Movement Template"

        tokens.append({
            "name": token_name,
            "description": desc,
            "gm_notes": "\n".join(gm_lines),
            "tags": build_tags("Token", "Template", "Movement", tag_name),
            "lua_script": "",
            "face": image_url,
            "back": image_url,
            "thickness": "0.2",
            "merge_distance": "15.0",
            "stackable": "false",
            "_local_images": (image_path,),
        })

    # Mat-scale weapon clearance templates (1 arena tile = 140mm on all chassis mats)
    weapon_rows = read_rows(CARD_DEFS_DIR / "weapons.csv")
    weapons_by_template: dict[str, list[str]] = {}
    for w in weapon_rows:
        tpl = _cell(w, "Template")
        if tpl:
            weapons_by_template.setdefault(tpl, []).append(_cell(w, "Name"))

    for spec in MAT_WEAPON_TOKEN_SPECS:
        tpl_name = spec["template"]
        image_name = spec["filename"]
        image_path = TTS_ASSETS_DIR / image_name
        image_url = TTS_ASSETS_URL + quote(image_name)
        w_list = ", ".join(weapons_by_template.get(tpl_name, []))
        gm_lines = [
            f"template:{tpl_name}",
            "scale:mat (1 tile = 140mm)",
            spec["dims_note"],
        ]
        if w_list:
            gm_lines.append(f"weapons:{w_list}")

        tokens.append({
            "name": spec["name"],
            "description": spec["description"],
            "gm_notes": "\n".join(gm_lines),
            "tags": build_tags("Token", "Template", "Weapon", "Mat", tpl_name),
            "lua_script": "",
            "face": image_url,
            "back": image_url,
            "thickness": "0.1",
            "merge_distance": "5.0",
            "stackable": "false",
            "_local_images": (image_path,),
        })

    return tokens


def to_indexed_dict(entries: list[dict]) -> dict[str, dict]:
    """Convert a list of items to a stringified 1-based indexed dict (1, 2, 3...).
    Strips internal helper keys (like `_local_image`)."""
    out: dict[str, dict] = {}
    for idx, entry in enumerate(entries, start=1):
        clean = {k: v for k, v in entry.items() if not k.startswith("_")}
        out[str(idx)] = clean
    return out


def main():
    parser = argparse.ArgumentParser(
        description="Write Tabletop Simulator metadata to json/cards.json."
    )
    parser.add_argument(
        "--output",
        default="json/cards.json",
        help="File to write (default: json/cards.json).",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Only print the summary and any warnings.",
    )
    args = parser.parse_args()

    output_path = WORKSPACE / args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Ensure mat-scale weapon clearance token PNGs exist in tts_assets/
    generate_mat_weapon_template_tokens(TTS_ASSETS_DIR)

    cards = enumerate_cards()
    tiles = enumerate_tiles()
    tokens = enumerate_tokens()

    doc = {
        "Card": to_indexed_dict(cards),
        "Tile": to_indexed_dict(tiles),
        "Token": to_indexed_dict(tokens),
        "Figurine": {},
    }

    json_text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    output_path.write_text(json_text, encoding="utf-8")

    if not args.quiet:
        print(f"Cards ({len(cards)}):")
        for c in cards:
            print(f"  {c['name']}  <- {c['face']}")
        print(f"\nTiles ({len(tiles)}):")
        for t in tiles:
            print(f"  {t['name']}  <- {t['face']}")
        print(f"\nTokens ({len(tokens)}):")
        for tok in tokens:
            print(f"  {tok['name']}  <- {tok['face']}")

    print(
        f"\nWrote {len(cards)} card(s), {len(tiles)} tile(s), "
        f"and {len(tokens)} token(s) to {output_path.relative_to(WORKSPACE)}"
    )

    # Check local image existence
    card_back_file = PICTURES_DIR / "backs" / "CardBack.png"
    if not card_back_file.is_file():
        print(f"\nWarning: Card back image not found: {card_back_file}")

    missing_cards = [
        c["name"]
        for c in cards
        if not c.get("_local_image") or not c["_local_image"].is_file()
    ]
    if missing_cards:
        print(f"\nWarning: {len(missing_cards)} card image(s) not found in {CARD_IMAGES_DIR.name}/:")
        for name in missing_cards:
            print(f"  {name}")

    missing_tiles = [
        t["name"]
        for t in tiles
        if any(not p.is_file() for p in t.get("_local_images", ()))
    ]
    if missing_tiles:
        print(f"\nWarning: {len(missing_tiles)} tile image(s) not found locally:")
        for name in missing_tiles:
            print(f"  {name}")

    missing_tokens = [
        tok["name"]
        for tok in tokens
        if any(not p.is_file() for p in tok.get("_local_images", ()))
    ]
    if missing_tokens:
        print(f"\nWarning: {len(missing_tokens)} token image(s) not found locally:")
        for name in missing_tokens:
            print(f"  {name}")


if __name__ == "__main__":
    main()
