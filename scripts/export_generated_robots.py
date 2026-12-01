"""
export_generated_robots.py

Exports the 20 validated combat robots into automata/<RobotName>.csv
and outputs automata/generated_automata.json with full metadata,
tactical objectives, and action tables.
"""

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from builder.server.data import load_all_cards
from playtest.engine.automata import ARCHETYPE_TABLES
from scripts.generate_all_blueprints import get_blueprints
from scripts.robot_builder_util import build_and_validate_robot
from scripts.automata_definitions import GENERATED_ARCHETYPE_TABLES

def export_all():
    catalog = load_all_cards()
    blueprints = get_blueprints()
    automata_dir = REPO_ROOT / "automata"
    automata_dir.mkdir(parents=True, exist_ok=True)

    robot_meta_list = []

    for bp in blueprints:
        valid, errs, csv_text, state = build_and_validate_robot(bp, catalog)
        if not valid:
            raise RuntimeError(f"Validation failed for {bp.name}: {errs}")

        # 1. Write CSV
        target_csv = automata_dir / f"{bp.name}.csv"
        with open(target_csv, "w", encoding="utf-8") as f:
            f.write(csv_text)

        # 2. Extract parts
        parts = []
        for cid, comp in sorted(state.components.items(), key=lambda x: int(x[0]) if x[0].isdigit() else x[0]):
            parts.append({
                "id": cid,
                "name": comp.name,
                "card_type": comp.card_type,
                "durability": comp.max_durability,
                "absorption": comp.absorption,
                "requirements": comp.requirements,
                "outputs": comp.outputs,
                "keywords": comp.keywords,
                "x": comp.x,
                "y": comp.y,
                "rotation": comp.rotation,
                "box": list(comp.box),
            })

        table_def = GENERATED_ARCHETYPE_TABLES.get(bp.automata_style) or ARCHETYPE_TABLES.get(bp.automata_style, {})

        chassis_card = catalog["by_name"].get(bp.chassis_name, {})
        robot_meta_list.append({
            "name": bp.name,
            "chassis": bp.chassis_name,
            "chassis_template": chassis_card.get("template", "Square"),
            "weight_limit": bp.weight_limit,
            "actual_weight": state.total_weight,
            "style": bp.style,
            "objectives": bp.objectives,
            "automata_style": bp.automata_style,
            "action_table": table_def,
            "left_drive_max": state.left_drive_max,
            "right_drive_max": state.right_drive_max,
            "active_weapons": [c.name for c in state.components.values() if c.card_type == "weapon" and c.is_active],
            "parts": parts,
            "csv_path": str(target_csv.relative_to(REPO_ROOT)),
        })

        print(f"Exported: {target_csv.name:<22} Wt={state.total_weight}/{bp.weight_limit} Drive={state.left_drive_max}L/{state.right_drive_max}R")

    # 3. Write metadata JSON
    json_path = automata_dir / "generated_automata.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(robot_meta_list, f, indent=2)
    print(f"Saved registry metadata to {json_path}")

if __name__ == "__main__":
    export_all()
