"""Arena layout, hazard zones, and miniature template geometry."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

# Arena world dimensions in mm (display viewBox 0 0 800 800)
ARENA_WIDTH = 800.0
ARENA_HEIGHT = 800.0

WALL_LEFT = 100.0
WALL_RIGHT = 700.0
WALL_TOP = 100.0
WALL_BOTTOM = 700.0

# Starting zones
PLAYER_START_ZONE = (300.0, 580.0, 500.0, 680.0)       # [min_x, min_y, max_x, max_y]
AUTOMATON_START_ZONE = (300.0, 120.0, 500.0, 220.0)

PLAYER_START_POSE = (400.0, 630.0, 0.0)      # (x, y, theta) facing North (0 deg)
AUTOMATON_START_POSE = (400.0, 170.0, 180.0)  # (x, y, theta) facing South (180 deg)

# 4 Corner hazard pit zones: [min_x, min_y, max_x, max_y]
HAZARD_PITS = [
    (0.0, 0.0, 150.0, 150.0),        # Top-Left
    (650.0, 0.0, 800.0, 150.0),      # Top-Right
    (0.0, 650.0, 150.0, 800.0),      # Bottom-Left
    (650.0, 650.0, 800.0, 800.0),    # Bottom-Right
]

# Arena board unit in mm (1 grid tile = 1 board unit = 40.0 mm)
BOARD_UNIT_MM = 40.0

# Explicit weapon template dimensions in board units (centered on card center)
WEAPON_TEMPLATE_SPECS: Dict[str, Dict[str, Any]] = {
    "Circle": {
        "shape": "circle",
        "radius_units": 1.0,
        "description": "Circle of radius 1 board unit",
    },
    "Large Circle": {
        "shape": "circle",
        "radius_units": 2.0,
        "description": "Circle of radius 2 board units",
    },
    "Line": {
        "shape": "line",
        "length_units": 1.0,
        "width_units": 0.2,
        "description": "Line of length 1 board unit and nominal width 0.2 board units",
    },
    "Prongs": {
        "shape": "prongs",
        "length_units": 1.0,
        "width_units": 0.2,
        "spacing_units": 1.0,
        "description": "Two lines (length 1, width 0.2) spaced 1 board unit apart",
    },
    "Bar": {
        "shape": "bar",
        "width_units": 2.0,
        "depth_units": 0.2,
        "description": "Bar of width 2 board units and nominal depth 0.2 board units",
    },
}

# Uniform isotropic scale from chassis mat (mm) to arena miniature (mm):
# 1 arena board unit (40.0 mm) maps to 140.0 mm on every chassis mat so that
# Triangle (3x2 tiles = 420x280 mm; 2.80u x 1.87u wedge = 392x261.8 mm) fits cleanly
# into A3 (420x297 mm), Square (2x2 tiles = 280x280 mm; 1.84u x 1.84u = 257.6x257.6 mm)
# fits cleanly into A3, and Wide (4x1 tiles = 560x140 mm; 3.84u x 0.84u = 537.6x117.6 mm)
# fits cleanly into Half-A2 (594x210 mm = 2x A4 landscape).
MAT_BOARD_UNIT_MM = 140.0
MAT_TO_MINI_SCALE = BOARD_UNIT_MM / MAT_BOARD_UNIT_MM  # 40 / 140 = 2/7 (~0.285714)

# Legacy default center constants (A3 center for Square / Triangle)
MAT_CENTER_X = 210.0
MAT_CENTER_Y = 150.0

# Isotropic aliases (kept for backward compatibility; Wide is no longer stretched)
WIDE_MAT_TO_MINI_SCALE_X = MAT_TO_MINI_SCALE
WIDE_MAT_TO_MINI_SCALE_Y = MAT_TO_MINI_SCALE

# Per-chassis sheet dimensions and center-pin origin (mm, top-left origin, -Y = forward)
MAT_SHEET_SPECS: Dict[str, Dict[str, Any]] = {
    "Square": {
        "sheet_w": 420.0,
        "sheet_h": 297.0,
        "origin_x": 210.0,
        "origin_y": 150.0,
        "paper_label": "A3 Mat (420mm x 297mm)",
        "paper_label_tex": r"A3 Mat (420mm $\times$ 297mm)",
        "css_page_size": "A3 landscape",
    },
    "Triangle": {
        "sheet_w": 420.0,
        "sheet_h": 297.0,
        "origin_x": 210.0,
        "origin_y": 225.0,
        "paper_label": "A3 Mat (420mm x 297mm)",
        "paper_label_tex": r"A3 Mat (420mm $\times$ 297mm)",
        "css_page_size": "A3 landscape",
    },
    "Wide": {
        "sheet_w": 594.0,
        "sheet_h": 210.0,
        "origin_x": 297.0,
        "origin_y": 130.0,
        "paper_label": "Half-A2 Mat (594mm x 210mm)",
        "paper_label_tex": r"Half-A2 Mat (594mm $\times$ 210mm)",
        "css_page_size": "594mm 210mm",
    },
}


def get_mat_sheet_spec(chassis_template: str = "Square") -> Dict[str, Any]:
    """Returns sheet dimensions, origin, and paper metadata for a chassis template."""
    tname = (chassis_template or "Square").capitalize()
    return MAT_SHEET_SPECS.get(tname, MAT_SHEET_SPECS["Square"])


def get_mat_sheet_size(chassis_template: str = "Square") -> Tuple[float, float]:
    """Returns (sheet_width_mm, sheet_height_mm) for the given chassis template."""
    spec = get_mat_sheet_spec(chassis_template)
    return (float(spec["sheet_w"]), float(spec["sheet_h"]))


def get_mat_origin(chassis_template: str = "Square") -> Tuple[float, float]:
    """Returns (origin_x, origin_y) in mm for the chassis center pin on its mat."""
    spec = get_mat_sheet_spec(chassis_template)
    return (float(spec["origin_x"]), float(spec["origin_y"]))


def get_mat_to_mini_scales(chassis_template: str = "Square") -> Tuple[float, float, float]:
    """
    Returns (origin_y, scale_x, scale_y) mapping chassis mat mm to local miniature mm.
    All three chassis use the exact same isotropic MAT_TO_MINI_SCALE (40/140):
    - Square: origin (210.0, 150.0) on A3 (420 x 297 mm)
    - Triangle: origin (210.0, 225.0) on A3 (420 x 297 mm)
    - Wide: origin (297.0, 130.0) on Half-A2 (594 x 210 mm)
    """
    _, origin_y = get_mat_origin(chassis_template)
    return (origin_y, MAT_TO_MINI_SCALE, MAT_TO_MINI_SCALE)


def get_mat_board_grid(
    chassis_template: str = "Square",
    sheet_w: Optional[float] = None,
    sheet_h: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Computes the arena board-unit grid projected isotropically (1.0u = 140.0 mm) onto
    each chassis mat, with tile-center alignment (phase = 0.5) on all three chassis:
      - Square (2x2 on A3 420x297): center pin at tile middle (210, 150);
        spans [-1.0u, +1.0u] x [-1.0u, +1.0u], ending halfway into surrounding tiles.
      - Triangle (3+1 T-shape on A3 420x297): center pin at middle rear tile (210, 225);
        3 rear tiles at y in [-0.5u, +0.5u], x in [-1.5u, +1.5u] plus 1 front stem tile
        at x in [-0.5u, +0.5u], y in [-1.5u, -0.5u].
      - Wide (4x1 on Half-A2 594x210): center pin at tile middle (297, 130);
        spans [-2.0u, +2.0u] x [-0.5u, +0.5u], ending halfway into the outer end tiles.

    Returns unit sizes (mm on mat), major (1.0u) and minor (0.5u) grid lines,
    and clipped occupied tile/sub-tile rectangles for rendering on printable mats,
    automata sheets, and Builder/Playtest UIs.
    """
    tname = (chassis_template or "Square").capitalize()
    spec = get_mat_sheet_spec(tname)
    if sheet_w is None:
        sheet_w = float(spec["sheet_w"])
    if sheet_h is None:
        sheet_h = float(spec["sheet_h"])

    origin_x, origin_y = float(spec["origin_x"]), float(spec["origin_y"])
    _, scale_x, scale_y = get_mat_to_mini_scales(tname)
    unit_x = BOARD_UNIT_MM / scale_x
    unit_y = BOARD_UNIT_MM / scale_y

    # Tile-center alignment (phase = 0.5) on all three chassis mats
    phase_x = 0.5
    phase_y = 0.5

    def _axis_lines(origin: float, unit: float, phase: float, limit: float) -> Tuple[List[float], List[float]]:
        majors: List[float] = []
        minors: List[float] = []
        k_min = int(math.floor(-origin / unit - 2))
        k_max = int(math.ceil((limit - origin) / unit + 2))
        for k in range(k_min, k_max + 1):
            m_pos = origin + (k + phase) * unit
            if 0.5 < m_pos < limit - 0.5:
                majors.append(round(m_pos, 3))
            s_pos = origin + (k + phase + 0.5) * unit
            if 0.5 < s_pos < limit - 0.5:
                minors.append(round(s_pos, 3))
        return sorted(majors), sorted(minors)

    major_x, minor_x = _axis_lines(origin_x, unit_x, phase_x, sheet_w)
    major_y, minor_y = _axis_lines(origin_y, unit_y, phase_y, sheet_h)

    # (u0, v0, du, dv) in board units relative to center pin (origin_x, origin_y)
    if tname == "Triangle":
        tile_specs: List[Tuple[float, float, float, float]] = [
            (-0.5, -1.5, 1.0, 1.0),  # Front stem
            (-1.5, -0.5, 1.0, 1.0),  # Rear left
            (-0.5, -0.5, 1.0, 1.0),  # Rear center
            (0.5, -0.5, 1.0, 1.0),   # Rear right
        ]
    elif tname == "Wide":
        # 4 tiles wide centered on middle tile: 3 full middle tiles + 2 outer half-tiles
        tile_specs = [
            (-2.0, -0.5, 0.5, 1.0),  # Left outer half-tile
            (-1.5, -0.5, 1.0, 1.0),  # Inner left
            (-0.5, -0.5, 1.0, 1.0),  # Center
            (0.5, -0.5, 1.0, 1.0),   # Inner right
            (1.5, -0.5, 0.5, 1.0),   # Right outer half-tile
        ]
    else:  # Square: 2x2 centered on middle tile (1 full center + 4 half-edges + 4 quarter-corners)
        x_spans = [(-1.0, 0.5), (-0.5, 1.0), (0.5, 0.5)]
        y_spans = [(-1.0, 0.5), (-0.5, 1.0), (0.5, 0.5)]
        tile_specs = [
            (u0, v0, du, dv)
            for v0, dv in y_spans
            for u0, du in x_spans
        ]

    occupied_tiles: List[Dict[str, float]] = []
    for u0, v0, du, dv in tile_specs:
        rx0 = origin_x + u0 * unit_x
        ry0 = origin_y + v0 * unit_y
        rw = du * unit_x
        rh = dv * unit_y
        rx1 = rx0 + rw
        ry1 = ry0 + rh
        cx0 = max(0.0, min(sheet_w, rx0))
        cy0 = max(0.0, min(sheet_h, ry0))
        cx1 = max(0.0, min(sheet_w, rx1))
        cy1 = max(0.0, min(sheet_h, ry1))
        if cx1 > cx0 + 0.1 and cy1 > cy0 + 0.1:
            occupied_tiles.append({
                "x": round(cx0, 3),
                "y": round(cy0, 3),
                "w": round(cx1 - cx0, 3),
                "h": round(cy1 - cy0, 3),
                "raw_x": round(rx0, 3),
                "raw_y": round(ry0, 3),
                "raw_w": round(rw, 3),
                "raw_h": round(rh, 3),
            })

    return {
        "template": tname,
        "sheet_w": sheet_w,
        "sheet_h": sheet_h,
        "origin_x": origin_x,
        "origin_y": origin_y,
        "unit_x": round(unit_x, 3),
        "unit_y": round(unit_y, 3),
        "major_x": major_x,
        "major_y": major_y,
        "minor_x": minor_x,
        "minor_y": minor_y,
        "occupied_tiles": occupied_tiles,
    }

