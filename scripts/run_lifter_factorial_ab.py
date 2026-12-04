#!/usr/bin/env python3
"""
run_lifter_factorial_ab.py

Repeatable, resumable 2^4 full-factorial A/B rules experiment testing four candidate
balance levers individually and across all 15 non-empty permutations vs Baseline (HEAD):

  R — Remove the +2 bonus throw strength received for being raised
  F — Reduce Four-Bar Lifter bonus throw strength by 1: Throws (6) -> Throws (5)
  W — Increase weight of both lifter weapons by 2: Four-Bar Lifter 4->6, Lifter Claw 2->4
  A — Increase Absorption by +1 for all non-armor / non-weapon components (24 cards:
      Batteries, Wires/ESCs/Protectors, Motors, Servos, Wheels, Belt/Pulley, Self-Righting Arm;
      excluding Plates, Wedges, Top Plate, UHMW, Forks, Titanium Horns, and all Weapons).

Every permutation runs full-depth structural GA + Top-5 vs Top-5 + All-Finalists vs
All-Finalists cross-ruleset tournaments inside isolated git worktrees via
`scripts/ab_test_rules.py`, reusing the matched Baseline (HEAD) GA results JSON.

Usage:
  python3 -u scripts/run_lifter_factorial_ab.py --workers $(nproc)
  python3 -u scripts/run_lifter_factorial_ab.py --only R F W A          # subset
  python3 -u scripts/run_lifter_factorial_ab.py --report-only           # rebuild master report
"""

from __future__ import annotations

import argparse
import csv
import html
import itertools
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
SPEC_DIR = REPO_ROOT / "scripts" / "ab_experiments" / "lifter_factorial"
PATCH_R = REPO_ROOT / "scripts" / "ab_experiments" / "no_raised_throw_bonus.patch"
DEFAULT_BASELINE_GA = (
    REPO_ROOT
    / "scripts"
    / "output"
    / "ab_tests"
    / "throws_suppressed_when_raised"
    / "variant_B"
    / "ga_evolved_results.json"
)
DEFAULT_OUT_ROOT = REPO_ROOT / "scripts" / "output" / "ab_tests" / "lifter_factorial"

FACTORS: Tuple[str, ...] = ("R", "F", "W", "A")
FACTOR_DESCRIPTIONS: Dict[str, str] = {
    "R": "No Raised +2 Throw Bonus",
    "F": "Four-Bar Lifter Throws (6→5)",
    "W": "Lifters Weight +2 (4→6, 2→4)",
    "A": "Non-Armor/Weapon Absorption +1",
}

# Armor & ground-game cards EXCLUDED from Factor A (+1 Absorption)
ARMOR_EXCLUDED_COMPONENTS: set[str] = {
    "Aluminum Plate",
    "TPU Plate",
    "Titanium Top Plate",
    "UHMW Wraparound Armor",
    "Titanium Wedge",
    "Steel Wedge",
    "AR500 Wedge",
    "Forks",
    "Titanium Horns",
}


