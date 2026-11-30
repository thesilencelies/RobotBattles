"""
robot_evolution.py

Evolutionary Combat Optimization and Tournament Engine for Robot Battles.
Iterates on 20 combat robots (10 in Weight 45, 10 in Weight 50) across
distinct styles against peer robots and the 7 baseline automata.
Generates an interactive visualized HTML report with physical layouts,
objectives, parts breakdowns, and full head-to-head matchup matrices.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import os
import random
import sys
import time
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from builder.server.data import (
    CARD_HEIGHT_MM,
    CARD_WIDTH_MM,
    CHASSIS_TEMPLATES,
    compute_card_box,
    load_all_cards,
    parse_robot_csv,
    read_saved_robot,
    serialize_robot_csv,
)
from playtest.engine.automata import (
    ARCHETYPE_TABLES,
    AUTOMATA_ARCHETYPES,
    compute_automaton_action_plan,
    get_automaton_action,
    roll_d6,
)
from playtest.engine.match import build_robot_state, create_match, execute_turn
from playtest.engine.types import MatchState, RobotState
from scripts.automata_definitions import GENERATED_ARCHETYPE_TABLES
from scripts.generate_all_blueprints import get_blueprints
from scripts.robot_builder_util import CardPlacement, RobotBlueprint, build_and_validate_robot

BASELINE_AUTOMATA = [
    "Beater_wide",
    "Billet_HammerSaw",
    "Chonk",
    "Nightwing_wide",
    "Sparrow_crusher",
    "Vyper_flipper",
    "Vyper_Spinner",
]

@dataclass
class MatchResult:
    bot_a: str
    bot_b: str
    winner: Optional[str]
    win_reason: str
    rounds: int
    damage_dealt_a: int
    damage_dealt_b: int
    destroyed_a: int
    destroyed_b: int
    is_ko: bool

@dataclass
class RobotStats:
    name: str
    weight_class: int
    style: str
    matches: int = 0
    wins: int = 0
    losses: int = 0
    draws: int = 0
    ko_wins: int = 0
    total_damage_dealt: int = 0
    total_damage_taken: int = 0
    total_rounds_survived: int = 0
    head_to_head: Dict[str, Dict[str, int]] = field(default_factory=lambda: defaultdict(lambda: {"wins": 0, "losses": 0, "draws": 0, "matches": 0}))

    @property
    def win_pct(self) -> float:
        return (self.wins / self.matches * 100) if self.matches > 0 else 0.0

    @property
    def ko_pct(self) -> float:
        return (self.ko_wins / self.wins * 100) if self.wins > 0 else 0.0

    @property
    def avg_damage_dealt(self) -> float:
        return (self.total_damage_dealt / self.matches) if self.matches > 0 else 0.0

    @property
    def avg_damage_taken(self) -> float:
        return (self.total_damage_taken / self.matches) if self.matches > 0 else 0.0

    @property
    def avg_rounds(self) -> float:
        return (self.total_rounds_survived / self.matches) if self.matches > 0 else 0.0


def simulate_single_match(
    csv_a: str,
    name_a: str,
    csv_b: str,
    name_b: str,
    max_rounds: int = 20,
) -> MatchResult:
    """Runs a complete autonomous match between two robots."""
    match = create_match(
        player_csv=csv_a,
        automaton_name=name_b,
        player_name=name_a,
        max_rounds=max_rounds,
    )

    for r in range(1, max_rounds + 1):
        if match.phase == "game_over":
            break

        # Bot A autonomous planning
        roll_a = roll_d6()
        act_a = get_automaton_action(name_a, match.player_robot, roll_a, opponent=match.automaton_robot)
        choice_a = compute_automaton_action_plan(match.player_robot, match.automaton_robot, act_a)

        # Bot B plans inside execute_turn using get_automaton_action
        execute_turn(match, player_choice=choice_a)

    # Outcome evaluation
    if match.winner == "player":
        winner_name = name_a
    elif match.winner == "automaton":
        winner_name = name_b
    else:
        winner_name = None

    p_bot = match.player_robot
    a_bot = match.automaton_robot

    dest_a = sum(1 for c in p_bot.components.values() if c.is_destroyed)
    dest_b = sum(1 for c in a_bot.components.values() if c.is_destroyed)
    dmg_a = sum(c.max_durability - c.current_durability for c in p_bot.components.values())
    dmg_b = sum(c.max_durability - c.current_durability for c in a_bot.components.values())

    is_ko = (match.round < max_rounds) or ("knocked out" in (match.win_reason or "").lower()) or ("immobilized" in (match.win_reason or "").lower())

    return MatchResult(
        bot_a=name_a,
        bot_b=name_b,
        winner=winner_name,
        win_reason=match.win_reason or "Match completed",
        rounds=match.round,
        damage_dealt_a=dmg_b,
        damage_dealt_b=dmg_a,
        destroyed_a=dest_a,
        destroyed_b=dest_b,
        is_ko=is_ko,
    )


def run_tournament(
    robot_csvs: Dict[str, str],
    robot_meta: Dict[str, Dict[str, Any]],
    matches_per_pair: int = 3,
    max_rounds: int = 20,
) -> Tuple[Dict[str, RobotStats], List[MatchResult]]:
    """Runs round-robin tournament across all robot CSVs."""
    names = list(robot_csvs.keys())
    stats: Dict[str, RobotStats] = {}
    for n in names:
        meta = robot_meta.get(n, {})
        stats[n] = RobotStats(
            name=n,
            weight_class=meta.get("weight_limit", 45),
            style=meta.get("style", "Mixed"),
        )

    all_results: List[MatchResult] = []
    total_pairs = (len(names) * (len(names) - 1)) // 2
    print(f"Executing round-robin tournament: {len(names)} robots ({total_pairs} pairings, {total_pairs * matches_per_pair} total bouts)...")

    bout_count = 0
    t0 = time.time()

    for i in range(len(names)):
        name_a = names[i]
        csv_a = robot_csvs[name_a]
        for j in range(i + 1, len(names)):
            name_b = names[j]
            csv_b = robot_csvs[name_b]

            for bout in range(matches_per_pair):
                res = simulate_single_match(csv_a, name_a, csv_b, name_b, max_rounds=max_rounds)
                all_results.append(res)
                bout_count += 1

                sa = stats[name_a]
                sb = stats[name_b]

                sa.matches += 1
                sb.matches += 1
                sa.total_damage_dealt += res.damage_dealt_a
                sa.total_damage_taken += res.damage_dealt_b
                sb.total_damage_dealt += res.damage_dealt_b
                sb.total_damage_taken += res.damage_dealt_a
                sa.total_rounds_survived += res.rounds
                sb.total_rounds_survived += res.rounds

                h_ab = sa.head_to_head[name_b]
                h_ba = sb.head_to_head[name_a]
                h_ab["matches"] += 1
                h_ba["matches"] += 1

                if res.winner == name_a:
                    sa.wins += 1
                    sb.losses += 1
                    h_ab["wins"] += 1
                    h_ba["losses"] += 1
                    if res.is_ko:
                        sa.ko_wins += 1
                elif res.winner == name_b:
                    sb.wins += 1
                    sa.losses += 1
                    h_ba["wins"] += 1
                    h_ab["losses"] += 1
                    if res.is_ko:
                        sb.ko_wins += 1
                else:
                    sa.draws += 1
                    sb.draws += 1
                    h_ab["draws"] += 1
                    h_ba["draws"] += 1

    t1 = time.time()
    print(f"Completed {bout_count} bouts in {t1 - t0:.2f}s ({bout_count / (t1 - t0):.1f} bouts/sec).")
    return stats, all_results


def generate_svg_layout(robot_dict: Dict[str, Any]) -> str:
    """Generates inline SVG diagram of placed cards on the chassis sheet."""
    tpl_name = robot_dict.get("chassis_template", "Square")
    tpl = CHASSIS_TEMPLATES.get(tpl_name, CHASSIS_TEMPLATES["Square"])
    pts_str = " ".join(f"{p[0]},{p[1]}" for p in tpl["points"])

    svg_parts = [
        f'<svg viewBox="0 0 420 297" class="w-full h-auto max-h-64 border rounded bg-slate-900 border-slate-700 shadow-inner">',
        f'<polygon points="{pts_str}" fill="rgba(30, 41, 59, 0.7)" stroke="#475569" stroke-width="2" stroke-dasharray="4 2"/>',
        f'<line x1="210" y1="10" x2="210" y2="285" stroke="rgba(100, 116, 139, 0.4)" stroke-width="1" stroke-dasharray="2 2"/>',
    ]

    color_map = {
        "weapon": "#ef4444",
        "motor": "#3b82f6",
        "battery": "#10b981",
        "wheel": "#06b6d4",
        "armor": "#f59e0b",
        "servo": "#8b5cf6",
        "component": "#64748b",
    }

    for p in robot_dict.get("parts", []):
        x, y = p["x"], p["y"]
        rot = p.get("rotation", 0)
        w, h = (CARD_HEIGHT_MM, CARD_WIDTH_MM) if rot in (90, 270) else (CARD_WIDTH_MM, CARD_HEIGHT_MM)

        cname = p["name"].lower()
        ctype = p.get("card_type", "component").lower()
        if ctype == "weapon":
            col = color_map["weapon"]
        elif "motor" in cname:
            col = color_map["motor"]
        elif "servo" in cname:
            col = color_map["servo"]
        elif "wheel" in cname or "tires" in cname:
            col = color_map["wheel"]
        elif "galaxy" in cname or "tattu" in cname or "battery" in cname:
            col = color_map["battery"]
        elif "wedge" in cname or "plate" in cname or "armor" in cname or "horns" in cname or "forks" in cname:
            col = color_map["armor"]
        else:
            col = color_map["component"]

        name_trunc = p["name"][:10]
        svg_parts.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{col}" fill-opacity="0.75" stroke="#ffffff" stroke-width="0.8" rx="2"/>'
        )
        svg_parts.append(
            f'<text x="{x + w/2}" y="{y + h/2 + 2}" font-size="5" font-weight="bold" fill="#ffffff" text-anchor="middle" pointer-events="none">{name_trunc}</text>'
        )

    svg_parts.append('</svg>')
    return "".join(svg_parts)


def build_html_report(
    robot_meta: Dict[str, Dict[str, Any]],
    stats: Dict[str, RobotStats],
    all_results: List[MatchResult],
    output_path: Path,
) -> None:
    """Generates rich interactive HTML report."""
    sorted_bots = sorted(stats.values(), key=lambda s: (s.win_pct, s.wins, s.avg_damage_dealt), reverse=True)
    all_names = [b.name for b in sorted_bots]

    # Pre-render cross-table
    cross_table_rows = []
    for bot_a in sorted_bots:
        row_cells = [f'<td class="sticky left-0 bg-slate-800 text-slate-200 font-bold px-3 py-2 border-b border-slate-700 whitespace-nowrap">{bot_a.name}</td>']
        for bot_b_name in all_names:
            if bot_a.name == bot_b_name:
                row_cells.append('<td class="bg-slate-900 border-b border-slate-700 text-center text-slate-600">-</td>')
            else:
                h = bot_a.head_to_head.get(bot_b_name, {"wins": 0, "losses": 0, "draws": 0, "matches": 0})
                w, l, d = h["wins"], h["losses"], h["draws"]
                tot = h["matches"]
                if tot == 0:
                    row_cells.append('<td class="border-b border-slate-700 text-center text-slate-600">0-0</td>')
                else:
                    win_rate = (w / tot) * 100
                    if win_rate > 50:
                        bg_cls = "bg-emerald-950 text-emerald-300 font-semibold"
                    elif win_rate < 50:
                        bg_cls = "bg-rose-950 text-rose-300 font-semibold"
                    else:
                        bg_cls = "bg-amber-950 text-amber-300 font-semibold"
                    row_cells.append(f'<td class="{bg_cls} border-b border-slate-700 text-center text-xs px-2 py-1">{w}-{l}{f"-{d}" if d else ""}</td>')
        cross_table_rows.append(f'<tr class="hover:bg-slate-750 transition-colors">{" ".join(row_cells)}</tr>')

    # Pre-render robot cards
    robot_cards_html = []
    for s in sorted_bots:
        meta = robot_meta.get(s.name, {})
        style_color = {
            "Fast": "text-cyan-400 bg-cyan-950/60 border-cyan-800",
            "All Offense": "text-red-400 bg-red-950/60 border-red-800",
            "Heavy Defence": "text-amber-400 bg-amber-950/60 border-amber-800",
            "Mixed": "text-purple-400 bg-purple-950/60 border-purple-800",
            "Control/Grappler": "text-emerald-400 bg-emerald-950/60 border-emerald-800",
        }.get(meta.get("style", "Mixed"), "text-slate-400 bg-slate-900 border-slate-700")

        parts_rows = []
        for p in meta.get("parts", []):
            parts_rows.append(
                f'<tr class="border-b border-slate-800 text-xs hover:bg-slate-800/40">'
                f'<td class="py-1 px-2 font-mono text-slate-400">#{p["id"]}</td>'
                f'<td class="py-1 px-2 font-medium text-slate-200">{p["name"]}</td>'
                f'<td class="py-1 px-2 text-slate-400">Dur: {p["durability"]} | Abs: {p["absorption"]}</td>'
                f'<td class="py-1 px-2 font-mono text-slate-400">({p["x"]:.0f}, {p["y"]:.0f})</td>'
                f'<td class="py-1 px-2 text-slate-400">{p["keywords"] or "-"}</td>'
                f'</tr>'
            )

        table_rows = []
        tbl = meta.get("action_table", {})
        for condition, rows in tbl.items():
            table_rows.append(f'<div class="mt-2 text-xs font-semibold uppercase tracking-wider text-slate-400">Condition: {condition}</div>')
            table_rows.append('<table class="w-full text-xs text-left text-slate-300 mt-1 mb-2 border border-slate-800 rounded"><thead class="bg-slate-800/80 text-slate-400 font-mono"><tr><th class="p-1">D6 Roll</th><th class="p-1">Action</th></tr></thead><tbody>')
            for r in rows:
                r_range = str(r["roll_min"]) if r["roll_min"] == r["roll_max"] else f"{r['roll_min']}-{r['roll_max']}"
                table_rows.append(f'<tr class="border-t border-slate-800"><td class="p-1 font-mono">{r_range}</td><td class="p-1 font-bold text-amber-300">{r["action"]}</td></tr>')
            table_rows.append('</tbody></table>')

        svg_layout = generate_svg_layout(meta)

        robot_cards_html.append(f"""
        <div class="bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-xl mb-8 transition-all hover:border-slate-700" id="card-{s.name}">
            <div class="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4 mb-4">
                <div class="flex items-center gap-3">
                    <h3 class="text-2xl font-black text-slate-100 tracking-tight">{s.name}</h3>
                    <span class="px-2.5 py-1 text-xs font-bold rounded-full border {style_color}">{meta.get('style', 'Mixed')}</span>
                    <span class="px-2.5 py-1 text-xs font-bold rounded-full bg-slate-800 text-slate-300 border border-slate-700">Limit: {meta.get('weight_limit', 45)} pts (Actual: {meta.get('actual_weight', 45)})</span>
                </div>
                <div class="flex items-center gap-6 text-sm">
                    <div class="text-center"><div class="text-xs text-slate-400 uppercase font-semibold">Record</div><div class="font-mono font-bold text-emerald-400 text-lg">{s.wins}W - {s.losses}L - {s.draws}D</div></div>
                    <div class="text-center"><div class="text-xs text-slate-400 uppercase font-semibold">Win Rate</div><div class="font-mono font-bold text-blue-400 text-lg">{s.win_pct:.1f}%</div></div>
                    <div class="text-center"><div class="text-xs text-slate-400 uppercase font-semibold">KO Rate</div><div class="font-mono font-bold text-purple-400 text-lg">{s.ko_pct:.1f}%</div></div>
                    <div class="text-center"><div class="text-xs text-slate-400 uppercase font-semibold">Avg Dmg Dealt</div><div class="font-mono font-bold text-rose-400 text-lg">{s.avg_damage_dealt:.1f}</div></div>
                </div>
            </div>

            <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
                <!-- Left Column: Tactical Objectives & Schematic Layout -->
                <div class="lg:col-span-5 flex flex-col gap-4">
                    <div class="bg-slate-800/50 p-4 rounded-lg border border-slate-800">
                        <h4 class="text-xs font-bold uppercase tracking-wider text-slate-400 mb-1">Tactical Objectives & Combat Role</h4>
                        <p class="text-sm text-slate-300 leading-relaxed">{meta.get('objectives', 'Standard combat robot tactics.')}</p>
                        <div class="mt-3 pt-3 border-t border-slate-700/60 flex items-center justify-between text-xs text-slate-400">
                            <span>Chassis: <strong class="text-slate-200">{meta.get('chassis', 'Chassis')}</strong></span>
                            <span>Drive: <strong class="text-cyan-300">{meta.get('left_drive_max', 0)}L / {meta.get('right_drive_max', 0)}R</strong></span>
                            <span>Archetype: <strong class="text-amber-300">{meta.get('automata_style', 'Standard')}</strong></span>
                        </div>
                    </div>
                    <div>
                        <div class="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2 flex items-center justify-between">
                            <span>Card Layout Schematic (A3 Sheet)</span>
                            <span class="text-[10px] text-slate-500 font-mono">Red=Weapon, Blue=Motor, Green=Battery, Cyan=Wheel, Orange=Armor</span>
                        </div>
                        {svg_layout}
                    </div>
                </div>

                <!-- Middle Column: Automata Action Tables -->
                <div class="lg:col-span-3 bg-slate-800/30 p-4 rounded-lg border border-slate-800 flex flex-col">
                    <h4 class="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2">Automata Action Decisions</h4>
                    <div class="overflow-y-auto max-h-80 pr-1">
                        {' '.join(table_rows)}
                    </div>
                </div>

                <!-- Right Column: Parts Bill of Materials -->
                <div class="lg:col-span-4 bg-slate-800/30 p-4 rounded-lg border border-slate-800 flex flex-col">
                    <h4 class="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2">Parts Roster ({len(meta.get('parts', []))} components)</h4>
                    <div class="overflow-y-auto max-h-80">
                        <table class="w-full text-left border-collapse">
                            <thead class="bg-slate-800 text-[10px] uppercase font-bold text-slate-400 sticky top-0">
                                <tr>
                                    <th class="py-1 px-2">ID</th>
                                    <th class="py-1 px-2">Component</th>
                                    <th class="py-1 px-2">Stats</th>
                                    <th class="py-1 px-2">Coord</th>
                                    <th class="py-1 px-2">Keywords</th>
                                </tr>
                            </thead>
                            <tbody>
                                {' '.join(parts_rows)}
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
        </div>
        """)

    html_doc = f"""<!DOCTYPE html>