# Base Chassis miniature polygons in local coordinates (facing North = -Y, 1u = 40.0 mm)
# Exact proportions matching rules/chassis_macros.tex:
# - Triangle: 2.80u x 1.87u wedge anchored at center of middle rear tile
# - Square:   1.84u x 1.84u square centered on tile middle (within 2x2 footprint)
# - Wide:     3.84u x 0.84u rectangle centered on tile middle (within 4x1 footprint)
CHASSIS_MINIATURE_SHAPES: Dict[str, List[Tuple[float, float]]] = {
    "Triangle": [
        (0.0, -58.0),   # Apex front (-1.45u)
        (56.0, -16.0),  # Right shoulder (+1.40u, -0.40u)
        (56.0, 16.8),   # Right rear corner (+1.40u, +0.42u)
        (-56.0, 16.8),  # Left rear corner (-1.40u, +0.42u)
        (-56.0, -16.0), # Left shoulder (-1.40u, -0.40u)
    ],
    "Square": [
        (-36.8, -36.8),  # Top left (-0.92u, -0.92u)
        (36.8, -36.8),   # Top right (+0.92u, -0.92u)
        (36.8, 36.8),    # Bottom right (+0.92u, +0.92u)
        (-36.8, 36.8),   # Bottom left (-0.92u, +0.92u)
    ],
    "Wide": [
        (-76.8, -16.8),  # Top left (-1.92u, -0.42u)
        (76.8, -16.8),   # Top right (+1.92u, -0.42u)
        (76.8, 16.8),    # Bottom right (+1.92u, +0.42u)
        (-76.8, 16.8),   # Bottom left (-1.92u, +0.42u)
    ],
}


