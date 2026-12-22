"""Combat resolution, damage progression, recoil feedback, pushing matches, and throws."""

from __future__ import annotations

import collections
import copy
import functools
import math
import random
import re
from typing import Any, Collection, Dict, List, Optional, Set, Tuple

from builder.server.data import (
    A3_HEIGHT_MM,
    A3_WIDTH_MM,
    CARD_HEIGHT_MM,
    CARD_WIDTH_MM,
)

from .field import (
    ARENA_HEIGHT,
    ARENA_WIDTH,
    MAT_CENTER_X,
    MAT_CENTER_Y,
    WALL_BOTTOM,
    WALL_LEFT,
    WALL_RIGHT,
    WALL_TOP,
    get_chassis_grid_cells,
    get_chassis_polygon,
    get_mat_origin,
    is_chassis_template_past_wall,
    is_hazard_wall_contact,
    is_in_hazard,
    push_robot_inside_arena_if_past_wall,
)
from .collision import (
    check_robot_forks_in_line,
    check_robots_in_contact,
    get_weapon_wall_contacts,
    polygons_intersect,
    world_to_local_point,
)
from .movement import (
    DRIVE_UNIT_MM,
    MINIATURE_RADIUS,
    WHEELBASE_MM,
    apply_joint_step,
    compute_movement_steps,
    generate_push_trajectory,
    get_heading_grid_delta,
    snap_pose_to_grid,
)
from .types import (
    CollisionEvent,
    CombatLogEntry,
    ComponentHealth,
    DamageTrainStep,
    MoveChoice,
    Pose,
    RobotState,
    TrajectoryPoint,
)

THROW_ROTATION_MAP: Dict[int, float] = {
    1: -45.0,  # 45 deg ACW
    2: 45.0,   # 45 deg CW
    3: -90.0,  # 90 deg ACW
    4: 90.0,   # 90 deg CW
    5: 180.0,  # 180 deg
    6: 0.0,    # no rotation
}


def parse_weapon_spin_and_damage(
    outputs: str,
    keywords: str,
    text: str,
    damage_stages: Optional[List[int]] = None,
) -> Tuple[int, int, Dict[int, int], str]:
    """
    Parses weapon damage stages (or legacy outputs/keywords) into:
    (advance_rate, max_stage, {stage: damage}, description).
    """
    is_pure_throw = "deals no damage" in text.lower() or ("throws" in text.lower() and "no damage" in text.lower())

    if damage_stages:
        max_stage = len(damage_stages)
        advance_rate = 1 if max_stage > 1 else 0
        damage_map = {
            idx + 1: (0 if is_pure_throw else int(val))
            for idx, val in enumerate(damage_stages)
        }
        bar_desc = " / ".join(str(int(v)) for v in damage_stages)
        if is_pure_throw:
            bar_desc = f"{bar_desc} (Deals 0 weapon damage; Throws only)"
        return advance_rate, max_stage, damage_map, bar_desc

    spin_match = re.search(r"Spin up\s*\(\s*(\d+)(?:\s*,\s*(\d+))?", keywords, re.IGNORECASE)
    if spin_match:
        if spin_match.group(2):
            spin_rate = int(spin_match.group(1))
            max_spin = int(spin_match.group(2))
        else:
            spin_rate = 1
            max_spin = int(spin_match.group(1))
    else:
        spin_rate = 0
        max_spin = 0

    damage_map: Dict[int, int] = {}

    formula_desc = outputs
    min_spin = 1 if max_spin > 0 else 0
    spin_levels = list(range(min_spin, max_spin + 1)) if max_spin > 0 else [0]

    for s in spin_levels:
        if is_pure_throw:
            damage_map[s] = 0
            formula_desc = f"{outputs} (Deals 0 weapon damage; Throws only)"
        elif re.match(r"^(W*)(?:XX|XXX|X\*X)(W+)$", outputs.upper()):
            m = re.match(r"^(W*)(?:XX|XXX|X\*X)(W+)$", outputs.upper())
            extra_w = len(m.group(1)) + max(0, len(m.group(2)) - 1)
            damage_map[s] = (s ** 2) + extra_w
            formula_desc = f"X^2 + {extra_w}" if extra_w > 0 else "X^2 (XxX * W)"
        elif re.match(r"^(W*)(\d*)X(W*)$", outputs):
            m = re.match(r"^(W*)(\d*)X(W*)$", outputs)
            prefix_w = len(m.group(1))
            k = int(m.group(2)) if m.group(2) else 1
            suffix_w = len(m.group(3))
            extra_w = prefix_w + max(0, suffix_w - 1)
            damage_map[s] = k * s + extra_w
            k_str = f"{k}X" if k > 1 else "X"
            formula_desc = f"{k_str} + {extra_w}" if extra_w > 0 else k_str
        elif re.match(r"^W+$", outputs):
            damage_map[s] = len(outputs)
            formula_desc = f"{len(outputs)} flat ({outputs})"
        elif re.match(r"^(\d+)W$", outputs):
            val = int(re.match(r"^(\d+)W$", outputs).group(1))
            damage_map[s] = val
            formula_desc = f"{val} flat"
        else:
            damage_map[s] = s
            formula_desc = outputs

    return spin_rate, max_spin, damage_map, formula_desc


def parse_throws_bonus(keywords: str, stage_level: int) -> Optional[int]:
    """
    Parses the 'Throws (X)' / 'Throws X' keyword from a weapon's keywords string.
    Returns the integer bonus throw strength (using current damage bar stage when X is 'X'), or None if absent.
    """
    m = re.search(r"\bthrows\s*\(?\s*(\d+|x)\s*\)?", keywords or "", re.IGNORECASE)
    if not m:
        return None
    val_str = m.group(1).lower()
    return stage_level if val_str == "x" else int(val_str)


def get_weapon_attack_strength(comp: ComponentHealth, spin_level: int) -> int:
    """Returns total attack strength (for damage, throw strength, and feedback)."""
    if comp.damage_stages:
        eff_stage = max(1, min(int(spin_level or 1), len(comp.damage_stages)))
        return int(comp.damage_stages[eff_stage - 1])

    text_lower = comp.text.lower()
    if "deals no damage" in text_lower:
        m = re.search(r"(\d+)W", comp.outputs.upper())
        if m:
            return int(m.group(1))
        w_cnt = comp.outputs.upper().count("W")
        if w_cnt > 0:
            return w_cnt
        return 0

    _, max_spin, d_map, _ = parse_weapon_spin_and_damage(comp.outputs, comp.keywords, comp.text)
    if max_spin == 0:
        return d_map.get(0, 0)
    eff_spin = min(spin_level, max_spin)
    return d_map.get(eff_spin, 0)


def apply_damage_to_component(
    comp: ComponentHealth,
    incoming: int,
    is_weapon_damage: bool = True,
) -> Tuple[str, int, int]:
    """
    Applies incoming integer damage according to the canonical rules:
    - All damage numbers are integers; when sharing or dividing, round down.
    - Component Damaged: takes damage equal to or greater than its durability.
    - Component Destroyed: takes damage equal to or greater than twice its durability.
    - Repeated Damage: if a damaged component takes damage equal to or greater than its durability again, destroyed.
    - Absorption on Destruction: absorbs damage equal to its durability instead of its absorption.
    - Absorption: if undamaged, absorbs damage up to absorption value.
    - Fragile keyword: if weapon damage, effective durability is 1 (destroyed immediately).
    Returns (status, absorbed_amount, excess_amount).
    """
    incoming = int(incoming)
    eff_dur = comp.max_durability
    if comp.is_fragile and is_weapon_damage:
        eff_dur = 1

    destroy_threshold = 1 if (comp.is_fragile and is_weapon_damage) else 2 * eff_dur

    if incoming >= destroy_threshold:
        comp.is_destroyed = True
        comp.current_durability = 0
        comp.is_active = False
        absorbed = eff_dur
        excess = max(0, incoming - absorbed)
        return "DESTROYED", absorbed, excess

    net_after_abs = max(0, incoming - comp.absorption)

    if incoming >= eff_dur:
        if comp.is_damaged:
            comp.is_destroyed = True
            comp.current_durability = 0
            comp.is_active = False
            absorbed = eff_dur
            excess = max(0, incoming - absorbed)
            return "DESTROYED", absorbed, excess
        else:
            comp.is_damaged = True
            comp.current_durability = max(1, eff_dur - net_after_abs)
            absorbed = min(incoming, comp.absorption)
            excess = net_after_abs
            return "DAMAGED", absorbed, excess
    else:
        absorbed = min(incoming, comp.absorption)
        excess = net_after_abs
        return "UNDAMAGED", absorbed, excess



def resolve_inward_damage_progression(
    robot: RobotState,
    initial_target_id: str,
    damage: int,
    is_weapon_damage: bool = True,
    steps: Optional[List[DamageTrainStep]] = None,
) -> List[str]:
    """
    Propagates integer damage from the initial contacted component inwards.
    When sharing damage among connected components, round down.
    """
    logs: List[str] = []
    damage = int(damage)
    if damage <= 0 or initial_target_id not in robot.components:
        return logs

    target = robot.components[initial_target_id]
    status, absorbed, excess = apply_damage_to_component(target, damage, is_weapon_damage)
    msg = f"{target.name} (#{target.id}) takes {damage} dmg -> {status} (absorbed {absorbed}, excess {excess})"
    logs.append(msg)
    if steps is not None:
        steps.append(DamageTrainStep(
            phase="damage",
            robot_id=robot.id,
            target_cid=target.id,
            from_cid=None,
            amount=damage,
            absorbed=absorbed,
            excess=excess,
            new_status=status,
            message=msg,
        ))

    visited: Set[str] = {initial_target_id}
    current_front: List[Tuple[str, int]] = [(initial_target_id, excess)]

    while current_front:
        next_front: List[Tuple[str, int]] = []
        for src_id, rem_dmg in current_front:
            if rem_dmg <= 0:
                continue

            candidates = []
            for nid in robot.connections.get(src_id, []):
                if nid not in visited and nid in robot.components and not robot.components[nid].is_destroyed:
                    ncomp = robot.components[nid]
                    origin_x, origin_y = get_mat_origin(robot.chassis_template)
                    dist = math.hypot(ncomp.x - origin_x, ncomp.y - origin_y)
                    candidates.append((nid, dist))

            if not candidates:
                continue

            # Prioritize inward path closer to chassis center
            candidates.sort(key=lambda c: c[1])
            split_dmg = rem_dmg // len(candidates)
            if split_dmg <= 0:
                continue

            for nid, _ in candidates:
                visited.add(nid)
                ncomp = robot.components[nid]
                nstatus, nabsorbed, nexcess = apply_damage_to_component(ncomp, split_dmg, is_weapon_damage)
                nmsg = f"{ncomp.name} (#{ncomp.id}) takes {split_dmg} excess dmg -> {nstatus} (absorbed {nabsorbed})"
                logs.append(nmsg)
                if steps is not None:
                    steps.append(DamageTrainStep(
                        phase="damage",
                        robot_id=robot.id,
                        target_cid=ncomp.id,
                        from_cid=src_id,
                        amount=split_dmg,
                        absorbed=nabsorbed,
                        excess=nexcess,
                        new_status=nstatus,
                        message=nmsg,
                    ))
                if nexcess > 0:
                    next_front.append((nid, nexcess))

        current_front = next_front

    return logs


def compute_battery_distances(robot: RobotState) -> Dict[str, int]:
    """
    Computes shortest supply-hop distance from any battery component to each component.
    Batteries have distance 0; components directly supplied by a battery have distance 1, etc.
    Uses both robot.reverse_supply and robot.supply_graph so tests setting either work.
    """
    from collections import deque

    rev_map: Dict[str, List[str]] = {}
    for sup_id, consumers in robot.reverse_supply.items():
        rev_map.setdefault(sup_id, []).extend(consumers)
    for cons_id, suppliers in robot.supply_graph.items():
        for sup_id in suppliers:
            lst = rev_map.setdefault(sup_id, [])
            if cons_id not in lst:
                lst.append(cons_id)

    battery_ids = [
        cid for cid, comp in robot.components.items()
        if (not comp.requirements.strip() and "E" in comp.outputs.upper())
        or "battery" in comp.name.lower()
        or "tattu" in comp.name.lower()
        or "galaxy" in comp.name.lower()
    ]
    dist: Dict[str, int] = {bid: 0 for bid in battery_ids}
    queue = deque(battery_ids)
    while queue:
        curr = queue.popleft()
        curr_d = dist[curr]
        for cons_id in rev_map.get(curr, []):
            if cons_id not in dist:
                dist[cons_id] = curr_d + 1
                queue.append(cons_id)
    return dist


