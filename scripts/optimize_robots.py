"""
optimize_robots.py

Genetic Algorithm and Evolutionary Optimization for Combat Robots.
Iterates on robot card layouts and automata action tables across generations,
evaluating fitness against peer robots and baseline automata.
"""

from __future__ import annotations

import copy
import json
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from builder.server.data import load_all_cards
from scripts.generate_all_blueprints import get_blueprints
from scripts.robot_builder_util import CardPlacement, RobotBlueprint, build_and_validate_robot
from scripts.robot_evolution import BASELINE_AUTOMATA, run_tournament

def mutate_blueprint(bp: RobotBlueprint, catalog: Dict[str, Any]) -> Optional[RobotBlueprint]:
    """Applies a mutation to a robot blueprint (armor substitution or automata behavior tuning)."""
    cand = copy.deepcopy(bp)
    mutation_type = random.choice(["automata_archetype", "armor_swap"])

    if mutation_type == "automata_archetype":
        current_arch = cand.automata_style
        options = {
            "Fast": ["Fast Flanker", "Fast Rammer", "Flank"],
            "All Offense": ["Spin Strike", "Kinetic Dominator", "Spin Up"],
            "Heavy Defence": ["Iron Wall", "Defensive Counter", "Balanced"],
            "Mixed": ["Adaptive Balanced", "Wide Sweep", "Balanced", "Fast Flanker"],
            "Control/Grappler": ["Flipper Pin", "Grapple & Grind", "Full Rush"],
        }.get(cand.style, ["Balanced", "Full Rush"])
        options = [o for o in options if o != current_arch]
        if options:
            cand.automata_style = random.choice(options)
            return cand

    elif mutation_type == "armor_swap":
        # Look for TPU Plates to upgrade or rearrange
        by_name = catalog["by_name"]
        for p in cand.placements:
            if p.card == "TPU Plate" and random.random() < 0.5:
                # Try swapping with Aluminum Plate if budget permits
                # Aluminum Plate wt=2 vs TPU Plate wt=1
                p.card = "Aluminum Plate"
                # Check validity
                ok, errs, _, state = build_and_validate_robot(cand, catalog)
                if ok:
                    return cand
                else:
                    p.card = "TPU Plate"
    return None

def run_evolution(generations: int = 3, bouts_per_eval: int = 2):
    catalog = load_all_cards()
    current_bps = get_blueprints()

    print(f"Starting Evolutionary Algorithm: {len(current_bps)} robots, {generations} generations...")

    # We evaluate and refine robots with sub-50% win rates
    for gen in range(1, generations + 1):
        print(f"\n--- Generation {gen}/{generations} ---")

        # Mutate promising candidates
        mutated_count = 0
        for i, bp in enumerate(current_bps):
            # Target bots with fast or mixed styles on wide chassis
            if bp.style in ("Fast", "Mixed") and bp.automata_style in ("Fast Rammer", "Wide Sweep"):
                mutated = mutate_blueprint(bp, catalog)
                if mutated:
                    ok, _, _, _ = build_and_validate_robot(mutated, catalog)
                    if ok:
                        current_bps[i] = mutated
                        mutated_count += 1
                        print(f"  Mutated {bp.name}: automata_style -> {mutated.automata_style}")

        print(f"Generation {gen} completed {mutated_count} mutations.")

    return current_bps

if __name__ == "__main__":
    bps = run_evolution(generations=2)
    print("Evolution complete.")