def get_chassis_grid_cells(
    chassis_template: str,
    pose: Any,
    grid_unit: float = 40.0,
) -> set[Tuple[int, int]]:
    """
    Returns the set of integer grid coordinates (gx, gy) occupied by a robot
    at the given pose according to the official snapped footprint rules:
    - Square (2x2): Always occupies a 2x2 block (4 squares) across all 8 headings.
    - Wide (5x1): Always occupies 5 squares across all 8 headings.
      Orthogonally: a straight 5-cell line centered at (cx, cy).
      Diagonally: a straight 5-cell diagonal line passing through (cx, cy).
    - Triangle (T-piece): Anchored at the center of the middle back tile.
      Occupies 4 squares orthogonally (3 rear base tiles + 1 front stem tile),
      and 6 squares diagonally arranged as a stepped 3-2-1 staircase.
    """
    tname = (chassis_template or "Square").capitalize()
    gx = pose.x / grid_unit
    gy = pose.y / grid_unit
    heading = int(round((pose.theta % 360.0) / 45.0) * 45) % 360

    if tname == "Square":
        vx = int(round(gx))
        vy = int(round(gy))
        return {(vx - 1, vy - 1), (vx, vy - 1), (vx - 1, vy), (vx, vy)}

    elif tname == "Wide":
        cx = int(math.floor(gx))
        cy = int(math.floor(gy))
        if heading in (0, 180):
            return {(cx - 2, cy), (cx - 1, cy), (cx, cy), (cx + 1, cy), (cx + 2, cy)}
        elif heading in (90, 270):
            return {(cx, cy - 2), (cx, cy - 1), (cx, cy), (cx, cy + 1), (cx, cy + 2)}
        elif heading in (45, 225):
            return {
                (cx - 2, cy - 2), (cx - 1, cy - 1), (cx, cy),
                (cx + 1, cy + 1), (cx + 2, cy + 2),
            }
        else:  # 135, 315
            return {
                (cx - 2, cy + 2), (cx - 1, cy + 1), (cx, cy),
                (cx + 1, cy - 1), (cx + 2, cy - 2),
            }

    elif tname == "Triangle":
        cx = int(math.floor(gx))
        cy = int(math.floor(gy))
        if heading == 0:
            return {(cx - 1, cy), (cx, cy), (cx + 1, cy), (cx, cy - 1)}
        elif heading == 180:
            return {(cx - 1, cy), (cx, cy), (cx + 1, cy), (cx, cy + 1)}
        elif heading == 90:
            return {(cx, cy - 1), (cx, cy), (cx, cy + 1), (cx + 1, cy)}
        elif heading == 270:
            return {(cx, cy - 1), (cx, cy), (cx, cy + 1), (cx - 1, cy)}
        elif heading == 45:
            return {
                (cx - 1, cy - 1), (cx, cy - 1), (cx + 1, cy - 1),
                (cx, cy), (cx + 1, cy),
                (cx + 1, cy + 1),
            }
        elif heading == 315:
            return {
                (cx - 1, cy - 1), (cx, cy - 1), (cx + 1, cy - 1),
                (cx - 1, cy), (cx, cy),
                (cx - 1, cy + 1),
            }
        elif heading == 135:
            return {
                (cx + 1, cy - 1),
                (cx, cy), (cx + 1, cy),
                (cx - 1, cy + 1), (cx, cy + 1), (cx + 1, cy + 1),
            }
        elif heading == 225:
            return {
                (cx - 1, cy - 1),
                (cx - 1, cy), (cx, cy),
                (cx - 1, cy + 1), (cx, cy + 1), (cx + 1, cy + 1),
            }

    # Fallback to Square
    vx = int(round(gx))
    vy = int(round(gy))
    return {(vx - 1, vy - 1), (vx, vy - 1), (vx - 1, vy), (vx, vy)}