def choose_feedback_supplier(
    robot: RobotState,
    supplier_ids: List[str],
    battery_distances: Optional[Dict[str, int]] = None,
) -> str:
    """
    Chooses ONE supplier at a feedback branch to take the full remaining feedback.
    Rule (Automaton / default): highest absorption, tie-break highest durability,
    then farthest from a battery.
    """
    if len(supplier_ids) == 1:
        return supplier_ids[0]
    if battery_distances is None:
        battery_distances = compute_battery_distances(robot)
    return max(
        supplier_ids,
        key=lambda sid: (
            robot.components[sid].absorption,
            robot.components[sid].max_durability,
            battery_distances.get(sid, 999999),
            sid,
        ),
    )


def select_throw_shock_target(
    robot: RobotState,
    touched_cids: List[str],
    battery_distances: Optional[Dict[str, int]] = None,
) -> Optional[str]:
    """
    Selects at most one touched component to receive throw shock feedback.
    Rule: if >1 component is touched, the opponent chooses which single touched component is hit.
    Automata always choose the touched component with the lowest durability,
    tie-breaking by closest to a battery.
    """
    valid = [cid for cid in touched_cids if cid in robot.components and not robot.components[cid].is_destroyed]
    if not valid:
        return None
    if len(valid) == 1:
        return valid[0]
    if battery_distances is None:
        battery_distances = compute_battery_distances(robot)
    return min(
        valid,
        key=lambda cid: (
            robot.components[cid].max_durability,
            battery_distances.get(cid, 999999),
            cid,
        ),
    )


def resolve_feedback_propagation(
    robot: RobotState,
    source_id: str,
    feedback_amount: int,
    phase: str = "recoil_feedback",
    steps: Optional[List[DamageTrainStep]] = None,
    branch_selector: Optional[Any] = None,
) -> List[str]:
    """
    Propagates feedback backwards along the supply graph
    (from weapon/drive back to motors, ESCs, batteries) until absorbed.
    At any branch with multiple suppliers, one chosen supplier takes the full remaining feedback
    (owning player's choice; automata pick highest absorption, then highest durability,
    then farthest from a battery).
    """
    logs: List[str] = []
    feedback_amount = int(feedback_amount)
    if feedback_amount <= 0 or source_id not in robot.components:
        return logs

    src_comp = robot.components[source_id]
    status, absorbed, excess = apply_damage_to_component(src_comp, feedback_amount, is_weapon_damage=False)
    msg = f"Feedback on {src_comp.name} (#{src_comp.id}): {feedback_amount} -> {status} (absorbed {absorbed})"
    logs.append(msg)
    if steps is not None:
        steps.append(DamageTrainStep(
            phase=phase,
            robot_id=robot.id,
            target_cid=src_comp.id,
            from_cid=None,
            amount=feedback_amount,
            absorbed=absorbed,
            excess=excess,
            new_status=status,
            message=msg,
        ))

    battery_distances: Optional[Dict[str, int]] = None
    curr_cid = source_id
    rem_dmg = excess
    visited = {source_id}

    while rem_dmg > 0:
        suppliers = [
            sid for sid in robot.supply_graph.get(curr_cid, [])
            if sid not in visited and sid in robot.components and not robot.components[sid].is_destroyed
        ]
        if not suppliers:
            break

        if len(suppliers) == 1:
            chosen_sid = suppliers[0]
        elif branch_selector is not None:
            chosen_sid = branch_selector(robot, suppliers)
        else:
            if battery_distances is None:
                battery_distances = compute_battery_distances(robot)
            chosen_sid = choose_feedback_supplier(robot, suppliers, battery_distances)

        visited.add(chosen_sid)
        scomp = robot.components[chosen_sid]
        sstatus, sabsorbed, sexcess = apply_damage_to_component(scomp, rem_dmg, is_weapon_damage=False)
        smsg = f"Feedback passed to supplier {scomp.name} (#{scomp.id}): {rem_dmg} -> {sstatus}"
        logs.append(smsg)
        if steps is not None:
            steps.append(DamageTrainStep(
                phase=phase,
                robot_id=robot.id,
                target_cid=scomp.id,
                from_cid=curr_cid,
                amount=rem_dmg,
                absorbed=sabsorbed,
                excess=sexcess,
                new_status=sstatus,
                message=smsg,
            ))
        curr_cid = chosen_sid
        rem_dmg = sexcess

    return logs


def resolve_weapon_wall_contact(
    robot: RobotState,
    throw_strength: int = 0,
    round_num: int = 1,
    phase: str = "collision",
    steps: Optional[List[DamageTrainStep]] = None,
) -> List[CombatLogEntry]:
    """
    Checks if any weapon on the robot contacts an arena wall at its current pose.
    Rule: 'Remove feedback when we touch a wall'
    When a weapon contacts a wall:
    - It loses all spin counters.
    - Suffers no feedback damage from the wall.
    """
    logs: List[CombatLogEntry] = []
    contacting_cids = get_weapon_wall_contacts(robot, robot.pose)
    for cid in contacting_cids:
        if cid in robot.components:
            w_comp = robot.components[cid]
            reset_stage = 1 if w_comp.damage_stages else 0
            prev_stage = robot.weapon_spin_counters.get(cid, reset_stage)

            # Reset damage marker to first stage and prevent end-of-turn advance this turn
            robot.weapon_spin_counters[cid] = reset_stage
            w_comp.spin_counters = reset_stage
            w_comp.damage_reset_this_turn = True

            logs.append(CombatLogEntry(
                round=round_num, phase=phase,
                message=(
                    f"💥 {robot.name}'s weapon {w_comp.name} contacted the wall! "
                    f"Damage marker reset to Stage {reset_stage} (was {prev_stage}) (no feedback damage from wall)."
                ),
            ))
    return logs


MAT_DROP_SIGMA_X: float = A3_WIDTH_MM / 4.0
MAT_DROP_SIGMA_Y: float = A3_HEIGHT_MM / 4.0


def _dropped_card_polygon(
    cx: float,
    cy: float,
    angle_deg: float,
    card_w: float = CARD_WIDTH_MM,
    card_h: float = CARD_HEIGHT_MM,
) -> List[Tuple[float, float]]:
    """Returns the 4 corner vertices of a card centered at (cx, cy) rotated by angle_deg."""
    rad = math.radians(angle_deg)
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)
    hw = card_w / 2.0
    hh = card_h / 2.0
    return [
        (cx + lx * cos_a - ly * sin_a, cy + lx * sin_a + ly * cos_a)
        for lx, ly in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))
    ]


def simulate_dropping_card(
    robot: RobotState,
    drop_pose: Optional[Tuple[float, float, float]] = None,
) -> List[str]:
    """
    Simulates flipping a card onto the A3 chassis mat (420 x 297 mm) from at least 30cm above
    to determine which components take throw shock feedback.

    Rule: 'flip a card onto the mat from at least 30cm above. Drop it again if it doesn't
    land on the mat. Each component the card touches experiences feedback equal to the
    throw strength'

    Samples the card's landing position from a normal distribution over both dimensions
    of the mat clipped to the sides of the mat, rotates the card to a random angle, and
    returns all non-destroyed component IDs overlapping (or touching) the dropped card.
    """
    active_comps = [c for c in robot.components.values() if not c.is_destroyed]
    if not active_comps:
        return []

    if drop_pose is not None:
        drop_x = max(0.0, min(A3_WIDTH_MM, float(drop_pose[0])))
        drop_y = max(0.0, min(A3_HEIGHT_MM, float(drop_pose[1])))
        angle_deg = float(drop_pose[2]) % 360.0
    else:
        drop_x = max(0.0, min(A3_WIDTH_MM, random.gauss(A3_WIDTH_MM / 2.0, MAT_DROP_SIGMA_X)))
        drop_y = max(0.0, min(A3_HEIGHT_MM, random.gauss(A3_HEIGHT_MM / 2.0, MAT_DROP_SIGMA_Y)))
        angle_deg = random.uniform(0.0, 360.0)

    card_poly = _dropped_card_polygon(drop_x, drop_y, angle_deg)

    hit_ids: List[str] = []
    for comp in active_comps:
        b = comp.box
        comp_poly = [
            (b[0], b[1]),
            (b[2], b[1]),
            (b[2], b[3]),
            (b[0], b[3]),
        ]
        if polygons_intersect(card_poly, comp_poly):
            hit_ids.append(comp.id)

    return hit_ids


simulate_dropping_dice = simulate_dropping_card


@functools.lru_cache(maxsize=512)
def _parse_resource_counts_items(res_str: str) -> Tuple[Tuple[str, int], ...]:
    counts: Dict[str, int] = {}
    if not res_str:
        return ()
    res_str = res_str.strip().upper()
    if not res_str:
        return ()
    tokens = res_str.split() if " " in res_str else [res_str]
    for token in tokens:
        m_num = re.match(r"^(\d+)([ESP])$", token)
        if m_num:
            r = m_num.group(2)
            counts[r] = counts.get(r, 0) + int(m_num.group(1))
            continue
        m_x = re.match(r"^X([ESP])$", token)
        if m_x:
            r = m_x.group(1)
            counts[r] = -1
            continue
        for ch in ["E", "S", "P", "D", "M"]:
            c = token.count(ch)
            if c > 0:
                counts[ch] = counts.get(ch, 0) + c
    return tuple(counts.items())


def parse_resource_counts(res_str: str) -> Dict[str, int]:
    """
    Parses a requirements or outputs string like 'EE', '6E', 'SSS', '4P', 'DD'
    into resource counts, e.g. {'E': 2}, {'E': 6}, {'S': 3}, {'P': 4}.
    XE or XS represents pass-through capacity (-1).
    """
    if not res_str:
        return {}
    return dict(_parse_resource_counts_items(res_str))


def _get_downstream_endpoints(cid: str, robot: RobotState) -> Set[str]:
    """
    Returns the set of endpoint categories ('left_drive', 'right_drive', 'weapon', 'self_right', 'other')
    reachable downstream from component cid.
    """
    endpoints: Set[str] = set()
    visited: Set[str] = set()
    queue = [cid]
    while queue:
        curr_id = queue.pop(0)
        if curr_id in visited:
            continue
        visited.add(curr_id)
        comp = robot.components.get(curr_id)
        if not comp:
            continue

        if "self-right" in comp.keywords.lower():
            endpoints.add("self_right")

        out = comp.outputs.upper()
        if "D" in out or "M" in out:
            card_cx = (comp.box[0] + comp.box[2]) / 2.0
            origin_x, _ = get_mat_origin(robot.chassis_template)
            if card_cx < origin_x:
                endpoints.add("left_drive")
            else:
                endpoints.add("right_drive")
        if comp.card_type == "weapon" or "W" in out or "spin up" in comp.keywords.lower():
            endpoints.add("weapon")

        # Downstream consumers have curr_id in their supply_graph
        for other_id, c_suppliers in robot.supply_graph.items():
            if curr_id in c_suppliers and other_id not in visited:
                queue.append(other_id)

    if not endpoints:
        endpoints.add("other")
    return endpoints


def _get_downstream_cids(cid: str, robot: RobotState) -> Set[str]:
    """Returns the set of all component IDs reachable downstream from cid in the supply graph."""
    descendants: Set[str] = set()
    queue = [cid]
    while queue:
        curr = queue.pop(0)
        for other_id, c_suppliers in robot.supply_graph.items():
            if curr in c_suppliers and other_id not in descendants:
                descendants.add(other_id)
                queue.append(other_id)
    return descendants


def _edmonds_karp(
    capacities: Dict[Tuple[str, str], int],
    adj: Dict[str, Set[str]],
    source: str,
    sink: str,
) -> Tuple[int, Dict[Tuple[str, str], int]]:
    """
    Edmonds-Karp algorithm for maximum flow in a directed network.
    Returns (total_flow, flow_map).
    """
    flow: Dict[Tuple[str, str], int] = collections.defaultdict(int)
    total_flow = 0

    while True:
        parent: Dict[str, Optional[str]] = {source: None}
        queue = collections.deque([source])
        while queue:
            u = queue.popleft()
            if u == sink:
                break
            for v in adj.get(u, ()):
                residual = capacities.get((u, v), 0) - flow[(u, v)]
                if v not in parent and residual > 0:
                    parent[v] = u
                    queue.append(v)

        if sink not in parent:
            break

        path_flow = 999999999
        curr = sink
        while curr != source:
            prev = parent[curr]
            assert prev is not None
            residual = capacities.get((prev, curr), 0) - flow[(prev, curr)]
            path_flow = min(path_flow, residual)
            curr = prev

        curr = sink
        while curr != source:
            prev = parent[curr]
            assert prev is not None
            flow[(prev, curr)] += path_flow
            flow[(curr, prev)] -= path_flow
            curr = prev

        total_flow += path_flow

    return total_flow, flow


