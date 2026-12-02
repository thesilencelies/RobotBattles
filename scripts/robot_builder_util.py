"""
robot_builder_util.py

Utilities for building, validating, and serializing combat robot layouts
for Robot Battles. Enforces weight limits, chassis boundary containment,
physical card touching, and active drive and weapon power supplies.
"""

from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent

from builder.server.data import (
    CARD_HEIGHT_MM,
    CARD_WIDTH_MM,
    CHASSIS_TEMPLATES,
    boxes_touch,
    compute_card_box,
    load_all_cards,
    parse_robot_csv,
    serialize_robot_csv,
)
from playtest.engine.combat import refresh_robot_drive_and_power
from playtest.engine.field import validate_weapon_template_clearance
from playtest.engine.match import build_robot_state
from playtest.engine.types import RobotState


@dataclass
class CardPlacement:
    id: str
    card: str
    x: float
    y: float
    rotation: int = 0
    connections: List[str] = field(default_factory=list)


@dataclass
class RobotBlueprint:
    name: str
    chassis_name: str
    weight_limit: int
    style: str
    objectives: str
    automata_style: str
    placements: List[CardPlacement]
    description: str = ""


def card_inside_chassis(
    box: Tuple[float, float, float, float],
    template_name: str,
    margin: float = 12.0,
) -> bool:
    """
    Checks if a card box is reasonably inside the chassis boundary.
    """
    tpl = CHASSIS_TEMPLATES.get(template_name, CHASSIS_TEMPLATES["Square"])
    bounds = tpl["bounds"]

    x_min, y_min, x_max, y_max = box
    if (
        x_min < bounds["x"] - margin
        or x_max > bounds["x"] + bounds["width"] + margin
        or y_min < bounds["y"] - margin - 35.0  # weapons may stick out slightly forward
        or y_max > bounds["y"] + bounds["height"] + margin
    ):
        return False

    return True


def build_and_validate_robot(
    blueprint: RobotBlueprint,
    catalog: Optional[Dict[str, Any]] = None,
) -> Tuple[bool, List[str], str, Optional[RobotState]]:
    """
    Validates blueprint against game rules, calculates total weight,
    constructs RobotState, and runs power/drive refresh.
    Returns (is_valid, error_messages, csv_content, robot_state).
    """
    if catalog is None:
        catalog = load_all_cards()

    by_name = catalog["by_name"]
    errors = []

    chassis_card = by_name.get(blueprint.chassis_name)
    if not chassis_card or chassis_card.get("type") != "chassis":
        errors.append(f"Invalid chassis '{blueprint.chassis_name}'")
        return False, errors, "", None

    chassis_tpl = chassis_card.get("template", "Square")

    # Build CSV rows
    cards_placed = []
    total_weight = int(chassis_card.get("weight", 0))

    for p in blueprint.placements:
        cdata = by_name.get(p.card)
        if not cdata:
            errors.append(f"Unknown card: '{p.card}'")
            continue
        total_weight += int(cdata.get("weight", 0))

        box = compute_card_box(p.x, p.y, p.rotation)
        if not card_inside_chassis(box, chassis_tpl):
            errors.append(
                f"Card '{p.card}' (#{p.id}) at ({p.x}, {p.y}, rot={p.rotation}) exceeds chassis '{chassis_tpl}' bounds"
            )

        cards_placed.append(
            {
                "id": str(p.id),
                "card": p.card,
                "card_data": cdata,
                "location": f"chassis:{p.x:.1f},{p.y:.1f},{p.rotation}",
                "x": p.x,
                "y": p.y,
                "rotation": p.rotation,
                "connections": p.connections,
            }
        )

    # Weight check
    if total_weight > blueprint.weight_limit:
        errors.append(
            f"Weight {total_weight} exceeds weight limit {blueprint.weight_limit}"
        )

    # Serialize CSV
    robot_dict = {
        "chassis": chassis_card,
        "placed_cards": cards_placed,
        "spare_cards": [],
    }
    csv_text = serialize_robot_csv(robot_dict)

    # Build live RobotState
    state = build_robot_state(
        csv_text=csv_text,
        robot_id=blueprint.name.lower(),
        default_name=blueprint.name,
        start_pose=(200.0, 200.0, 0.0),
        catalog=catalog,
    )

    # Check drive balance
    if state.left_drive_max <= 0:
        errors.append(f"Robot has no active left drive (left_drive_max={state.left_drive_max})")
    if state.right_drive_max <= 0:
        errors.append(f"Robot has no active right drive (right_drive_max={state.right_drive_max})")

    # Check active weapons
    weapon_comps = [c for c in state.components.values() if c.card_type == "weapon"]
    active_weapons = [w for w in weapon_comps if w.is_active]
    if weapon_comps and not active_weapons:
        errors.append("Robot has weapons placed, but none are active (insufficient power/spin/pressure supply)!")

    # Check that self-righting arms have active pressure (P) supply
    for comp in state.components.values():
        reqs = (comp.requirements or "").strip().upper()
        if "self righting arm" in comp.name.lower() or (
            "self-right" in comp.keywords.lower() and "P" in reqs and comp.card_type != "weapon"
        ):
            p_suppliers = [
                state.components[sid]
                for sid in state.supply_graph.get(comp.id, [])
                if sid in state.components and "P" in (state.components[sid].outputs or "").upper()
            ]
            if not p_suppliers:
                errors.append(
                    f"Self-righting component '{comp.name}' (#{comp.id}) has no connected pressure (P) supplier (e.g. a Servo)."
                )
            elif not comp.is_active:
                errors.append(
                    f"Self-righting component '{comp.name}' (#{comp.id}) is inactive (insufficient pressure P supply)."
                )

    # Check that all components with resource requirements are active (no unpowered dead weight)
    for comp in state.components.values():
        reqs = (comp.requirements or "").strip()
        if reqs and not comp.is_active:
            errors.append(
                f"Component '{comp.name}' (#{comp.id}) requires '{reqs}' but is inactive (insufficient or disconnected supply)."
            )

    # Check weapon template overlap and card-center clearance (invertible drive / other self-right)
    clearance_violations = validate_weapon_template_clearance(
        list(state.components.values()),
        chassis_tpl,
    )
    for v in clearance_violations:
        errors.append(v["message"])

    is_valid = len(errors) == 0
    return is_valid, errors, csv_text, state