def push_robot_inside_arena_if_past_wall(
    pose: Any,
    chassis_template: str = "Square",
    grid_unit: float = 40.0,
    wall_left: float = WALL_LEFT,
    wall_right: float = WALL_RIGHT,
    wall_top: float = WALL_TOP,
    wall_bottom: float = WALL_BOTTOM,
) -> Any:
    """
    Rule: 'when a robot would occupy any tile past a wall (say due to rotating)
    it is pushed into the arena until all of it is inside the arena.'
    Pushes the pose inward along the discrete grid until all occupied tiles
    fall strictly within the perimeter walls [wall_left, wall_right] and [wall_top, wall_bottom].
    """
    res = pose.clone()
    for _ in range(16):
        cells = get_chassis_grid_cells(chassis_template, res, grid_unit=grid_unit)
        if not cells:
            break
        min_x = min(cx * grid_unit for cx, cy in cells)
        max_x = max((cx + 1) * grid_unit for cx, cy in cells)
        min_y = min(cy * grid_unit for cx, cy in cells)
        max_y = max((cy + 1) * grid_unit for cx, cy in cells)

        pushed = False
        if min_x < wall_left - 1e-4:
            res.x += grid_unit
            pushed = True
        elif max_x > wall_right + 1e-4:
            res.x -= grid_unit
            pushed = True

        if min_y < wall_top - 1e-4:
            res.y += grid_unit
            pushed = True
        elif max_y > wall_bottom + 1e-4:
            res.y -= grid_unit
            pushed = True

        if not pushed:
            break
    return res