def refresh_robot_drive_and_power(
    robot: RobotState,
    current_move: Optional[MoveChoice] = None,
    chosen_components: Optional[Collection[str]] = None,
    is_automaton: bool = False,
    check_shortfall: bool = True,
) -> None:
    """
    Recomputes active components and left/right drive max counts based on current health,
    enforcing resource supply and split supply rules:
    - A component is only active if its requirements are supplied by connected components.
    - If multiple components supply multiple components, sum up and distribute available supply across connected components.
    - When supply is insufficient to power all connected components:
      - The player can choose which components get supplied during planning phase each turn.
      - The automaton chooses in order: self-righting if it is inverted, then weapons then drive.
    """
    left_drive_active = current_move is None or current_move.left != 0
    right_drive_active = current_move is None or current_move.right != 0

    # Initialize all components to inactive
    for cid, c in robot.components.items():
        c.is_active = False
        c.reset_supplied = False

    # Pass 1: Identify root components (batteries with no requirements)
    active_set: Set[str] = set()
    avail_supply: Dict[str, Dict[str, int]] = {}  # cid -> {resource: available_amount}

    for cid, c in robot.components.items():
        if not c.is_destroyed:
            reqs = c.requirements.strip().upper()
            if not reqs:
                if c.is_resetting:
                    c.is_active = False
                    c.reset_supplied = True
                    avail_supply[cid] = {}
                else:
                    c.is_active = True
                    active_set.add(cid)
                    avail_supply[cid] = parse_resource_counts(c.outputs)

    def deduct_supply(sup_id: str, res: str, amt: int, visited: Optional[Set[str]] = None) -> None:
        if visited is None:
            visited = set()
        if sup_id in visited or amt <= 0:
            return
        visited.add(sup_id)
        cur = avail_supply.get(sup_id, {}).get(res, 0)
        if cur == -1:
            # Pass-through node: propagate deduction upstream
            rem = amt
            for usup in robot.supply_graph.get(sup_id, []):
                if usup in active_set and rem > 0:
                    u_cur = avail_supply.get(usup, {}).get(res, 0)
                    if u_cur > 0:
                        take = min(rem, u_cur)
                        deduct_supply(usup, res, take, visited)
                        rem -= take
        elif cur > 0:
            avail_supply[sup_id][res] = max(0, cur - amt)

    # Pass 2: Iteratively propagate and allocate supply along the supply graph
    changed = True
    iterations = 0
    while changed and iterations < 15:
        changed = False
        iterations += 1

        for res_type in ["E", "S", "P", "D", "M"]:
            # 1. Collect active suppliers that provide res_type
            suppliers = [
                sid for sid in active_set
                if avail_supply.get(sid, {}).get(res_type, 0) > 0 or avail_supply.get(sid, {}).get(res_type, 0) == -1
            ]
            if not suppliers:
                continue

            # 2. Collect eligible unpowered consumers requiring res_type connected to these suppliers
            candidate_cids = [
                cid for cid, c in robot.components.items()
                if not c.is_destroyed
                and not c.is_active
                and not (c.is_resetting and c.reset_supplied)
                and (parse_resource_counts(c.requirements).get(res_type, 0) > 0
                     or parse_resource_counts(c.requirements).get(res_type, 0) == -1)
                and any(sid in suppliers for sid in robot.supply_graph.get(cid, []))
            ]
            if not candidate_cids:
                continue

            # 3. Sort candidates according to canonical rules:
            # - Player explicit choice if provided
            # - Automaton (or default fallback): self-righting (if inverted), then weapons, then drive
            # - Within same category, largest requirement first
            # - Stable tie-breaker by cid
            def consumer_sort_key(cid: str):
                c = robot.components[cid]
                endpoints = _get_downstream_endpoints(cid, robot)

                if chosen_components is not None:
                    desc = _get_downstream_cids(cid, robot)
                    if isinstance(chosen_components, (list, tuple)):
                        matched_indices = []
                        if cid in chosen_components:
                            matched_indices.append(chosen_components.index(cid))
                        for d in desc:
                            if d in chosen_components:
                                matched_indices.append(chosen_components.index(d))
                        cat_pri = min(matched_indices) if matched_indices else 100
                    else:
                        is_chosen = (cid in chosen_components) or any(d in chosen_components for d in desc)
                        cat_pri = 0 if is_chosen else 100
                else:
                    is_self_right = "self_right" in endpoints
                    is_weapon = "weapon" in endpoints
                    is_drive = (
                        ("left_drive" in endpoints and left_drive_active) or
                        ("right_drive" in endpoints and right_drive_active)
                    )

                    if robot.is_inverted and is_self_right:
                        cat_pri = 0
                    elif is_weapon:
                        cat_pri = 1
                    elif is_drive:
                        cat_pri = 2
                    else:
                        cat_pri = 3

                req_counts = parse_resource_counts(c.requirements)
                req_val = req_counts.get(res_type, 0)
                if req_val == -1:
                    req_val = 0
                return (cat_pri, -req_val, cid)

            sorted_candidates = sorted(candidate_cids, key=consumer_sort_key)

            # 4. Helper to construct flow network and test feasibility
            def solve_flow_network(test_consumers: List[str]) -> Tuple[bool, int, Dict[Tuple[str, str], int]]:
                SRC = "__SRC__"
                DST = "__DST__"
                capacities: Dict[Tuple[str, str], int] = {}
                adj: Dict[str, Set[str]] = collections.defaultdict(set)

                def add_edge(u: str, v: str, cap: int):
                    if cap > 0:
                        capacities[(u, v)] = cap
                        adj[u].add(v)
                        adj[v].add(u)

                for sid in suppliers:
                    s_cap = avail_supply.get(sid, {}).get(res_type, 0)
                    if s_cap == -1:
                        s_cap = 9999
                    add_edge(SRC, sid, s_cap)

                target = 0
                for cid in test_consumers:
                    c = robot.components[cid]
                    req_val = parse_resource_counts(c.requirements).get(res_type, 0)
                    if req_val == -1:
                        req_val = 0
                    target += req_val
                    if req_val > 0:
                        add_edge(cid, DST, req_val)

                    for sid in robot.supply_graph.get(cid, []):
                        if sid in suppliers:
                            add_edge(sid, cid, 9999)

                if target == 0:
                    return True, 0, {}

                total_flow, flow_map = _edmonds_karp(capacities, adj, SRC, DST)
                return (total_flow == target), total_flow, flow_map

            # 5. Fast path: if all candidates are simultaneously feasible, every prefix
            # is feasible by max-flow monotonicity, so greedy accepts all of them.
            all_feasible, _, all_flows = solve_flow_network(sorted_candidates)
            if all_feasible:
                selected_consumers = sorted_candidates
                final_flows = all_flows
            else:
                # Best-effort greedy selection using max-flow feasibility:
                # A component is supplied unless doing so would make a higher-priority component inactive
                selected_consumers = []
                final_flows = {}
                for cand in sorted_candidates:
                    feasible, _, flows = solve_flow_network(selected_consumers + [cand])
                    if feasible:
                        selected_consumers.append(cand)
                        final_flows = flows

                if not selected_consumers:
                    continue

            # Deduct flows from suppliers
            for sid in suppliers:
                for cid in selected_consumers:
                    f = final_flows.get((sid, cid), 0)
                    if f > 0:
                        deduct_supply(sid, res_type, f)

            # 7. Activate selected components and expose their outputs
            for cid in selected_consumers:
                c = robot.components[cid]
                if c.is_resetting:
                    c.reset_supplied = True
                    c.is_active = False
                    avail_supply[cid] = {}
                else:
                    c.is_active = True
                    active_set.add(cid)
                    out_counts = parse_resource_counts(c.outputs)
                    # Pass-through handling (XE / XS)
                    for r, cnt in out_counts.items():
                        if cnt == -1:
                            req_in = parse_resource_counts(c.requirements).get(r, 0)
                            out_counts[r] = req_in if req_in > 0 else 9999
                    avail_supply[cid] = out_counts
                changed = True

    for cid, c in robot.components.items():
        if c.is_resetting:
            c.is_active = False

    # Count drive outputs on left and right sides
    left_drive = 0
    right_drive = 0

    for cid, c in robot.components.items():
        # Damage bar rule: if a weapon becomes inactive (unpowered, inverted without invertible,
        # resetting, or destroyed), its damage marker resets to Stage 1 (or 0 for legacy).
        is_weapon_comp = (
            c.card_type == "weapon"
            or bool(c.damage_stages)
            or cid in robot.weapon_spin_counters
            or "spin up" in c.keywords.lower()
        )
        if is_weapon_comp:
            reset_stage = 1 if c.damage_stages else 0
            is_inv_disabled = robot.is_inverted and not c.is_invertible
            if not c.is_active or c.is_destroyed or is_inv_disabled:
                robot.weapon_spin_counters[cid] = reset_stage
                c.spin_counters = reset_stage
                c.damage_reset_this_turn = True
            else:
                cur = robot.weapon_spin_counters.get(cid, reset_stage)
                if c.damage_stages and cur < 1:
                    cur = 1
                    robot.weapon_spin_counters[cid] = 1
                c.spin_counters = cur
        else:
            c.spin_counters = robot.weapon_spin_counters.get(cid, 0)

        if not c.is_active or c.is_destroyed:
            continue
        out = c.outputs.upper()
        if "D" in out or "M" in out:
            count = out.count("D") + out.count("M")
            # Inverted check: non-invertible wheels stop functioning
            if robot.is_inverted and not c.is_invertible:
                continue

            card_cx = (c.box[0] + c.box[2]) / 2.0
            origin_x, _ = get_mat_origin(robot.chassis_template)
            if card_cx < origin_x:
                left_drive += count
            else:
                right_drive += count

    robot.left_drive_max = left_drive
    robot.right_drive_max = right_drive
    robot.chosen_components = list(chosen_components) if chosen_components is not None else None
    if check_shortfall:
        has_shortfall, _ = detect_supply_shortfall(
            robot,
            _baseline_ready=(current_move is None and chosen_components is None),
            _after_refresh=True,
        )
        robot.has_supply_shortfall = has_shortfall


def _snapshot_power_state(robot: RobotState):
    return (
        robot.left_drive_max,
        robot.right_drive_max,
        robot.chosen_components,
        dict(robot.weapon_spin_counters),
        {
            cid: (c.is_active, c.reset_supplied, c.spin_counters, c.damage_reset_this_turn)
            for cid, c in robot.components.items()
        },
    )


def _restore_power_state(robot: RobotState, snap) -> None:
    left_d, right_d, chosen, spin_map, comp_map = snap
    robot.left_drive_max = left_d
    robot.right_drive_max = right_d
    robot.chosen_components = chosen
    robot.weapon_spin_counters = spin_map
    for cid, (is_act, rst_sup, sp_cnt, dmg_rst) in comp_map.items():
        c = robot.components[cid]
        c.is_active = is_act
        c.reset_supplied = rst_sup
        c.spin_counters = sp_cnt
        c.damage_reset_this_turn = dmg_rst


def detect_supply_shortfall(
    robot: RobotState,
    _baseline_ready: bool = False,
    _after_refresh: bool = False,
) -> Tuple[bool, List[str]]:
    """
    Checks if there is a supply shortfall where not all connected, non-destroyed
    components with requirements can be supplied simultaneously.
    Returns (has_shortfall, starved_or_competing_component_ids).
    """
    consumers = [
        cid for cid, c in robot.components.items()
        if not c.is_destroyed and c.requirements.strip()
    ]
    if not consumers:
        return False, []

    if _after_refresh and all(
        robot.components[cid].is_active or robot.components[cid].is_resetting
        for cid in consumers
    ):
        return False, []

    if _baseline_ready:
        inactive = [
            cid for cid in consumers
            if not robot.components[cid].is_active and not robot.components[cid].is_resetting
        ]
        if not inactive:
            return False, []
        snap = _snapshot_power_state(robot)
    else:
        snap = _snapshot_power_state(robot)
        try:
            refresh_robot_drive_and_power(robot, chosen_components=None, check_shortfall=False)
            inactive = [
                cid for cid in consumers
                if not robot.components[cid].is_active and not robot.components[cid].is_resetting
            ]
        finally:
            _restore_power_state(robot, snap)
        if not inactive:
            return False, []

    # Check if any inactive component CAN be powered if prioritized alone
    competing = []
    try:
        for cid in inactive:
            refresh_robot_drive_and_power(robot, chosen_components=[cid], check_shortfall=False)
            if robot.components[cid].is_active or robot.components[cid].reset_supplied:
                competing.append(cid)
            _restore_power_state(robot, snap)
    finally:
        _restore_power_state(robot, snap)

    if competing:
        return True, competing
    return False, []


