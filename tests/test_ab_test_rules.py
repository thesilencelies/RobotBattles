"""Unit tests for scripts/ab_test_rules.py."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ab_test_rules import (
    apply_card_overrides_to_dir,
    build_ab_html,
    build_ab_markdown,
    compute_ab_comparison,
    extract_all_finalists,
    parse_inline_overrides,
    significance_stars,
    two_prop_z_test,
    wilson_ci_95,
)


class TestABTestRules(unittest.TestCase):
    def test_statistics_helpers(self):
        lo, hi = wilson_ci_95(50.0, 100)
        self.assertGreater(lo, 39.0)
        self.assertLess(hi, 61.0)
        self.assertEqual(wilson_ci_95(0.0, 0), (0.0, 0.0))

        z, p = two_prop_z_test(50.0, 200, 70.0, 200)
        self.assertGreater(z, 3.0)
        self.assertLess(p, 0.001)
        self.assertEqual(significance_stars(p), "***")
        self.assertEqual(significance_stars(0.5), "")

    def test_parse_inline_overrides_and_apply_to_csv(self):
        parsed = parse_inline_overrides([
            "Four-Bar Lifter:Text=Deals no damage. Increases throw strength by 4",
            "Titanium Wedge:Weight=7",
        ])
        self.assertEqual(parsed["Titanium Wedge"]["Weight"], "7")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            shutil.copytree(REPO_ROOT / "cardDefinitions", tmp_dir / "cardDefinitions")
            changes = apply_card_overrides_to_dir(tmp_dir, parsed)
            self.assertEqual(len(changes), 2)
            weapons_txt = (tmp_dir / "cardDefinitions" / "weapons.csv").read_text(encoding="utf-8")
            self.assertIn("Increases throw strength by 4", weapons_txt)
            comps_txt = (tmp_dir / "cardDefinitions" / "components.csv").read_text(encoding="utf-8")
            self.assertIn("Titanium Wedge,7,", comps_txt)

    def test_compare_saved_ga_json_and_generate_reports(self):
        ga_json = REPO_ROOT / "scripts" / "output" / "ga_evolved_results.json"
        self.assertTrue(ga_json.exists(), "Expected saved ga_evolved_results.json")
        data_a = json.loads(ga_json.read_text(encoding="utf-8"))
        # Create perturbed copy B (+10pp on Hammer Saw across all classes)
        data_b = json.loads(ga_json.read_text(encoding="utf-8"))
        for block in data_b["classes"].values():
            if "Hammer Saw" in block["best_per_weapon"]:
                block["best_per_weapon"]["Hammer Saw"]["best"]["win_pct"] += 15.0

        comp = compute_ab_comparison(
            data_a, data_b, "Baseline A", "Candidate B", "unit_test_exp", notes_b=["Buffed Hammer Saw"]
        )
        hs = next(r for r in comp["weapon_summary"] if r["weapon"] == "Hammer Saw")
        self.assertAlmostEqual(hs["delta_pp"], 15.0, places=1)
        self.assertEqual(hs["sig"], "***")

        md = build_ab_markdown(comp)
        self.assertIn("A/B Rules Test Report: `unit_test_exp`", md)
        self.assertIn("Hammer Saw", md)

        with tempfile.TemporaryDirectory() as tmp:
            html_path = Path(tmp) / "ab_report.html"
            build_ab_html(comp, html_path)
            content = html_path.read_text(encoding="utf-8")
            self.assertIn("A/B Rules Test: unit_test_exp", content)
            self.assertIn("Hammer Saw", content)

    def test_extract_all_finalists_deduplicates_and_covers_all_weapons(self):
        ga_json = REPO_ROOT / "scripts" / "output" / "ga_evolved_results.json"
        data = json.loads(ga_json.read_text(encoding="utf-8"))
        finalists = extract_all_finalists(data, "45")
        expected_weapons = set(data["classes"]["45"]["best_per_weapon"].keys())
        actual_weapons = {f["primary_weapon"] for f in finalists}
        self.assertGreaterEqual(len(finalists), len(expected_weapons))
        self.assertEqual(expected_weapons, actual_weapons & expected_weapons)
        # Ensure names are unique
        names = [f["name"] for f in finalists]
        self.assertEqual(len(names), len(set(names)))

    def test_live_cli_ab_smoke_with_worktree_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmd = [
                sys.executable,
                str(REPO_ROOT / "scripts" / "ab_test_rules.py"),
                "--name", "smoke_cli_ab",
                "--ref-a", "HEAD",
                "--override", "Hammer Saw:Durability=6",
                "--eval", "ga",
                "--classes", "45",
                "--generations", "2",
                "--pop-size", "16",
                "--bouts", "2",
                "--final-bouts", "2",
                "--cross-top-k", "2",
                "--cross-bouts", "2",
                "--all-finalists-bouts", "1",
                "--workers", "4",
                "--out-root", tmp,
            ]
            proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}")
            out_dir = Path(tmp) / "smoke_cli_ab"
            self.assertTrue((out_dir / "ab_comparison.json").exists())
            self.assertTrue((out_dir / "ab_summary.md").exists())
            self.assertTrue((out_dir / "ab_report.html").exists())
            comp = json.loads((out_dir / "ab_comparison.json").read_text(encoding="utf-8"))
            self.assertIn("45", comp["classes"])
            self.assertTrue(any("Hammer Saw.Durability" in n for n in comp["notes_b"]))
            cr = comp.get("cross_ruleset")
            self.assertIsNotNone(cr)
            self.assertIn("45", cr["per_class"])
            self.assertEqual(len(cr["per_class"]["45"]["under_ruleset_a"]["matrix"]), 2)
            self.assertEqual(len(cr["per_class"]["45"]["under_ruleset_b"]["matrix"]), 2)
            af = comp.get("all_finalists_cross")
            self.assertIsNotNone(af)
            self.assertEqual(af["roster_mode"], "all_finalists")
            self.assertIn("45", af["per_class"])
            self.assertGreaterEqual(len(af["per_class"]["45"]["roster_a"]), 10)
            self.assertGreaterEqual(len(af["per_class"]["45"]["roster_b"]), 10)
            self.assertTrue(af["per_weapon_summary"])
            md_txt = (out_dir / "ab_summary.md").read_text(encoding="utf-8")
            html_txt = (out_dir / "ab_report.html").read_text(encoding="utf-8")
            self.assertIn("Cross-Ruleset Head-to-Head", md_txt)
            self.assertIn("Cross-Ruleset Head-to-Head", html_txt)
            self.assertIn("All-Finalists vs All-Finalists Cross-Ruleset Tournament", md_txt)
            self.assertIn("All-Finalists vs All-Finalists Cross-Ruleset Tournament", html_txt)


if __name__ == "__main__":
    unittest.main()