def card_to_miniature_offset(
    card_x: float,
    card_y: float,
    card_w: float = 44.0,
    card_h: float = 64.0,
    chassis_template: str = "Square",
) -> Tuple[float, float]:
    """
    Computes local miniature offset (lx, ly) in mm relative to chassis miniature origin (0, 0)
    from a card placed on the chassis mat using isotropic MAT_TO_MINI_SCALE (40/140):
      - Square: origin (210, 150) on A3 (420 x 297 mm)
      - Triangle: origin (210, 225) on A3 (420 x 297 mm)
      - Wide: origin (297, 130) on Half-A2 (594 x 210 mm)
    On the sheet: -y is forward (towards front arrow).
    On the miniature: -y is forward (heading North = 0 deg).
    """
    origin_x, origin_y = get_mat_origin(chassis_template)
    _, scale_x, scale_y = get_mat_to_mini_scales(chassis_template)
    card_cx = card_x + card_w / 2.0
    card_cy = card_y + card_h / 2.0
    dx_mat = card_cx - origin_x
    dy_mat = card_cy - origin_y
    return (dx_mat * scale_x, dy_mat * scale_y)


def normalize_weapon_template_name(template_name: str) -> str:
    """Normalizes a weapon template string to one of the 5 canonical names."""
    tname = (template_name or "Line").strip()
    if "Large Circle" in tname:
        return "Large Circle"
    if "Circle" in tname:
        return "Circle"
    if "Bar" in tname:
        return "Bar"
    if "Prongs" in tname:
        return "Prongs"
    return "Line"


def get_weapon_template_geometry(
    template_name: str,
    offset: Tuple[float, float],
) -> Dict[str, Any]:
    """
    Returns the local geometry of a weapon template centered on the card's location
    using explicit board-unit dimensions (1 board unit = BOARD_UNIT_MM = 40.0 mm):
      - Circle: radius 1 unit (40 mm)
      - Large Circle: radius 2 units (80 mm)
      - Line: length 1 unit (40 mm), width 0.2 units (8 mm, nominal)
      - Prongs: two Lines (length 1, width 0.2) spaced 1 unit (40 mm) apart
      - Bar: width 2 units (80 mm), nominal depth 0.2 units (8 mm)
    """
    ox, oy = offset
    canon = normalize_weapon_template_name(template_name)

    if canon == "Large Circle":
        radius = WEAPON_TEMPLATE_SPECS["Large Circle"]["radius_units"] * BOARD_UNIT_MM
        pts = []
        for i in range(24):
            ang = math.radians(i * (360.0 / 24.0))
            pts.append((ox + radius * math.sin(ang), oy - radius * math.cos(ang)))
        # Active area is forward perimeter arc (from -90 deg to +90 deg relative to heading)
        active_pts = []
        for i in range(13):
            ang = math.radians(-90.0 + i * 15.0)
            active_pts.append((ox + radius * math.sin(ang), oy - radius * math.cos(ang)))
        active_pts.append((ox, oy))
        return {
            "type": "circle",
            "template": canon,
            "center": (ox, oy),
            "radius": radius,
            "polygon": pts,
            "polygons": [pts],
            "active_polygon": active_pts,
            "active_polygons": [active_pts],
        }

    elif canon == "Circle":
        radius = WEAPON_TEMPLATE_SPECS["Circle"]["radius_units"] * BOARD_UNIT_MM
        pts = []
        for i in range(24):
            ang = math.radians(i * (360.0 / 24.0))
            pts.append((ox + radius * math.sin(ang), oy - radius * math.cos(ang)))
        active_pts = []
        for i in range(13):
            ang = math.radians(-90.0 + i * 15.0)
            active_pts.append((ox + radius * math.sin(ang), oy - radius * math.cos(ang)))
        active_pts.append((ox, oy))
        return {
            "type": "circle",
            "template": canon,
            "center": (ox, oy),
            "radius": radius,
            "polygon": pts,
            "polygons": [pts],
            "active_polygon": active_pts,
            "active_polygons": [active_pts],
        }

    elif canon == "Bar":
        # Horizontal bar: 2.0 units wide x 0.2 units nominal depth, centered at (ox, oy)
        w = WEAPON_TEMPLATE_SPECS["Bar"]["width_units"] * BOARD_UNIT_MM
        h = WEAPON_TEMPLATE_SPECS["Bar"]["depth_units"] * BOARD_UNIT_MM
        half_w = w / 2.0
        half_h = h / 2.0
        poly = [
            (ox - half_w, oy - half_h),
            (ox + half_w, oy - half_h),
            (ox + half_w, oy + half_h),
            (ox - half_w, oy + half_h),
        ]
        # Active zone is front half of the bar
        active_poly = [
            (ox - half_w, oy - half_h),
            (ox + half_w, oy - half_h),
            (ox + half_w, oy),
            (ox - half_w, oy),
        ]
        return {
            "type": "polygon",
            "template": canon,
            "center": (ox, oy),
            "polygon": poly,
            "polygons": [poly],
            "active_polygon": active_poly,
            "active_polygons": [active_poly],
        }

    elif canon == "Prongs":
        # Two Lines (length 1.0 unit, width 0.2 units) spaced 1.0 unit apart, centered at (ox, oy)
        spec = WEAPON_TEMPLATE_SPECS["Prongs"]
        half_w = (spec["width_units"] * BOARD_UNIT_MM) / 2.0
        half_l = (spec["length_units"] * BOARD_UNIT_MM) / 2.0
        half_spacing = (spec["spacing_units"] * BOARD_UNIT_MM) / 2.0

        cx_l = ox - half_spacing
        cx_r = ox + half_spacing
        prong_left = [
            (cx_l - half_w, oy - half_l),
            (cx_l + half_w, oy - half_l),
            (cx_l + half_w, oy + half_l),
            (cx_l - half_w, oy + half_l),
        ]
        prong_right = [
            (cx_r - half_w, oy - half_l),
            (cx_r + half_w, oy - half_l),
            (cx_r + half_w, oy + half_l),
            (cx_r - half_w, oy + half_l),
        ]
        # Active zone is front half of each prong
        active_prong_left = [
            (cx_l - half_w, oy - half_l),
            (cx_l + half_w, oy - half_l),
            (cx_l + half_w, oy),
            (cx_l - half_w, oy),
        ]
        active_prong_right = [
            (cx_r - half_w, oy - half_l),
            (cx_r + half_w, oy - half_l),
            (cx_r + half_w, oy),
            (cx_r - half_w, oy),
        ]
        return {
            "type": "multi_polygon",
            "template": canon,
            "center": (ox, oy),
            "polygon": prong_left,
            "polygons": [prong_left, prong_right],
            "active_polygon": active_prong_left,
            "active_polygons": [active_prong_left, active_prong_right],
        }

    else:
        # Line: length 1.0 unit (40 mm), width 0.2 units (8 mm, nominal), centered at (ox, oy)
        spec = WEAPON_TEMPLATE_SPECS["Line"]
        half_w = (spec["width_units"] * BOARD_UNIT_MM) / 2.0
        half_l = (spec["length_units"] * BOARD_UNIT_MM) / 2.0
        poly = [
            (ox - half_w, oy - half_l),
            (ox + half_w, oy - half_l),
            (ox + half_w, oy + half_l),
            (ox - half_w, oy + half_l),
        ]
        active_poly = [
            (ox - half_w, oy - half_l),
            (ox + half_w, oy - half_l),
            (ox + half_w, oy),
            (ox - half_w, oy),
        ]
        return {
            "type": "polygon",
            "template": canon,
            "center": (ox, oy),
            "polygon": poly,
            "polygons": [poly],
            "active_polygon": active_poly,
            "active_polygons": [active_poly],
        }