def end_of_turn_damage_advance(robot: RobotState) -> List[str]:
    """
    Advances each active weapon's damage marker up one stage on its damage bar
    (up to max power) at the END of each turn, UNLESS that weapon reset to Stage 1
    during that turn (from attacking, touching a wall, or becoming inactive).
    Clears damage_reset_this_turn flags for the next turn.
    """
    logs: List[str] = []
    for cid, comp in robot.components.items():
        if comp.card_type != "weapon":
            continue
        reset_stage = 1 if comp.damage_stages else 0
        is_inv_disabled = robot.is_inverted and not comp.is_invertible
        if comp.is_destroyed or not comp.is_active or is_inv_disabled:
            robot.weapon_spin_counters[cid] = reset_stage
            comp.spin_counters = reset_stage
            comp.damage_reset_this_turn = False
            continue
        if comp.damage_reset_this_turn:
            # Weapon reset to Stage 1 during this turn -> stays at Stage 1 for next turn
            robot.weapon_spin_counters[cid] = reset_stage
            comp.spin_counters = reset_stage
            comp.damage_reset_this_turn = False
            continue
        advance_rate, max_stage, _, _ = parse_weapon_spin_and_damage(
            comp.outputs, comp.keywords, comp.text, comp.damage_stages
        )
        if comp.damage_stages:
            curr = max(1, robot.weapon_spin_counters.get(cid, 1))
            if max_stage > 1 and curr < max_stage:
                new_val = min(max_stage, curr + max(1, advance_rate))
                robot.weapon_spin_counters[cid] = new_val
                comp.spin_counters = new_val
                dmg_val = comp.damage_stages[new_val - 1]
                logs.append(
                    f"⚡ {robot.name}'s {comp.name} advances on damage bar (Stage {new_val}/{max_stage} -> {dmg_val} dmg)"
                )
            else:
                robot.weapon_spin_counters[cid] = curr
                comp.spin_counters = curr
        elif max_stage > 0:
            curr = robot.weapon_spin_counters.get(cid, 0)
            if curr < max_stage:
                new_val = min(max_stage, curr + advance_rate)
                robot.weapon_spin_counters[cid] = new_val
                comp.spin_counters = new_val
                logs.append(f"🌀 {robot.name}'s {comp.name} spins up (+{advance_rate} -> {new_val}/{max_stage} spin counters)")
    return logs


start_of_turn_spin_up = end_of_turn_damage_advance
start_of_turn_damage_advance = end_of_turn_damage_advance


def separate_robots_full_unit(
    r1: RobotState,
    r2: RobotState,
    round_num: int,
    log_prefix: str = "Inertial separation",
) -> List[CombatLogEntry]:
    """
    Separates two robots that are touching by moving both robots back a full unit
    (DRIVE_UNIT_MM) away from contact, clamped to arena boundaries.
    """
    logs: List[CombatLogEntry] = []
    if check_robots_in_contact(r1, r2):
        d_sep = math.hypot(r2.pose.x - r1.pose.x, r2.pose.y - r1.pose.y)
        if d_sep < 1e-4:
            nx, ny = 1.0, 0.0
        else:
            nx, ny = (r2.pose.x - r1.pose.x) / d_sep, (r2.pose.y - r1.pose.y) / d_sep

        # Move each robot back a full unit away from contact
        overlap = max(0.0, (2.0 * MINIATURE_RADIUS) - d_sep)
        step_mm = overlap / 2.0 + DRIVE_UNIT_MM

        target_r1_x = r1.pose.x - nx * step_mm
        target_r1_y = r1.pose.y - ny * step_mm
        target_r2_x = r2.pose.x + nx * step_mm
        target_r2_y = r2.pose.y + ny * step_mm

        new_r1_x = max(WALL_LEFT + MINIATURE_RADIUS, min(WALL_RIGHT - MINIATURE_RADIUS, target_r1_x))
        new_r1_y = max(WALL_TOP + MINIATURE_RADIUS, min(WALL_BOTTOM - MINIATURE_RADIUS, target_r1_y))
        new_r2_x = max(WALL_LEFT + MINIATURE_RADIUS, min(WALL_RIGHT - MINIATURE_RADIUS, target_r2_x))
        new_r2_y = max(WALL_TOP + MINIATURE_RADIUS, min(WALL_BOTTOM - MINIATURE_RADIUS, target_r2_y))

        actual_step1 = math.hypot(new_r1_x - r1.pose.x, new_r1_y - r1.pose.y)
        actual_step2 = math.hypot(new_r2_x - r2.pose.x, new_r2_y - r2.pose.y)

        r1.pose.x = new_r1_x
        r1.pose.y = new_r1_y
        r2.pose.x = new_r2_x
        r2.pose.y = new_r2_y

        logs.append(CombatLogEntry(
            round=round_num, phase="collision",
            message=f"↔️ {log_prefix}: robots were touching and both moved back a full unit to separate ({r1.name}: {actual_step1:.0f}mm, {r2.name}: {actual_step2:.0f}mm).",
        ))
    return logs


def get_largest_absolute_drive_strength(robot: RobotState, choice: Optional[MoveChoice] = None) -> int:
    """Returns the largest absolute drive strength chosen by the robot, or active capacity as fallback."""
    if choice is not None:
        val = max(abs(choice.left), abs(choice.right))
        if val > 0:
            return val
    if getattr(robot, "current_choice", None) is not None:
        val = max(abs(robot.current_choice.left), abs(robot.current_choice.right))
        if val > 0:
            return val
    return max(abs(robot.left_drive_max), abs(robot.right_drive_max))


def check_wall_penetration(
    pose: Pose,
    chassis_template: Optional[str] = None,
) -> Tuple[bool, Tuple[float, float], float]:
    if chassis_template is not None:
        poly = get_chassis_polygon(chassis_template, pose.x, pose.y, pose.theta)
        if poly:
            d_left = WALL_LEFT - min(vx for vx, _ in poly)
            d_right = max(vx for vx, _ in poly) - WALL_RIGHT
            d_top = WALL_TOP - min(vy for _, vy in poly)
            d_bottom = max(vy for _, vy in poly) - WALL_BOTTOM
            max_pen = max(d_left, d_right, d_top, d_bottom)
            if max_pen > 1e-4:
                nx = 1.0 if d_left > 1e-4 else (-1.0 if d_right > 1e-4 else 0.0)
                ny = 1.0 if d_top > 1e-4 else (-1.0 if d_bottom > 1e-4 else 0.0)
                norm = math.hypot(nx, ny)
                if norm > 1e-4:
                    nx /= norm
                    ny /= norm
                else:
                    nx, ny = 1.0, 0.0
                return True, (nx, ny), max_pen
            return False, (0.0, 0.0), 0.0

    d_left = (WALL_LEFT + MINIATURE_RADIUS) - pose.x
    d_right = pose.x - (WALL_RIGHT - MINIATURE_RADIUS)
    d_top = (WALL_TOP + MINIATURE_RADIUS) - pose.y
    d_bottom = pose.y - (WALL_BOTTOM - MINIATURE_RADIUS)
    max_pen = max(d_left, d_right, d_top, d_bottom)
    if max_pen > 0.5:
        nx = 1.0 if d_left > 0.5 else (-1.0 if d_right > 0.5 else 0.0)
        ny = 1.0 if d_top > 0.5 else (-1.0 if d_bottom > 0.5 else 0.0)
        norm = math.hypot(nx, ny)
        if norm > 1e-4:
            nx /= norm
            ny /= norm
        else:
            nx, ny = 1.0, 0.0
        return True, (nx, ny), max_pen
    return False, (0.0, 0.0), 0.0


def check_robots_overlapping(r1: RobotState, r2: RobotState) -> bool:
    """
    Checks if two robots' chassis templates are overlapping.
    Rule: There are no discrete tile-occupancy envelopes; collisions and overlap
    are determined directly by template polygon intersection.
    """
    poly1 = get_chassis_polygon(r1.chassis_template, r1.pose.x, r1.pose.y, r1.pose.theta)
    poly2 = get_chassis_polygon(r2.chassis_template, r2.pose.x, r2.pose.y, r2.pose.theta)
    return polygons_intersect(poly1, poly2)


def ensure_robots_not_overlapping(
    moving_bot: RobotState,
    stationary_bot: RobotState,
    round_num: int,
    logs: List[CombatLogEntry],
) -> None:
    """
    Guarantees robots cannot end contact overlapping.
    Rule: 'After movement concludes (or after an active contact without a throw),
    move the passive robot back out of overlap---unless moving it back would hit
    a wall (or the active robot is Raised), in which case move the active robot
    back instead.'
    """
    for _ in range(10):
        if not check_robots_overlapping(moving_bot, stationary_bot):
            break

        # Calculate push direction from moving_bot towards stationary_bot
        dx = stationary_bot.pose.x - moving_bot.pose.x
        dy = stationary_bot.pose.y - moving_bot.pose.y
        dist = math.hypot(dx, dy)
        if dist > 1e-4:
            p_dir_x = dx / dist
            p_dir_y = dy / dist
        else:
            dx_g, dy_g = get_heading_grid_delta(moving_bot.pose.theta)
            p_dir_x = float(dx_g)
            p_dir_y = float(dy_g)
            mag = math.hypot(p_dir_x, p_dir_y)
            if mag > 1e-4:
                p_dir_x /= mag
                p_dir_y /= mag
            else:
                p_dir_x, p_dir_y = 0.0, -1.0

        p_step_x = round(p_dir_x) * DRIVE_UNIT_MM
        p_step_y = round(p_dir_y) * DRIVE_UNIT_MM
        if p_step_x == 0 and p_step_y == 0:
            p_step_y = -DRIVE_UNIT_MM

        if moving_bot.is_raised:
            # While the active robot is raised, move the active robot back out of overlap instead.
            prev_m_x, prev_m_y = moving_bot.pose.x, moving_bot.pose.y
            deflect_m = Pose(
                moving_bot.pose.x - p_step_x,
                moving_bot.pose.y - p_step_y,
                moving_bot.pose.theta,
            )
            deflect_m = push_robot_inside_arena_if_past_wall(
                snap_pose_to_grid(deflect_m, moving_bot.chassis_template),
                moving_bot.chassis_template,
            )
            moving_bot.pose = deflect_m
            logs.append(CombatLogEntry(
                round=round_num, phase="collision",
                message=(
                    f"🔱 {moving_bot.name} is RAISED: instead of pushing {stationary_bot.name}, it is moved back from the contact to ({moving_bot.pose.x:.1f}, {moving_bot.pose.y:.1f})."
                ),
            ))
            if abs(moving_bot.pose.x - prev_m_x) < 1e-4 and abs(moving_bot.pose.y - prev_m_y) < 1e-4:
                break
            continue

        cand_s = Pose(
            stationary_bot.pose.x + p_step_x,
            stationary_bot.pose.y + p_step_y,
            stationary_bot.pose.theta,  # Pushing does not rotate the passive robot
        )
        cand_s = snap_pose_to_grid(cand_s, stationary_bot.chassis_template)
        hit_s = is_chassis_template_past_wall(cand_s, stationary_bot.chassis_template)

        if hit_s:
            # Moving passive robot back would hit a wall: move active robot back instead
            stationary_bot.pose = push_robot_inside_arena_if_past_wall(
                snap_pose_to_grid(stationary_bot.pose, stationary_bot.chassis_template),
                stationary_bot.chassis_template,
            )

            prev_m_x, prev_m_y = moving_bot.pose.x, moving_bot.pose.y
            deflect_m = Pose(
                moving_bot.pose.x - p_step_x,
                moving_bot.pose.y - p_step_y,
                moving_bot.pose.theta,
            )
            moving_bot.pose = push_robot_inside_arena_if_past_wall(
                snap_pose_to_grid(deflect_m, moving_bot.chassis_template),
                moving_bot.chassis_template,
            )

            logs.append(CombatLogEntry(
                round=round_num, phase="collision",
                message=(
                    f"🧱 {stationary_bot.name} would be pushed into the wall! "
                    f"{stationary_bot.name} stops at the wall and {moving_bot.name} is deflected back one space to ({moving_bot.pose.x:.1f}, {moving_bot.pose.y:.1f})."
                ),
            ))
            w_logs_s = resolve_weapon_wall_contact(stationary_bot, throw_strength=0, round_num=round_num, phase="collision")
            logs.extend(w_logs_s)
            w_logs_m = resolve_weapon_wall_contact(moving_bot, throw_strength=0, round_num=round_num, phase="collision")
            logs.extend(w_logs_m)
            if abs(moving_bot.pose.x - prev_m_x) < 1e-4 and abs(moving_bot.pose.y - prev_m_y) < 1e-4:
                break
        else:
            stationary_bot.pose = cand_s
            logs.append(CombatLogEntry(
                round=round_num, phase="collision",
                message=(
                    f"↔️ Non-overlapping push: {stationary_bot.name} is pushed back to ({stationary_bot.pose.x:.1f}, {stationary_bot.pose.y:.1f}) "
                    f"(theta unchanged: {stationary_bot.pose.theta}°)."
                ),
            ))