<html lang="en" class="dark">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Robot Battles - Evolutionary Optimization & Matchup Analysis</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        body {{ background-color: #0b0f17; color: #cbd5e1; font-family: ui-sans-serif, system-ui, -apple-system, sans-serif; }}
        .custom-scroll::-webkit-scrollbar {{ width: 6px; height: 6px; }}
        .custom-scroll::-webkit-scrollbar-track {{ background: #0f172a; }}
        .custom-scroll::-webkit-scrollbar-thumb {{ background: #334155; border-radius: 3px; }}
    </style>
</head>
<body class="p-6 lg:p-10 max-w-7xl mx-auto custom-scroll">
    <!-- Header -->
    <header class="mb-10 pb-6 border-b border-slate-800 flex flex-wrap items-center justify-between gap-6">
        <div>
            <div class="flex items-center gap-3">
                <span class="text-3xl">🤖⚔️</span>
                <h1 class="text-4xl font-extrabold text-white tracking-tight">Robot Battles Optimization Report</h1>
            </div>
            <p class="text-slate-400 mt-2 text-sm max-w-3xl leading-relaxed">
                Evolutionary performance report and head-to-head field analysis for 20 newly synthesized combat robots
                across Weight Limits 45 and 50 (Fast, All Offense, Heavy Defence, Mixed, Control/Grappler) tested in
                exhaustive round-robin combat against peer robots and the 7 baseline automata.
            </p>
        </div>
        <div class="flex gap-4">
            <div class="bg-slate-800/80 border border-slate-700 px-4 py-3 rounded-xl text-center">
                <div class="text-xs text-slate-400 uppercase font-bold">Field Size</div>
                <div class="text-2xl font-black text-cyan-400 font-mono">27 Robots</div>
            </div>
            <div class="bg-slate-800/80 border border-slate-700 px-4 py-3 rounded-xl text-center">
                <div class="text-xs text-slate-400 uppercase font-bold">Bouts Simulated</div>
                <div class="text-2xl font-black text-amber-400 font-mono">{len(all_results)}</div>
            </div>
            <div class="bg-slate-800/80 border border-slate-700 px-4 py-3 rounded-xl text-center">
                <div class="text-xs text-slate-400 uppercase font-bold">Weight Classes</div>
                <div class="text-2xl font-black text-purple-400 font-mono">45 & 50</div>
            </div>
        </div>
    </header>

    <!-- Navigation / Table of Contents -->
    <div class="bg-slate-900 border border-slate-800 rounded-xl p-4 mb-8 flex flex-wrap items-center gap-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
        <span>Jump to:</span>
        <a href="#standings" class="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-200 hover:bg-slate-700 transition-colors">Tournament Standings</a>
        <a href="#matrix" class="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-200 hover:bg-slate-700 transition-colors">Head-to-Head Cross-Table</a>
        <a href="#showcase" class="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-200 hover:bg-slate-700 transition-colors">Robot Showcase & Schematics</a>
    </div>

    <!-- Section 1: Tournament Standings Table -->
    <section id="standings" class="mb-12">
        <div class="flex items-center justify-between mb-4">
            <h2 class="text-xl font-bold text-white flex items-center gap-2">🏆 Overall Field Standings</h2>
            <span class="text-xs text-slate-400">Ranked by Win % then Total Wins</span>
        </div>
        <div class="overflow-x-auto bg-slate-900 border border-slate-800 rounded-xl shadow-lg">
            <table class="w-full text-left text-sm border-collapse">
                <thead class="bg-slate-800/90 text-xs font-bold uppercase tracking-wider text-slate-400 border-b border-slate-700">
                    <tr>
                        <th class="py-3 px-4">Rank</th>
                        <th class="py-3 px-4">Robot</th>
                        <th class="py-3 px-4">Class</th>
                        <th class="py-3 px-4">Style</th>
                        <th class="py-3 px-4 text-center">Matches</th>
                        <th class="py-3 px-4 text-center">W - L - D</th>
                        <th class="py-3 px-4 text-right">Win %</th>
                        <th class="py-3 px-4 text-right">KO %</th>
                        <th class="py-3 px-4 text-right">Avg Dmg Dealt</th>
                        <th class="py-3 px-4 text-right">Avg Dmg Taken</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-slate-800/80 font-mono text-xs">
    """

    for rank, s in enumerate(sorted_bots, 1):
        meta = robot_meta.get(s.name, {})
        is_gen = not (s.name in BASELINE_AUTOMATA)
        tag = "<span class='text-cyan-400 ml-1 text-[10px] uppercase font-sans font-bold bg-cyan-950 px-1.5 py-0.5 rounded'>Gen</span>" if is_gen else "<span class='text-amber-400 ml-1 text-[10px] uppercase font-sans font-bold bg-amber-950 px-1.5 py-0.5 rounded'>Base</span>"
        html_doc += f"""
                    <tr class="hover:bg-slate-800/50 transition-colors">
                        <td class="py-3 px-4 font-bold text-slate-500">#{rank}</td>
                        <td class="py-3 px-4 font-sans font-bold text-slate-200 text-sm"><a href="#card-{s.name}" class="hover:text-cyan-400 hover:underline">{s.name}</a> {tag}</td>
                        <td class="py-3 px-4 text-slate-400">{meta.get('weight_limit', 45)} pts</td>
                        <td class="py-3 px-4 font-sans text-slate-300">{meta.get('style', 'Mixed')}</td>
                        <td class="py-3 px-4 text-center text-slate-400">{s.matches}</td>
                        <td class="py-3 px-4 text-center font-bold text-slate-200">{s.wins} - {s.losses} - {s.draws}</td>
                        <td class="py-3 px-4 text-right font-bold text-blue-400">{s.win_pct:.1f}%</td>
                        <td class="py-3 px-4 text-right font-bold text-purple-400">{s.ko_pct:.1f}%</td>
                        <td class="py-3 px-4 text-right text-emerald-400 font-bold">{s.avg_damage_dealt:.1f}</td>
                        <td class="py-3 px-4 text-right text-rose-400 font-bold">{s.avg_damage_taken:.1f}</td>
                    </tr>
        """

    html_doc += f"""
                </tbody>
            </table>
        </div>
    </section>

    <!-- Section 2: Head-to-Head Cross Table Matrix -->
    <section id="matrix" class="mb-12">
        <div class="flex items-center justify-between mb-4">
            <h2 class="text-xl font-bold text-white flex items-center gap-2">⚔️ Complete Head-to-Head Matchup Matrix</h2>
            <div class="flex items-center gap-4 text-xs font-mono">
                <span class="flex items-center gap-1.5"><span class="w-3 h-3 bg-emerald-950 border border-emerald-700 rounded"></span> Win Rate &gt; 50%</span>
                <span class="flex items-center gap-1.5"><span class="w-3 h-3 bg-rose-950 border border-rose-700 rounded"></span> Win Rate &lt; 50%</span>
                <span class="flex items-center gap-1.5"><span class="w-3 h-3 bg-amber-950 border border-amber-700 rounded"></span> Even (50%)</span>
            </div>
        </div>
        <div class="overflow-x-auto bg-slate-900 border border-slate-800 rounded-xl shadow-lg custom-scroll">
            <table class="w-full text-xs text-left border-collapse font-mono">
                <thead class="bg-slate-800 text-slate-400 text-[10px] uppercase font-bold sticky top-0">
                    <tr>
                        <th class="p-3 sticky left-0 bg-slate-800 z-10">Robot</th>
                        {' '.join(f'<th class="p-2 text-center whitespace-nowrap">{n[:7]}</th>' for n in all_names)}
                    </tr>
                </thead>
                <tbody>
                    {' '.join(cross_table_rows)}
                </tbody>
            </table>
        </div>
    </section>

    <!-- Section 3: Robot Showcase & Schematics -->
    <section id="showcase" class="mb-12">
        <div class="flex items-center justify-between mb-6">
            <div>
                <h2 class="text-xl font-bold text-white flex items-center gap-2">🔍 Detailed Robot Profiles & Schematics</h2>
                <p class="text-xs text-slate-400 mt-1">Tactical objectives, complete components breakdown, automata action tables, and physical card placement schematics.</p>
            </div>
        </div>
        {' '.join(robot_cards_html)}
    </section>

    <footer class="pt-8 mt-12 border-t border-slate-800 text-center text-xs text-slate-500">
        Generated by Robot Battles Automated Combat Engine &bull; {time.strftime('%Y-%m-%d %H:%M:%S')}
    </footer>
</body>
</html>"""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_doc)
    print(f"Generated HTML Visualized Report at: {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Robot Battles Evolutionary Tournament and Visualized Report")
    parser.add_argument("--bouts", type=int, default=3, help="Bouts per robot pairing (default: 3)")
    parser.add_argument("--rounds", type=int, default=20, help="Max rounds per match (default: 20)")
    parser.add_argument("--output", type=str, default="scripts/output/robot_evolution_report.html", help="HTML report output path")
    args = parser.parse_args()

    # Load metadata and CSVs
    json_path = REPO_ROOT / "automata" / "generated_automata.json"
    with open(json_path, "r", encoding="utf-8") as f:
        gen_meta_list = json.load(f)

    robot_meta: Dict[str, Dict[str, Any]] = {}
    robot_csvs: Dict[str, str] = {}

    # 1. Add generated robots
    for m in gen_meta_list:
        name = m["name"]
        csv_txt = read_saved_robot(name)
        if csv_txt:
            robot_meta[name] = m
            robot_csvs[name] = csv_txt

    # 2. Add baseline automata
    catalog = load_all_cards()
    for bname in BASELINE_AUTOMATA:
        csv_txt = read_saved_robot(bname)
        if csv_txt:
            robot_csvs[bname] = csv_txt
            p = parse_robot_csv(csv_txt)
            ch = p.get("chassis", {})
            state = build_robot_state(csv_txt, bname.lower(), bname, (200, 200, 0), catalog)
            parts = []
            for cid, comp in state.components.items():
                parts.append({
                    "id": cid,
                    "name": comp.name,
                    "card_type": comp.card_type,
                    "durability": comp.max_durability,
                    "absorption": comp.absorption,
                    "x": comp.x,
                    "y": comp.y,
                    "rotation": comp.rotation,
                    "keywords": comp.keywords,
                })
            arch = AUTOMATA_ARCHETYPES.get(bname.lower(), "Balanced")
            robot_meta[bname] = {
                "name": bname,
                "chassis": ch.get("name", "Chassis"),
                "chassis_template": ch.get("template", "Square"),
                "weight_limit": state.total_weight,
                "actual_weight": state.total_weight,
                "style": "Baseline Automata",
                "objectives": f"Baseline human-designed combat robot executing the canonical {arch} automata flowchart.",
                "automata_style": arch,
                "action_table": ARCHETYPE_TABLES.get(arch, {}),
                "left_drive_max": state.left_drive_max,
                "right_drive_max": state.right_drive_max,
                "parts": parts,
            }

    print(f"Loaded {len(robot_csvs)} combat robots into tournament pool.")

    # Run tournament
    stats, all_results = run_tournament(
        robot_csvs=robot_csvs,
        robot_meta=robot_meta,
        matches_per_pair=args.bouts,
        max_rounds=args.rounds,
    )

    # Save results JSON
    res_json_path = REPO_ROOT / "scripts" / "output" / "tournament_results.json"
    res_json_path.parent.mkdir(parents=True, exist_ok=True)
    with open(res_json_path, "w", encoding="utf-8") as f:
        json.dump({
            "total_bouts": len(all_results),
            "standings": [
                {
                    "rank": idx + 1,
                    "name": s.name,
                    "weight_class": s.weight_class,
                    "style": s.style,
                    "matches": s.matches,
                    "wins": s.wins,
                    "losses": s.losses,
                    "draws": s.draws,
                    "win_pct": round(s.win_pct, 1),
                    "ko_pct": round(s.ko_pct, 1),
                    "avg_damage_dealt": round(s.avg_damage_dealt, 1),
                    "avg_damage_taken": round(s.avg_damage_taken, 1),
                }
                for idx, s in enumerate(sorted(stats.values(), key=lambda x: (x.win_pct, x.wins), reverse=True))
            ]
        }, f, indent=2)

    # Generate HTML report
    out_html = Path(args.output)
    if not out_html.is_absolute():
        out_html = REPO_ROOT / out_html
    build_html_report(robot_meta, stats, all_results, out_html)


if __name__ == "__main__":
    main()