def transform_point(
    local_pt: Tuple[float, float],
    center_x: float,
    center_y: float,
    theta_deg: float,
) -> Tuple[float, float]:
    """Transforms a local coordinate (where North is -y) to world coordinates with heading theta_deg."""
    lx, ly = local_pt
    rad = math.radians(theta_deg)
    cos_t = math.cos(rad)
    sin_t = math.sin(rad)
    wx = center_x + lx * cos_t - ly * sin_t
    wy = center_y + lx * sin_t + ly * cos_t
    return (wx, wy)


def transform_polygon(
    polygon: List[Tuple[float, float]],
    center_x: float,
    center_y: float,
    theta_deg: float,
) -> List[Tuple[float, float]]:
    """Transforms an entire polygon from local to world space."""
    return [transform_point(pt, center_x, center_y, theta_deg) for pt in polygon]


def is_in_hazard(x: float, y: float) -> bool:
    """Checks if (x, y) falls within any hazard pit or outside the outer arena walls."""
    # Outside walls
    if x < WALL_LEFT or x > WALL_RIGHT or y < WALL_TOP or y > WALL_BOTTOM:
        return True
    # Inside hazard pit zones
    for min_x, min_y, max_x, max_y in HAZARD_PITS:
        if min_x <= x <= max_x and min_y <= y <= max_y:
            return True
    return False


def is_hazard_wall_contact(x: float, y: float, tol: float = 35.0) -> bool:
    """
    Checks if a contact at or near the arena wall falls on a marked Hazard Wall segment
    (the yellow-hatched outer edge segments at the four corners of the arena).
    """
    if is_in_hazard(x, y):
        return True
    near_top = abs(y - WALL_TOP) <= tol
    near_bottom = abs(y - WALL_BOTTOM) <= tol
    near_left = abs(x - WALL_LEFT) <= tol
    near_right = abs(x - WALL_RIGHT) <= tol

    if near_top or near_bottom:
        if x <= 220.0 or x >= 580.0:
            return True
    if near_left or near_right:
        if y <= 220.0 or y >= 580.0:
            return True
    return False


def get_chassis_polygon(template_name: str, x: float, y: float, theta: float) -> List[Tuple[float, float]]:
    shape = CHASSIS_MINIATURE_SHAPES.get(template_name, CHASSIS_MINIATURE_SHAPES["Square"])
    return transform_polygon(shape, x, y, theta)