def resolve_inert_contact(
    col: CollisionEvent,
    r1: RobotState,
    r2: RobotState,
    round_num: int,
    steps: Optional[List[DamageTrainStep]] = None,
    r1_choice: Optional[MoveChoice] = None,
    r2_choice: Optional[MoveChoice] = None,
    r1_rem_steps: Optional[List[Dict[str, Any]]] = None,
    r2_rem_steps: Optional[List[Dict[str, Any]]] = None,
    moving_robot_id: Optional[str] = None,
    moving_rem_steps: Optional[List[Dict[str, Any]]] = None,
    push_trajectories: Optional[Dict[str, List[TrajectoryPoint]]] = None,
) -> List[CombatLogEntry]:
    """
    Executes inert contact (pushing) resolution adhering to discrete grid rules:
    - Alternating movement: The moving robot pushes the non-moving robot in the direction
      the moving robot is moving until the moving robot finishes that action card.
    - Pushing no longer rotates the static robot (its orientation remains fixed).
    - If a robot would be pushed into a wall, it stops against the wall and the pushing robot
      is deflected back one space instead.
    - Robots cannot end a turn on top of each other: if not thrown, static robot is pushed back until non-overlapping.
    """
    logs: List[CombatLogEntry] = []
    logs.append(CombatLogEntry(
        round=round_num,
        phase="collision",
        message=f"🛡️ PUSHING MATCH (Inert Contact): {col.description}",
    ))

    # Alternating movement pushing:
    if moving_robot_id:
        moving_bot = r1 if r1.id == moving_robot_id else r2
        stationary_bot = r2 if r1.id == moving_robot_id else r1
        moving_rem = moving_rem_steps
        if moving_rem is None:
            moving_rem = r1_rem_steps if r1.id == moving_robot_id else r2_rem_steps
        if moving_rem is None:
            moving_rem = []

        logs.append(CombatLogEntry(
            round=round_num, phase="collision",
            message=f"🔄 Inertial Push: {moving_bot.name} pushes {stationary_bot.name} along remaining {len(moving_rem)} steps of current action card.",
        ))

        if moving_bot.is_raised:
            # While the active robot is raised, whenever it would push or move the passive robot
            # back from contact, the active robot is moved back from the contact instead.
            if check_robots_overlapping(moving_bot, stationary_bot):
                ensure_robots_not_overlapping(moving_bot, stationary_bot, round_num, logs)
            else:
                dx = stationary_bot.pose.x - moving_bot.pose.x
                dy = stationary_bot.pose.y - moving_bot.pose.y
                dist = math.hypot(dx, dy)
                if dist > 1e-4:
                    ux, uy = dx / dist, dy / dist
                else:
                    dx_g, dy_g = get_heading_grid_delta(moving_bot.pose.theta)
                    ux, uy = float(dx_g), float(dy_g)
                    mag = math.hypot(ux, uy)
                    if mag > 1e-4:
                        ux, uy = ux / mag, uy / mag
                    else:
                        ux, uy = 0.0, -1.0

                p_step_x = round(ux) * DRIVE_UNIT_MM
                p_step_y = round(uy) * DRIVE_UNIT_MM
                deflect_m = Pose(
                    moving_bot.pose.x - p_step_x,
                    moving_bot.pose.y - p_step_y,
                    moving_bot.pose.theta,
                )
                moving_bot.pose = push_robot_inside_arena_if_past_wall(
                    snap_pose_to_grid(deflect_m, moving_bot.chassis_template),
                    moving_bot.chassis_template,
                )
                logs.append(CombatLogEntry(
                    round=round_num, phase="collision",
                    message=(
                        f"🔱 {moving_bot.name} is RAISED: instead of pushing {stationary_bot.name}, "
                        f"it is moved back from the contact to ({moving_bot.pose.x:.1f}, {moving_bot.pose.y:.1f})."
                    ),
                ))
            if push_trajectories is not None:
                if moving_bot.id in push_trajectories:
                    push_trajectories[moving_bot.id].append(TrajectoryPoint(moving_bot.pose.x, moving_bot.pose.y, moving_bot.pose.theta, 0.0))
                if stationary_bot.id in push_trajectories:
                    push_trajectories[stationary_bot.id].append(TrajectoryPoint(stationary_bot.pose.x, stationary_bot.pose.y, stationary_bot.pose.theta, 0.0))
            return logs

        for step in moving_rem:
            prev_m = moving_bot.pose.clone()
            prev_s = stationary_bot.pose.clone()

            raw_m, raw_s = apply_joint_step(
                moving_bot.pose, stationary_bot.pose, step, clamp_to_walls=False,
                active_chassis=moving_bot.chassis_template,
                passive_chassis=stationary_bot.chassis_template,
                rotate_passive=False,
            )

            hit_m = is_chassis_template_past_wall(raw_m, moving_bot.chassis_template)
            hit_s = is_chassis_template_past_wall(raw_s, stationary_bot.chassis_template)

            if hit_m or hit_s:
                if hit_s:
                    # Passive robot would be pushed into wall:
                    # Passive robot stops at wall, active robot is deflected back one space
                    if is_hazard_wall_contact(raw_s.x, raw_s.y):
                        stationary_bot.is_knocked_out = True
                        stationary_bot.is_eliminated = True
                        logs.append(CombatLogEntry(
                            round=round_num, phase="collision",
                            message=f"☠️ {stationary_bot.name} was pushed into a marked HAZARD WALL! KNOCKED OUT!",
                        ))
                    stationary_bot.pose = push_robot_inside_arena_if_past_wall(
                        snap_pose_to_grid(prev_s, stationary_bot.chassis_template),
                        stationary_bot.chassis_template,
                    )
                    w_logs_s = resolve_weapon_wall_contact(stationary_bot, throw_strength=0, round_num=round_num, phase="collision", steps=steps)
                    logs.extend(w_logs_s)

                    # Deflect pushing robot back one space (DRIVE_UNIT_MM = 40mm)
                    dx = stationary_bot.pose.x - moving_bot.pose.x
                    dy = stationary_bot.pose.y - moving_bot.pose.y
                    dist = math.hypot(dx, dy)
                    if dist > 1e-4:
                        ux, uy = dx / dist, dy / dist
                    else:
                        dx_g, dy_g = get_heading_grid_delta(moving_bot.pose.theta)
                        ux, uy = float(dx_g), float(dy_g)
                        mag = math.hypot(ux, uy)
                        if mag > 1e-4:
                            ux, uy = ux / mag, uy / mag
                        else:
                            ux, uy = 0.0, -1.0

                    p_step_x = round(ux) * DRIVE_UNIT_MM
                    p_step_y = round(uy) * DRIVE_UNIT_MM
                    deflect_m = Pose(
                        moving_bot.pose.x - p_step_x,
                        moving_bot.pose.y - p_step_y,
                        moving_bot.pose.theta,
                    )
                    moving_bot.pose = push_robot_inside_arena_if_past_wall(
                        snap_pose_to_grid(deflect_m, moving_bot.chassis_template),
                        moving_bot.chassis_template,
                    )

                    w_logs_m = resolve_weapon_wall_contact(moving_bot, throw_strength=0, round_num=round_num, phase="collision", steps=steps)
                    logs.extend(w_logs_m)

                    logs.append(CombatLogEntry(
                        round=round_num, phase="collision",
                        message=f"🧱 {stationary_bot.name} was pushed into the wall! {stationary_bot.name} stops at the wall and {moving_bot.name} is deflected back one space to ({moving_bot.pose.x:.1f}, {moving_bot.pose.y:.1f}).",
                    ))
                else:
                    cand_m = push_robot_inside_arena_if_past_wall(raw_m, moving_bot.chassis_template)
                    moving_bot.pose = cand_m
                    if is_hazard_wall_contact(raw_m.x, raw_m.y):
                        moving_bot.is_knocked_out = True
                        moving_bot.is_eliminated = True
                        logs.append(CombatLogEntry(
                            round=round_num, phase="collision",
                            message=f"☠️ {moving_bot.name} hit a marked HAZARD WALL! KNOCKED OUT!",
                        ))
                    w_logs = resolve_weapon_wall_contact(moving_bot, throw_strength=0, round_num=round_num, phase="collision", steps=steps)
                    logs.extend(w_logs)
                    logs.append(CombatLogEntry(
                        round=round_num, phase="collision",
                        message=f"🧱 {moving_bot.name} hit the wall and stopped at the wall (no throw).",
                    ))
                break
            else:
                cand_m = raw_m
                cand_s = raw_s
                if push_trajectories is not None:
                    sub = 4
                    for s in range(1, sub + 1):
                        alpha = s / float(sub)
                        ix_m = prev_m.x + (cand_m.x - prev_m.x) * alpha
                        iy_m = prev_m.y + (cand_m.y - prev_m.y) * alpha
                        d_th_m = (cand_m.theta - prev_m.theta + 180.0) % 360.0 - 180.0
                        ith_m = (prev_m.theta + d_th_m * alpha) % 360.0
                        if moving_bot.id in push_trajectories:
                            push_trajectories[moving_bot.id].append(TrajectoryPoint(ix_m, iy_m, ith_m, 0.0))

                        ix_s = prev_s.x + (cand_s.x - prev_s.x) * alpha
                        iy_s = prev_s.y + (cand_s.y - prev_s.y) * alpha
                        d_th_s = (cand_s.theta - prev_s.theta + 180.0) % 360.0 - 180.0
                        ith_s = (prev_s.theta + d_th_s * alpha) % 360.0
                        if stationary_bot.id in push_trajectories:
                            push_trajectories[stationary_bot.id].append(TrajectoryPoint(ix_s, iy_s, ith_s, 0.0))

                moving_bot.pose = cand_m
                stationary_bot.pose = cand_s

        ensure_robots_not_overlapping(moving_bot, stationary_bot, round_num, logs)
        if push_trajectories is not None:
            if moving_bot.id in push_trajectories:
                push_trajectories[moving_bot.id].append(TrajectoryPoint(moving_bot.pose.x, moving_bot.pose.y, moving_bot.pose.theta, 0.0))
            if stationary_bot.id in push_trajectories:
                push_trajectories[stationary_bot.id].append(TrajectoryPoint(stationary_bot.pose.x, stationary_bot.pose.y, stationary_bot.pose.theta, 0.0))

    else:
        # Legacy fallback when moving_robot_id is not specified
        if r1_rem_steps is None:
            if hasattr(col, "r1_remaining_steps") and col.r1_remaining_steps:
                r1_rem_steps = list(col.r1_remaining_steps)
            elif r1_choice is not None:
                all_r1 = compute_movement_steps(r1_choice.left, r1_choice.right)
                k = col.step_index
                r1_rem_steps = all_r1[k:] if k < len(all_r1) else []
            elif col.r1_remaining_dist > 0:
                n_steps = max(1, int(round(col.r1_remaining_dist / DRIVE_UNIT_MM)))
                r1_rem_steps = [{"type": "forwards", "direction": 1} for _ in range(n_steps)]
            else:
                r1_rem_steps = []

        if r2_rem_steps is None:
            if hasattr(col, "r2_remaining_steps") and col.r2_remaining_steps:
                r2_rem_steps = list(col.r2_remaining_steps)
            elif r2_choice is not None:
                all_r2 = compute_movement_steps(r2_choice.left, r2_choice.right)
                k = col.step_index
                r2_rem_steps = all_r2[k:] if k < len(all_r2) else []
            elif col.r2_remaining_dist > 0:
                n_steps = max(1, int(round(col.r2_remaining_dist / DRIVE_UNIT_MM)))
                r2_rem_steps = [{"type": "forwards", "direction": 1} for _ in range(n_steps)]
            else:
                r2_rem_steps = []

        if not r1_rem_steps and not r2_rem_steps and (col.push_vector != (0.0, 0.0) or col.r1_rem_vector != (0.0, 0.0) or col.r2_rem_vector != (0.0, 0.0)):
            if col.r1_rem_vector != (0.0, 0.0):
                p_dx, p_dy = col.r1_rem_vector
            elif col.r2_rem_vector != (0.0, 0.0):
                p_dx, p_dy = col.r2_rem_vector
            else:
                p_dx, p_dy = col.push_vector

            cand1 = Pose(r1.pose.x + p_dx, r1.pose.y + p_dy, r1.pose.theta)
            cand2 = Pose(r2.pose.x + p_dx, r2.pose.y + p_dy, r2.pose.theta)
            hit1, _, _ = check_wall_penetration(cand1)
            hit2, _, _ = check_wall_penetration(cand2)

            r1.pose.x = max(WALL_LEFT + MINIATURE_RADIUS, min(WALL_RIGHT - MINIATURE_RADIUS, cand1.x))
            r1.pose.y = max(WALL_TOP + MINIATURE_RADIUS, min(WALL_BOTTOM - MINIATURE_RADIUS, cand1.y))
            r2.pose.x = max(WALL_LEFT + MINIATURE_RADIUS, min(WALL_RIGHT - MINIATURE_RADIUS, cand2.x))
            r2.pose.y = max(WALL_TOP + MINIATURE_RADIUS, min(WALL_BOTTOM - MINIATURE_RADIUS, cand2.y))

            logs.append(CombatLogEntry(
                round=round_num, phase="collision",
                message=f"Robots push together along displaced vector: ({p_dx:.1f}, {p_dy:.1f}).",
            ))

            if hit1 or hit2:
                wall_bot = r1 if hit1 else r2
                pushing_bot = r2 if hit1 else r1
                if is_hazard_wall_contact(wall_bot.pose.x, wall_bot.pose.y):
                    wall_bot.is_knocked_out = True
                    wall_bot.is_eliminated = True
                    logs.append(CombatLogEntry(
                        round=round_num, phase="collision",
                        message=f"☠️ {wall_bot.name} was pushed into a marked HAZARD WALL! KNOCKED OUT!",
                    ))
                w_logs = resolve_weapon_wall_contact(wall_bot, throw_strength=0, round_num=round_num, phase="collision", steps=steps)
                logs.extend(w_logs)
                logs.append(CombatLogEntry(
                    round=round_num, phase="collision",
                    message=f"🧱 {wall_bot.name} was pushed into the wall by {pushing_bot.name} and stopped at the wall (no throw).",
                ))

        if len(r1_rem_steps) >= len(r2_rem_steps):
            push_phases = [(r1, r2, r1_rem_steps, r1_choice), (r2, r1, r2_rem_steps, r2_choice)]
        else:
            push_phases = [(r2, r1, r2_rem_steps, r2_choice), (r1, r2, r1_rem_steps, r1_choice)]

        wall_throw_occurred = False
        for pushing_bot, pushed_bot, bot_steps, bot_choice in push_phases:
            if wall_throw_occurred:
                break
            if not bot_steps:
                continue

            logs.append(CombatLogEntry(
                round=round_num, phase="collision",
                message=f"🔄 Inertial Push: {pushing_bot.name} moves both robots ({len(bot_steps)} remaining steps).",
            ))

            for step in bot_steps:
                raw_pushing, raw_pushed = apply_joint_step(
                    pushing_bot.pose, pushed_bot.pose, step, clamp_to_walls=False,
                    active_chassis=pushing_bot.chassis_template, passive_chassis=pushed_bot.chassis_template,
                )

                hit_pushing = is_chassis_template_past_wall(raw_pushing, pushing_bot.chassis_template)
                hit_pushed = is_chassis_template_past_wall(raw_pushed, pushed_bot.chassis_template)

                if hit_pushing or hit_pushed:
                    wall_throw_occurred = True
                    wall_bot = pushed_bot if hit_pushed else pushing_bot
                    wall_raw = raw_pushed if hit_pushed else raw_pushing
                    if is_hazard_wall_contact(wall_raw.x, wall_raw.y):
                        wall_bot.is_knocked_out = True
                        wall_bot.is_eliminated = True
                        logs.append(CombatLogEntry(
                            round=round_num, phase="collision",
                            message=f"☠️ {wall_bot.name} was pushed into a marked HAZARD WALL! KNOCKED OUT!",
                        ))
                    pushing_bot.pose = push_robot_inside_arena_if_past_wall(raw_pushing, pushing_bot.chassis_template)
                    pushed_bot.pose = push_robot_inside_arena_if_past_wall(raw_pushed, pushed_bot.chassis_template)
                    w_logs = resolve_weapon_wall_contact(wall_bot, throw_strength=0, round_num=round_num, phase="collision", steps=steps)
                    logs.extend(w_logs)
                    logs.append(CombatLogEntry(
                        round=round_num, phase="collision",
                        message=f"🧱 {wall_bot.name} was pushed into the wall by {pushing_bot.name} and stopped at the wall (no throw).",
                    ))
                    break
                else:
                    pushing_bot.pose = raw_pushing
                    pushed_bot.pose = raw_pushed

    # Hazard pit / out of arena knockout check
    for robot in (r1, r2):
        if is_in_hazard(robot.pose.x, robot.pose.y):
            robot.is_knocked_out = True
            robot.is_eliminated = True
            logs.append(CombatLogEntry(
                round=round_num, phase="collision",
                message=f"☠️ {robot.name} fell into the HAZARD PIT during inertial contact! KNOCKED OUT!",
            ))

    return logs


