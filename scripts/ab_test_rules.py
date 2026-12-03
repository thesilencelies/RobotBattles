"""
ab_test_rules.py

Repeatable A/B Testing Harness for Combat Robotics Game Rules & Card Balance.

Compares a Baseline (Variant A) against a Candidate Ruleset / Card Balance (Variant B)
using matched RNG seeds, isolated temporary git worktrees (so the main workspace stays
clean), automatic seed weight/power adaptation when card costs change, statistical
significance testing (Wilson 95% CI + two-proportion z-test), and side-by-side
HTML / Markdown / JSON reports.

Three supported workflows:
  1. Git ref comparison (branches, commits, or uncommitted WORKTREE):
       python3 scripts/ab_test_rules.py \\
         --name wedge_throw_rework \\
         --ref-a f2221c2 --ref-b WORKTREE \\
         --eval ga --classes 45 50 55 60 --generations 8 --pop-size 24

  2. Declarative experiment spec JSON (no branch or manual CSV edits required!):
       python3 scripts/ab_test_rules.py \\
         --name nerf_four_bar_test \\
         --spec scripts/ab_experiments/example_experiment.json \\
         --eval ga --classes 45 60 --generations 5 --pop-size 20

  3. Zero-compute diff report from two previously saved GA or tournament JSONs:
       python3 scripts/ab_test_rules.py \\
         --name compare_prev_runs \\
         --compare-a /tmp/run_a.json --compare-b scripts/output/ga_evolved_results.json
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


# ---------------------------------------------------------------------------
# Statistical Helpers (Wilson 95% CI & Two-Proportion Z-Test)
# ---------------------------------------------------------------------------


def wilson_ci_95(wins: float, n: int) -> Tuple[float, float]:
    """Returns (low_pct, high_pct) 95% Wilson score interval for win proportion."""
    if n <= 0:
        return (0.0, 0.0)
    z = 1.959963984540054
    p = max(0.0, min(1.0, wins / n))
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return (max(0.0, (center - half) * 100.0), min(100.0, (center + half) * 100.0))


def two_prop_z_test(p1_pct: float, n1: int, p2_pct: float, n2: int) -> Tuple[float, float]:
    """
    Two-sided two-proportion z-test comparing win rates p1_pct (n1 bouts) vs p2_pct (n2 bouts).
    Returns (z_stat, p_value).
    """
    if n1 <= 0 or n2 <= 0:
        return (0.0, 1.0)
    p1 = max(0.0, min(1.0, p1_pct / 100.0))
    p2 = max(0.0, min(1.0, p2_pct / 100.0))
    pooled = (p1 * n1 + p2 * n2) / (n1 + n2)
    se = math.sqrt(max(1e-12, pooled * (1.0 - pooled) * (1.0 / n1 + 1.0 / n2)))
    z = (p2 - p1) / se
    p_val = math.erfc(abs(z) / math.sqrt(2.0))
    return (z, p_val)


def significance_stars(p_val: float) -> str:
    if p_val < 0.001:
        return "***"
    if p_val < 0.01:
        return "**"
    if p_val < 0.05:
        return "*"
    return ""


# ---------------------------------------------------------------------------
# Card CSV Override & Isolated Worktree Management
# ---------------------------------------------------------------------------


def apply_card_overrides_to_dir(
    work_dir: Path,
    card_overrides: Dict[str, Dict[str, Any]],
) -> List[str]:
    """
    Applies declarative card field overrides (e.g. Weight, Durability, Absorption,
    Outputs, Requirements, Keywords, Text) to cardDefinitions/*.csv inside `work_dir`.
    Returns human-readable list of applied changes.
    """
    if not card_overrides:
        return []

    changes: List[str] = []
    csv_files = [
        work_dir / "cardDefinitions" / "weapons.csv",
        work_dir / "cardDefinitions" / "components.csv",
        work_dir / "cardDefinitions" / "chassis.csv",
    ]
    remaining = set(card_overrides.keys())

    for csv_path in csv_files:
        if not csv_path.exists():
            continue
        with open(csv_path, "r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            fieldnames = list(reader.fieldnames or [])
            rows = list(reader)

        # Case-insensitive header lookup
        col_map = {c.strip().lower(): c for c in fieldnames}
        modified = False

        for row in rows:
            name = (row.get("Name") or "").strip()
            if name in card_overrides:
                remaining.discard(name)
                for field_k, new_val in card_overrides[name].items():
                    col = col_map.get(field_k.strip().lower())
                    if col is None:
                        raise ValueError(
                            f"Unknown CSV column '{field_k}' for card '{name}' in {csv_path.name}. "
                            f"Valid columns: {fieldnames}"
                        )
                    old_val = row.get(col, "")
                    row[col] = str(new_val)
                    changes.append(f"{name}.{col}: {old_val!r} -> {str(new_val)!r}")
                    modified = True

        if modified:
            with open(csv_path, "w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(rows)

    if remaining:
        raise ValueError(f"Card override targets not found in cardDefinitions/*.csv: {sorted(remaining)}")
    return changes


def auto_repair_seeds_in_worktree(work_dir: Path) -> List[str]:
    """
    Checks all 58 generated blueprints in `work_dir`; if card weight/requirement changes
    made any seed overweight, automatically trims non-essential armor/wedges in-place
    inside the temporary worktree (updating generate_all_blueprints.py + automata/*.csv)
    so Variant B runs cleanly without crashing on overweight seeds.
    """
    repair_script = r"""
import json, random, sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from builder.server.data import load_all_cards
from scripts.generate_all_blueprints import get_blueprints
from scripts.robot_builder_util import CardPlacement, build_and_validate_robot
from scripts.structural_ga import CardPools, Genome, trim_to_weight, validate_genome

catalog = load_all_cards()
pools = CardPools.from_catalog(catalog)
rng = random.Random(12345)
repaired = []

for bp in get_blueprints():
    ok, errs, csv_txt, _ = build_and_validate_robot(bp, catalog)
    if ok:
        continue
    g = Genome(
        name=bp.name,
        chassis_name=bp.chassis_name,
        weight_limit=bp.weight_limit,
        placements=[CardPlacement(p.id, p.card, p.x, p.y, p.rotation, list(p.connections)) for p in bp.placements],
        automata_style=bp.automata_style,
    )
    if trim_to_weight(g, pools, rng):
        ok2, _ = validate_genome(g, pools, max_overlap_ratio=0.55)
        if ok2:
            out_csv = Path("automata") / f"{bp.name}.csv"
            out_csv.write_text(g.csv_text, encoding="utf-8")
            repaired.append(f"{bp.name} (trimmed to {g.total_weight}/{g.weight_limit}kg)")

print(json.dumps(repaired))
"""
    proc = subprocess.run(
        [sys.executable, "-c", repair_script],
        cwd=str(work_dir),
        capture_output=True,
        text=True,
        check=True,
    )
    lines = [ln for ln in proc.stdout.strip().splitlines() if ln.strip()]
    return json.loads(lines[-1]) if lines else []


def create_isolated_checkout(ref: str, base_tmp: Path, label: str) -> Tuple[Path, bool]:
    """
    Prepares an isolated directory for `ref`:
      - If `ref == "WORKTREE"`, copies the current working tree (excluding .git/large outputs)
        so overrides/repairs never dirty the user's real workspace.
      - Otherwise creates a detached `git worktree` at `ref`.
    Returns (path, is_git_worktree).
    """
    target = base_tmp / f"variant_{label}"
    if ref.upper() == "WORKTREE":
        def _ignore(directory: str, names: List[str]) -> Set[str]:
            rel = Path(directory).resolve()
            ignored: Set[str] = set()
            for n in names:
                if n in (".git", "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv"):
                    ignored.add(n)
                elif rel == REPO_ROOT / "scripts" / "output" and n not in ("",):
                    ignored.add(n)
            return ignored

        shutil.copytree(REPO_ROOT, target, ignore=_ignore, symlinks=True)
        return target, False

    subprocess.run(
        ["git", "worktree", "add", "--detach", str(target), ref],
        cwd=str(REPO_ROOT),
        check=True,
        capture_output=True,
        text=True,
    )
    return target, True


def cleanup_isolated_checkout(path: Path, is_git_worktree: bool) -> None:
    if is_git_worktree:
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(path)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
    elif path.exists():
        shutil.rmtree(path, ignore_errors=True)


# ---------------------------------------------------------------------------
# Running Variant Evaluation (GA or Tournament)
# ---------------------------------------------------------------------------


def run_variant_evaluation(
    work_dir: Path,
    eval_mode: str,
    classes: Sequence[int],
    generations: int,
    pop_size: int,
    bouts: int,
    final_bouts: int,
    seed: int,
    workers: int,
    out_dir: Path,
    label: str,
    card_overrides: Optional[Dict[str, Dict[str, Any]]] = None,
    patch_file: Optional[Path] = None,
) -> Tuple[Dict[str, Any], List[str]]:
    """
    Applies optional overrides/patches inside `work_dir`, runs either `structural_ga.py`
    or `robot_evolution.py`, and returns (loaded_results_json, applied_notes).
    """
    notes: List[str] = []
    if patch_file is not None:
        subprocess.run(
            ["git", "apply", str(patch_file.resolve())],
            cwd=str(work_dir),
            check=True,
            capture_output=True,
            text=True,
        )
        notes.append(f"Applied patch: {patch_file}")

    if card_overrides:
        override_notes = apply_card_overrides_to_dir(work_dir, card_overrides)
        notes.extend(override_notes)
        repaired = auto_repair_seeds_in_worktree(work_dir)
        if repaired:
            notes.append(f"Auto-trimmed {len(repaired)} overweight seeds in temp worktree")

    variant_out = out_dir / f"variant_{label}"
    variant_out.mkdir(parents=True, exist_ok=True)

    # Ensure structural_ga.py exists in older commits if ref-a predates it
    ga_script = work_dir / "scripts" / "structural_ga.py"
    if eval_mode == "ga" and not ga_script.exists():
        shutil.copy2(REPO_ROOT / "scripts" / "structural_ga.py", ga_script)
        notes.append("Copied structural_ga.py into older git ref worktree")

    t0 = time.time()
    if eval_mode == "ga":
        cmd = [
            sys.executable, "-u", str(ga_script),
            "--classes", *[str(c) for c in classes],
            "--generations", str(generations),
            "--pop-size", str(pop_size),
            "--bouts", str(bouts),
            "--final-bouts", str(final_bouts),
            "--seed", str(seed),
            "--workers", str(workers),
            "--out-dir", str(variant_out),
        ]
        result_file = variant_out / "ga_evolved_results.json"
    else:
        evo_script = work_dir / "scripts" / "robot_evolution.py"
        cmd = [
            sys.executable, "-u", str(evo_script),
            "--bouts", str(final_bouts),
            "--seed", str(seed),
            "--workers", str(workers),
        ]
        result_file = work_dir / "scripts" / "output" / "tournament_results.json"

    print(f"\n[A/B Variant {label}] Running ({eval_mode}): {' '.join(cmd)}")
    subprocess.run(cmd, cwd=str(work_dir), check=True)
    elapsed = round(time.time() - t0, 1)
    notes.append(f"Completed {eval_mode} in {elapsed}s")

    data = json.loads(result_file.read_text(encoding="utf-8"))
    if eval_mode == "tournament":
        # Copy tournament json into variant_out for persistence
        (variant_out / "tournament_results.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data, notes


# ---------------------------------------------------------------------------
# Unified Normalization & Side-by-Side Statistical Comparison
# ---------------------------------------------------------------------------


def _detect_format(data: Dict[str, Any]) -> str:
    if "classes" in data and isinstance(data["classes"], dict):
        return "ga"
    if any(k.startswith("weight_") for k in data.keys()):
        return "tournament"
    raise ValueError(f"Unrecognized results JSON format (keys={list(data.keys())})")


def _normalize_ga_results(data: Dict[str, Any]) -> Dict[str, Any]:
    """Normalizes structural_ga.py output into a canonical per-class comparison structure."""
    final_bouts = int(data.get("config", {}).get("final_bouts", 8))
    classes_out: Dict[str, Any] = {}

    for wc, block in data["classes"].items():
        # Estimate benchmark bouts per finalist: final_bouts * (len(seeds) + 7 baselines - 1)
        n_opps = max(1, len(block.get("seeds", [])) + 6)
        est_bouts = final_bouts * n_opps

        weapons: Dict[str, Dict[str, Any]] = {}
        for w, entry in block.get("best_per_weapon", {}).items():
            best = entry["best"]
            weapons[w] = {
                "win_pct": float(best["win_pct"]),
                "bouts": est_bouts,
                "bot_name": best["name"],
                "is_seed": bool(best.get("is_seed", False)),
                "dest_dealt": float(best.get("avg_dest_dealt", 0.0)),
                "dest_taken": float(best.get("avg_dest_taken", 0.0)),
                "chassis": best.get("features", {}).get("chassis_template", "?"),
                "csv_text": best.get("csv_text", ""),
                "mutations": best.get("mutations", []),
            }

        top_ev = block.get("evolved", [])[:10]
        n_top = max(1, len(top_ev))
        features = {
            "forks_pct": sum(1 for g in top_ev if g["features"]["has_forks"]) / n_top * 100.0,
            "top_plate_pct": sum(1 for g in top_ev if g["features"]["has_top_plate"]) / n_top * 100.0,
            "uhmw_pct": sum(1 for g in top_ev if g["features"]["has_uhmw"]) / n_top * 100.0,
            "srimech_pct": sum(1 for g in top_ev if g["features"]["has_srimech"]) / n_top * 100.0,
            "redundant_wpn_pct": sum(1 for g in top_ev if g["features"]["has_redundant_weapon_supply"]) / n_top * 100.0,
            "relays_pct": sum(1 for g in top_ev if g["features"]["has_relays"]) / n_top * 100.0,
            "single_wedge_pct": sum(1 for g in top_ev if g["features"]["wedge_count"] == 1) / n_top * 100.0,
            "dual_wedge_pct": sum(1 for g in top_ev if g["features"]["wedge_count"] >= 2) / n_top * 100.0,
            "dual_weapon_pct": sum(1 for g in top_ev if g["features"]["weapon_count"] >= 2) / n_top * 100.0,
            "avg_drive": sum(int(g["drive"].split("L")[0]) for g in top_ev) / n_top if top_ev else 0.0,
            "chassis_counts": dict(Counter(g["features"]["chassis_template"] for g in top_ev)),
        }

        champ = top_ev[0] if top_ev else (block.get("seeds", [None])[0])
        classes_out[str(wc)] = {
            "weapons": weapons,
            "features": features,
            "champion": champ,
            "top_seed": block.get("seeds", [None])[0],
        }

    return {"format": "ga", "classes": classes_out}


def _normalize_tournament_results(data: Dict[str, Any]) -> Dict[str, Any]:
    """Normalizes robot_evolution.py tournament_results.json into the same canonical structure."""
    from builder.server.data import load_all_cards, parse_robot_csv, read_saved_robot

    by = load_all_cards()["by_name"]
    classes_out: Dict[str, Any] = {}

    for wc in ("45", "50", "55", "60"):
        key = f"weight_{wc}"
        if key not in data:
            continue
        standings = data[key].get("standings", [])
        weapons: Dict[str, Dict[str, Any]] = {}

        for row in standings:
            if row.get("is_baseline"):
                continue
            raw = read_saved_robot(row["name"])
            if not raw:
                continue
            parsed = parse_robot_csv(raw)
            weaps = [c["card"] for c in parsed["placed_cards"] if by.get(c["card"], {}).get("type") == "weapon"]
            w = weaps[0] if weaps else "None"
            if w not in weapons or row["win_pct"] > weapons[w]["win_pct"]:
                weapons[w] = {
                    "win_pct": float(row["win_pct"]),
                    "bouts": int(row.get("matches", 1)),
                    "bot_name": row["name"],
                    "is_seed": True,
                    "dest_dealt": float(row.get("avg_destruction_dealt", 0.0)),
                    "dest_taken": float(row.get("avg_destruction_taken", 0.0)),
                    "chassis": "?",
                    "csv_text": raw,
                    "mutations": [],
                }

        champ_row = standings[0] if standings else None
        champ = None
        if champ_row:
            champ = {
                "name": champ_row["name"],
                "win_pct": float(champ_row["win_pct"]),
                "primary_weapon": next(
                    (w for w, info in weapons.items() if info["bot_name"] == champ_row["name"]),
                    "Baseline",
                ),
                "csv_text": read_saved_robot(champ_row["name"]) or "",
                "mutations": [],
            }

        classes_out[wc] = {
            "weapons": weapons,
            "features": {},
            "champion": champ,
            "top_seed": champ,
        }

    return {"format": "tournament", "classes": classes_out}


def compute_ab_comparison(
    data_a: Dict[str, Any],
    data_b: Dict[str, Any],
    label_a: str,
    label_b: str,
    experiment_name: str,
    notes_a: Sequence[str] = (),
    notes_b: Sequence[str] = (),
) -> Dict[str, Any]:
    fmt_a = _detect_format(data_a)
    fmt_b = _detect_format(data_b)
    norm_a = _normalize_ga_results(data_a) if fmt_a == "ga" else _normalize_tournament_results(data_a)
    norm_b = _normalize_ga_results(data_b) if fmt_b == "ga" else _normalize_tournament_results(data_b)

    shared_classes = sorted(
        set(norm_a["classes"].keys()) & set(norm_b["classes"].keys()),
        key=lambda x: int(x),
    )
    if not shared_classes:
        raise ValueError(
            f"No overlapping weight classes between A ({list(norm_a['classes'].keys())}) "
            f"and B ({list(norm_b['classes'].keys())})"
        )

    all_weapons = sorted({
        w
        for wc in shared_classes
        for w in (set(norm_a["classes"][wc]["weapons"].keys()) | set(norm_b["classes"][wc]["weapons"].keys()))
    })

    weapon_summary: List[Dict[str, Any]] = []
    for w in all_weapons:
        per_class: Dict[str, Any] = {}
        a_wins_total, a_bouts_total = 0.0, 0
        b_wins_total, b_bouts_total = 0.0, 0

        for wc in shared_classes:
            wa = norm_a["classes"][wc]["weapons"].get(w)
            wb = norm_b["classes"][wc]["weapons"].get(w)
            if wa and wb:
                z, pval = two_prop_z_test(wa["win_pct"], wa["bouts"], wb["win_pct"], wb["bouts"])
                per_class[wc] = {
                    "a_win_pct": round(wa["win_pct"], 2),
                    "b_win_pct": round(wb["win_pct"], 2),
                    "delta_pp": round(wb["win_pct"] - wa["win_pct"], 2),
                    "z": round(z, 2),
                    "p_value": round(pval, 5),
                    "sig": significance_stars(pval),
                    "a_bot": wa["bot_name"],
                    "b_bot": wb["bot_name"],
                }
                a_wins_total += wa["win_pct"] / 100.0 * wa["bouts"]
                a_bouts_total += wa["bouts"]
                b_wins_total += wb["win_pct"] / 100.0 * wb["bouts"]
                b_bouts_total += wb["bouts"]

        a_avg = (a_wins_total / a_bouts_total * 100.0) if a_bouts_total else 0.0
        b_avg = (b_wins_total / b_bouts_total * 100.0) if b_bouts_total else 0.0
        z_all, p_all = two_prop_z_test(a_avg, a_bouts_total, b_avg, b_bouts_total)
        ci_a = wilson_ci_95(a_wins_total, a_bouts_total)
        ci_b = wilson_ci_95(b_wins_total, b_bouts_total)

        weapon_summary.append({
            "weapon": w,
            "a_avg_pct": round(a_avg, 2),
            "b_avg_pct": round(b_avg, 2),
            "delta_pp": round(b_avg - a_avg, 2),
            "a_ci95": [round(ci_a[0], 1), round(ci_a[1], 1)],
            "b_ci95": [round(ci_b[0], 1), round(ci_b[1], 1)],
            "z": round(z_all, 2),
            "p_value": round(p_all, 5),
            "sig": significance_stars(p_all),
            "per_class": per_class,
        })

    weapon_summary.sort(key=lambda r: r["b_avg_pct"], reverse=True)

    # Balance health metrics (lower std_dev and smaller max-min spread = healthier balance!)
    a_avgs = [r["a_avg_pct"] for r in weapon_summary]
    b_avgs = [r["b_avg_pct"] for r in weapon_summary]

    def _health(vals: List[float]) -> Dict[str, float]:
        if not vals:
            return {}
        s = sorted(vals)
        return {
            "std_dev": round(statistics.pstdev(s), 2),
            "max_min_spread": round(s[-1] - s[0], 2),
            "top3_mean": round(sum(s[-3:]) / min(3, len(s)), 2),
            "bottom3_mean": round(sum(s[:3]) / min(3, len(s)), 2),
            "top3_minus_bot3": round(sum(s[-3:]) / min(3, len(s)) - sum(s[:3]) / min(3, len(s)), 2),
            "weapons_above_80": sum(1 for v in s if v >= 80.0),
            "weapons_below_50": sum(1 for v in s if v < 50.0),
        }

    health_a = _health(a_avgs)
    health_b = _health(b_avgs)

    # Structural feature diffs per class (when GA format)
    structural_diffs: Dict[str, Any] = {}
    champions: Dict[str, Any] = {}
    for wc in shared_classes:
        fa = norm_a["classes"][wc]["features"]
        fb = norm_b["classes"][wc]["features"]
        if fa and fb:
            structural_diffs[wc] = {
                k: {
                    "a": round(fa[k], 1),
                    "b": round(fb[k], 1),
                    "delta": round(fb[k] - fa[k], 1),
                }
                for k in (
                    "forks_pct", "top_plate_pct", "uhmw_pct", "srimech_pct",
                    "redundant_wpn_pct", "relays_pct", "single_wedge_pct",
                    "dual_wedge_pct", "dual_weapon_pct", "avg_drive",
                )
                if k in fa and k in fb
            }
        champions[wc] = {
            "a": norm_a["classes"][wc]["champion"],
            "b": norm_b["classes"][wc]["champion"],
        }

    return {
        "experiment_name": experiment_name,
        "label_a": label_a,
        "label_b": label_b,
        "format": fmt_a,
        "classes": shared_classes,
        "notes_a": list(notes_a),
        "notes_b": list(notes_b),
        "balance_health": {
            "a": health_a,
            "b": health_b,
            "delta_std_dev": round(health_b["std_dev"] - health_a["std_dev"], 2),
            "delta_spread": round(health_b["max_min_spread"] - health_a["max_min_spread"], 2),
            "delta_top3_minus_bot3": round(health_b["top3_minus_bot3"] - health_a["top3_minus_bot3"], 2),
        },
        "weapon_summary": weapon_summary,
        "structural_diffs": structural_diffs,
        "champions": champions,
    }


# ---------------------------------------------------------------------------
# Markdown & Interactive HTML A/B Report Generators
# ---------------------------------------------------------------------------


def build_ab_markdown(comp: Dict[str, Any]) -> str:
    ha = comp["balance_health"]["a"]
    hb = comp["balance_health"]["b"]
    bh = comp["balance_health"]
    classes = comp["classes"]

    lines = [
        f"# A/B Rules Test Report: `{comp['experiment_name']}`",
        "",
        f"- **Variant A (Baseline):** `{comp['label_a']}`",
        f"- **Variant B (Candidate):** `{comp['label_b']}`",
        f"- **Weight Classes:** {', '.join(f'{c} kg' for c in classes)}",
        "",
    ]
    if comp["notes_b"]:
        lines.append("### Variant B Changes Applied")
        for n in comp["notes_b"]:
            lines.append(f"- {n}")
        lines.append("")

    verdict = (
        "TIGHTER BALANCE (lower weapon spread)"
        if bh["delta_std_dev"] < -0.5
        else ("WIDER SPREAD (more polarized)" if bh["delta_std_dev"] > 0.5 else "SIMILAR OVERALL SPREAD")
    )
    lines.extend([
        f"## Balance Health Summary — {verdict}",
        "",
        "| Metric | Variant A | Variant B | Δ (B − A) |",
        "|---|---:|---:|---:|",
        f"| Weapon Win% Std Dev (lower = better) | {ha['std_dev']:.2f} pp | **{hb['std_dev']:.2f} pp** | {bh['delta_std_dev']:+.2f} pp |",
        f"| Max − Min Spread | {ha['max_min_spread']:.1f} pp | **{hb['max_min_spread']:.1f} pp** | {bh['delta_spread']:+.1f} pp |",
        f"| Top-3 Avg − Bottom-3 Avg | {ha['top3_minus_bot3']:.1f} pp | **{hb['top3_minus_bot3']:.1f} pp** | {bh['delta_top3_minus_bot3']:+.1f} pp |",
        f"| Weapons ≥ 80% / < 50% | {ha['weapons_above_80']} / {ha['weapons_below_50']} | **{hb['weapons_above_80']} / {hb['weapons_below_50']}** | — |",
        "",
        "## Weapon Performance Comparison (A → B)",
        "",
        "| Weapon | " + " | ".join(f"{c} kg (Δ)" for c in classes) + " | Avg A → B | Δ (Sig) |",
        "|---|" + "|".join("---:" for _ in classes) + "|---:|---:|",
    ])

    for r in comp["weapon_summary"]:
        cls_cells = []
        for c in classes:
            pc = r["per_class"].get(c)
            if pc:
                cls_cells.append(f"{pc['b_win_pct']:.1f}% ({pc['delta_pp']:+.1f}{pc['sig']})")
            else:
                cls_cells.append("—")
        lines.append(
            f"| **{r['weapon']}** | "
            + " | ".join(cls_cells)
            + f" | {r['a_avg_pct']:.1f}% → **{r['b_avg_pct']:.1f}%** | **{r['delta_pp']:+.1f} pp** {r['sig']} |"
        )

    lines.append("")
    lines.append("*Significance (two-proportion z-test): `*` p < 0.05, `**` p < 0.01, `***` p < 0.001.*")

    if comp["structural_diffs"]:
        lines.extend([
            "",
            "## Structural Adaptation (Top-10 Evolved Finalists: A → B)",
            "",
            "| Feature | " + " | ".join(f"{c} kg" for c in classes) + " |",
            "|---|" + "|".join("---:" for _ in classes) + "|",
        ])
        feat_labels = [
            ("forks_pct", "Forks / Horns %"),
            ("single_wedge_pct", "1-Wedge %"),
            ("dual_wedge_pct", "2+ Wedges %"),
            ("top_plate_pct", "Titanium Top Plate %"),
            ("uhmw_pct", "UHMW Wraparound %"),
            ("srimech_pct", "Self-Righting Arm %"),
            ("redundant_wpn_pct", "Redundant Weapon Supply %"),
            ("relays_pct", "Relays / ESC / Protectors %"),
            ("avg_drive", "Avg Drive (L)"),
        ]
        for fk, flabel in feat_labels:
            cells = []
            for c in classes:
                d = comp["structural_diffs"].get(c, {}).get(fk)
                if d:
                    unit = "" if fk == "avg_drive" else "%"
                    cells.append(f"{d['a']:.0f}{unit} → {d['b']:.0f}{unit} ({d['delta']:+.0f})")
                else:
                    cells.append("—")
            lines.append(f"| {flabel} | " + " | ".join(cells) + " |")

    return "\n".join(lines) + "\n"


def build_ab_html(comp: Dict[str, Any], out_path: Path) -> None:
    from builder.server.data import load_all_cards, parse_robot_csv
    from scripts.robot_evolution import generate_svg_layout

    catalog = load_all_cards()
    by = catalog["by_name"]

    def _svg(csv_text: str) -> str:
        if not csv_text:
            return ""
        parsed = parse_robot_csv(csv_text)
        for c in parsed["placed_cards"]:
            c["card_data"] = by.get(c["card"], {})
        if isinstance(parsed.get("chassis"), str):
            parsed["chassis"] = by.get(parsed["chassis"], {"name": parsed["chassis"], "template": "Square"})
        elif isinstance(parsed.get("chassis"), dict) and "template" not in parsed["chassis"]:
            cname = parsed["chassis"].get("name") or parsed["chassis"].get("card", "Viper Wedge Chassis")
            parsed["chassis"] = by.get(cname, {"name": cname, "template": "Square"})
        return generate_svg_layout(parsed)

    ha = comp["balance_health"]["a"]
    hb = comp["balance_health"]["b"]
    bh = comp["balance_health"]
    classes = comp["classes"]

    def _delta_span(val: float, invert: bool = False) -> str:
        good = (val < -0.5) if invert else (val > 0.5)
        bad = (val > 0.5) if invert else (val < -0.5)
        col = "#4ade80" if good else ("#f87171" if bad else "#94a3b8")
        return f"<span style='color:{col};font-weight:700'>{val:+.1f}</span>"

    # Weapon rows
    w_rows = []
    for r in comp["weapon_summary"]:
        cls_tds = []
        for c in classes:
            pc = r["per_class"].get(c)
            if pc:
                cls_tds.append(
                    f"<td>{pc['b_win_pct']:.1f}% {_delta_span(pc['delta_pp'])}<span class='sig'>{pc['sig']}</span></td>"
                )
            else:
                cls_tds.append("<td>—</td>")
        w_rows.append(
            f"<tr><td><strong>{html.escape(r['weapon'])}</strong></td>"
            + "".join(cls_tds)
            + f"<td>{r['a_avg_pct']:.1f}% → <strong>{r['b_avg_pct']:.1f}%</strong></td>"
            + f"<td>{_delta_span(r['delta_pp'])} pp <span class='sig'>{r['sig']}</span></td>"
            + f"<td class='muted'>[{r['b_ci95'][0]:.1f}–{r['b_ci95'][1]:.1f}%]</td></tr>"
        )

    # Structural diff rows
    s_html = ""
    if comp["structural_diffs"]:
        feat_labels = [
            ("forks_pct", "Forks / Horns %"),
            ("single_wedge_pct", "1-Wedge %"),
            ("dual_wedge_pct", "2+ Wedges %"),
            ("top_plate_pct", "Titanium Top Plate %"),
            ("uhmw_pct", "UHMW Wraparound %"),
            ("srimech_pct", "Self-Righting Arm %"),
            ("redundant_wpn_pct", "Redundant Weapon Supply %"),
            ("relays_pct", "Relays / ESC / Protectors %"),
            ("avg_drive", "Avg Drive (L)"),
        ]
        s_rows = []
        for fk, flabel in feat_labels:
            tds = []
            for c in classes:
                d = comp["structural_diffs"].get(c, {}).get(fk)
                if d:
                    u = "" if fk == "avg_drive" else "%"
                    tds.append(f"<td>{d['a']:.0f}{u} → <strong>{d['b']:.0f}{u}</strong> ({d['delta']:+.0f})</td>")
                else:
                    tds.append("<td>—</td>")
            s_rows.append(f"<tr><td>{flabel}</td>{''.join(tds)}</tr>")
        s_html = (
            "<section class='card'><h2>Structural Adaptation (Top-10 Evolved: A → B)</h2>"
            "<table><tr><th>Feature</th>"
            + "".join(f"<th>{c} kg</th>" for c in classes)
            + "</tr>"
            + "".join(s_rows)
            + "</table></section>"
        )

    # Champion side-by-side cards
    champ_blocks = []
    for c in classes:
        ca = comp["champions"][c].get("a")
        cb = comp["champions"][c].get("b")
        if not ca and not cb:
            continue

        def _champ_card(side_label: str, g: Optional[Dict[str, Any]]) -> str:
            if not g:
                return "<div class='bot-box'>—</div>"
            return (
                f"<div class='bot-box'>"
                f"<div class='bot-head'><strong>{html.escape(side_label)}: {html.escape(g['name'])}</strong> "
                f"<span class='pill'>{g['win_pct']:.1f}%</span></div>"
                f"<div class='muted'>{html.escape(g.get('primary_weapon', ''))}</div>"
                f"<div class='svg-wrap'>{_svg(g.get('csv_text', ''))}</div>"
                f"</div>"
            )

        champ_blocks.append(
            f"<div class='champ-row'><h3>{c} kg Champions</h3><div class='grid2'>"
            f"{_champ_card('Variant A', ca)}{_champ_card('Variant B', cb)}</div></div>"
        )

    notes_html = ""
    if comp["notes_b"]:
        notes_html = (
            "<div class='notes'><strong>Variant B Changes:</strong><ul>"
            + "".join(f"<li>{html.escape(n)}</li>" for n in comp["notes_b"])
            + "</ul></div>"
        )

    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>A/B Test: {html.escape(comp['experiment_name'])}</title>
<style>
body{{font-family:system-ui,-apple-system,sans-serif;background:#0b1120;color:#e2e8f0;margin:0;padding:24px;}}
h1,h2,h3{{color:#f8fafc;margin-top:0;}}
.card{{background:#111827;border:1px solid #1f2937;border-radius:12px;padding:20px;margin-bottom:24px;}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:18px;}}
.kpi{{background:#0f172a;border:1px solid #334155;border-radius:10px;padding:14px;}}
.kpi-label{{font-size:12px;color:#94a3b8;}} .kpi-val{{font-size:20px;font-weight:700;margin-top:4px;}}
table{{width:100%;border-collapse:collapse;font-size:13px;}}
th,td{{padding:7px 10px;border-bottom:1px solid #1f2937;text-align:left;}}
th{{background:#1e293b;color:#cbd5e1;}}
.sig{{color:#fbbf24;font-weight:700;margin-left:3px;}}
.muted{{color:#94a3b8;font-size:12px;}}
.grid2{{display:grid;grid-template-columns:1fr 1fr;gap:16px;}}
.bot-box{{background:#0f172a;border:1px solid #334155;border-radius:10px;padding:12px;}}
.bot-head{{display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;}}
.pill{{background:#065f46;color:#6ee7b7;padding:2px 8px;border-radius:999px;font-weight:700;font-size:12px;}}
.svg-wrap{{margin-top:8px;text-align:center;}}
.notes{{background:#1e293b;border-radius:8px;padding:12px 16px;margin-bottom:16px;font-size:13px;}}
</style></head><body>
<h1>A/B Rules Test: {html.escape(comp['experiment_name'])}</h1>
<p class="muted">Variant A (Baseline): <strong>{html.escape(comp['label_a'])}</strong> ·
Variant B (Candidate): <strong>{html.escape(comp['label_b'])}</strong> ·
Classes: {', '.join(f'{c} kg' for c in classes)}</p>
{notes_html}
<div class="kpis">
  <div class="kpi"><div class="kpi-label">Weapon Win% Std Dev (lower = tighter)</div>
    <div class="kpi-val">{ha['std_dev']:.1f} → {hb['std_dev']:.1f} {_delta_span(bh['delta_std_dev'], invert=True)}</div></div>
  <div class="kpi"><div class="kpi-label">Max − Min Weapon Spread</div>
    <div class="kpi-val">{ha['max_min_spread']:.1f} → {hb['max_min_spread']:.1f} {_delta_span(bh['delta_spread'], invert=True)}</div></div>
  <div class="kpi"><div class="kpi-label">Top-3 Avg − Bottom-3 Avg</div>
    <div class="kpi-val">{ha['top3_minus_bot3']:.1f} → {hb['top3_minus_bot3']:.1f} {_delta_span(bh['delta_top3_minus_bot3'], invert=True)}</div></div>
  <div class="kpi"><div class="kpi-label">Weapons ≥80% / &lt;50%</div>
    <div class="kpi-val">{ha['weapons_above_80']}/{ha['weapons_below_50']} → {hb['weapons_above_80']}/{hb['weapons_below_50']}</div></div>
</div>
<section class="card">
  <h2>Weapon Performance Matrix (Variant A → Variant B)</h2>
  <table>
    <tr><th>Weapon</th>{''.join(f'<th>{c} kg (Δ)</th>' for c in classes)}<th>Avg A → B</th><th>Δ (Sig)</th><th>B 95% CI</th></tr>
    {''.join(w_rows)}
  </table>
  <p class="muted" style="margin-top:10px;">Significance (two-proportion z-test): * p &lt; 0.05, ** p &lt; 0.01, *** p &lt; 0.001.</p>
</section>
{s_html}
<section class="card">
  <h2>Champions Side-by-Side</h2>
  {''.join(champ_blocks)}
</section>
</body></html>"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------


def parse_inline_overrides(items: Sequence[str]) -> Dict[str, Dict[str, Any]]:
    """Parses CLI --override 'Card Name:Field=Value' strings."""
    overrides: Dict[str, Dict[str, Any]] = {}
    for raw in items:
        if ":" not in raw or "=" not in raw:
            raise ValueError(f"Invalid --override '{raw}'. Expected 'Card Name:Field=Value'.")
        card_part, rest = raw.split(":", 1)
        field_part, val_part = rest.split("=", 1)
        overrides.setdefault(card_part.strip(), {})[field_part.strip()] = val_part.strip()
    return overrides


def main() -> None:
    parser = argparse.ArgumentParser(description="Repeatable A/B Rules & Balance Test Harness")
    parser.add_argument("--name", type=str, required=True, help="Experiment name (used for output folder)")
    parser.add_argument("--ref-a", type=str, default="HEAD", help="Git ref for Baseline Variant A (or 'WORKTREE')")
    parser.add_argument("--ref-b", type=str, default="WORKTREE", help="Git ref for Candidate Variant B (or 'WORKTREE')")
    parser.add_argument("--spec", type=str, default=None, help="Path to JSON experiment spec (defines Variant B overrides/patch)")
    parser.add_argument("--override", action="append", default=[], help="Inline Variant B override: 'Card Name:Field=Value'")
    parser.add_argument("--compare-a", type=str, default=None, help="Compare existing JSON file A without re-running")
    parser.add_argument("--compare-b", type=str, default=None, help="Compare existing JSON file B without re-running")
    parser.add_argument("--label-a", type=str, default=None, help="Custom display label for Variant A")
    parser.add_argument("--label-b", type=str, default=None, help="Custom display label for Variant B")
    parser.add_argument("--eval", choices=["ga", "tournament"], default="ga", help="Evaluation engine (default: ga)")
    parser.add_argument("--classes", type=int, nargs="+", default=[45, 50, 55, 60], help="Weight classes to test")
    parser.add_argument("--generations", type=int, default=6, help="GA generations per class (default: 6)")
    parser.add_argument("--pop-size", type=int, default=24, help="GA population size per class (default: 24)")
    parser.add_argument("--bouts", type=int, default=2, help="GA selection bouts/opp (default: 2)")
    parser.add_argument("--final-bouts", type=int, default=8, help="Final benchmark bouts/opp (default: 8)")
    parser.add_argument("--seed", type=int, default=42, help="Matched RNG seed for both variants")
    parser.add_argument("--workers", type=int, default=None, help="Parallel CPU workers")
    parser.add_argument("--out-root", type=str, default="scripts/output/ab_tests", help="Output root directory")
    args = parser.parse_args()

    out_dir = Path(args.out_root) / args.name
    out_dir.mkdir(parents=True, exist_ok=True)
    workers = args.workers or max(1, os.cpu_count() or 8)

    # Mode 3: Direct JSON comparison
    if args.compare_a and args.compare_b:
        data_a = json.loads(Path(args.compare_a).read_text(encoding="utf-8"))
        data_b = json.loads(Path(args.compare_b).read_text(encoding="utf-8"))
        label_a = args.label_a or Path(args.compare_a).name
        label_b = args.label_b or Path(args.compare_b).name
        notes_a, notes_b = [], []
    else:
        spec_overrides: Dict[str, Dict[str, Any]] = {}
        patch_file: Optional[Path] = None
        ref_a = args.ref_a
        ref_b = args.ref_b

        if args.spec:
            spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
            ref_a = spec.get("ref_a", ref_a)
            ref_b = spec.get("ref_b", ref_a)  # default Variant B starts from same ref as A when applying spec overrides!
            spec_overrides.update(spec.get("card_overrides", {}))
            if spec.get("patch_file"):
                patch_file = Path(spec["patch_file"])
            if not args.label_a and spec.get("label_a"):
                args.label_a = spec["label_a"]
            if not args.label_b and spec.get("label_b"):
                args.label_b = spec["label_b"]

        cli_overrides = parse_inline_overrides(args.override)
        for card_name, fields in cli_overrides.items():
            spec_overrides.setdefault(card_name, {}).update(fields)
        if cli_overrides and not args.spec and args.ref_b == "WORKTREE" and args.ref_a == "HEAD":
            ref_b = ref_a

        label_a = args.label_a or f"{ref_a}"
        label_b = args.label_b or (f"{ref_b} + overrides" if spec_overrides or patch_file else f"{ref_b}")

        with tempfile.TemporaryDirectory(prefix=f"ab_{args.name}_") as tmp:
            tmp_path = Path(tmp)
            dir_a, is_wt_a = create_isolated_checkout(ref_a, tmp_path, "A")
            dir_b, is_wt_b = create_isolated_checkout(ref_b, tmp_path, "B")
            try:
                data_a, notes_a = run_variant_evaluation(
                    dir_a, args.eval, args.classes, args.generations, args.pop_size,
                    args.bouts, args.final_bouts, args.seed, workers, out_dir, "A",
                )
                data_b, notes_b = run_variant_evaluation(
                    dir_b, args.eval, args.classes, args.generations, args.pop_size,
                    args.bouts, args.final_bouts, args.seed, workers, out_dir, "B",
                    card_overrides=spec_overrides, patch_file=patch_file,
                )
            finally:
                cleanup_isolated_checkout(dir_a, is_wt_a)
                cleanup_isolated_checkout(dir_b, is_wt_b)

    comp = compute_ab_comparison(
        data_a, data_b, label_a, label_b, args.name, notes_a=notes_a, notes_b=notes_b
    )

    json_path = out_dir / "ab_comparison.json"
    md_path = out_dir / "ab_summary.md"
    html_path = out_dir / "ab_report.html"

    json_path.write_text(json.dumps(comp, indent=2), encoding="utf-8")
    md_text = build_ab_markdown(comp)
    md_path.write_text(md_text, encoding="utf-8")
    build_ab_html(comp, html_path)

    print("\n" + md_text)
    print(f"Saved A/B JSON:     {json_path}")
    print(f"Saved A/B Markdown: {md_path}")
    print(f"Saved A/B HTML:     {html_path}")


if __name__ == "__main__":
    main()