def point_in_polygon(px: float, py: float, poly: List[Tuple[float, float]]) -> bool:
    """Standard ray-casting algorithm for point-in-polygon."""
    n = len(poly)
    inside = False
    p1x, p1y = poly[0]
    for i in range(1, n + 1):
        p2x, p2y = poly[i % n]
        if py > min(p1y, p2y):
            if py <= max(p1y, p2y):
                if px <= max(p1x, p2x):
                    if p1y != p2y:
                        xinters = (py - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
                    if p1x == p2x or px <= xinters:
                        inside = not inside
        p1x, p1y = p2x, p2y
    return inside


def _rotate_local_point(
    pt: Tuple[float, float], center: Tuple[float, float], angle_deg: float
) -> Tuple[float, float]:
    """Rotates a 2D point around center by angle_deg (clockwise in y-down coords)."""
    if abs(angle_deg % 360.0) < 1e-6:
        return pt
    rad = math.radians(angle_deg)
    cos_t = math.cos(rad)
    sin_t = math.sin(rad)
    dx = pt[0] - center[0]
    dy = pt[1] - center[1]
    return (center[0] + dx * cos_t - dy * sin_t, center[1] + dx * sin_t + dy * cos_t)


def _point_segment_distance(
    px: float, py: float, x1: float, y1: float, x2: float, y2: float
) -> float:
    vx, vy = x2 - x1, y2 - y1
    seg_len_sq = vx * vx + vy * vy
    if seg_len_sq < 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * vx + (py - y1) * vy) / seg_len_sq))
    return math.hypot(px - (x1 + t * vx), py - (y1 + t * vy))


def _point_in_or_on_polygon(
    px: float, py: float, poly: List[Tuple[float, float]], eps: float = 1e-4
) -> bool:
    if point_in_polygon(px, py, poly):
        return True
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if _point_segment_distance(px, py, x1, y1, x2, y2) <= eps:
            return True
    return False


def _convex_polygons_overlap(
    poly1: List[Tuple[float, float]], poly2: List[Tuple[float, float]], eps: float = 1e-4
) -> bool:
    """SAT overlap test for convex polygons (excludes bare boundary touching within eps)."""
    for poly in (poly1, poly2):
        n = len(poly)
        for i in range(n):
            p1 = poly[i]
            p2 = poly[(i + 1) % n]
            edge = (p2[0] - p1[0], p2[1] - p1[1])
            axis = (-edge[1], edge[0])
            mag = math.hypot(axis[0], axis[1])
            if mag < 1e-9:
                continue
            axis = (axis[0] / mag, axis[1] / mag)
            proj1 = [p[0] * axis[0] + p[1] * axis[1] for p in poly1]
            proj2 = [p[0] * axis[0] + p[1] * axis[1] for p in poly2]
            if max(proj1) <= min(proj2) + eps or max(proj2) <= min(proj1) + eps:
                return False
    return True


def _circle_polygon_overlap(
    cx: float, cy: float, radius: float, poly: List[Tuple[float, float]], eps: float = 1e-4
) -> bool:
    if point_in_polygon(cx, cy, poly):
        return True
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if _point_segment_distance(cx, cy, x1, y1, x2, y2) < radius - eps:
            return True
    return False


def _weapon_templates_overlap(
    geom1: Dict[str, Any], rot1: float, geom2: Dict[str, Any], rot2: float, eps: float = 1e-4
) -> bool:
    """Tests whether two weapon templates overlap in local miniature space."""
    is_c1 = geom1.get("type") == "circle"
    is_c2 = geom2.get("type") == "circle"

    if is_c1 and is_c2:
        c1, c2 = geom1["center"], geom2["center"]
        return math.hypot(c1[0] - c2[0], c1[1] - c2[1]) < (geom1["radius"] + geom2["radius"] - eps)

    polys1 = [
        [_rotate_local_point(p, geom1["center"], rot1) for p in poly]
        for poly in geom1.get("polygons", [geom1["polygon"]])
    ]
    polys2 = [
        [_rotate_local_point(p, geom2["center"], rot2) for p in poly]
        for poly in geom2.get("polygons", [geom2["polygon"]])
    ]

    if is_c1:
        cx, cy = geom1["center"]
        r = geom1["radius"]
        return any(_circle_polygon_overlap(cx, cy, r, p2, eps=eps) for p2 in polys2)

    if is_c2:
        cx, cy = geom2["center"]
        r = geom2["radius"]
        return any(_circle_polygon_overlap(cx, cy, r, p1, eps=eps) for p1 in polys1)

    for p1 in polys1:
        for p2 in polys2:
            if _convex_polygons_overlap(p1, p2, eps=eps):
                return True
    return False


def _point_in_weapon_template(
    pt: Tuple[float, float], geom: Dict[str, Any], rot: float, eps: float = 1e-4
) -> bool:
    """Tests whether a card center point lies within a weapon template in local miniature space."""
    px, py = pt
    if geom.get("type") == "circle":
        cx, cy = geom["center"]
        return math.hypot(px - cx, py - cy) <= geom["radius"] + eps

    center = geom["center"]
    for poly in geom.get("polygons", [geom["polygon"]]):
        rot_poly = [_rotate_local_point(p, center, rot) for p in poly]
        if _point_in_or_on_polygon(px, py, rot_poly, eps=eps):
            return True
    return False