def _resolve_single_weapon_attack(
    attacker: RobotState,
    defender: RobotState,
    weapon: ComponentHealth,
    col: CollisionEvent,
    defender_ray_cids: List[str],
    round_num: int,
    logs: List[CombatLogEntry],
    steps: Optional[List[DamageTrainStep]] = None,
) -> Tuple[int, int]:
    """
    Executes a single weapon attack from attacker against defender.
    Returns (atk_str, throw_str_on_defender).
    Adheres to:
    - Multi-component contact: each contacted component is damaged, and throw strength received is the maximum transferred.
    - Overhead: targets Titanium Top Plate or random component along contact line, causes no throw.
    - Double absorption on Wedge (unless inverted).
    - Destroyed component absorbs durability instead of absorption.
    """
    # Rule: weapons that have reset cannot attack while they are inactive due to reset, nor if already used
    if not weapon.is_active or weapon.is_resetting or (weapon.is_reset and not weapon.is_active) or weapon.was_used_this_turn:
        return (0, 0)

    weapon.was_used_this_turn = True
    default_stage = 1 if weapon.damage_stages else 0
    spin = attacker.weapon_spin_counters.get(weapon.id, default_stage)
    if weapon.damage_stages and spin < 1:
        spin = 1
    atk_str = get_weapon_attack_strength(weapon, spin)
    dmg = 0 if "deals no damage" in weapon.text.lower() else atk_str
    stage_label = f"Stage {spin}/{len(weapon.damage_stages)}" if weapon.damage_stages else f"Spin {spin}"
    logs.append(CombatLogEntry(
        round=round_num, phase="collision",
        message=f"💥 {attacker.name} attacks with {weapon.name} at {stage_label} dealing {dmg} dmg (Attack Strength {atk_str})!",
    ))

    # Target Selection
    target_cids: List[str] = []
    if weapon.is_overhead:
        # Rule: "An Overhead weapon targets a random component along the contact ray rather than the single outermost component.
        # If the target robot has an active upright Titanium Top Plate, it is hit instead, even if not on the ray."
        top_plate = next((
            c for c in defender.components.values()
            if "top plate" in c.name.lower() and not c.is_destroyed
        ), None) if not defender.is_inverted else None

        if top_plate:
            target_cids = [top_plate.id]
            logs.append(CombatLogEntry(
                round=round_num, phase="collision",
                message=f"🛡️ {defender.name}'s Titanium Top Plate intercepts the Overhead attack!",
            ))
        else:
            ray_candidates = [
                cid for cid in defender_ray_cids
                if cid in defender.components and not defender.components[cid].is_destroyed
                and "does not get hit by weapons" not in (defender.components[cid].text or "").lower()
            ]
            if not ray_candidates:
                ray_candidates = [
                    c.id for c in defender.components.values()
                    if not c.is_destroyed and "does not get hit by weapons" not in (c.text or "").lower()
                ]
            if not ray_candidates:
                ray_candidates = [cid for cid in defender_ray_cids if cid in defender.components]
            if not ray_candidates:
                ray_candidates = list(defender.components.keys())

            picked_id = random.choice(ray_candidates)
            target_cids = [picked_id]
            logs.append(CombatLogEntry(
                round=round_num, phase="collision",
                message=f"🎯 Overhead strike: randomly hits {defender.components[picked_id].name} along the contact ray!",
            ))
    else:
        # Outermost contacted component(s)
        # Rule: "Similarly if a weapon contacts multiple components at once, each component is damaged, and the throw strength received is the maximum that would be transferred."
        # Rule: "does not get hit by weapons" (Hammer Saw) cannot be hit by weapons
        if defender_ray_cids:
            target_cids = [
                cid for cid in defender_ray_cids
                if cid in defender.components and "does not get hit by weapons" not in (defender.components[cid].text or "").lower()
            ]
        if not target_cids:
            fallback_comps = [
                c.id for c in defender.components.values()
                if not c.is_destroyed and "does not get hit by weapons" not in (c.text or "").lower()
            ]
            if fallback_comps:
                target_cids = [fallback_comps[0]]
            elif defender_ray_cids:
                target_cids = [cid for cid in defender_ray_cids if cid in defender.components]
            else:
                target_cids = [list(defender.components.keys())[0]] if defender.components else []

    # Keyword: Throws (X) — "Unless raised, add X to this attack's throw strength."
    throws_kw_val = parse_throws_bonus(weapon.keywords, spin)
    bonus_throw = 0
    if throws_kw_val is not None:
        if attacker.is_raised:
            logs.append(CombatLogEntry(
                round=round_num, phase="collision",
                message=f"🔱 {attacker.name} is RAISED: {weapon.name}'s Throws ({throws_kw_val}) bonus does not apply!",
            ))
        else:
            bonus_throw = throws_kw_val
    else:
        m_throw = re.search(r"increase[s]?\s+throw\s+strength\s+by\s+(\d+|x)\b", weapon.text, re.IGNORECASE)
        if m_throw:
            val_str = m_throw.group(1).lower()
            bonus_throw = spin if val_str == "x" else int(val_str)

    # Apply damage to each contacted component and calculate throw strength against each
    # Rule: "For weapons with multiple points of contact they can both hit the same thing, but they only deal damage once."
    comp_throw_strs: List[int] = []
    damaged_cids: Set[str] = set()
    for target_id in target_cids:
        t_comp = defender.components.get(target_id)
        if not t_comp:
            continue
        if dmg > 0 and target_id not in damaged_cids:
            damaged_cids.add(target_id)
            status, absorbed, excess = apply_damage_to_component(t_comp, dmg, is_weapon_damage=True)
            msg = f"{t_comp.name} (#{t_comp.id}) takes {dmg} dmg -> {status} (absorbed {absorbed}, excess {excess})"
            logs.append(CombatLogEntry(round=round_num, phase="collision", message=f"  [Damage] {msg}"))
            if steps is not None:
                steps.append(DamageTrainStep(
                    phase="damage",
                    robot_id=defender.id,
                    target_cid=t_comp.id,
                    from_cid=None,
                    amount=dmg,
                    absorbed=absorbed,
                    excess=excess,
                    new_status=status,
                    message=msg,
                ))

        # Base throw strength calculation:
        # Rule: Base throw strength is attack strength minus hit component absorption (minimum 0),
        # or reduced directly to 0 when hitting an intact upright Wedge (does not work while inverted).
        # Rule: If a component is destroyed, it absorbs damage equal to its durability instead of its absorption.
        # Rule: Any bonuses to throw strength (Throws (X) unless raised) are then added on top of base throw;
        # attacks with 0 base throw after absorption/wedge still throw if total throw strength > 0.
        is_wedge = False
        if t_comp.is_destroyed:
            eff_abs = t_comp.max_durability
            base_throw = max(0, atk_str - eff_abs)
        else:
            is_wedge = t_comp.is_wedge and (not defender.is_inverted or t_comp.is_invertible)
            if t_comp.is_wedge and (defender.is_inverted and not t_comp.is_invertible):
                logs.append(CombatLogEntry(
                    round=round_num, phase="collision",
                    message=f"🛡️ {defender.name}'s {t_comp.name} was hit, but does not function while INVERTED!",
                ))
            eff_abs = t_comp.absorption
            base_throw = 0 if is_wedge else max(0, atk_str - eff_abs)

        if "double the throw strength" in weapon.text.lower():
            comp_throw = (base_throw + bonus_throw) * 2
        else:
            comp_throw = base_throw + bonus_throw

        if is_wedge:
            logs.append(CombatLogEntry(
                round=round_num, phase="collision",
                message=f"🛡️ {defender.name}'s Wedge was hit — base throw reduced to 0 (bonus throw +{bonus_throw} -> throw strength {comp_throw})!",
            ))
            if comp_throw == 0:
                logs.append(CombatLogEntry(
                    round=round_num, phase="collision",
                    message=f"🛡️ {defender.name}'s Wedge was hit — base throw negated (0 before raised bonuses)!",
                ))
        elif eff_abs > 0 and atk_str > 0:
            logs.append(CombatLogEntry(
                round=round_num, phase="collision",
                message=f"  [Absorption] {t_comp.name} absorbs {eff_abs} from base throw {atk_str} (base {base_throw} + bonus {bonus_throw} -> {comp_throw}).",
            ))

        comp_throw_strs.append(comp_throw)

    throw_str = max(comp_throw_strs, default=0)
    if len(target_cids) > 1:
        logs.append(CombatLogEntry(
            round=round_num, phase="collision",
            message=f"💥 Multi-component contact: {weapon.name} contacted {len(target_cids)} components ({', '.join(defender.components[c].name for c in target_cids if c in defender.components)}) -> maximum throw transferred is {throw_str}!",
        ))

    # Calculate throw strength overrides
    if weapon.is_overhead:
        # Rule: Overhead causes no throw
        throw_str = 0
        logs.append(CombatLogEntry(
            round=round_num, phase="collision",
            message=f"🎯 Overhead strike: {weapon.name} causes no throw on {defender.name}!",
        ))

    if "always inverts" in weapon.text.lower():
        defender.is_inverted = not defender.is_inverted
        logs.append(CombatLogEntry(
            round=round_num, phase="collision",
            message=f"🔄 {weapon.name} always inverts: {defender.name} is now {'INVERTED' if defender.is_inverted else 'UPRIGHT'}!",
        ))

    if "crushing claw" in weapon.name.lower() or "target moves with this robot" in weapon.text.lower():
        defender.grabbed_by = attacker.id
        weapon.was_used_this_turn = False  # Holds opponent next turn, then resets
        logs.append(CombatLogEntry(
            round=round_num, phase="collision",
            message=f"🗜️ {attacker.name}'s Crushing Claw grabs {defender.name}! Next turn {defender.name} will move with {attacker.name} as if raised.",
        ))

    # Reset damage marker back to first stage after attacking (prevents end-of-turn advance this turn)
    reset_stage = 1 if weapon.damage_stages else 0
    attacker.weapon_spin_counters[weapon.id] = reset_stage
    weapon.spin_counters = reset_stage
    weapon.damage_reset_this_turn = True

    return atk_str, throw_str


