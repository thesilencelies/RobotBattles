"""
optimize_robots.py

Evolutionary Optimization for Combat Robots, separated by weight class:
  - Weight 45 robots evolve strictly against Weight 45 peers + 7 human-defined baseline automata.
  - Weight 50 robots evolve strictly against Weight 50 peers + 7 human-defined baseline automata.

Every mutated candidate is validated with build_and_validate_robot (enforcing weight limits,
chassis boundaries, active weapons, active drive, pressure supply for self-righting arms,
and zero unpowered required components).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import copy
import os
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from builder.server.data import load_all_cards, read_saved_robot
from scripts.generate_all_blueprints import get_blueprints
from scripts.robot_builder_util import RobotBlueprint, build_and_validate_robot
from scripts.robot_evolution import BASELINE_AUTOMATA, _simulate_pair_worker


STYLE_ARCHETYPE_POOL: Dict[str, List[str]] = {
    "Fast": ["Fast Flanker", "Fast Rammer", "Flank", "Adaptive Balanced"],
    "All Offense": ["Spin Strike", "Kinetic Dominator", "Spin Up", "Adaptive Balanced"],
    "Heavy Defence": ["Iron Wall", "Defensive Counter", "Balanced", "Adaptive Balanced"],
    "Mixed": ["Adaptive Balanced", "Wide Sweep", "Balanced", "Fast Flanker", "Defensive Counter"],
    "Control/Grappler": ["Flipper Pin", "Grapple & Grind", "Full Rush", "Flank"],
}


def evaluate_candidate_against_pool(
    cand_name: str,
    cand_csv: str,
    cand_arch: str,
    opponents: Dict[str, Tuple[str, Optional[str]]],
    bouts_per_opponent: int = 4,
    max_rounds: int = 20,
    seed: int = 100,
    workers: int = 8,
) -> float:
    """Returns win rate (%) of candidate against all opponents in its weight-class + baseline pool."""
    tasks = []
    for idx, (opp_name, (opp_csv, opp_arch)) in enumerate(opponents.items()):
        if opp_name == cand_name:
            continue
        tasks.append((
            cand_csv,
            cand_name,
            opp_csv,
            opp_name,
            bouts_per_opponent,
            max_rounds,
            seed + idx * 9973,
            cand_arch,
            opp_arch,
        ))

    wins = 0
    draws = 0
    total = 0
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
        for pair_res in ex.map(_simulate_pair_worker, tasks):
            for res in pair_res:
                total += 1
                if res.winner == cand_name:
                    wins += 1
                elif res.winner is None:
                    draws += 1
    return ((wins + 0.5 * draws) / total * 100.0) if total > 0 else 0.0


def optimize_weight_class(
    blueprints: List[RobotBlueprint],
    weight_class: int,
    catalog: Dict[str, Any],
    bouts_per_eval: int = 4,
    seed: int = 42,
    workers: Optional[int] = None,
) -> List[Tuple[str, str, str, float, float]]:
    """
    Tests alternative automata archetypes for every robot in `weight_class`
    against its same-weight peers + the 7 human-defined baselines.
    Returns list of (name, old_arch, best_arch, old_score, best_score).
    """
    if workers is None:
        workers = max(1, min(os.cpu_count() or 4, 12))

    class_bps = [bp for bp in blueprints if bp.weight_limit == weight_class]
    pool_csvs: Dict[str, Tuple[str, Optional[str]]] = {}

    for bp in class_bps:
        ok, errs, csv_txt, _ = build_and_validate_robot(bp, catalog)
        if not ok:
            raise RuntimeError(f"Invalid blueprint {bp.name}: {errs}")
        pool_csvs[bp.name] = (csv_txt, bp.automata_style)

    for bname in BASELINE_AUTOMATA:
        csv_txt = read_saved_robot(bname)
        if csv_txt:
            pool_csvs[bname] = (csv_txt, None)

    print(f"\n=== Optimizing Weight Class {weight_class} ({len(class_bps)} bots vs {len(pool_csvs) - 1} opponents, {bouts_per_eval} bouts/opp) ===")
    changes = []

    for bp in class_bps:
        cand_csv = pool_csvs[bp.name][0]
        base_arch = bp.automata_style
        base_score = evaluate_candidate_against_pool(
            bp.name, cand_csv, base_arch, pool_csvs, bouts_per_opponent=bouts_per_eval, seed=seed, workers=workers
        )
        best_arch = base_arch
        best_score = base_score

        for alt_arch in STYLE_ARCHETYPE_POOL.get(bp.style, []):
            if alt_arch == base_arch:
                continue
            alt_score = evaluate_candidate_against_pool(
                bp.name, cand_csv, alt_arch, pool_csvs, bouts_per_opponent=bouts_per_eval, seed=seed, workers=workers
            )
            if alt_score > best_score + 2.0:  # require >2% improvement to switch
                best_score = alt_score
                best_arch = alt_arch

        status = f"IMPROVED {base_arch} ({base_score:.1f}%) -> {best_arch} ({best_score:.1f}%)" if best_arch != base_arch else f"KEPT {base_arch} ({base_score:.1f}%)"
        print(f"  {bp.name:16} [{bp.style:16}]: {status}")
        changes.append((bp.name, base_arch, best_arch, base_score, best_score))
        bp.automata_style = best_arch
        pool_csvs[bp.name] = (cand_csv, best_arch)

    return changes


def main():
    parser = argparse.ArgumentParser(description="Weight-Class Evolutionary Automata Optimizer (45, 50, 55, 60kg)")
    parser.add_argument("--bouts", type=int, default=4, help="Bouts per opponent during evaluation (default: 4)")
    parser.add_argument("--workers", type=int, default=None, help="Parallel worker processes")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed")
    parser.add_argument("--classes", type=int, nargs="+", default=[45, 50, 55, 60], help="Weight classes to optimize")
    args = parser.parse_args()

    t0 = time.time()
    catalog = load_all_cards()
    bps = get_blueprints()

    for idx, wc in enumerate(args.classes):
        optimize_weight_class(bps, wc, catalog, bouts_per_eval=args.bouts, seed=args.seed + idx * 1000, workers=args.workers)

    print(f"\nOptimization finished in {time.time() - t0:.1f}s.")


if __name__ == "__main__":
    main()
