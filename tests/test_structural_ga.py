"""Unit tests for scripts/structural_ga.py."""

from __future__ import annotations

import random
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.robot_builder_util import CardPlacement
from scripts.structural_ga import (
    CardPools,
    Genome,
    analyze_genome_features,
    apply_random_mutation,
    build_ga_html_report,
    crossover_genomes,
    mutate_add_or_remove_second_weapon,
    mutate_armor_and_counters,
    mutate_automata_style,
    mutate_battery_redundancy,
    mutate_chassis,
    mutate_drive_train,
    mutate_ground_game,
    mutate_reposition_card,
    mutate_self_righting,
    mutate_weapon_position,
    mutate_weapon_power_redundancy,
    mutate_weapon_swap,
    run_ga_for_weight_class,
    seed_genomes_for_class,
    validate_genome,
)


class TestStructuralGA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pools = CardPools.from_catalog()
        cls.seeds_50, _ = seed_genomes_for_class(50, cls.pools, random.Random(7), pop_size=15)

    def test_card_pools_dynamic_classification(self):
        self.assertEqual(len(self.pools.chassis), 3)
        self.assertEqual(len(self.pools.weapons), 14)
        self.assertIn("Titanium Wedge", self.pools.wedges)
        self.assertIn("Forks", self.pools.forks)
        self.assertIn("Titanium Horns", self.pools.forks)
        self.assertIn("Power Switch Protector", self.pools.power_relays)
        self.assertIn("Belt", self.pools.spin_relays)
        self.assertIn("Timing Pulley", self.pools.spin_relays)
        self.assertIn("22mm Beetle Gearmotor", self.pools.motors)
        self.assertIn("Self righting arm", self.pools.self_righters)

    def test_anti_stacking_rejects_stacked_cards(self):
        g = self.seeds_50[0].clone("StackedBot")
        # Duplicate card at exact same coordinates as an existing card
        first = g.placements[0]
        g.placements.append(CardPlacement("99", "TPU Plate", first.x, first.y, first.rotation))
        ok, errs = validate_genome(g, self.pools)
        self.assertFalse(ok)
        self.assertTrue(any("stack" in e.lower() for e in errs), f"Expected stack error, got {errs}")

    def test_structural_mutations_produce_valid_diverse_offspring(self):
        rng = random.Random(123)
        operators = [
            ("ground_game", mutate_ground_game),
            ("weapon_redundancy", mutate_weapon_power_redundancy),
            ("armor_counters", mutate_armor_and_counters),
            ("weapon_position", mutate_weapon_position),
            ("drive_train", mutate_drive_train),
            ("battery_redundancy", mutate_battery_redundancy),
            ("reposition", mutate_reposition_card),
            ("self_righting", mutate_self_righting),
            ("automata_style", mutate_automata_style),
            ("weapon_swap", mutate_weapon_swap),
            ("second_weapon", mutate_add_or_remove_second_weapon),
            ("chassis", mutate_chassis),
        ]
        # Verify each operator succeeds in producing at least 1 strictly valid child across trials
        for name, op in operators:
            valid_found = 0
            for _ in range(40):
                parent = rng.choice(self.seeds_50).clone()
                changed, tag = op(parent, self.pools, rng)
                if not changed:
                    continue
                ok, _ = validate_genome(parent, self.pools)
                if ok:
                    valid_found += 1
                    break
            self.assertGreater(valid_found, 0, f"Mutation operator '{name}' failed to produce a valid child in 40 trials")

    def test_crossover_and_random_mutation_produce_valid_children(self):
        rng = random.Random(42)
        cross_ok = 0
        for _ in range(25):
            pa, pb = rng.sample(self.seeds_50, 2)
            child = crossover_genomes(pa, pb, self.pools, rng)
            if child is not None:
                ok, errs = validate_genome(child, self.pools)
                self.assertTrue(ok, f"Crossover returned invalid genome: {errs}")
                cross_ok += 1
                break
        self.assertGreater(cross_ok, 0)

        mut = apply_random_mutation(self.seeds_50[0], self.pools, rng, pin_weapon=self.seeds_50[0].primary_weapon)
        self.assertIsNotNone(mut)
        self.assertEqual(mut.primary_weapon, self.seeds_50[0].primary_weapon)
        feats = analyze_genome_features(mut, self.pools)
        self.assertGreaterEqual(feats["weapon_count"], 1)

    def test_micro_ga_end_to_end_and_html_report(self):
        res = run_ga_for_weight_class(
            weight_class=45,
            pools=self.pools,
            generations=2,
            pop_size=16,
            bouts_per_opp=2,
            final_bouts=2,
            max_rounds=10,
            seed=99,
            workers=4,
        )
        self.assertEqual(len(res["gen_history"]), 2)
        self.assertGreater(len(res["seeds"]), 0)
        self.assertGreater(len(res["best_per_weapon"]), 0)

        with tempfile.TemporaryDirectory() as tmp:
            html_path = Path(tmp) / "ga_report.html"
            build_ga_html_report(
                {
                    "config": {
                        "classes": [45],
                        "generations": 2,
                        "pop_size": 16,
                        "bouts_per_opp": 2,
                        "final_bouts": 2,
                    },
                    "classes": {"45": res},
                },
                html_path,
            )
            content = html_path.read_text(encoding="utf-8")
            self.assertIn("Structural Genetic Algorithm", content)
            self.assertIn("Weight Class 45 kg", content)


if __name__ == "__main__":
    unittest.main()