def _execute_throw(
    robot: RobotState,
    throw_str: int,
    contact_point: Tuple[float, float],
    round_num: int,
    logs: List[CombatLogEntry],
    steps: Optional[List[DamageTrainStep]] = None,
    hit_octant: Optional[str] = None,
) -> None:
    if throw_str <= 0:
        return

    # Capture pre-throw side hit status (for chassis text like "flip strength is doubled for hits on the side")
    lx_pre, ly_pre = world_to_local_point(contact_point[0], contact_point[1], robot.pose.x, robot.pose.y, robot.pose.theta)
    is_side_hit = (abs(lx_pre) > abs(ly_pre)) or ((hit_octant or "").lower() in ("left", "right"))

    roll_d6 = random.randint(1, 6)
    thrown_units = min(throw_str, roll_d6)
    displacement_mm = thrown_units * DRIVE_UNIT_MM

    # Vector away from contact point
    dx = robot.pose.x - contact_point[0]
    dy = robot.pose.y - contact_point[1]
    dist = math.hypot(dx, dy)
    if dist < 1e-4:
        dx, dy = 1.0, 0.0
        dist = 1.0
    nx, ny = dx / dist, dy / dist

    target_x = robot.pose.x + nx * displacement_mm
    target_y = robot.pose.y + ny * displacement_mm

    # Robot orientation after active contact: decided by throwing a dice and looking up the d6 rotation table
    orientation_roll = random.randint(1, 6)
    spin_rot = THROW_ROTATION_MAP[orientation_roll]
    new_theta = (robot.pose.theta + spin_rot) % 360.0

    # Check if throw hits a wall (either center reaches perimeter or rotated template extends past wall)
    unclamped_pose = Pose(target_x, target_y, new_theta)
    raw_target_pose = snap_pose_to_grid(unclamped_pose, robot.chassis_template)
    hit_wall = (
        target_x <= (WALL_LEFT + 20)
        or target_x >= (WALL_RIGHT - 20)
        or target_y <= (WALL_TOP + 20)
        or target_y >= (WALL_BOTTOM - 20)
        or is_chassis_template_past_wall(unclamped_pose, robot.chassis_template)
    )

    wall_contact_x = max(WALL_LEFT + 20, min(WALL_RIGHT - 20, target_x))
    wall_contact_y = max(WALL_TOP + 20, min(WALL_BOTTOM - 20, target_y))
    robot.pose = push_robot_inside_arena_if_past_wall(raw_target_pose, robot.chassis_template)
    robot.pose = snap_pose_to_grid(robot.pose, robot.chassis_template)

    # Throw damage rule: always equal to throw strength
    throw_dmg = throw_str

    if hit_wall:
        # Check marked Hazard Wall knockout
        if is_hazard_wall_contact(wall_contact_x, wall_contact_y):
            robot.is_knocked_out = True
            robot.is_eliminated = True
            logs.append(CombatLogEntry(
                round=round_num, phase="collision",
                message=f"☠️ {robot.name} was thrown into a marked HAZARD WALL! KNOCKED OUT!",
            ))
        logs.append(CombatLogEntry(
            round=round_num, phase="collision",
            message=f"🚀 {robot.name} is THROWN into a WALL! (Strength {throw_str}, d6 Roll {roll_d6} -> hit wall, takes throw damage {throw_dmg})",
        ))
        w_wall_logs = resolve_weapon_wall_contact(robot, throw_strength=throw_str, round_num=round_num, phase="collision", steps=steps)
        logs.extend(w_wall_logs)
    else:
        logs.append(CombatLogEntry(
            round=round_num, phase="collision",
            message=f"🚀 {robot.name} is THROWN! (Strength {throw_str}, d6 Roll {roll_d6} -> {thrown_units} units / {displacement_mm:.0f}mm away, takes throw damage {throw_dmg})",
        ))

    logs.append(CombatLogEntry(
        round=round_num, phase="collision",
        message=f"🧭 Thrown orientation: {robot.name} rolled {orientation_roll} -> rotated {int(spin_rot)}° (now {robot.pose.theta:.0f}°).",
    ))

    # Flip check: if throw strength - thrown distance > flip value of chassis
    eff_flip = robot.flip_strength
    if is_side_hit and "flip strength is doubled for hits on the side" in (robot.chassis_text or "").lower():
        eff_flip *= 2
    excess_throw = throw_str - thrown_units
    if excess_throw > eff_flip:
        robot.is_inverted = not robot.is_inverted
        logs.append(CombatLogEntry(
            round=round_num, phase="collision",
            message=f"🔄 FLIP! (Remaining throw {excess_throw} > Flip value {eff_flip}) -> {robot.name} is now {'INVERTED' if robot.is_inverted else 'UPRIGHT'}!",
        ))

    # Throw shock feedback: flip a card onto the mat; at most ONE touched component is hit
    # (if >1 component is touched, opponent chooses; automata pick lowest durability, tie-break closest to battery)
    if throw_dmg > 0:
        raw_hits = simulate_dropping_card(robot)
        if isinstance(raw_hits, str):
            shock_cids = [raw_hits]
        elif raw_hits:
            shock_cids = list(raw_hits)
        else:
            shock_cids = []

        valid_cids = [cid for cid in shock_cids if cid in robot.components and not robot.components[cid].is_destroyed]
        chosen_cid = select_throw_shock_target(robot, valid_cids)
        if chosen_cid is not None:
            chosen_comp = robot.components[chosen_cid]
            if len(valid_cids) > 1:
                touched_names = ", ".join(f"{robot.components[cid].name} (#{cid})" for cid in valid_cids)
                logs.append(CombatLogEntry(
                    round=round_num, phase="collision",
                    message=(
                        f"⚡ Flipping card onto mat: touches {touched_names} -> "
                        f"throw shock of {throw_dmg} hits {chosen_comp.name} (#{chosen_cid})!"
                    ),
                ))
            else:
                logs.append(CombatLogEntry(
                    round=round_num, phase="collision",
                    message=f"⚡ Flipping card onto mat: throw shock of {throw_dmg} hits {chosen_comp.name} (#{chosen_cid})!",
                ))
            shock_logs = resolve_feedback_propagation(robot, chosen_cid, throw_dmg, phase="shock_feedback", steps=steps)
            for sl in shock_logs:
                logs.append(CombatLogEntry(round=round_num, phase="collision", message=f"  [Shock Feedback] {sl}"))
        else:
            logs.append(CombatLogEntry(
                round=round_num, phase="collision",
                message=f"⚡ Flipping card onto mat: no components touched (throw shock of {throw_dmg} missed).",
            ))

    # Hazard pit knockout check
    if is_in_hazard(robot.pose.x, robot.pose.y):
        robot.is_knocked_out = True
        robot.is_eliminated = True
        logs.append(CombatLogEntry(
            round=round_num, phase="collision",
            message=f"☠️ {robot.name} fell into the HAZARD PIT / out of the arena! KNOCKED OUT!",
        ))