def validate_weapon_template_clearance(
    placed_cards: List[Any],
    chassis_template: str = "Square",
    by_name: Optional[Dict[str, Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """
    Enforces the weapon template clearance rule using card centers only:
      1. Weapon templates may not overlap each other.
      2. A weapon template must not pass through the card center of any invertible
         drive component or any other component with the Self-right keyword.

    Accepts either placed-card dicts (from parse_robot_csv / Builder) or
    ComponentHealth objects (from RobotState.components.values()).
    Returns a list of violation dicts (empty if valid).
    """
    entries: List[Dict[str, Any]] = []
    for idx, item in enumerate(placed_cards or []):
        if isinstance(item, dict):
            cid = str(item.get("id", idx + 1))
            cname = str(item.get("card") or item.get("name") or "")
            cdata = item.get("card_data") or item.get("cardData") or (by_name.get(cname, {}) if by_name else {})
            ctype = str(cdata.get("type") or item.get("card_type") or "component").lower()
            kw = str(cdata.get("keywords") or item.get("keywords") or "")
            outputs = str(cdata.get("outputs") or item.get("outputs") or "")
            wtpl = str(cdata.get("template") or item.get("template") or "")
            x = float(item.get("x", 0.0))
            y = float(item.get("y", 0.0))
            rot = int(item.get("rotation", 0)) % 360
        else:
            cid = str(getattr(item, "id", idx + 1))
            cname = str(getattr(item, "name", ""))
            ctype = str(getattr(item, "card_type", "component")).lower()
            kw = str(getattr(item, "keywords", ""))
            outputs = str(getattr(item, "outputs", ""))
            wtpl = str(getattr(item, "template", ""))
            x = float(getattr(item, "x", 0.0))
            y = float(getattr(item, "y", 0.0))
            rot = int(getattr(item, "rotation", 0)) % 360

        cw = 64.0 if rot in (90, 270) else 44.0
        ch = 44.0 if rot in (90, 270) else 64.0
        offset = card_to_miniature_offset(x, y, cw, ch, chassis_template)
        entries.append({
            "id": cid,
            "name": cname,
            "type": ctype,
            "keywords": kw,
            "outputs": outputs,
            "template": normalize_weapon_template_name(wtpl) if ctype == "weapon" else "",
            "offset": offset,
            "rotation": rot,
        })

    weapons = [e for e in entries if e["type"] == "weapon"]
    weapon_geoms = [
        (w, get_weapon_template_geometry(w["template"], w["offset"]))
        for w in weapons
    ]

    violations: List[Dict[str, Any]] = []

    # 1. Weapon templates may not overlap each other
    for i in range(len(weapon_geoms)):
        w1, g1 = weapon_geoms[i]
        for j in range(i + 1, len(weapon_geoms)):
            w2, g2 = weapon_geoms[j]
            if _weapon_templates_overlap(g1, w1["rotation"], g2, w2["rotation"]):
                violations.append({
                    "kind": "weapon_overlap",
                    "weapon_id": w1["id"],
                    "weapon_name": w1["name"],
                    "weapon_template": w1["template"],
                    "other_id": w2["id"],
                    "other_name": w2["name"],
                    "message": (
                        f"Weapon template overlap: {w1['name']} (#{w1['id']}, {w1['template']}) "
                        f"overlaps {w2['name']} (#{w2['id']}, {w2['template']})"
                    ),
                })

    # 2. Weapon template must not pass through card center of invertible drive or another self-right component
    for w, geom in weapon_geoms:
        for other in entries:
            if other["id"] == w["id"]:
                continue
            kw_low = other["keywords"].lower()
            out_up = other["outputs"].upper()
            is_inv_drive = ("invertible" in kw_low) and ("D" in out_up or "M" in out_up)
            is_self_right = "self-right" in kw_low
            if not (is_inv_drive or is_self_right):
                continue

            if _point_in_weapon_template(other["offset"], geom, w["rotation"]):
                reasons = []
                if is_inv_drive:
                    reasons.append("invertible drive")
                if is_self_right:
                    reasons.append("self-right")
                reason_str = " / ".join(reasons)
                dist_mm = math.hypot(
                    other["offset"][0] - w["offset"][0],
                    other["offset"][1] - w["offset"][1],
                )
                violations.append({
                    "kind": "clearance",
                    "reasons": reasons,
                    "weapon_id": w["id"],
                    "weapon_name": w["name"],
                    "weapon_template": w["template"],
                    "other_id": other["id"],
                    "other_name": other["name"],
                    "distance_units": round(dist_mm / BOARD_UNIT_MM, 2),
                    "message": (
                        f"Weapon template clearance violation: {w['name']} (#{w['id']}, {w['template']}) "
                        f"covers {other['name']} (#{other['id']}, {reason_str}) center "
                        f"({dist_mm / BOARD_UNIT_MM:.2f} board units away)"
                    ),
                })

    return violations