def compute_factor_a_overrides() -> Dict[str, Dict[str, Any]]:
    """Reads cardDefinitions/components.csv and returns +1 Absorption for all non-armor components."""
    comp_csv = REPO_ROOT / "cardDefinitions" / "components.csv"
    overrides: Dict[str, Dict[str, Any]] = {}
    with open(comp_csv, "r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            name = (row.get("Name") or "").strip()
            if not name or name in ARMOR_EXCLUDED_COMPONENTS:
                continue
            cur_abs = int(row["Absorption"])
            overrides[name] = {"Absorption": str(cur_abs + 1)}
    return overrides


def build_combo_spec(combo: str) -> Dict[str, Any]:
    """Builds the ab_test_rules.py JSON spec for a factor subset string (e.g. 'R', 'RF', 'RFWA')."""
    letters = [c for c in FACTORS if c in combo]
    code = "".join(letters)
    card_overrides: Dict[str, Dict[str, Any]] = {}

    if "F" in letters:
        card_overrides.setdefault("Four-Bar Lifter", {})["Keywords"] = (
            "Trigger;Self-right;Reset;Wedge;Throws (5)"
        )
    if "W" in letters:
        card_overrides.setdefault("Four-Bar Lifter", {})["Weight"] = "6"
        card_overrides.setdefault("Lifter Claw", {})["Weight"] = "4"
    if "A" in letters:
        for name, fields in compute_factor_a_overrides().items():
            card_overrides.setdefault(name, {}).update(fields)

    label_parts = [f"{k}({FACTOR_DESCRIPTIONS[k]})" for k in letters]
    spec: Dict[str, Any] = {
        "ref_a": "HEAD",
        "ref_b": "HEAD",
        "label_a": "HEAD (Baseline)",
        "label_b": f"[{code}] " + " + ".join(label_parts),
        "description": f"2^4 Lifter Balance Factorial — Variant {code}: " + "; ".join(label_parts),
        "factors": letters,
        "card_overrides": card_overrides,
    }
    if "R" in letters:
        spec["patch_file"] = str(PATCH_R.relative_to(REPO_ROOT))
    return spec


def all_non_empty_combos() -> List[str]:
    combos: List[str] = []
    for r in range(1, len(FACTORS) + 1):
        for tup in itertools.combinations(FACTORS, r):
            combos.append("".join(tup))
    return combos


def write_all_specs() -> Dict[str, Path]:
    SPEC_DIR.mkdir(parents=True, exist_ok=True)
    paths: Dict[str, Path] = {}
    for code in all_non_empty_combos():
        spec = build_combo_spec(code)
        p = SPEC_DIR / f"{code}.json"
        p.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
        paths[code] = p
    return paths


def _extract_metrics_from_comp(code: str, comp: Dict[str, Any]) -> Dict[str, Any]:
    """Extracts canonical leaderboard & factorial metrics from one ab_comparison.json."""
    hb = comp["balance_health"]["b"]
    ws_map = {r["weapon"]: r for r in comp["weapon_summary"]}
    fb_home = ws_map.get("Four-Bar Lifter", {}).get("b_avg_pct", 0.0)
    lc_home = ws_map.get("Lifter Claw", {}).get("b_avg_pct", 0.0)
    non_lifters = [
        r["b_avg_pct"] for r in comp["weapon_summary"]
        if r["weapon"] not in ("Four-Bar Lifter", "Lifter Claw")
    ]
    non_lifter_avg = round(sum(non_lifters) / max(1, len(non_lifters)), 2)

    cr = comp.get("cross_ruleset") or {}
    cr_agg = cr.get("aggregate") or {}
    af = comp.get("all_finalists_cross") or {}
    af_agg = af.get("aggregate") or {}
    pws_map = {r["weapon"]: r for r in af.get("per_weapon_summary", [])}

    def _af_mean_shift(w: str) -> Optional[float]:
        row = pws_map.get(w)
        return row["mean_shift_pp"] if row else None

    def _af_b_under_b(w: str) -> Optional[float]:
        row = pws_map.get(w)
        if row and row.get("roster_b"):
            return row["roster_b"]["under_b_pct"]
        return None

    return {
        "code": code,
        "factors": {f: (f in code) for f in FACTORS},
        "order": 0 if code == "BASE" else len(code),
        "label": comp["label_b"] if code != "BASE" else comp["label_a"],
        "std_dev": hb["std_dev"],
        "max_min_spread": hb["max_min_spread"],
        "top3_minus_bot3": hb["top3_minus_bot3"],
        "weapons_above_80": hb["weapons_above_80"],
        "weapons_below_50": hb["weapons_below_50"],
        "four_bar_home_pct": fb_home,
        "lifter_claw_home_pct": lc_home,
        "non_lifter_home_avg": non_lifter_avg,
        "top5_under_a_b_pct": cr_agg.get("b_vs_a_under_a_pct"),
        "top5_under_b_b_pct": cr_agg.get("b_vs_a_under_b_pct"),
        "top5_shift_pp": cr_agg.get("ruleset_shift_pp"),
        "top5_sig": cr_agg.get("sig", ""),
        "af_under_a_b_pct": af_agg.get("b_vs_a_under_a_pct"),
        "af_under_b_b_pct": af_agg.get("b_vs_a_under_b_pct"),
        "af_shift_pp": af_agg.get("ruleset_shift_pp"),
        "af_sig": af_agg.get("sig", ""),
        "af_four_bar_shift_pp": _af_mean_shift("Four-Bar Lifter"),
        "af_lifter_claw_shift_pp": _af_mean_shift("Lifter Claw"),
        "af_four_bar_under_b_pct": _af_b_under_b("Four-Bar Lifter"),
        "af_lifter_claw_under_b_pct": _af_b_under_b("Lifter Claw"),
        "weapons_home_pct": {w: r["b_avg_pct"] for w, r in ws_map.items()},
        "weapons_af_shift_pp": {w: r["mean_shift_pp"] for w, r in pws_map.items()},
        "weapons_af_b_under_b": {
            w: r["roster_b"]["under_b_pct"] for w, r in pws_map.items() if r.get("roster_b")
        },
        "structural_diffs": comp.get("structural_diffs", {}),
    }


def _extract_baseline_row(sample_comp: Dict[str, Any]) -> Dict[str, Any]:
    """Extracts the Baseline ('BASE') row from Variant A fields of any completed ab_comparison.json."""
    ha = sample_comp["balance_health"]["a"]
    ws_map = {r["weapon"]: r for r in sample_comp["weapon_summary"]}
    fb_home = ws_map.get("Four-Bar Lifter", {}).get("a_avg_pct", 0.0)
    lc_home = ws_map.get("Lifter Claw", {}).get("a_avg_pct", 0.0)
    non_lifters = [
        r["a_avg_pct"] for r in sample_comp["weapon_summary"]
        if r["weapon"] not in ("Four-Bar Lifter", "Lifter Claw")
    ]
    non_lifter_avg = round(sum(non_lifters) / max(1, len(non_lifters)), 2)

    return {
        "code": "BASE",
        "factors": {f: False for f in FACTORS},
        "order": 0,
        "label": "HEAD (Baseline — no changes)",
        "std_dev": ha["std_dev"],
        "max_min_spread": ha["max_min_spread"],
        "top3_minus_bot3": ha["top3_minus_bot3"],
        "weapons_above_80": ha["weapons_above_80"],
        "weapons_below_50": ha["weapons_below_50"],
        "four_bar_home_pct": fb_home,
        "lifter_claw_home_pct": lc_home,
        "non_lifter_home_avg": non_lifter_avg,
        "top5_under_a_b_pct": 50.0,
        "top5_under_b_b_pct": 50.0,
        "top5_shift_pp": 0.0,
        "top5_sig": "",
        "af_under_a_b_pct": 50.0,
        "af_under_b_b_pct": 50.0,
        "af_shift_pp": 0.0,
        "af_sig": "",
        "af_four_bar_shift_pp": 0.0,
        "af_lifter_claw_shift_pp": 0.0,
        "af_four_bar_under_b_pct": None,
        "af_lifter_claw_under_b_pct": None,
        "weapons_home_pct": {w: r["a_avg_pct"] for w, r in ws_map.items()},
        "weapons_af_shift_pp": {w: 0.0 for w in ws_map.keys()},
        "weapons_af_b_under_b": {},
        "structural_diffs": {},
    }


def compute_factorial_effects(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Computes exact 2^4 Yates main effects and 2-way interaction effects when all 16
    cells (BASE + 15 permutations) are present. If incomplete, computes marginal means
    across available cells and flags `complete=False`.
    """
    complete = len(rows) == 16
    metrics = [
        ("std_dev", "Weapon Std Dev (pp, lower=better)"),
        ("max_min_spread", "Max − Min Spread (pp, lower=better)"),
        ("top3_minus_bot3", "Top-3 − Bottom-3 (pp, lower=better)"),
        ("four_bar_home_pct", "Four-Bar Lifter Home Win%"),
        ("lifter_claw_home_pct", "Lifter Claw Home Win%"),
        ("non_lifter_home_avg", "Non-Lifter 12-Weapon Avg Win%"),
        ("af_four_bar_shift_pp", "Four-Bar Cross-Ruleset Shift (pp)"),
        ("af_lifter_claw_shift_pp", "Lifter Claw Cross-Ruleset Shift (pp)"),
    ]

    main_effects: Dict[str, Dict[str, Any]] = {}
    for f in FACTORS:
        main_effects[f] = {}
        for mkey, _ in metrics:
            on_vals = [r[mkey] for r in rows if r["factors"][f] and r.get(mkey) is not None]
            off_vals = [r[mkey] for r in rows if not r["factors"][f] and r.get(mkey) is not None]
            if on_vals and off_vals:
                on_m = sum(on_vals) / len(on_vals)
                off_m = sum(off_vals) / len(off_vals)
                main_effects[f][mkey] = {
                    "on_mean": round(on_m, 2),
                    "off_mean": round(off_m, 2),
                    "effect": round(on_m - off_m, 2),
                }

    interactions: Dict[str, Dict[str, Any]] = {}
    for f1, f2 in itertools.combinations(FACTORS, 2):
        key = f"{f1}x{f2}"
        interactions[key] = {}
        for mkey, _ in metrics:
            # Standard 2^k interaction contrast:
            # 0.5 * [(mean(+,+) - mean(+,-)) - (mean(-,+) - mean(-,-))]
            def _mean(b1: bool, b2: bool) -> Optional[float]:
                vals = [
                    r[mkey] for r in rows
                    if r["factors"][f1] == b1 and r["factors"][f2] == b2 and r.get(mkey) is not None
                ]
                return (sum(vals) / len(vals)) if vals else None

            m11, m10, m01, m00 = _mean(True, True), _mean(True, False), _mean(False, True), _mean(False, False)
            if None not in (m11, m10, m01, m00):
                inter = 0.5 * ((m11 - m10) - (m01 - m00))
                interactions[key][mkey] = round(inter, 2)

    return {
        "complete": complete,
        "cells_present": len(rows),
        "metrics": metrics,
        "main_effects": main_effects,
        "interactions": interactions,
    }


def build_master_reports(out_root: Path) -> Dict[str, Any]:
    """Reads all completed permutation ab_comparison.json files and builds master MD/HTML/JSON."""
    completed: Dict[str, Dict[str, Any]] = {}
    for code in all_non_empty_combos():
        p = out_root / code / "ab_comparison.json"
        if p.exists():
            completed[code] = json.loads(p.read_text(encoding="utf-8"))

    if not completed:
        return {}

    sample_comp = next(iter(completed.values()))
    base_row = _extract_baseline_row(sample_comp)
    rows = [base_row] + [_extract_metrics_from_comp(c, completed[c]) for c in all_non_empty_combos() if c in completed]

    # Sort copy by std_dev ascending (tightest balance first)
    ranked = sorted(rows, key=lambda r: (r["std_dev"], r["max_min_spread"]))
    effects = compute_factorial_effects(rows)

    all_weapons = sorted({w for r in rows for w in r["weapons_home_pct"].keys()})

    master = {
        "factors": FACTOR_DESCRIPTIONS,
        "cells_completed": len(completed),
        "total_permutations": 15,
        "rows_in_order": rows,
        "ranked_by_balance": ranked,
        "factorial_effects": effects,
        "all_weapons": all_weapons,
    }

    (out_root / "factorial_results.json").write_text(json.dumps(master, indent=2), encoding="utf-8")

    # ---- Markdown report ----
    def _fmt(v: Optional[float], signed: bool = False, suffix: str = "") -> str:
        if v is None:
            return "—"
        return f"{v:+.1f}{suffix}" if signed else f"{v:.1f}{suffix}"

    lines = [
        "# 2⁴ Full-Factorial Lifter Balance A/B Study",
        "",
        f"**Completed Permutations:** {len(completed)} / 15 (+ Baseline HEAD = {len(rows)} / 16 cells)",
        "",
        "### Factors Tested",
        "- **R**: Remove the `+2` bonus throw strength received for being raised",
        "- **F**: Reduce `Four-Bar Lifter` bonus throw strength by 1 (`Throws (6)` → `Throws (5)`)",
        "- **W**: Increase weight of both lifter weapons by `+2` (`Four-Bar Lifter` `4→6`, `Lifter Claw` `2→4`)",
        "- **A**: Increase `Absorption` by `+1` on all 24 non-armor/non-weapon components (Batteries, Wires/ESCs, Motors, Servos, Wheels, Belt/Pulley, Self-Righting Arm)",
        "",
        "## 1. Full Leaderboard (Ranked by Weapon Win% Std Dev — Lower = Tighter Balance)",
        "",
        "| Rank | Variant | Std Dev | Spread | Top3−Bot3 | ≥80 / <50 | Four-Bar (GA / Cross Δ) | Lifter Claw (GA / Cross Δ) | 12 Non-Lifters Avg | Top-5 Shift | All-Fin Shift |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for rank_i, r in enumerate(ranked, 1):
        fb_cell = f"{r['four_bar_home_pct']:.1f}% ({_fmt(r['af_four_bar_shift_pp'], True)})"
        lc_cell = f"{r['lifter_claw_home_pct']:.1f}% ({_fmt(r['af_lifter_claw_shift_pp'], True)})"
        t5_cell = f"{_fmt(r['top5_shift_pp'], True)} {r['top5_sig']}".strip()
        af_cell = f"{_fmt(r['af_shift_pp'], True)} {r['af_sig']}".strip()
        lines.append(
            f"| {rank_i} | **`{r['code']}`** | **{r['std_dev']:.2f}** | {r['max_min_spread']:.1f} | "
            f"{r['top3_minus_bot3']:.1f} | {r['weapons_above_80']} / {r['weapons_below_50']} | "
            f"{fb_cell} | {lc_cell} | {r['non_lifter_home_avg']:.1f}% | {t5_cell} | {af_cell} |"
        )

    lines.extend([
        "",
        "## 2. Main Effects (Average Marginal Impact of Turning Each Factor ON Across All Contexts)",
        "",
        f"*Status: {'Exact 2⁴ full-factorial orthogonal effects (16/16 cells)' if effects['complete'] else f'Interim marginal means ({len(rows)}/16 cells)'}*",
        "",
        "| Factor | Std Dev Δ | Spread Δ | Top3−Bot3 Δ | Four-Bar GA Δ | Lifter Claw GA Δ | 12 Non-Lifters Δ | Four-Bar Cross Δ | Lifter Claw Cross Δ |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for f in FACTORS:
        me = effects["main_effects"][f]
        def _e(k: str) -> str:
            return f"**{me[k]['effect']:+.2f}**" if k in me else "—"
        lines.append(
            f"| **{f}** ({FACTOR_DESCRIPTIONS[f]}) | {_e('std_dev')} | {_e('max_min_spread')} | "
            f"{_e('top3_minus_bot3')} | {_e('four_bar_home_pct')} | {_e('lifter_claw_home_pct')} | "
            f"{_e('non_lifter_home_avg')} | {_e('af_four_bar_shift_pp')} | {_e('af_lifter_claw_shift_pp')} |"
        )

    lines.extend([
        "",
        "## 3. Two-Way Interactions (Synergy / Antagonism Between Factor Pairs)",
        "",
        "| Pair | Std Dev Inter. | Spread Inter. | Four-Bar GA Inter. | Lifter Claw GA Inter. | Non-Lifters Inter. |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for pair_key, vals in effects["interactions"].items():
        def _iv(k: str) -> str:
            return f"{vals[k]:+.2f}" if k in vals else "—"
        lines.append(
            f"| **{pair_key}** | {_iv('std_dev')} | {_iv('max_min_spread')} | "
            f"{_iv('four_bar_home_pct')} | {_iv('lifter_claw_home_pct')} | {_iv('non_lifter_home_avg')} |"
        )

    lines.extend([
        "",
        "## 4. Full 14-Weapon Home GA Win% Matrix Across All Variants",
        "",
        "| Weapon | " + " | ".join(f"`{r['code']}`" for r in rows) + " |",
        "|---|" + "|".join("---:" for _ in rows) + "|",
    ])
    for w in sorted(all_weapons, key=lambda x: base_row["weapons_home_pct"].get(x, 0.0), reverse=True):
        cells = [f"{r['weapons_home_pct'].get(w, 0.0):.1f}" for r in rows]
        lines.append(f"| **{w}** | " + " | ".join(cells) + " |")

    lines.extend([
        "",
        "## 5. Full 14-Weapon All-Finalists Cross-Ruleset Shift Matrix (Rule A → Rule B, Mean Δ pp)",
        "",
        "| Weapon | " + " | ".join(f"`{r['code']}`" for r in rows if r["code"] != "BASE") + " |",
        "|---|" + "|".join("---:" for r in rows if r["code"] != "BASE") + "|",
    ])
    for w in sorted(all_weapons, key=lambda x: base_row["weapons_home_pct"].get(x, 0.0), reverse=True):
        cells = []
        for r in rows:
            if r["code"] == "BASE":
                continue
            v = r["weapons_af_shift_pp"].get(w)
            cells.append(f"{v:+.1f}" if v is not None else "—")
        lines.append(f"| **{w}** | " + " | ".join(cells) + " |")

    md_text = "\n".join(lines) + "\n"
    (out_root / "factorial_summary.md").write_text(md_text, encoding="utf-8")

    # ---- Interactive HTML report ----
    def _color_delta(val: Optional[float], invert: bool = False) -> str:
        if val is None:
            return "<td>—</td>"
        good = (val < -0.5) if invert else (val > 0.5)
        bad = (val > 0.5) if invert else (val < -0.5)
        col = "#4ade80" if good else ("#f87171" if bad else "#94a3b8")
        return f"<td style='color:{col};font-weight:700'>{val:+.2f}</td>"

    rank_trs = []
    for idx_r, r in enumerate(ranked, 1):
        link = f"<a href='{r['code']}/ab_report.html' style='color:#60a5fa;text-decoration:none'>{r['code']}</a>" if r["code"] != "BASE" else "BASE"
        bg = " style='background:#1e293b'" if r["code"] == "BASE" else (" style='background:#052e16'" if idx_r == 1 else "")
        fb_d = r["af_four_bar_shift_pp"]
        lc_d = r["af_lifter_claw_shift_pp"]
        fb_s = f" ({fb_d:+.1f})" if fb_d is not None else ""
        lc_s = f" ({lc_d:+.1f})" if lc_d is not None else ""
        rank_trs.append(
            f"<tr{bg}><td>{idx_r}</td><td><strong>{link}</strong></td>"
            f"<td><strong>{r['std_dev']:.2f}</strong></td><td>{r['max_min_spread']:.1f}</td>"
            f"<td>{r['top3_minus_bot3']:.1f}</td><td>{r['weapons_above_80']} / {r['weapons_below_50']}</td>"
            f"<td>{r['four_bar_home_pct']:.1f}%<span class='muted'>{fb_s}</span></td>"
            f"<td>{r['lifter_claw_home_pct']:.1f}%<span class='muted'>{lc_s}</span></td>"
            f"<td>{r['non_lifter_home_avg']:.1f}%</td>"
            f"<td>{_fmt(r['top5_shift_pp'], True)} <span class='sig'>{r['top5_sig']}</span></td>"
            f"<td>{_fmt(r['af_shift_pp'], True)} <span class='sig'>{r['af_sig']}</span></td></tr>"
        )

    me_trs = []
    for f in FACTORS:
        me = effects["main_effects"][f]
        me_trs.append(
            f"<tr><td><strong>{f}</strong> — {html.escape(FACTOR_DESCRIPTIONS[f])}</td>"
            f"{_color_delta(me.get('std_dev', {}).get('effect'), invert=True)}"
            f"{_color_delta(me.get('max_min_spread', {}).get('effect'), invert=True)}"
            f"{_color_delta(me.get('top3_minus_bot3', {}).get('effect'), invert=True)}"
            f"{_color_delta(me.get('four_bar_home_pct', {}).get('effect'), invert=True)}"
            f"{_color_delta(me.get('lifter_claw_home_pct', {}).get('effect'), invert=True)}"
            f"{_color_delta(me.get('non_lifter_home_avg', {}).get('effect'), invert=False)}"
            f"{_color_delta(me.get('af_four_bar_shift_pp', {}).get('effect'), invert=True)}"
            f"{_color_delta(me.get('af_lifter_claw_shift_pp', {}).get('effect'), invert=True)}</tr>"
        )

    w_hdr = "<tr><th>Weapon</th>" + "".join(f"<th>{r['code']}</th>" for r in rows) + "</tr>"
    w_trs = []
    for w in sorted(all_weapons, key=lambda x: base_row["weapons_home_pct"].get(x, 0.0), reverse=True):
        tds = []
        for r in rows:
            v = r["weapons_home_pct"].get(w, 0.0)
            if v >= 80:
                bg = "#7f1d1d"
            elif v >= 70:
                bg = "#14532d"
            elif v >= 55:
                bg = "#1e3a8a"
            elif v < 45:
                bg = "#3b0764"
            else:
                bg = "#1e293b"
            tds.append(f"<td style='background:{bg};text-align:center'>{v:.0f}%</td>")
        w_trs.append(f"<tr><td><strong>{html.escape(w)}</strong></td>{''.join(tds)}</tr>")

    html_doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>2^4 Lifter Balance Factorial Study</title>
<style>
body{{font-family:system-ui,-apple-system,sans-serif;background:#0b1120;color:#e2e8f0;margin:0;padding:24px;}}
h1,h2,h3{{color:#f8fafc;margin-top:0;}}
.card{{background:#111827;border:1px solid #1f2937;border-radius:12px;padding:20px;margin-bottom:24px;overflow-x:auto;}}
table{{width:100%;border-collapse:collapse;font-size:13px;}}
th,td{{padding:7px 8px;border-bottom:1px solid #1f2937;text-align:left;white-space:nowrap;}}
th{{background:#1e293b;color:#cbd5e1;}}
.sig{{color:#fbbf24;font-weight:700;}}
.muted{{color:#94a3b8;font-size:11px;}}
</style></head><body>
<h1>2⁴ Full-Factorial Lifter Balance Study</h1>
<p class="muted">Completed {len(completed)}/15 permutations (+ Baseline HEAD = {len(rows)}/16 cells) · Full-depth GA (45–60 kg, 6 gens, pop 24, 8 final bouts) + Top-5 &amp; All-Finalists Cross-Ruleset Tournaments</p>
<div class="card">
<h2>1. Ranked Leaderboard (by Weapon Win% Std Dev — lower = tighter balance)</h2>
<table>
<tr><th>#</th><th>Variant</th><th>Std Dev</th><th>Spread</th><th>Top3−Bot3</th><th>≥80/&lt;50</th><th>Four-Bar (Cross Δ)</th><th>Lifter Claw (Cross Δ)</th><th>12 Non-Lifters</th><th>Top-5 Shift</th><th>All-Fin Shift</th></tr>
{''.join(rank_trs)}
</table>
</div>
<div class="card">
<h2>2. Main Effects (Average Marginal Effect of Enabling Each Factor)</h2>
<table>
<tr><th>Factor</th><th>Std Dev Δ</th><th>Spread Δ</th><th>Top3−Bot3 Δ</th><th>Four-Bar GA Δ</th><th>Lifter Claw GA Δ</th><th>12 Non-Lifters Δ</th><th>Four-Bar Cross Δ</th><th>Lifter Claw Cross Δ</th></tr>
{''.join(me_trs)}
</table>
</div>
<div class="card">
<h2>3. 14-Weapon Home GA Win% Heatmap Across All 16 Rulesets</h2>
<p class="muted">Red ≥80% (too dominant) · Green 70–79% · Blue 55–69% · Slate 45–54% · Purple &lt;45% (underpowered)</p>
<table>{w_hdr}{''.join(w_trs)}</table>
</div>
</body></html>"""
    (out_root / "factorial_report.html").write_text(html_doc, encoding="utf-8")
    return master


def main() -> None:
    parser = argparse.ArgumentParser(description="Run 2^4 full-factorial lifter balance A/B study")
    parser.add_argument("--only", nargs="+", default=None, help="Optional subset of combo codes (e.g. R F W A RFWA)")
    parser.add_argument("--classes", type=int, nargs="+", default=[45, 50, 55, 60])
    parser.add_argument("--generations", type=int, default=6)
    parser.add_argument("--pop-size", type=int, default=24)
    parser.add_argument("--bouts", type=int, default=2)
    parser.add_argument("--final-bouts", type=int, default=8)
    parser.add_argument("--cross-top-k", type=int, default=5)
    parser.add_argument("--cross-bouts", type=int, default=12)
    parser.add_argument("--all-finalists-bouts", type=int, default=4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--baseline-ga", type=str, default=str(DEFAULT_BASELINE_GA))
    parser.add_argument("--out-root", type=str, default=str(DEFAULT_OUT_ROOT))
    parser.add_argument("--force", action="store_true", help="Re-run even if ab_comparison.json already exists")
    parser.add_argument("--report-only", action="store_true", help="Only rebuild master factorial report from existing outputs")
    args = parser.parse_args()

    out_root = Path(args.out_root).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    spec_paths = write_all_specs()
    workers = args.workers or max(1, os.cpu_count() or 8)

    if args.report_only:
        build_master_reports(out_root)
        print(f"Rebuilt master reports in {out_root}")
        return

    combos = args.only if args.only else all_non_empty_combos()
    t_start = time.time()
    print(f"=== Starting 2^4 Lifter Balance Factorial Study ({len(combos)} variants, workers={workers}) ===", flush=True)
    print(f"Baseline GA reused from: {args.baseline_ga}", flush=True)

    for idx, code in enumerate(combos, 1):
        comp_path = out_root / code / "ab_comparison.json"
        if comp_path.exists() and not args.force:
            existing = json.loads(comp_path.read_text(encoding="utf-8"))
            if existing.get("all_finalists_cross"):
                print(f"[{idx}/{len(combos)}] Skipping {code} (already completed with all_finalists_cross)", flush=True)
                continue

        spec_path = spec_paths[code]
        t0 = time.time()
        print(f"\n[{idx}/{len(combos)}] >>> Running Variant {code}: {FACTOR_DESCRIPTIONS if len(code)==0 else ' + '.join(FACTOR_DESCRIPTIONS[c] for c in code)}", flush=True)
        cmd = [
            sys.executable, "-u", str(REPO_ROOT / "scripts" / "ab_test_rules.py"),
            "--name", code,
            "--spec", str(spec_path),
            "--reuse-a", str(Path(args.baseline_ga).resolve()),
            "--eval", "ga",
            "--classes", *[str(c) for c in args.classes],
            "--generations", str(args.generations),
            "--pop-size", str(args.pop_size),
            "--bouts", str(args.bouts),
            "--final-bouts", str(args.final_bouts),
            "--cross-top-k", str(args.cross_top_k),
            "--cross-bouts", str(args.cross_bouts),
            "--all-finalists-bouts", str(args.all_finalists_bouts),
            "--seed", str(args.seed),
            "--workers", str(workers),
            "--out-root", str(out_root),
        ]
        proc = subprocess.run(cmd, cwd=str(REPO_ROOT))
        if proc.returncode != 0:
            raise RuntimeError(f"Variant {code} failed with exit code {proc.returncode}")
        dt = time.time() - t0
        elapsed = (time.time() - t_start) / 60.0
        print(f"[{idx}/{len(combos)}] <<< Completed Variant {code} in {dt/60.0:.1f} min (total elapsed {elapsed:.1f} min)", flush=True)

        # Incrementally rebuild master factorial report after every variant!
        build_master_reports(out_root)

    build_master_reports(out_root)
    print(f"\n=== ALL {len(combos)} VARIANTS COMPLETE in {(time.time() - t_start)/60.0:.1f} min ===", flush=True)
    print(f"Master Markdown: {out_root / 'factorial_summary.md'}", flush=True)
    print(f"Master HTML:     {out_root / 'factorial_report.html'}", flush=True)
    print(f"Master JSON:     {out_root / 'factorial_results.json'}", flush=True)


if __name__ == "__main__":
    main()