def resolve_collision_combat(
    col: CollisionEvent,
    r1: RobotState,
    r2: RobotState,
    round_num: int,
    steps: Optional[List[DamageTrainStep]] = None,
    r1_choice: Optional[MoveChoice] = None,
    r2_choice: Optional[MoveChoice] = None,
    moving_robot_id: Optional[str] = None,
    moving_rem_steps: Optional[List[Dict[str, Any]]] = None,
    push_trajectories: Optional[Dict[str, List[TrajectoryPoint]]] = None,
) -> List[CombatLogEntry]:
    """
    Executes combat resolution adhering strictly to combat_robotics_game.tex.
    """
    logs: List[CombatLogEntry] = []

    # Check Ground Game: Forks keyword (applies to both active and inert contact)
    # Rule: "If any part of the opposing robot is in line with the forks during contact, they become raised for this contact (does not work while inverted)"
    r1_forks_in_line = check_robot_forks_in_line(
        r1, r2, col.contact_point, (r1.pose.x, r1.pose.y, r1.pose.theta), col.robot1_components, opp_pose=r2.pose
    )
    r2_forks_in_line = check_robot_forks_in_line(
        r2, r1, col.contact_point, (r2.pose.x, r2.pose.y, r2.pose.theta), col.robot2_components, opp_pose=r1.pose
    )
    r1_forks_lift = r1_forks_in_line
    r2_forks_lift = r2_forks_in_line

    # Check Ground Game: Wedge keyword (applies to both active and inert contact)
    # Rule: "If this component makes contact, the opponent becomes raised for this contact and this component has double absorption against weapon contact (does not work while inverted)"
    r1_wedge_in_contact = any(
        cid in r1.components
        and r1.components[cid].is_wedge
        and not r1.components[cid].is_destroyed
        and (not r1.is_inverted or r1.components[cid].is_invertible)
        for cid in col.robot1_components
    )
    r2_wedge_in_contact = any(
        cid in r2.components
        and r2.components[cid].is_wedge
        and not r2.components[cid].is_destroyed
        and (not r2.is_inverted or r2.components[cid].is_invertible)
        for cid in col.robot2_components
    )
    r1_inverted_wedge_contact = any(
        cid in r1.components
        and r1.components[cid].is_wedge
        and not r1.components[cid].is_destroyed
        and r1.is_inverted and not r1.components[cid].is_invertible
        for cid in col.robot1_components
    )
    r2_inverted_wedge_contact = any(
        cid in r2.components
        and r2.components[cid].is_wedge
        and not r2.components[cid].is_destroyed
        and r2.is_inverted and not r2.components[cid].is_invertible
        for cid in col.robot2_components
    )
    if r1_inverted_wedge_contact:
        logs.append(CombatLogEntry(
            round=round_num, phase="collision",
            message=f"🛡️ {r1.name}'s Wedge made contact, but does not function while INVERTED!",
        ))
    if r2_inverted_wedge_contact:
        logs.append(CombatLogEntry(
            round=round_num, phase="collision",
            message=f"🛡️ {r2.name}'s Wedge made contact, but does not function while INVERTED!",
        ))

    r1_wedge_lift = r1_wedge_in_contact
    r2_wedge_lift = r2_wedge_in_contact

    r1_would_raise_r2 = r1_forks_lift or r1_wedge_lift
    r2_would_raise_r1 = r2_forks_lift or r2_wedge_lift

    if r1_would_raise_r2 and r2_would_raise_r1:
        # Rule: "Forks always raise wedges; otherwise, when both robots would be raised in the same contact,
        # randomly choose one by rolling a dice: that one is raised and the other isn't."
        if r1_forks_lift and not r2_forks_lift:
            r2.is_raised = True
            r1.is_raised = False
            logs.append(CombatLogEntry(
                round=round_num, phase="collision",
                message=f"🔱 Ground Game: {r1.name}'s Forks always raise {r2.name}'s Wedge! ({r2.name} is RAISED for this action: any time it would push another robot instead it is moved back from contact)",
            ))
        elif r2_forks_lift and not r1_forks_lift:
            r1.is_raised = True
            r2.is_raised = False
            logs.append(CombatLogEntry(
                round=round_num, phase="collision",
                message=f"🔱 Ground Game: {r2.name}'s Forks always raise {r1.name}'s Wedge! ({r1.name} is RAISED for this action: any time it would push another robot instead it is moved back from contact)",
            ))
        else:
            die_roll = random.randint(1, 6)
            if die_roll <= 3:
                r1.is_raised = True
                r2.is_raised = False
                logs.append(CombatLogEntry(
                    round=round_num, phase="collision",
                    message=f"🎲 Ground Game Clash: Both robots contested ground game! Dice roll ({die_roll}) selects {r1.name} to be RAISED ({r2.name} stays grounded). ({r1.name} is RAISED for this action: any time it would push another robot instead it is moved back from contact)",
                ))
            else:
                r2.is_raised = True
                r1.is_raised = False
                logs.append(CombatLogEntry(
                    round=round_num, phase="collision",
                    message=f"🎲 Ground Game Clash: Both robots contested ground game! Dice roll ({die_roll}) selects {r2.name} to be RAISED ({r1.name} stays grounded). ({r2.name} is RAISED for this action: any time it would push another robot instead it is moved back from contact)",
                ))
    elif r1_would_raise_r2:
        r2.is_raised = True
        cause = "Forks lift" if r1_forks_lift else "Wedge lifts"
        logs.append(CombatLogEntry(
            round=round_num, phase="collision",
            message=f"🔱 {r1.name}'s {cause} {r2.name}! ({r2.name} is RAISED for this action: any time it would push another robot instead it is moved back from contact)",
        ))
    elif r2_would_raise_r1:
        r1.is_raised = True
        cause = "Forks lift" if r2_forks_lift else "Wedge lifts"
        logs.append(CombatLogEntry(
            round=round_num, phase="collision",
            message=f"🔱 {r2.name}'s {cause} {r1.name}! ({r1.name} is RAISED for this action: any time it would push another robot instead it is moved back from contact)",
        ))

    if col.contact_type == "ACTIVE":
        # ======================================================================
        # ACTIVE WEAPON CONTACT
        # ======================================================================
        logs.append(CombatLogEntry(
            round=round_num,
            phase="collision",
            message=f"⚔️ ACTIVE WEAPON HIT: {col.description}",
        ))

        # Identify attacking weapons involved
        # Rule: weapons that have reset cannot attack while they are inactive due to reset
        w1_cand_ids = [
            cid for cid in (col.r1_active_weapons if col.r1_active_weapons else col.robot1_components)
            if cid in r1.components and r1.components[cid].card_type == "weapon" and not r1.components[cid].is_destroyed
            and r1.components[cid].is_active and not r1.components[cid].is_resetting
            and not (r1.components[cid].is_reset and not r1.components[cid].is_active)
            and col.r1_active_hit
        ] if col.r1_active_hit else []
        w2_cand_ids = [
            cid for cid in (col.r2_active_weapons if col.r2_active_weapons else col.robot2_components)
            if cid in r2.components and r2.components[cid].card_type == "weapon" and not r2.components[cid].is_destroyed
            and r2.components[cid].is_active and not r2.components[cid].is_resetting
            and not (r2.components[cid].is_reset and not r2.components[cid].is_active)
            and col.r2_active_hit
        ] if col.r2_active_hit else []

        if not w1_cand_ids and not w2_cand_ids:
            # Neither robot can actively attack (e.g. weapons are inactive due to reset) -> proceed with inertial contact
            return resolve_inert_contact(
                col, r1, r2, round_num, steps=steps, r1_choice=r1_choice, r2_choice=r2_choice,
                moving_robot_id=moving_robot_id, moving_rem_steps=moving_rem_steps, push_trajectories=push_trajectories,
            )

        # Trigger keyword handling:
        # Rule: "Trigger does not attack if the opposing robot's active weapon hits anywhere unless it is still in contact after that contact resolves. If they both have Trigger, they both will attack. Trigger weapons don't get feedback if they don't attack."
        all_w1_trigger = bool(w1_cand_ids) and all(r1.components[wid].is_trigger for wid in w1_cand_ids if wid in r1.components)
        all_w2_trigger = bool(w2_cand_ids) and all(r2.components[wid].is_trigger for wid in w2_cand_ids if wid in r2.components)
        both_sides_only_trigger = all_w1_trigger and all_w2_trigger

        r1_suppressed_trigger: List[str] = []
        r2_suppressed_trigger: List[str] = []

        if bool(w2_cand_ids) and not both_sides_only_trigger:
            for wid in w1_cand_ids:
                if wid in r1.components and r1.components[wid].is_trigger:
                    r1_suppressed_trigger.append(wid)
                    logs.append(CombatLogEntry(
                        round=round_num, phase="collision",
                        message=f"⚡ {r1.components[wid].name} has TRIGGER: does not attack because {r2.name}'s active weapon made contact!",
                    ))

        if bool(w1_cand_ids) and not both_sides_only_trigger:
            for wid in w2_cand_ids:
                if wid in r2.components and r2.components[wid].is_trigger:
                    r2_suppressed_trigger.append(wid)
                    logs.append(CombatLogEntry(
                        round=round_num, phase="collision",
                        message=f"⚡ {r2.components[wid].name} has TRIGGER: does not attack because {r1.name}'s active weapon made contact!",
                    ))

        w1_active_ids = [wid for wid in w1_cand_ids if wid not in r1_suppressed_trigger]
        w2_active_ids = [wid for wid in w2_cand_ids if wid not in r2_suppressed_trigger]

        # Rule: "If a robot has multiple weapons that make contact, determine which component each hits independently, the throw strength is the maximum throw transferred, and each receives the full feedback."
        r1_atk_results: List[Tuple[str, int, int]] = []
        for wid in w1_active_ids:
            w_comp = r1.components.get(wid)
            if not w_comp:
                continue
            targets = col.r1_weapon_targets.get(wid) if col.r1_weapon_targets else None
            if targets is None:
                if w_comp.is_overhead:
                    targets = col.robot2_components
                else:
                    targets = [col.robot2_components[0]] if col.robot2_components else []
            atk_str, throw_transferred = _resolve_single_weapon_attack(
                attacker=r1, defender=r2, weapon=w_comp, col=col,
                defender_ray_cids=targets, round_num=round_num,
                logs=logs, steps=steps
            )
            r1_atk_results.append((wid, atk_str, throw_transferred))

        r2_atk_results: List[Tuple[str, int, int]] = []
        for wid in w2_active_ids:
            w_comp = r2.components.get(wid)
            if not w_comp:
                continue
            targets = col.r2_weapon_targets.get(wid) if col.r2_weapon_targets else None
            if targets is None:
                if w_comp.is_overhead:
                    targets = col.robot1_components
                else:
                    targets = [col.robot1_components[0]] if col.robot1_components else []
            atk_str, throw_transferred = _resolve_single_weapon_attack(
                attacker=r2, defender=r1, weapon=w_comp, col=col,
                defender_ray_cids=targets, round_num=round_num,
                logs=logs, steps=steps
            )
            r2_atk_results.append((wid, atk_str, throw_transferred))

        throw_str_2 = max([throw for _, _, throw in r1_atk_results], default=0)
        throw_str_1 = max([throw for _, _, throw in r2_atk_results], default=0)

        # Recoil feedback: weapons receive feedback equal to half the combined attack strength in the contact
        # "and each receives the full feedback"
        total_contact_atk = sum(atk for _, atk, _ in r1_atk_results) + sum(atk for _, atk, _ in r2_atk_results)
        if total_contact_atk > 0:
            recoil_fb = total_contact_atk // 2
            if recoil_fb > 0:
                for wid, _, _ in r1_atk_results:
                    fb_logs = resolve_feedback_propagation(r1, wid, recoil_fb, phase="recoil_feedback", steps=steps)
                    for fl in fb_logs:
                        logs.append(CombatLogEntry(round=round_num, phase="collision", message=f"  [Recoil Feedback] {fl}"))
                for wid, _, _ in r2_atk_results:
                    fb_logs = resolve_feedback_propagation(r2, wid, recoil_fb, phase="recoil_feedback", steps=steps)
                    for fl in fb_logs:
                        logs.append(CombatLogEntry(round=round_num, phase="collision", message=f"  [Recoil Feedback] {fl}"))

        # Execute throws away from contact point
        _execute_throw(r1, throw_str_1, col.contact_point, round_num, logs, steps, hit_octant=col.robot1_octant)
        _execute_throw(r2, throw_str_2, col.contact_point, round_num, logs, steps, hit_octant=col.robot2_octant)

        # Check deferred Trigger weapons:
        # Rule: "Trigger should attack if the contact has not been removed by a throw."
        thr2_def = 0
        thr1_def = 0
        contact_removed_by_throw = (throw_str_1 > 0 or throw_str_2 > 0) and not check_robots_in_contact(r1, r2)

        if r1_suppressed_trigger and not (r1.is_knocked_out or r1.is_eliminated) and not (r2.is_knocked_out or r2.is_eliminated):
            if not contact_removed_by_throw:
                r1_trig_results: List[Tuple[str, int, int]] = []
                for wid in r1_suppressed_trigger:
                    w_comp = r1.components.get(wid)
                    if not w_comp or w_comp.is_destroyed:
                        continue
                    logs.append(CombatLogEntry(
                        round=round_num, phase="collision",
                        message=f"⚡ Contact was not removed by a throw! Trigger weapon {w_comp.name} attacks {r2.name}!",
                    ))
                    targets = col.r1_weapon_targets.get(wid) if col.r1_weapon_targets else None
                    if targets is None:
                        if w_comp.is_overhead:
                            targets = col.robot2_components
                        else:
                            targets = [col.robot2_components[0]] if col.robot2_components else []
                    atk_def, thr_def = _resolve_single_weapon_attack(
                        attacker=r1, defender=r2, weapon=w_comp, col=col,
                        defender_ray_cids=targets, round_num=round_num,
                        logs=logs, steps=steps
                    )
                    r1_trig_results.append((wid, atk_def, thr_def))
                total_trig_atk = sum(a for _, a, _ in r1_trig_results)
                thr2_def = max([t for _, _, t in r1_trig_results], default=0)
                if total_trig_atk > 0:
                    fb = total_trig_atk // 2
                    for wid, _, _ in r1_trig_results:
                        fb_logs = resolve_feedback_propagation(r1, wid, fb, phase="recoil_feedback", steps=steps)
                        for fl in fb_logs:
                            logs.append(CombatLogEntry(round=round_num, phase="collision", message=f"  [Recoil Feedback] {fl}"))
                if thr2_def > 0:
                    _execute_throw(r2, thr2_def, col.contact_point, round_num, logs, steps, hit_octant=col.robot2_octant)

        if r2_suppressed_trigger and not (r1.is_knocked_out or r1.is_eliminated) and not (r2.is_knocked_out or r2.is_eliminated):
            if not contact_removed_by_throw:
                r2_trig_results: List[Tuple[str, int, int]] = []
                for wid in r2_suppressed_trigger:
                    w_comp = r2.components.get(wid)
                    if not w_comp or w_comp.is_destroyed:
                        continue
                    logs.append(CombatLogEntry(
                        round=round_num, phase="collision",
                        message=f"⚡ Contact was not removed by a throw! Trigger weapon {w_comp.name} attacks {r1.name}!",
                    ))
                    targets = col.r2_weapon_targets.get(wid) if col.r2_weapon_targets else None
                    if targets is None:
                        if w_comp.is_overhead:
                            targets = col.robot1_components
                        else:
                            targets = [col.robot1_components[0]] if col.robot1_components else []
                    atk_def, thr_def = _resolve_single_weapon_attack(
                        attacker=r2, defender=r1, weapon=w_comp, col=col,
                        defender_ray_cids=targets, round_num=round_num,
                        logs=logs, steps=steps
                    )
                    r2_trig_results.append((wid, atk_def, thr_def))
                total_trig_atk = sum(a for _, a, _ in r2_trig_results)
                thr1_def = max([t for _, _, t in r2_trig_results], default=0)
                if total_trig_atk > 0:
                    fb = total_trig_atk // 2
                    for wid, _, _ in r2_trig_results:
                        fb_logs = resolve_feedback_propagation(r2, wid, fb, phase="recoil_feedback", steps=steps)
                        for fl in fb_logs:
                            logs.append(CombatLogEntry(round=round_num, phase="collision", message=f"  [Recoil Feedback] {fl}"))
                if thr1_def > 0:
                    _execute_throw(r1, thr1_def, col.contact_point, round_num, logs, steps, hit_octant=col.robot1_octant)

        # Rule: If there is not a throw on contact then the static robot is pushed back until it is not overlapping,
        # and the robots remain in their resulting adjacent positions where movement concludes.
        # Rule: "If the weapon template overlaps an opposing robot then there is active contact at that point,
        # and the rest of the movement for that action does not occur."
        had_throw_on_contact = (throw_str_1 > 0 or throw_str_2 > 0 or thr2_def > 0 or thr1_def > 0)
        if not (r1.is_knocked_out or r1.is_eliminated) and not (r2.is_knocked_out or r2.is_eliminated):
            if not had_throw_on_contact:
                logs.append(CombatLogEntry(
                    round=round_num, phase="collision",
                    message="⚡ Active clash concludes without throw — robots conclude adjacent in resulting positions.",
                ))
                m_bot = r2 if moving_robot_id == r2.id else r1
                s_bot = r1 if moving_robot_id == r2.id else r2
                ensure_robots_not_overlapping(m_bot, s_bot, round_num, logs)

    else:
        # Standard inert pushing contact
        inert_logs = resolve_inert_contact(
            col, r1, r2, round_num, steps=steps, r1_choice=r1_choice, r2_choice=r2_choice,
            moving_robot_id=moving_robot_id, moving_rem_steps=moving_rem_steps, push_trajectories=push_trajectories,
        )
        logs.extend(inert_logs)

    # Note: raised status persists until the end of the turn (cleared during round cleanup)
    # per rule: "If a robot ends up raised in a collision, it loses all remaining actions and stays raised until the end of the turn."

    # Refresh drive capabilities and power
    refresh_robot_drive_and_power(r1)
    refresh_robot_drive_and_power(r2)

    return logs
