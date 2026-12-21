"""Composite miniature polygon intersection, active weapon red-zone detection, and contact resolution."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from .field import (
    CHASSIS_MINIATURE_SHAPES,
    MAT_CENTER_X,
    MAT_CENTER_Y,
    MAT_TO_MINI_SCALE,
    WALL_BOTTOM,
    WALL_LEFT,
    WALL_RIGHT,
    WALL_TOP,
    card_to_miniature_offset,
    get_chassis_grid_cells,
    get_chassis_polygon,
    get_mat_origin,
    get_mat_to_mini_scales,
    get_weapon_template_geometry,
    point_in_polygon,
    transform_point,
    transform_polygon,
)
from .types import CollisionEvent, ComponentHealth, Pose, RobotState, TrajectoryPoint

OCTANT_NAMES = [
    "Front",
    "Front-Right",
    "Right",
    "Back-Right",
    "Back",
    "Back-Left",
    "Left",
    "Front-Left",
]


def normalize_angle_deg(deg: float) -> float:
    """Normalizes angle to [-180.0, 180.0)."""
    a = deg % 360.0
    if a >= 180.0:
        a -= 360.0
    return a


def get_octant(from_x: float, from_y: float, to_x: float, to_y: float, heading_deg: float) -> str:
    """
    Determines which of the 8 octants of a robot the target point lies in,
    relative to its heading (where heading 0 is North = -y).
    """
    dx = to_x - from_x
    dy = to_y - from_y
    if abs(dx) < 1e-4 and abs(dy) < 1e-4:
        return "Front"

    point_dir_deg = math.degrees(math.atan2(dx, -dy))
    relative_angle = normalize_angle_deg(point_dir_deg - heading_deg)

    if -22.5 <= relative_angle < 22.5:
        return "Front"
    elif 22.5 <= relative_angle < 67.5:
        return "Front-Right"
    elif 67.5 <= relative_angle < 112.5:
        return "Right"
    elif 112.5 <= relative_angle < 157.5:
        return "Back-Right"
    elif relative_angle >= 157.5 or relative_angle < -157.5:
        return "Back"
    elif -157.5 <= relative_angle < -112.5:
        return "Back-Left"
    elif -112.5 <= relative_angle < -67.5:
        return "Left"
    else:
        return "Front-Left"


def polygons_intersect(poly1: List[Tuple[float, float]], poly2: List[Tuple[float, float]]) -> bool:
    """Separating Axis Theorem (SAT) for convex/simple polygon intersection."""
    for poly in [poly1, poly2]:
        n = len(poly)
        for i in range(n):
            p1 = poly[i]
            p2 = poly[(i + 1) % n]
            edge = (p2[0] - p1[0], p2[1] - p1[1])
            axis = (-edge[1], edge[0])

            mag = math.hypot(axis[0], axis[1])
            if mag < 1e-6:
                continue
            axis = (axis[0] / mag, axis[1] / mag)

            proj1 = [p[0] * axis[0] + p[1] * axis[1] for p in poly1]
            min1, max1 = min(proj1), max(proj1)

            proj2 = [p[0] * axis[0] + p[1] * axis[1] for p in poly2]
            min2, max2 = min(proj2), max(proj2)

            if max1 < min2 or max2 < min1:
                return False

    return True


def find_polygon_contact_center(
    poly1: List[Tuple[float, float]], poly2: List[Tuple[float, float]]
) -> Tuple[float, float]:
    """Finds an approximate midpoint of contact between two intersecting polygons."""
    pts_in_2 = [p for p in poly1 if point_in_polygon(p[0], p[1], poly2)]
    pts_in_1 = [p for p in poly2 if point_in_polygon(p[0], p[1], poly1)]
    all_pts = pts_in_2 + pts_in_1

    if all_pts:
        avg_x = sum(p[0] for p in all_pts) / len(all_pts)
        avg_y = sum(p[1] for p in all_pts) / len(all_pts)
        return (avg_x, avg_y)

    c1x = sum(p[0] for p in poly1) / len(poly1)
    c1y = sum(p[1] for p in poly1) / len(poly1)
    c2x = sum(p[0] for p in poly2) / len(poly2)
    c2y = sum(p[1] for p in poly2) / len(poly2)
    return ((c1x + c2x) / 2.0, (c1y + c2y) / 2.0)


def world_to_local_point(
    wx: float, wy: float, center_x: float, center_y: float, theta_deg: float
) -> Tuple[float, float]:
    """Transforms world coordinate (wx, wy) into local robot miniature space (where North is -y)."""
    dx = wx - center_x
    dy = wy - center_y
    rad = math.radians(-theta_deg)
    cos_t = math.cos(rad)
    sin_t = math.sin(rad)
    lx = dx * cos_t - dy * sin_t
    ly = dx * sin_t + dy * cos_t
    return (lx, ly)


def local_miniature_to_mat_point(lx: float, ly: float, chassis_template: str = "Square") -> Tuple[float, float]:
    """Converts local miniature coordinates to chassis mat coordinates in mm."""
    origin_x, origin_y = get_mat_origin(chassis_template)
    _, scale_x, scale_y = get_mat_to_mini_scales(chassis_template)
    mx = origin_x + lx / scale_x
    my = origin_y + ly / scale_y
    return (mx, my)


def rotate_point_around(
    pt: Tuple[float, float], center: Tuple[float, float], angle_deg: float
) -> Tuple[float, float]:
    """Rotates a 2D point around center by angle_deg (clockwise in y-down coords)."""
    if abs(angle_deg) < 1e-4:
        return pt
    rad = math.radians(angle_deg)
    cos_t = math.cos(rad)
    sin_t = math.sin(rad)
    dx = pt[0] - center[0]
    dy = pt[1] - center[1]
    return (center[0] + dx * cos_t - dy * sin_t, center[1] + dx * sin_t + dy * cos_t)


def get_robot_miniature_parts(
    robot: RobotState, px: float, py: float, theta: float
) -> Dict[str, Any]:
    """
    Constructs the composite miniature geometry (chassis polygon + weapon polygons)
    transformed to the given world pose.
    """
    chassis_poly = get_chassis_polygon(robot.chassis_template, px, py, theta)

    weapon_parts = []
    active_weapon_parts = []

    for cid, comp in robot.components.items():
        if comp.card_type != "weapon" or comp.is_destroyed:
            continue
        # Invertible check
        if robot.is_inverted and not comp.is_invertible:
            continue

        cw = 64.0 if comp.rotation in (90, 270) else 44.0
        ch = 44.0 if comp.rotation in (90, 270) else 64.0
        offset = card_to_miniature_offset(comp.x, comp.y, cw, ch, robot.chassis_template)
        geom = get_weapon_template_geometry(comp.template, offset)

        w_polys_local = [
            [rotate_point_around(p, offset, comp.rotation) for p in wp]
            for wp in geom.get("polygons", [geom["polygon"]])
        ]
        act_poly_local = [rotate_point_around(p, offset, comp.rotation) for p in geom["active_polygon"]]
        act_polys_local = [
            [rotate_point_around(p, offset, comp.rotation) for p in ap]
            for ap in geom.get("active_polygons", [geom["active_polygon"]])
        ]

        w_polys = [transform_polygon(wp, px, py, theta) for wp in w_polys_local]
        act_poly = transform_polygon(act_poly_local, px, py, theta)
        act_polys = [transform_polygon(ap, px, py, theta) for ap in act_polys_local]

        weapon_parts.append({
            "cid": cid,
            "polygon": w_polys[0],
            "polygons": w_polys,
            "is_trigger": bool(comp.is_trigger),
        })
        # Rule: weapons that have reset cannot attack while they are inactive due to reset
        if comp.is_active and not comp.is_resetting and not (comp.is_reset and not comp.is_active):
            active_weapon_parts.append({
                "cid": cid,
                "polygon": act_poly,
                "polygons": act_polys,
                "is_trigger": bool(comp.is_trigger),
            })

    all_body_polygons = [chassis_poly] + [p for wp in weapon_parts for p in wp["polygons"]]
    # Rule: Trigger weapon templates are kept out of the way when not triggered and do not count
    # for weapon-on-weapon contact assignment.
    non_trigger_body_polygons = [chassis_poly] + [
        p for wp in weapon_parts if not wp.get("is_trigger") for p in wp["polygons"]
    ]

    return {
        "chassis_polygon": chassis_poly,
        "weapon_parts": weapon_parts,
        "active_weapon_parts": active_weapon_parts,
        "all_body_polygons": all_body_polygons,
        "non_trigger_body_polygons": non_trigger_body_polygons,
    }


def is_wedge_fork_or_drive(c: ComponentHealth) -> bool:
    kw = (c.keywords or "").upper()
    nm = (c.name or "").upper()
    out = (c.outputs or "").upper()
    has_wedge = c.is_wedge or "WEDGE" in kw or "WEDGE" in nm
    has_fork = c.is_forks or "FORK" in kw or "FORK" in nm
    has_drive = out.count("D") > 0 or out.count("M") > 0 or "DRIVE" in kw or "DRIVE" in nm or "WHEEL" in nm
    return has_wedge or has_fork or has_drive


def ray_aabb_distance(ox: float, oy: float, dx: float, dy: float, box: Tuple[float, float, float, float]) -> Optional[float]:
    """
    Computes entry distance t >= 0 along ray (ox, oy) + t * (dx, dy) to axis-aligned box (bmin_x, bmin_y, bmax_x, bmax_y).
    Returns t >= 0 if intersects, or None. If (ox, oy) is inside, returns 0.0.
    """
    bmin_x, bmin_y, bmax_x, bmax_y = box
    if bmin_x <= ox <= bmax_x and bmin_y <= oy <= bmax_y:
        return 0.0

    tmin = 0.0
    tmax = float("inf")
    for o, d, bmin, bmax in [(ox, dx, bmin_x, bmax_x), (oy, dy, bmin_y, bmax_y)]:
        if abs(d) < 1e-6:
            if o < bmin or o > bmax:
                return None
        else:
            t1 = (bmin - o) / d
            t2 = (bmax - o) / d
            if t1 > t2:
                t1, t2 = t2, t1
            tmin = max(tmin, t1)
            tmax = min(tmax, t2)
            if tmin > tmax:
                return None
    return tmin if tmin >= 0.0 else None


def ray_segment_intersection(
    ox: float, oy: float, dx: float, dy: float,
    x1: float, y1: float, x2: float, y2: float
) -> Optional[float]:
    """
    Finds intersection parameter t >= 0 along ray (ox, oy) + t * (dx, dy)
    with line segment from (x1, y1) to (x2, y2).
    """
    sx = x2 - x1
    sy = y2 - y1
    denom = dx * sy - dy * sx
    if abs(denom) < 1e-7:
        return None  # Parallel or collinear

    t = ((x1 - ox) * sy - (y1 - oy) * sx) / denom
    s = ((x1 - ox) * dy - (y1 - oy) * dx) / denom
    if t >= -1e-4 and -1e-4 <= s <= 1.0 + 1e-4:
        return max(0.0, t)
    return None


def ray_polygon_distance(
    ox: float, oy: float, dx: float, dy: float, polygon: List[Tuple[float, float]]
) -> Optional[float]:
    """
    Returns entry distance t >= 0 along ray into polygon.
    If (ox, oy) is inside the polygon (or on its boundary), returns 0.0.
    """
    if point_in_polygon(ox, oy, polygon):
        return 0.0

    n = len(polygon)
    min_t: Optional[float] = None
    for i in range(n):
        p1 = polygon[i]
        p2 = polygon[(i + 1) % n]
        t = ray_segment_intersection(ox, oy, dx, dy, p1[0], p1[1], p2[0], p2[1])
        if t is not None:
            if min_t is None or t < min_t:
                min_t = t
    return min_t


def get_component_side(comp: ComponentHealth, chassis_template: str = "Square") -> str:
    """
    Determines which side of the robot the component is on:
    'front', 'back', 'left', or 'right'.
    Uses the center of the component relative to the chassis center/origin on the mat.
    """
    card_cx = (comp.box[0] + comp.box[2]) / 2.0
    card_cy = (comp.box[1] + comp.box[3]) / 2.0
    origin_x, origin_y = get_mat_origin(chassis_template)
    dx = card_cx - origin_x
    dy = card_cy - origin_y
    if abs(dy) >= abs(dx):
        return "back" if dy > 0 else "front"
    else:
        return "right" if dx > 0 else "left"


CHASSIS_MAT_BOUNDS: Dict[str, Tuple[float, float, float, float]] = {
    "Square": (81.2, 21.2, 338.8, 278.8),
    "Triangle": (14.0, 22.0, 406.0, 283.8),
    "Wide": (28.2, 71.2, 565.8, 188.8),
}


def is_side_component(comp: ComponentHealth) -> bool:
    """
    Returns True if the component has the 'Side' keyword ('this component is
    considered to extend across the full side it is on'), or legacy wraparound
    side-redirect text.
    """
    if getattr(comp, "is_side", False):
        return True
    kw_tokens = [k.strip().lower() for k in (comp.keywords or "").split(";") if k.strip()]
    if "side" in kw_tokens:
        return True
    nm = (comp.name or "").lower()
    txt = (comp.text or "").lower().replace("'", "")
    return ("wraparound" in nm and "uhm" in nm) or ("attacks that hit this components side hit this instead" in txt)


def is_uhmw_wraparound_armor(comp: ComponentHealth) -> bool:
    """Backward-compatible alias for is_side_component."""
    return is_side_component(comp)


def get_effective_component_box(
    comp: ComponentHealth, chassis_template: str = "Square"
) -> Tuple[float, float, float, float]:
    """
    Returns the component's effective bounding box on the A3 chassis mat.
    Rule (Side): 'this component is considered to extend across the full side it is on'.
    For a Side component, this yields a bar of the same depth/height as the card
    extending across the full chassis width (front/back) or length (left/right).
    """
    bmin_x, bmin_y, bmax_x, bmax_y = comp.box
    if not is_side_component(comp):
        return comp.box
    tname = (chassis_template or "Square").capitalize()
    cmin_x, cmin_y, cmax_x, cmax_y = CHASSIS_MAT_BOUNDS.get(tname, CHASSIS_MAT_BOUNDS["Square"])
    side = get_component_side(comp, chassis_template)
    if side in ("front", "back"):
        return (min(cmin_x, bmin_x), bmin_y, max(cmax_x, bmax_x), bmax_y)
    return (bmin_x, min(cmin_y, bmin_y), bmax_x, max(cmax_y, bmax_y))


def find_components_along_contact_line(
    robot: RobotState,
    contact_pt: Tuple[float, float],
    robot_x: float,
    robot_y: float,
    robot_theta: float,
    octant: str,
    skip_without_wedge_fork_drive: bool = False,
    active_cid: Optional[str] = None,
    is_weapon_contact: bool = False,
) -> List[str]:
    """
    Maps world contact point onto the A3 chassis sheet to determine which
    component(s) along the contact line were contacted.
    Rule: 'The first remaining component on the robot along the line corresponding to the contact point is the component hit.'
    Rule: 'When working out what component is hit, if a template is crossed that weapon is the component hit in that contact.'
    Rule: 'Where ambiguous, both components make contact.'
    Rule: 'Similarly if a weapon contacts multiple components at once, each component is damaged...'
    Rule: 'unless inverted this component's attacks skip past components without wedge, fork or drive'
    Rule (Side): 'this component is considered to extend across the full side it is on' (a full-side bar at card depth).
    Rule: 'does not get hit by weapons' (e.g. Hammer Saw) - cannot be targeted by incoming weapon attacks.
    """
    if active_cid and active_cid in robot.components and not robot.components[active_cid].is_destroyed:
        if not (is_weapon_contact and "does not get hit by weapons" in (robot.components[active_cid].text or "").lower()):
            return [active_cid]

    active_comps = [c for c in robot.components.values() if not c.is_destroyed]
    if not active_comps:
        return []

    if is_weapon_contact:
        non_exempt = [c for c in active_comps if "does not get hit by weapons" not in (c.text or "").lower()]
        if non_exempt:
            active_comps = non_exempt

    lx, ly = world_to_local_point(contact_pt[0], contact_pt[1], robot_x, robot_y, robot_theta)
    mx, my = local_miniature_to_mat_point(lx, ly, robot.chassis_template)
    origin_x, origin_y = get_mat_origin(robot.chassis_template)
    _, scale_x, scale_y = get_mat_to_mini_scales(robot.chassis_template)

    # Inward ray in local miniature coordinates from outside through (lx, ly) towards robot center (0.0, 0.0)
    ldx = -lx
    ldy = -ly
    ldist = math.hypot(ldx, ldy)
    lux, luy = (ldx / ldist, ldy / ldist) if ldist > 1e-4 else (0.0, -1.0)

    far_mini = 300.0
    far_lx = lx - far_mini * lux
    far_ly = ly - far_mini * luy

    # Equivalent inward ray on the chassis mat from outside through (mx, my) toward (origin_x, origin_y)
    dx = origin_x - mx
    dy = origin_y - my
    dist = math.hypot(dx, dy)
    ux, uy = (dx / dist, dy / dist) if dist > 1e-4 else (0.0, -1.0)

    far_mat = 1000.0
    far_mx = mx - far_mat * ux
    far_my = my - far_mat * uy

    def dist_point_to_box(px: float, py: float, box: Tuple[float, float, float, float]) -> float:
        clamped_x = max(box[0], min(box[2], px))
        clamped_y = max(box[1], min(box[3], py))
        return math.hypot(px - clamped_x, py - clamped_y)

    # Compute effective boxes (Side components extend across their full side at their exact card depth)
    comp_candidates = active_comps
    if skip_without_wedge_fork_drive:
        filtered_comps = [c for c in active_comps if is_wedge_fork_or_drive(c)]
        if filtered_comps:
            comp_candidates = filtered_comps

    comp_hits: List[Tuple[float, float, ComponentHealth]] = []
    for c in comp_candidates:
        eff_box = get_effective_component_box(c, robot.chassis_template)
        t_mat = ray_aabb_distance(far_mx, far_my, ux, uy, eff_box)
        if t_mat is not None and t_mat >= 0.0:
            mini_box = (
                (eff_box[0] - MAT_CENTER_X) * scale_x,
                (eff_box[1] - origin_y) * scale_y,
                (eff_box[2] - MAT_CENTER_X) * scale_x,
                (eff_box[3] - origin_y) * scale_y,
            )
            t_mini = ray_aabb_distance(far_lx, far_ly, lux, luy, mini_box)
            if t_mini is None:
                t_mini = far_mini
            comp_hits.append((t_mini, t_mat, c))

    min_comp_t_mini = min((item[0] for item in comp_hits), default=None)

    # Rule: "When working out what component is hit, if a template is crossed that weapon is the component hit in that contact."
    # Rule: "Templates of weapons with Trigger don't count for weapon-on-weapon contact assignment
    # (they are not active due to trigger, so are assumed to be kept out of the way)."
    active_weapons = [
        c for c in active_comps
        if c.card_type == "weapon"
        and (not robot.is_inverted or c.is_invertible)
        and not (is_weapon_contact and c.is_trigger)
    ]
    if skip_without_wedge_fork_drive:
        active_weapons = [c for c in active_weapons if is_wedge_fork_or_drive(c)]

    crossed_weapon_templates: List[Tuple[float, ComponentHealth]] = []
    for w_comp in active_weapons:
        cw = 64.0 if w_comp.rotation in (90, 270) else 44.0
        ch = 44.0 if w_comp.rotation in (90, 270) else 64.0
        offset = card_to_miniature_offset(w_comp.x, w_comp.y, cw, ch, robot.chassis_template)
        geom = get_weapon_template_geometry(w_comp.template, offset)
        best_t: Optional[float] = None
        for poly in geom.get("polygons", [geom["polygon"]]):
            w_poly_local = [rotate_point_around(p, offset, w_comp.rotation) for p in poly]
            t_enter = ray_polygon_distance(far_lx, far_ly, lux, luy, w_poly_local)
            if t_enter is not None and t_enter <= far_mini + ldist + 5.0:
                if best_t is None or t_enter < best_t:
                    best_t = t_enter
        if best_t is not None:
            crossed_weapon_templates.append((best_t, w_comp))

    if crossed_weapon_templates:
        crossed_weapon_templates.sort(key=lambda item: item[0])
        min_wt = crossed_weapon_templates[0][0]
        # Weapon template wins if crossed at or before the outermost component along the incoming line
        if min_comp_t_mini is None or min_wt <= min_comp_t_mini + 1.5:
            hit_wpn_cids: List[str] = []
            for t_val, w_comp in crossed_weapon_templates:
                if abs(t_val - min_wt) <= 1.5:
                    if w_comp.id not in hit_wpn_cids:
                        hit_wpn_cids.append(w_comp.id)
            if hit_wpn_cids:
                return hit_wpn_cids

    if comp_hits:
        intersections: List[Tuple[float, ComponentHealth]] = sorted(
            [(t_mat, c) for _, t_mat, c in comp_hits],
            key=lambda item: item[0],
        )
    else:
        closest_comps = sorted(
            comp_candidates,
            key=lambda c: dist_point_to_box(mx, my, get_effective_component_box(c, robot.chassis_template)),
        )
        intersections = [
            (dist_point_to_box(mx, my, get_effective_component_box(c, robot.chassis_template)), c)
            for c in closest_comps
        ]

    if not intersections:
        return [active_comps[0].id]

    min_t = intersections[0][0]
    # Include components whose boundary is within 4mm of first contact (seam / multi-contact)
    hit_cids: List[str] = []
    for t_val, comp in intersections:
        if abs(t_val - min_t) <= 4.0:
            if comp.id not in hit_cids:
                hit_cids.append(comp.id)

    return hit_cids if hit_cids else [intersections[0][1].id]


def find_contacted_components_on_mat(
    robot: RobotState,
    contact_pt: Tuple[float, float],
    robot_x: float,
    robot_y: float,
    robot_theta: float,
    octant: str,
    active_cid: Optional[str] = None,
    is_weapon_contact: bool = False,
) -> List[str]:
    """Backward-compatible wrapper for mapping world contact point to contacted component."""
    return find_components_along_contact_line(
        robot, contact_pt, robot_x, robot_y, robot_theta, octant,
        skip_without_wedge_fork_drive=False, active_cid=active_cid,
        is_weapon_contact=is_weapon_contact,
    )


def _find_body_contact_pair(
    parts1: Dict[str, Any],
    parts2: Dict[str, Any],
) -> Optional[Tuple[List[Tuple[float, float]], List[Tuple[float, float]]]]:
    """
    Finds the first intersecting pair of body polygons (chassis or weapons) between two robots.
    Symmetric across r1 and r2:
    - Chassis vs Chassis: always collides.
    - Chassis vs any Weapon (Trigger or non-Trigger): collides.
    - Non-Trigger Weapon vs Non-Trigger Weapon: collides.
    - Trigger Weapon vs any Weapon (Trigger or non-Trigger): does NOT collide
      (Trigger weapon templates are kept out of the way until triggered and only
      contact the opposing chassis).
    """
    c1 = parts1["chassis_polygon"]
    c2 = parts2["chassis_polygon"]

    if polygons_intersect(c1, c2):
        return (c1, c2)

    for wp2 in parts2["weapon_parts"]:
        for polyB in wp2.get("polygons", [wp2["polygon"]]):
            if polygons_intersect(c1, polyB):
                return (c1, polyB)

    for wp1 in parts1["weapon_parts"]:
        for polyA in wp1.get("polygons", [wp1["polygon"]]):
            if polygons_intersect(polyA, c2):
                return (polyA, c2)

    non_trig_wpn_polys_2 = [
        p for wp in parts2["weapon_parts"]
        if not wp.get("is_trigger")
        for p in wp.get("polygons", [wp["polygon"]])
    ]
    for wp1 in parts1["weapon_parts"]:
        if wp1.get("is_trigger"):
            continue
        for polyA in wp1.get("polygons", [wp1["polygon"]]):
            for polyB in non_trig_wpn_polys_2:
                if polygons_intersect(polyA, polyB):
                    return (polyA, polyB)

    return None


def detect_collision(
    r1: RobotState,
    traj1: List[TrajectoryPoint],
    r2: RobotState,
    traj2: List[TrajectoryPoint],
) -> Optional[CollisionEvent]:
    """
    Steps along both trajectories simultaneously from t=0.0 to t=1.0.
    Detects first collision between composite miniatures, tests active weapon red zones,
    and calculates remaining motion vectors for pushing match.
    """
    num_steps = max(len(traj1), len(traj2))
    start_k = 0 if num_steps <= 1 else 1
    end_k = 1 if num_steps <= 1 else num_steps

    for k in range(start_k, end_k):
        p1 = traj1[min(k, len(traj1) - 1)]
        p2 = traj2[min(k, len(traj2) - 1)]

        parts1 = get_robot_miniature_parts(r1, p1.x, p1.y, p1.theta)
        parts2 = get_robot_miniature_parts(r2, p2.x, p2.y, p2.theta)

        # Check collision across body polygons symmetrically:
        # Trigger weapon templates are kept out of the way for weapon-on-weapon contact
        # and only trigger contact when overlapping the opposing chassis.
        has_contact = False
        contact_pt = (0.0, 0.0)

        contact_pair = _find_body_contact_pair(parts1, parts2)
        if contact_pair is not None:
            has_contact = True
            contact_pt = find_polygon_contact_center(contact_pair[0], contact_pair[1])

        # Check discrete grid cell overlap
        if not has_contact:
            cells1 = get_chassis_grid_cells(r1.chassis_template, p1)
            cells2 = get_chassis_grid_cells(r2.chassis_template, p2)
            shared_cells = cells1 & cells2
            if shared_cells:
                has_contact = True
                sc = list(shared_cells)[0]
                contact_pt = ((sc[0] + 0.5) * 40.0, (sc[1] + 0.5) * 40.0)

        if has_contact:
            # Check Active weapon contact across ALL active weapons:
            # Does R1 active weapons touch any part of R2?
            r1_active_weapons: List[str] = []
            r1_weapon_targets: Dict[str, List[str]] = {}
            for act in parts1["active_weapon_parts"]:
                w_cid = act["cid"]
                w_comp = r1.components.get(w_cid)
                if not w_comp or w_comp.is_destroyed:
                    continue
                sub_polys = act.get("polygons", [act["polygon"]])
                w_targets: List[str] = []
                w_hit = False
                is_trig_1 = bool(act.get("is_trigger"))
                non_trig_wpn_polys_2 = [
                    p for wp in parts2["weapon_parts"]
                    if not wp.get("is_trigger")
                    for p in wp["polygons"]
                ]
                for sub_poly in sub_polys:
                    if is_trig_1:
                        intersecting_polys = (
                            [parts2["chassis_polygon"]]
                            if polygons_intersect(sub_poly, parts2["chassis_polygon"])
                            else []
                        )
                    else:
                        hit_wpn_polys = [p for p in non_trig_wpn_polys_2 if polygons_intersect(sub_poly, p)]
                        intersecting_polys = hit_wpn_polys or [
                            polyB for polyB in parts2["non_trigger_body_polygons"] if polygons_intersect(sub_poly, polyB)
                        ]
                    if intersecting_polys:
                        w_hit = True
                        wpn_contact_pt = find_polygon_contact_center(sub_poly, intersecting_polys[0])
                        skip_rule = ("skip past components without wedge, fork or drive" in (w_comp.text or "").lower() and not r1.is_inverted)
                        oct_r2 = get_octant(p2.x, p2.y, wpn_contact_pt[0], wpn_contact_pt[1], p2.theta)
                        targets = find_components_along_contact_line(
                            r2, wpn_contact_pt, p2.x, p2.y, p2.theta, oct_r2,
                            skip_without_wedge_fork_drive=skip_rule,
                            is_weapon_contact=True,
                        )
                        for t in targets:
                            w_targets.append(t)
                if w_hit:
                    r1_active_weapons.append(w_cid)
                    r1_weapon_targets[w_cid] = w_targets

            # Does R2 active weapons touch any part of R1?
            r2_active_weapons: List[str] = []
            r2_weapon_targets: Dict[str, List[str]] = {}
            for act in parts2["active_weapon_parts"]:
                w_cid = act["cid"]
                w_comp = r2.components.get(w_cid)
                if not w_comp or w_comp.is_destroyed:
                    continue
                sub_polys = act.get("polygons", [act["polygon"]])
                w_targets: List[str] = []
                w_hit = False
                is_trig_2 = bool(act.get("is_trigger"))
                non_trig_wpn_polys_1 = [
                    p for wp in parts1["weapon_parts"]
                    if not wp.get("is_trigger")
                    for p in wp["polygons"]
                ]
                for sub_poly in sub_polys:
                    if is_trig_2:
                        intersecting_polys = (
                            [parts1["chassis_polygon"]]
                            if polygons_intersect(sub_poly, parts1["chassis_polygon"])
                            else []
                        )
                    else:
                        hit_wpn_polys = [p for p in non_trig_wpn_polys_1 if polygons_intersect(sub_poly, p)]
                        intersecting_polys = hit_wpn_polys or [
                            polyA for polyA in parts1["non_trigger_body_polygons"] if polygons_intersect(sub_poly, polyA)
                        ]
                    if intersecting_polys:
                        w_hit = True
                        wpn_contact_pt = find_polygon_contact_center(sub_poly, intersecting_polys[0])
                        skip_rule = ("skip past components without wedge, fork or drive" in (w_comp.text or "").lower() and not r2.is_inverted)
                        oct_r1 = get_octant(p1.x, p1.y, wpn_contact_pt[0], wpn_contact_pt[1], p1.theta)
                        targets = find_components_along_contact_line(
                            r1, wpn_contact_pt, p1.x, p1.y, p1.theta, oct_r1,
                            skip_without_wedge_fork_drive=skip_rule,
                            is_weapon_contact=True,
                        )
                        for t in targets:
                            w_targets.append(t)
                if w_hit:
                    r2_active_weapons.append(w_cid)
                    r2_weapon_targets[w_cid] = w_targets

            is_active_hit = bool(r1_active_weapons or r2_active_weapons)
            contact_type = "ACTIVE" if is_active_hit else "INERT"

            oct1 = get_octant(p1.x, p1.y, contact_pt[0], contact_pt[1], p1.theta)
            oct2 = get_octant(p2.x, p2.y, contact_pt[0], contact_pt[1], p2.theta)

            if r1_active_weapons:
                comps1 = list(r1_active_weapons)
            else:
                comps1 = find_contacted_components_on_mat(r1, contact_pt, p1.x, p1.y, p1.theta, oct1, active_cid=None)

            if r2_active_weapons:
                comps2 = list(r2_active_weapons)
            else:
                comps2 = find_contacted_components_on_mat(r2, contact_pt, p2.x, p2.y, p2.theta, oct2, active_cid=None)

            # Remaining motion vectors from contact step k to destination t=1.0
            dest1 = traj1[-1]
            dest2 = traj2[-1]
            v1_rem_x = dest1.x - p1.x
            v1_rem_y = dest1.y - p1.y
            v2_rem_x = dest2.x - p2.x
            v2_rem_y = dest2.y - p2.y

            r1_rem_dist = math.hypot(v1_rem_x, v1_rem_y)
            r2_rem_dist = math.hypot(v2_rem_x, v2_rem_y)

            # The pair of robots move in a straight line created by summing their remaining motion templates
            push_vec = (v1_rem_x + v2_rem_x, v1_rem_y + v2_rem_y)

            desc_parts = []
            if contact_type == "ACTIVE":
                if r1_active_weapons and r2_active_weapons:
                    desc_parts.append(f"Head-on active weapon clash! ({r1.name} and {r2.name})")
                elif r1_active_weapons:
                    w_names = ", ".join(r1.components[w].name for w in r1_active_weapons if w in r1.components)
                    desc_parts.append(f"{r1.name}'s active {w_names} strikes {r2.name}'s {oct2} octant!")
                else:
                    w_names = ", ".join(r2.components[w].name for w in r2_active_weapons if w in r2.components)
                    desc_parts.append(f"{r2.name}'s active {w_names} strikes {r1.name}'s {oct1} octant!")
            else:
                desc_parts.append(f"Inert pushing contact: {r1.name} ({oct1}) vs {r2.name} ({oct2})")

            return CollisionEvent(
                time_t=p1.t,
                step_index=k,
                contact_point=contact_pt,
                robot1_octant=oct1,
                robot2_octant=oct2,
                robot1_components=comps1,
                robot2_components=comps2,
                contact_type=contact_type,
                description=" ".join(desc_parts),
                r1_remaining_dist=r1_rem_dist,
                r2_remaining_dist=r2_rem_dist,
                r1_rem_vector=(v1_rem_x, v1_rem_y),
                r2_rem_vector=(v2_rem_x, v2_rem_y),
                push_vector=push_vec,
                r1_active_hit=bool(r1_active_weapons),
                r2_active_hit=bool(r2_active_weapons),
                r1_active_weapons=r1_active_weapons,
                r2_active_weapons=r2_active_weapons,
                r1_weapon_targets=r1_weapon_targets,
                r2_weapon_targets=r2_weapon_targets,
            )

    return None


def check_robots_in_contact(r1: RobotState, r2: RobotState) -> bool:
    """
    Checks whether any body polygons (chassis or weapons) of r1 and r2
    are currently intersecting in their current poses.
    Trigger weapon templates do not count for weapon-on-weapon contact and only
    contact the opposing chassis.
    """
    parts1 = get_robot_miniature_parts(r1, r1.pose.x, r1.pose.y, r1.pose.theta)
    parts2 = get_robot_miniature_parts(r2, r2.pose.x, r2.pose.y, r2.pose.theta)
    return _find_body_contact_pair(parts1, parts2) is not None


def check_weapon_template_overlap(r1: RobotState, r2: RobotState) -> bool:
    """
    Checks if any weapon template of r1 overlaps r2, or if any weapon template
    of r2 overlaps r1, in their current poses.
    Rule: 'a collision also happens if a weapon template overlaps the opposing robot after the movement.'
    Rule: 'Templates of weapons with Trigger don't count for weapon-on-weapon contact assignment' —
    Trigger weapon templates only collide with the opposing chassis, not opposing weapon templates.
    """
    parts1 = get_robot_miniature_parts(r1, r1.pose.x, r1.pose.y, r1.pose.theta)
    parts2 = get_robot_miniature_parts(r2, r2.pose.x, r2.pose.y, r2.pose.theta)

    for wp1 in parts1["weapon_parts"]:
        target_polys_2 = [parts2["chassis_polygon"]] if wp1.get("is_trigger") else parts2["non_trigger_body_polygons"]
        for wpoly1 in wp1.get("polygons", [wp1["polygon"]]):
            for polyB in target_polys_2:
                if polygons_intersect(wpoly1, polyB):
                    return True

    for wp2 in parts2["weapon_parts"]:
        target_polys_1 = [parts1["chassis_polygon"]] if wp2.get("is_trigger") else parts1["non_trigger_body_polygons"]
        for wpoly2 in wp2.get("polygons", [wp2["polygon"]]):
            for polyA in target_polys_1:
                if polygons_intersect(wpoly2, polyA):
                    return True

    return False


def check_robot_forks_in_line(
    fork_robot: RobotState,
    opp_robot: RobotState,
    contact_pt: Optional[Tuple[float, float]] = None,
    fork_pose: Any = None,
    contacted_cids: Optional[List[str]] = None,
    opp_pose: Any = None,
) -> bool:
    """
    Checks if any part of the opposing robot is in line with fork_robot's forks during contact.
    Rule: 'The forks trigger if any part of the opposing robot is in line with the fork, not just the contact point'
    """
    fork_comps = [
        c for c in fork_robot.components.values()
        if (c.is_forks or "FORKS" in c.keywords.upper()) and not c.is_destroyed
    ]
    if fork_robot.is_inverted:
        fork_comps = [c for c in fork_comps if c.is_invertible]
    if not fork_comps:
        return False

    # 1. Direct component contact with forks
    fork_ids = {c.id for c in fork_comps}
    if contacted_cids and any(cid in fork_ids for cid in contacted_cids):
        return True

    # Resolve fork_robot pose
    if fork_pose is None:
        fx, fy, ftheta = fork_robot.pose.x, fork_robot.pose.y, fork_robot.pose.theta
    elif hasattr(fork_pose, "x"):
        fx, fy, ftheta = fork_pose.x, fork_pose.y, fork_pose.theta
    else:
        fx, fy, ftheta = fork_pose

    # Resolve opp_robot pose
    if opp_pose is None:
        ox, oy, otheta = opp_robot.pose.x, opp_robot.pose.y, opp_robot.pose.theta
    elif hasattr(opp_pose, "x"):
        ox, oy, otheta = opp_pose.x, opp_pose.y, opp_pose.theta
    else:
        ox, oy, otheta = opp_pose

    # Opposing robot geometry (all body polygons: chassis + weapons)
    opp_parts = get_robot_miniature_parts(opp_robot, ox, oy, otheta)
    opp_polys = list(opp_parts.get("all_body_polygons", []))

    # Also include 12-gon approximation of the 70mm diameter disc base
    opp_disc = [
        (ox + 35.0 * math.cos(2.0 * math.pi * i / 12.0), oy + 35.0 * math.sin(2.0 * math.pi * i / 12.0))
        for i in range(12)
    ]
    opp_polys.append(opp_disc)

    fork_origin_x, fork_origin_y = get_mat_origin(fork_robot.chassis_template)
    _, fork_scale_x, fork_scale_y = get_mat_to_mini_scales(fork_robot.chassis_template)
    for fc in fork_comps:
        min_x, min_y, max_x, max_y = fc.box

        # Lateral span in local miniature coordinates (relative to fork_origin_x)
        lx_left = (min_x - fork_origin_x) * fork_scale_x
        lx_right = (max_x - fork_origin_x) * fork_scale_x
        lx_min = min(lx_left, lx_right) - 2.0
        lx_max = max(lx_left, lx_right) + 2.0

        # Longitudinal span: extending forward from rear edge of the fork card
        # Heading 0 is North = -Y (forward)
        ly_rear = (max_y - fork_origin_y) * fork_scale_y + 2.0
        ly_front = ly_rear - 150.0  # extends forward across the contact zone

        corridor_local = [
            (lx_min, ly_front),
            (lx_max, ly_front),
            (lx_max, ly_rear),
            (lx_min, ly_rear),
        ]
        corridor_world = transform_polygon(corridor_local, fx, fy, ftheta)

        # Check if ANY part of opposing robot's geometry intersects the fork corridor
        for poly in opp_polys:
            if polygons_intersect(corridor_world, poly):
                return True

        # Check if contact point falls inside the corridor
        if contact_pt and point_in_polygon(contact_pt[0], contact_pt[1], corridor_world):
            return True

    return False


def get_weapon_wall_contacts(
    robot: RobotState,
    pose: Pose,
    wall_tol: float = 1.0,
) -> List[str]:
    """
    Returns list of weapon component IDs whose miniature polygons contact
    or cross the arena perimeter walls.
    """
    parts = get_robot_miniature_parts(robot, pose.x, pose.y, pose.theta)
    contacting_cids: List[str] = []
    for w_part in parts["weapon_parts"]:
        cid = w_part["cid"]
        hits_wall = any(
            x <= WALL_LEFT + wall_tol
            or x >= WALL_RIGHT - wall_tol
            or y <= WALL_TOP + wall_tol
            or y >= WALL_BOTTOM - wall_tol
            for poly in w_part.get("polygons", [w_part["polygon"]])
            for x, y in poly
        )
        if hits_wall and cid not in contacting_cids:
            contacting_cids.append(cid)
    return contacting_cids
