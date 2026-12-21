"""
robot_evolution.py

Evolutionary Combat Optimization and Weight-Class Tournament Engine for Robot Battles.
Runs focused round-robin tournaments per weight class:
  - Weight 45 Tournament: 10 Weight-45 generated robots + 7 human-defined baseline automata
  - Weight 50 Tournament: 10 Weight-50 generated robots + 7 human-defined baseline automata
With at least 15 matches per robot pair (default 16, alternating starting sides for zero bias).
Generates an interactive visualized HTML report with separate weight-class standings,
head-to-head matchup matrices, physical layouts, objectives, and parts breakdowns.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import html
import json
import os
import random
import sys
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from builder.server.data import (
    CARD_HEIGHT_MM,
    CARD_WIDTH_MM,
    CHASSIS_TEMPLATES,
    load_all_cards,
    parse_robot_csv,
    read_saved_robot,
)
from playtest.engine.automata import (
    ARCHETYPE_TABLES,
    AUTOMATA_ARCHETYPES,
    compute_automaton_action_plan,
    get_automaton_action,
    roll_d6,
)
from playtest.engine.combat import refresh_robot_drive_and_power, start_of_turn_spin_up
from playtest.engine.field import get_mat_board_grid
from playtest.engine.match import (
    AUTOMATON_START_POSE,
    PLAYER_START_POSE,
    build_robot_state,
    execute_turn,
)
from playtest.engine.types import CombatLogEntry, MatchState

WEIGHT_CLASSES = [45, 50, 55, 60]

BASELINE_AUTOMATA = [
    "Beater_wide",
    "Billet_HammerSaw",
    "Chonk",
    "Nightwing_wide",
    "Sparrow_crusher",
    "Vyper_flipper",
    "Vyper_Spinner",
]

# Per-process cached card catalog for multiprocessing workers
_WORKER_CATALOG: Optional[Dict[str, Any]] = None


def _get_worker_catalog() -> Dict[str, Any]:
    global _WORKER_CATALOG
    if _WORKER_CATALOG is None:
        _WORKER_CATALOG = load_all_cards()
    return _WORKER_CATALOG


@dataclass
class MatchResult:
    bot_a: str
    bot_b: str
    winner: Optional[str]
    win_reason: str
    rounds: int
    destruction_dealt_a: float
    destruction_dealt_b: float
    destroyed_a: int
    damaged_a: int
    destroyed_b: int
    damaged_b: int
    is_ko: bool


@dataclass
class RobotStats:
    name: str
    weight_class: int
    style: str
    is_baseline: bool = False
    matches: int = 0
    wins: int = 0
    losses: int = 0
    draws: int = 0
    ko_wins: int = 0
    vs_baseline_matches: int = 0
    vs_baseline_wins: int = 0
    total_destruction_dealt: float = 0.0
    total_destruction_taken: float = 0.0
    total_rounds_survived: int = 0
    head_to_head: Dict[str, Dict[str, int]] = field(
        default_factory=lambda: defaultdict(lambda: {"wins": 0, "losses": 0, "draws": 0, "matches": 0})
    )

    @property
    def win_pct(self) -> float:
        return (self.wins / self.matches * 100.0) if self.matches > 0 else 0.0

    @property
    def vs_baseline_win_pct(self) -> float:
        return (self.vs_baseline_wins / self.vs_baseline_matches * 100.0) if self.vs_baseline_matches > 0 else 0.0

    @property
    def ko_pct(self) -> float:
        return (self.ko_wins / self.wins * 100.0) if self.wins > 0 else 0.0

    @property
    def avg_destruction_dealt(self) -> float:
        return (self.total_destruction_dealt / self.matches) if self.matches > 0 else 0.0

    @property
    def avg_destruction_taken(self) -> float:
        return (self.total_destruction_taken / self.matches) if self.matches > 0 else 0.0

    @property
    def avg_rounds(self) -> float:
        return (self.total_rounds_survived / self.matches) if self.matches > 0 else 0.0


def simulate_single_match(
    csv_a: str,
    name_a: str,
    csv_b: str,
    name_b: str,
    max_rounds: int = 20,
    catalog: Optional[Dict[str, Any]] = None,
    seed: Optional[int] = None,
    arch_override_a: Optional[str] = None,
    arch_override_b: Optional[str] = None,
) -> MatchResult:
    """Runs a complete autonomous match between two robots from in-memory CSVs."""
    if seed is not None:
        random.seed(seed)

    if catalog is None:
        catalog = _get_worker_catalog()

    p_robot = build_robot_state(
        csv_text=csv_a,
        robot_id="player",
        default_name=name_a,
        start_pose=PLAYER_START_POSE,
        catalog=catalog,
    )
    a_robot = build_robot_state(
        csv_text=csv_b,
        robot_id="automaton",
        default_name=name_b,
        start_pose=AUTOMATON_START_POSE,
        catalog=catalog,
    )

    for bot in (p_robot, a_robot):
        for comp in bot.components.values():
            comp.damage_reset_this_turn = False
    if any(c.card_type == "weapon" and not c.damage_stages for c in p_robot.components.values()):
        start_of_turn_spin_up(p_robot)
    if any(c.card_type == "weapon" and not c.damage_stages for c in a_robot.components.values()):
        start_of_turn_spin_up(a_robot)

    # Temporarily apply archetype overrides if requested (used by optimizer)
    prev_a = prev_b = None
    key_a = name_a.strip().lower().replace(" ", "_")
    key_b = name_b.strip().lower().replace(" ", "_")
    if arch_override_a:
        prev_a = AUTOMATA_ARCHETYPES.get(key_a)
        AUTOMATA_ARCHETYPES[key_a] = arch_override_a
    if arch_override_b:
        prev_b = AUTOMATA_ARCHETYPES.get(key_b)
        AUTOMATA_ARCHETYPES[key_b] = arch_override_b

    try:
        match = MatchState(
            match_id=str(uuid.uuid4())[:8],
            round=1,
            max_rounds=max_rounds,
            phase="planning",
            player_robot=p_robot,
            automaton_robot=a_robot,
            automaton_type=name_b,
            log=[
                CombatLogEntry(
                    round=1,
                    phase="planning",
                    message=f"Match initialized: {p_robot.name} vs {a_robot.name} ({max_rounds} rounds max)",
                )
            ],
        )

        for _ in range(1, max_rounds + 1):
            if match.phase == "game_over":
                break

            roll_a = roll_d6()
            act_a = get_automaton_action(name_a, match.player_robot, roll_a, opponent=match.automaton_robot)
            choice_a = compute_automaton_action_plan(match.player_robot, match.automaton_robot, act_a)

            execute_turn(match, player_choice=choice_a)
    finally:
        if arch_override_a:
            if prev_a is None:
                AUTOMATA_ARCHETYPES.pop(key_a, None)
            else:
                AUTOMATA_ARCHETYPES[key_a] = prev_a
        if arch_override_b:
            if prev_b is None:
                AUTOMATA_ARCHETYPES.pop(key_b, None)
            else:
                AUTOMATA_ARCHETYPES[key_b] = prev_b

    if match.winner == "player":
        winner_name = name_a
    elif match.winner == "automaton":
        winner_name = name_b
    else:
        winner_name = None

    p_bot = match.player_robot
    a_bot = match.automaton_robot

    dest_a = sum(1 for c in p_bot.components.values() if c.is_destroyed)
    dmgd_a = sum(1 for c in p_bot.components.values() if c.is_damaged and not c.is_destroyed)
    dest_b = sum(1 for c in a_bot.components.values() if c.is_destroyed)
    dmgd_b = sum(1 for c in a_bot.components.values() if c.is_damaged and not c.is_destroyed)

    # Total destruction score: 1.0 per destroyed component, 0.5 per damaged component
    destruction_on_a = dest_a + 0.5 * dmgd_a
    destruction_on_b = dest_b + 0.5 * dmgd_b

    is_ko = (
        (match.round < max_rounds)
        or ("knocked out" in (match.win_reason or "").lower())
        or ("immobilized" in (match.win_reason or "").lower())
    )

    return MatchResult(
        bot_a=name_a,
        bot_b=name_b,
        winner=winner_name,
        win_reason=match.win_reason or "Match completed",
        rounds=match.round,
        destruction_dealt_a=destruction_on_b,
        destruction_dealt_b=destruction_on_a,
        destroyed_a=dest_a,
        damaged_a=dmgd_a,
        destroyed_b=dest_b,
        damaged_b=dmgd_b,
        is_ko=is_ko,
    )


def _simulate_pair_worker(
    args: Tuple[str, str, str, str, int, int, int, Optional[str], Optional[str]]
) -> List[MatchResult]:
    """Worker function that simulates all bouts for one robot pairing with alternating sides."""
    csv_a, name_a, csv_b, name_b, matches_per_pair, max_rounds, base_seed, arch_a, arch_b = args
    catalog = _get_worker_catalog()
    pair_results: List[MatchResult] = []

    for bout in range(matches_per_pair):
        bout_seed = base_seed + bout * 7919
        if bout % 2 == 0:
            res = simulate_single_match(
                csv_a,
                name_a,
                csv_b,
                name_b,
                max_rounds=max_rounds,
                catalog=catalog,
                seed=bout_seed,
                arch_override_a=arch_a,
                arch_override_b=arch_b,
            )
            pair_results.append(res)
        else:
            # Swap starting sides to eliminate any side/order bias, then map stats back to (A, B)
            res = simulate_single_match(
                csv_b,
                name_b,
                csv_a,
                name_a,
                max_rounds=max_rounds,
                catalog=catalog,
                seed=bout_seed,
                arch_override_a=arch_b,
                arch_override_b=arch_a,
            )
            pair_results.append(
                MatchResult(
                    bot_a=name_a,
                    bot_b=name_b,
                    winner=res.winner,
                    win_reason=res.win_reason,
                    rounds=res.rounds,
                    destruction_dealt_a=res.destruction_dealt_b,
                    destruction_dealt_b=res.destruction_dealt_a,
                    destroyed_a=res.destroyed_b,
                    damaged_a=res.damaged_b,
                    destroyed_b=res.destroyed_a,
                    damaged_b=res.damaged_a,
                    is_ko=res.is_ko,
                )
            )
    return pair_results


def run_tournament(
    robot_csvs: Dict[str, str],
    robot_meta: Dict[str, Dict[str, Any]],
    matches_per_pair: int = 16,
    max_rounds: int = 20,
    label: str = "Tournament",
    workers: Optional[int] = None,
    seed: int = 42,
    arch_overrides: Optional[Dict[str, str]] = None,
) -> Tuple[Dict[str, RobotStats], List[MatchResult]]:
    """Runs a parallelized round-robin tournament across the provided robot pool."""
    names = list(robot_csvs.keys())
    baseline_set = set(BASELINE_AUTOMATA)
    arch_overrides = arch_overrides or {}

    stats: Dict[str, RobotStats] = {}
    for n in names:
        meta = robot_meta.get(n, {})
        stats[n] = RobotStats(
            name=n,
            weight_class=meta.get("weight_limit", 45),
            style=meta.get("style", "Mixed"),
            is_baseline=(n in baseline_set),
        )

    tasks: List[Tuple[str, str, str, str, int, int, int, Optional[str], Optional[str]]] = []
    pair_idx = 0
    for i in range(len(names)):
        name_a = names[i]
        csv_a = robot_csvs[name_a]
        for j in range(i + 1, len(names)):
            name_b = names[j]
            csv_b = robot_csvs[name_b]
            pair_seed = seed + pair_idx * 100003
            tasks.append((
                csv_a,
                name_a,
                csv_b,
                name_b,
                matches_per_pair,
                max_rounds,
                pair_seed,
                arch_overrides.get(name_a),
                arch_overrides.get(name_b),
            ))
            pair_idx += 1

    total_pairs = len(tasks)
    total_bouts = total_pairs * matches_per_pair
    if workers is None:
        workers = max(1, min(os.cpu_count() or 4, 12))

    print(
        f"[{label}] Executing round-robin: {len(names)} robots "
        f"({total_pairs} pairings x {matches_per_pair} bouts = {total_bouts} total bouts, workers={workers})..."
    )

    t0 = time.time()
    all_results: List[MatchResult] = []

    if workers <= 1 or total_pairs <= 2:
        for t in tasks:
            all_results.extend(_simulate_pair_worker(t))
    else:
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
            for pair_res in ex.map(_simulate_pair_worker, tasks, chunksize=2):
                all_results.extend(pair_res)

    for res in all_results:
        sa = stats[res.bot_a]
        sb = stats[res.bot_b]

        sa.matches += 1
        sb.matches += 1
        sa.total_destruction_dealt += res.destruction_dealt_a
        sa.total_destruction_taken += res.destruction_dealt_b
        sb.total_destruction_dealt += res.destruction_dealt_b
        sb.total_destruction_taken += res.destruction_dealt_a
        sa.total_rounds_survived += res.rounds
        sb.total_rounds_survived += res.rounds

        if sb.is_baseline:
            sa.vs_baseline_matches += 1
        if sa.is_baseline:
            sb.vs_baseline_matches += 1

        h_ab = sa.head_to_head[res.bot_b]
        h_ba = sb.head_to_head[res.bot_a]
        h_ab["matches"] += 1
        h_ba["matches"] += 1

        if res.winner == res.bot_a:
            sa.wins += 1
            sb.losses += 1
            h_ab["wins"] += 1
            h_ba["losses"] += 1
            if sb.is_baseline:
                sa.vs_baseline_wins += 1
            if res.is_ko:
                sa.ko_wins += 1
        elif res.winner == res.bot_b:
            sb.wins += 1
            sa.losses += 1
            h_ba["wins"] += 1
            h_ab["losses"] += 1
            if sa.is_baseline:
                sb.vs_baseline_wins += 1
            if res.is_ko:
                sb.ko_wins += 1
        else:
            sa.draws += 1
            sb.draws += 1
            h_ab["draws"] += 1
            h_ba["draws"] += 1

    elapsed = max(0.001, time.time() - t0)
    print(f"[{label}] Completed {len(all_results)} bouts in {elapsed:.2f}s ({len(all_results) / elapsed:.1f} bouts/sec).")
    return stats, all_results


def generate_svg_layout(robot_dict: Dict[str, Any]) -> str:
    """Generates inline SVG diagram of placed cards on the chassis sheet with arena board-unit grid."""
    tpl_name = robot_dict.get("chassis_template", "Square")
    tpl = CHASSIS_TEMPLATES.get(tpl_name, CHASSIS_TEMPLATES["Square"])
    pts_str = " ".join(f"{p[0]},{p[1]}" for p in tpl["points"])
    board_grid = get_mat_board_grid(tpl_name)
    sheet_w = board_grid["sheet_w"]
    sheet_h = board_grid["sheet_h"]

    svg_parts = [
        f'<svg viewBox="0 0 {sheet_w:g} {sheet_h:g}" class="w-full h-auto max-h-64 border rounded bg-slate-900 border-slate-700 shadow-inner">',
    ]
    for tile in board_grid["occupied_tiles"]:
        svg_parts.append(
            f'<rect x="{tile["x"]:.2f}" y="{tile["y"]:.2f}" width="{tile["w"]:.2f}" height="{tile["h"]:.2f}" '
            f'fill="rgba(56, 189, 248, 0.08)" stroke="rgba(148, 163, 184, 0.45)" stroke-width="1.2"/>'
        )
    for mx in board_grid["minor_x"]:
        svg_parts.append(f'<line x1="{mx:.2f}" y1="0" x2="{mx:.2f}" y2="{sheet_h:g}" stroke="rgba(148, 163, 184, 0.22)" stroke-width="0.6" stroke-dasharray="3 3"/>')
    for my in board_grid["minor_y"]:
        svg_parts.append(f'<line x1="0" y1="{my:.2f}" x2="{sheet_w:g}" y2="{my:.2f}" stroke="rgba(148, 163, 184, 0.22)" stroke-width="0.6" stroke-dasharray="3 3"/>')
    for mx in board_grid["major_x"]:
        svg_parts.append(f'<line x1="{mx:.2f}" y1="0" x2="{mx:.2f}" y2="{sheet_h:g}" stroke="rgba(148, 163, 184, 0.55)" stroke-width="1.2"/>')
    for my in board_grid["major_y"]:
        svg_parts.append(f'<line x1="0" y1="{my:.2f}" x2="{sheet_w:g}" y2="{my:.2f}" stroke="rgba(148, 163, 184, 0.55)" stroke-width="1.2"/>')
    svg_parts.extend([
        f'<polygon points="{pts_str}" fill="rgba(30, 41, 59, 0.55)" stroke="#38bdf8" stroke-width="2" stroke-dasharray="4 2"/>',
    ])

    color_map = {
        "weapon": "#ef4444",
        "motor": "#3b82f6",
        "battery": "#10b981",
        "wheel": "#06b6d4",
        "armor": "#f59e0b",
        "servo": "#8b5cf6",
        "self_right": "#ec4899",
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
        elif "self righting" in cname:
            col = color_map["self_right"]
        elif "servo" in cname:
            col = color_map["servo"]
        elif "motor" in cname:
            col = color_map["motor"]
        elif "wheel" in cname or "tires" in cname:
            col = color_map["wheel"]
        elif "galaxy" in cname or "tattu" in cname or "battery" in cname:
            col = color_map["battery"]
        elif "wedge" in cname or "plate" in cname or "armor" in cname or "horns" in cname or "forks" in cname:
            col = color_map["armor"]
        else:
            col = color_map["component"]

        name_trunc = html.escape(p["name"][:11])
        svg_parts.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{col}" fill-opacity="0.78" stroke="#ffffff" stroke-width="0.8" rx="2"/>'
        )
        svg_parts.append(
            f'<text x="{x + w/2}" y="{y + h/2 + 2}" font-size="5" font-weight="bold" fill="#ffffff" text-anchor="middle" pointer-events="none">{name_trunc}</text>'
        )

    svg_parts.append("</svg>")
    return "".join(svg_parts)


def _render_standings_section(
    section_id: str,
    title: str,
    subtitle: str,
    stats: Dict[str, RobotStats],
    robot_meta: Dict[str, Dict[str, Any]],
) -> str:
    sorted_bots = sorted(stats.values(), key=lambda s: (s.win_pct, s.wins, s.total_destruction_dealt), reverse=True)
    rows_html = []
    for rank, s in enumerate(sorted_bots, 1):
        meta = robot_meta.get(s.name, {})
        is_gen = not s.is_baseline
        tag = (
            "<span class='text-cyan-400 ml-1 text-[10px] uppercase font-sans font-bold bg-cyan-950 px-1.5 py-0.5 rounded'>Gen</span>"
            if is_gen
            else "<span class='text-amber-400 ml-1 text-[10px] uppercase font-sans font-bold bg-amber-950 px-1.5 py-0.5 rounded'>Human</span>"
        )
        vs_base_txt = f"{s.vs_baseline_win_pct:.1f}%" if s.vs_baseline_matches > 0 else "-"
        rows_html.append(f"""
                    <tr class="hover:bg-slate-800/50 transition-colors">
                        <td class="py-2.5 px-3 font-bold text-slate-500">#{rank}</td>
                        <td class="py-2.5 px-3 font-sans font-bold text-slate-200 text-sm whitespace-nowrap"><a href="#card-{s.name}" class="hover:text-cyan-400 hover:underline">{s.name}</a> {tag}</td>
                        <td class="py-2.5 px-3 text-slate-400 whitespace-nowrap">{meta.get('actual_weight', meta.get('weight_limit', 45))} pts</td>
                        <td class="py-2.5 px-3 font-sans text-slate-300 whitespace-nowrap">{meta.get('style', 'Mixed')}</td>
                        <td class="py-2.5 px-3 text-center text-slate-400">{s.matches}</td>
                        <td class="py-2.5 px-3 text-center font-bold text-slate-200 whitespace-nowrap">{s.wins}-{s.losses}-{s.draws}</td>
                        <td class="py-2.5 px-3 text-right font-bold text-blue-400">{s.win_pct:.1f}%</td>
                        <td class="py-2.5 px-3 text-right font-bold text-amber-300">{vs_base_txt}</td>
                        <td class="py-2.5 px-3 text-right font-bold text-purple-400">{s.ko_pct:.1f}%</td>
                        <td class="py-2.5 px-3 text-right text-emerald-400 font-bold whitespace-nowrap" title="{s.avg_destruction_dealt:.2f} destruction/bout">{s.total_destruction_dealt:.1f} <span class="text-slate-500 font-normal">({s.avg_destruction_dealt:.2f})</span></td>
                        <td class="py-2.5 px-3 text-right text-rose-400 font-bold whitespace-nowrap" title="{s.avg_destruction_taken:.2f} destruction/bout">{s.total_destruction_taken:.1f} <span class="text-slate-500 font-normal">({s.avg_destruction_taken:.2f})</span></td>
                    </tr>
        """)

    return f"""
    <section id="{section_id}" class="mb-10">
        <div class="flex flex-wrap items-center justify-between gap-2 mb-4">
            <div>
                <h2 class="text-xl font-bold text-white flex items-center gap-2">{title}</h2>
                <p class="text-xs text-slate-400 mt-0.5">{subtitle}</p>
            </div>
            <span class="text-xs text-slate-400">Destruction = 1.0/destroyed + 0.5/damaged &bull; Total (Avg/Bout)</span>
        </div>
        <div class="overflow-x-auto bg-slate-900 border border-slate-800 rounded-xl shadow-lg">
            <table class="w-full text-left text-sm border-collapse">
                <thead class="bg-slate-800/90 text-xs font-bold uppercase tracking-wider text-slate-400 border-b border-slate-700">
                    <tr>
                        <th class="py-3 px-3">Rank</th>
                        <th class="py-3 px-3">Robot</th>
                        <th class="py-3 px-3">Wt</th>
                        <th class="py-3 px-3">Style</th>
                        <th class="py-3 px-3 text-center">Bouts</th>
                        <th class="py-3 px-3 text-center">W-L-D</th>
                        <th class="py-3 px-3 text-right">Win %</th>
                        <th class="py-3 px-3 text-right">vs Human</th>
                        <th class="py-3 px-3 text-right">KO %</th>
                        <th class="py-3 px-3 text-right">Destr Dealt</th>
                        <th class="py-3 px-3 text-right">Destr Taken</th>
                    </tr>
                </thead>
                <tbody class="divide-y divide-slate-800/80 font-mono text-xs">
                    {''.join(rows_html)}
                </tbody>
            </table>
        </div>
    </section>
    """


def _render_matrix_section(
    section_id: str,
    title: str,
    stats: Dict[str, RobotStats],
    bouts_per_pair: int,
) -> str:
    sorted_bots = sorted(stats.values(), key=lambda s: (s.win_pct, s.wins, s.total_destruction_dealt), reverse=True)
    all_names = [b.name for b in sorted_bots]

    cross_table_rows = []
    for bot_a in sorted_bots:
        badge = "<span class='text-amber-400 ml-1 text-[9px]'>H</span>" if bot_a.is_baseline else ""
        row_cells = [
            f'<td class="sticky left-0 bg-slate-800 text-slate-200 font-bold px-3 py-2 border-b border-slate-700 whitespace-nowrap">'
            f'<a href="#card-{bot_a.name}" class="hover:text-cyan-400">{bot_a.name}</a>{badge}</td>'
        ]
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
                    win_rate = (w / tot) * 100.0
                    if win_rate >= 65:
                        bg_cls = "bg-emerald-950 text-emerald-300 font-bold"
                    elif win_rate > 50:
                        bg_cls = "bg-emerald-950/60 text-emerald-300 font-semibold"
                    elif win_rate <= 35:
                        bg_cls = "bg-rose-950 text-rose-300 font-bold"
                    elif win_rate < 50:
                        bg_cls = "bg-rose-950/60 text-rose-300 font-semibold"
                    else:
                        bg_cls = "bg-amber-950 text-amber-300 font-semibold"
                    tip = html.escape(f"{bot_a.name} vs {bot_b_name}: {w}W-{l}L-{d}D ({win_rate:.0f}%)")
                    cell_txt = f"{w}-{l}" + (f"-{d}" if d else "")
                    row_cells.append(
                        f'<td title="{tip}" class="{bg_cls} border-b border-slate-700 text-center text-xs px-2 py-1.5 whitespace-nowrap">{cell_txt}</td>'
                    )
        cross_table_rows.append(f'<tr class="hover:bg-slate-750 transition-colors">{" ".join(row_cells)}</tr>')

    return f"""
    <section id="{section_id}" class="mb-12">
        <div class="flex flex-wrap items-center justify-between gap-2 mb-4">
            <div>
                <h2 class="text-xl font-bold text-white flex items-center gap-2">{title}</h2>
                <p class="text-xs text-slate-400 mt-0.5">{bouts_per_pair} bouts per pairing (alternating starting sides). Rows show W-L(-D) vs columns. (H = Human-defined baseline)</p>
            </div>
            <div class="flex items-center gap-4 text-xs font-mono">
                <span class="flex items-center gap-1.5"><span class="w-3 h-3 bg-emerald-950 border border-emerald-700 rounded"></span> &gt;50%</span>
                <span class="flex items-center gap-1.5"><span class="w-3 h-3 bg-rose-950 border border-rose-700 rounded"></span> &lt;50%</span>
                <span class="flex items-center gap-1.5"><span class="w-3 h-3 bg-amber-950 border border-amber-700 rounded"></span> 50%</span>
            </div>
        </div>
        <div class="overflow-x-auto bg-slate-900 border border-slate-800 rounded-xl shadow-lg custom-scroll">
            <table class="w-full text-xs text-left border-collapse font-mono">
                <thead class="bg-slate-800 text-slate-400 text-[10px] uppercase font-bold sticky top-0">
                    <tr>
                        <th class="p-3 sticky left-0 bg-slate-800 z-10">Robot</th>
                        {' '.join(f'<th class="p-2 text-center whitespace-nowrap" title="{n}">{n[:8]}</th>' for n in all_names)}
                    </tr>
                </thead>
                <tbody>
                    {' '.join(cross_table_rows)}
                </tbody>
            </table>
        </div>
    </section>
    """


def _render_robot_card(
    name: str,
    meta: Dict[str, Any],
    primary_stats: RobotStats,
    extra_badges: Optional[List[Tuple[str, RobotStats]]] = None,
) -> str:
    style_color = {
        "Fast": "text-cyan-400 bg-cyan-950/60 border-cyan-800",
        "All Offense": "text-red-400 bg-red-950/60 border-red-800",
        "Heavy Defence": "text-amber-400 bg-amber-950/60 border-amber-800",
        "Mixed": "text-purple-400 bg-purple-950/60 border-purple-800",
        "Control/Grappler": "text-emerald-400 bg-emerald-950/60 border-emerald-800",
        "Baseline Automata": "text-amber-300 bg-amber-950/60 border-amber-700",
    }.get(meta.get("style", "Mixed"), "text-slate-400 bg-slate-900 border-slate-700")

    parts_rows = []
    for p in meta.get("parts", []):
        req = p.get("requirements", "") or "-"
        out = p.get("outputs", "") or "-"
        parts_rows.append(
            f'<tr class="border-b border-slate-800 text-xs hover:bg-slate-800/40">'
            f'<td class="py-1 px-2 font-mono text-slate-400">#{p["id"]}</td>'
            f'<td class="py-1 px-2 font-medium text-slate-200">{p["name"]}</td>'
            f'<td class="py-1 px-2 font-mono text-slate-400">{req}&rarr;{out}</td>'
            f'<td class="py-1 px-2 text-slate-400">D:{p["durability"]} A:{p["absorption"]}</td>'
            f'<td class="py-1 px-2 text-slate-400">{p.get("keywords") or "-"}</td>'
            f'</tr>'
        )

    table_rows = []
    tbl = meta.get("action_table", {})
    for condition, rows in tbl.items():
        table_rows.append(f'<div class="mt-2 text-xs font-semibold uppercase tracking-wider text-slate-400">Condition: {condition}</div>')
        table_rows.append(
            '<table class="w-full text-xs text-left text-slate-300 mt-1 mb-2 border border-slate-800 rounded">'
            '<thead class="bg-slate-800/80 text-slate-400 font-mono"><tr><th class="p-1">D6 Roll</th><th class="p-1">Action</th></tr></thead><tbody>'
        )
        for r in rows:
            r_range = str(r["roll_min"]) if r["roll_min"] == r["roll_max"] else f"{r['roll_min']}-{r['roll_max']}"
            table_rows.append(f'<tr class="border-t border-slate-800"><td class="p-1 font-mono">{r_range}</td><td class="p-1 font-bold text-amber-300">{r["action"]}</td></tr>')
        table_rows.append("</tbody></table>")

    # Best & worst matchups in primary tournament
    matchups = [
        (opp, h["wins"], h["losses"], h["draws"], h["matches"], (h["wins"] / h["matches"] * 100.0) if h["matches"] else 0.0)
        for opp, h in primary_stats.head_to_head.items()
        if h["matches"] > 0
    ]
    matchups_best = sorted(matchups, key=lambda x: (x[5], x[1]), reverse=True)[:3]
    matchups_worst = sorted(matchups, key=lambda x: (x[5], -x[2]))[:3]
    best_str = ", ".join(f"{o} ({w}-{l})" for o, w, l, _, _, _ in matchups_best) or "-"
    worst_str = ", ".join(f"{o} ({w}-{l})" for o, w, l, _, _, _ in matchups_worst) or "-"

    # Self-righting badge
    sr_parts = [p["name"] for p in meta.get("parts", []) if "self-right" in (p.get("keywords") or "").lower()]
    sr_text = ", ".join(sr_parts) if sr_parts else "Invertible Drive"

    secondary_badge = ""
    if extra_badges:
        badge_parts = []
        for sec_label, sec_s in extra_badges:
            badge_parts.append(
                f'<div class="text-center border-l border-slate-800 pl-3">'
                f'<div class="text-[10px] text-slate-400 uppercase font-semibold">{sec_label}</div>'
                f'<div class="font-mono font-bold text-cyan-300 text-sm">{sec_s.win_pct:.1f}%</div>'
                f'</div>'
            )
        secondary_badge = "".join(badge_parts)

    svg_layout = generate_svg_layout(meta)

    return f"""
        <div class="bg-slate-900 border border-slate-800 rounded-xl p-5 shadow-xl mb-6 transition-all hover:border-slate-700" id="card-{name}">
            <div class="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4 mb-4">
                <div class="flex flex-wrap items-center gap-2.5">
                    <h3 class="text-2xl font-black text-slate-100 tracking-tight">{name}</h3>
                    <span class="px-2.5 py-1 text-xs font-bold rounded-full border {style_color}">{meta.get('style', 'Mixed')}</span>
                    <span class="px-2.5 py-1 text-xs font-bold rounded-full bg-slate-800 text-slate-300 border border-slate-700">Weight: {meta.get('actual_weight', meta.get('weight_limit', 45))} / {meta.get('weight_limit', 45)} pts</span>
                </div>
                <div class="flex flex-wrap items-center gap-5 text-sm">
                    <div class="text-center"><div class="text-xs text-slate-400 uppercase font-semibold">Record</div><div class="font-mono font-bold text-emerald-400 text-lg">{primary_stats.wins}W-{primary_stats.losses}L-{primary_stats.draws}D</div></div>
                    <div class="text-center"><div class="text-xs text-slate-400 uppercase font-semibold">Win Rate</div><div class="font-mono font-bold text-blue-400 text-lg">{primary_stats.win_pct:.1f}%</div></div>
                    <div class="text-center"><div class="text-xs text-slate-400 uppercase font-semibold">KO Rate</div><div class="font-mono font-bold text-purple-400 text-lg">{primary_stats.ko_pct:.1f}%</div></div>
                    <div class="text-center"><div class="text-xs text-slate-400 uppercase font-semibold">Destr Dealt</div><div class="font-mono font-bold text-emerald-300 text-lg">{primary_stats.total_destruction_dealt:.1f} <span class="text-xs text-slate-400">({primary_stats.avg_destruction_dealt:.2f})</span></div></div>
                    <div class="text-center"><div class="text-xs text-slate-400 uppercase font-semibold">Destr Taken</div><div class="font-mono font-bold text-rose-400 text-lg">{primary_stats.total_destruction_taken:.1f} <span class="text-xs text-slate-400">({primary_stats.avg_destruction_taken:.2f})</span></div></div>
                    {secondary_badge}
                </div>
            </div>

            <div class="grid grid-cols-1 lg:grid-cols-12 gap-5">
                <!-- Left Column: Tactical Objectives & Schematic Layout -->
                <div class="lg:col-span-5 flex flex-col gap-4">
                    <div class="bg-slate-800/50 p-4 rounded-lg border border-slate-800">
                        <h4 class="text-xs font-bold uppercase tracking-wider text-slate-400 mb-1">Tactical Objectives & Combat Role</h4>
                        <p class="text-sm text-slate-300 leading-relaxed">{meta.get('objectives', 'Standard combat robot tactics.')}</p>
                        <div class="mt-3 pt-3 border-t border-slate-700/60 grid grid-cols-2 gap-y-1.5 text-xs text-slate-400">
                            <span>Chassis: <strong class="text-slate-200">{meta.get('chassis', 'Chassis')}</strong></span>
                            <span>Drive: <strong class="text-cyan-300">{meta.get('left_drive_max', 0)}L / {meta.get('right_drive_max', 0)}R</strong></span>
                            <span>Archetype: <strong class="text-amber-300">{meta.get('automata_style', 'Standard')}</strong></span>
                            <span>Recovery: <strong class="text-pink-300">{sr_text}</strong></span>
                        </div>
                        <div class="mt-3 pt-2.5 border-t border-slate-700/60 text-xs space-y-1">
                            <div class="text-emerald-300"><span class="text-slate-400">Best vs:</span> {best_str}</div>
                            <div class="text-rose-300"><span class="text-slate-400">Toughest vs:</span> {worst_str}</div>
                        </div>
                    </div>
                    <div>
                        <div class="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2 flex flex-wrap items-center justify-between gap-1">
                            <span>Card Layout Schematic ({meta.get('chassis_template', 'Square')})</span>
                            <span class="text-[10px] text-slate-500 font-mono">Red=Wep Blue=Mot Purp=Servo Pink=SR Green=Bat Cyan=Whl Org=Arm</span>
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
                                    <th class="py-1 px-2">Supply</th>
                                    <th class="py-1 px-2">Stats</th>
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
    """


def build_html_report(
    robot_meta: Dict[str, Dict[str, Any]],
    stats_by_class: Dict[int, Dict[str, RobotStats]],
    results_by_class: Dict[int, List[MatchResult]],
    bouts_per_pair: int,
    output_path: Path,
) -> None:
    """Generates rich interactive HTML report with dedicated tournaments for every weight class."""
    weight_classes = sorted(stats_by_class.keys())
    total_bouts = sum(len(res) for res in results_by_class.values())
    n_base = len(BASELINE_AUTOMATA)
    total_gen = sum(
        sum(1 for s in stats_by_class[wc].values() if not s.is_baseline)
        for wc in weight_classes
    )

    accent_map = {
        45: ("cyan", "border-cyan-900/60", "text-cyan-400", "bg-cyan-950/70 text-cyan-300 border-cyan-800/60 hover:bg-cyan-900/70"),
        50: ("purple", "border-purple-900/60", "text-purple-400", "bg-purple-950/70 text-purple-300 border-purple-800/60 hover:bg-purple-900/70"),
        55: ("emerald", "border-emerald-900/60", "text-emerald-400", "bg-emerald-950/70 text-emerald-300 border-emerald-800/60 hover:bg-emerald-900/70"),
        60: ("rose", "border-rose-900/60", "text-rose-400", "bg-rose-950/70 text-rose-300 border-rose-800/60 hover:bg-rose-900/70"),
    }

    nav_links = []
    divisions_html = []
    profiles_html = []

    for idx, wc in enumerate(weight_classes, 1):
        st = stats_by_class[wc]
        n_gen = sum(1 for s in st.values() if not s.is_baseline)
        pairs = (len(st) * (len(st) - 1)) // 2
        _, border_cls, text_cls, pill_cls = accent_map.get(
            wc, ("slate", "border-slate-800", "text-slate-300", "bg-slate-800 text-slate-200 border-slate-700 hover:bg-slate-700")
        )

        nav_links.append(
            f'<a href="#standings-{wc}" class="px-3 py-1.5 rounded-lg border {pill_cls} transition-colors">{wc}kg Standings</a>'
            f'<a href="#matrix-{wc}" class="px-2.5 py-1.5 rounded-lg bg-slate-800 text-slate-300 hover:bg-slate-700 transition-colors">{wc}kg Matrix</a>'
            f'<a href="#profiles-{wc}" class="px-2.5 py-1.5 rounded-lg bg-slate-800 text-slate-300 hover:bg-slate-700 transition-colors">{wc}kg Bots</a>'
        )

        standings_html = _render_standings_section(
            section_id=f"standings-{wc}",
            title=f"🏆 {wc}kg Weight Class Tournament Standings",
            subtitle=f"{n_gen} generated {wc}kg robots (covering all 14 weapons) + {n_base} human-defined baseline automata ({len(st)} robots, {pairs} pairings).",
            stats=st,
            robot_meta=robot_meta,
        )
        matrix_html = _render_matrix_section(
            section_id=f"matrix-{wc}",
            title=f"⚔️ {wc}kg Weight Class Head-to-Head Matrix",
            stats=st,
            bouts_per_pair=bouts_per_pair,
        )
        divisions_html.append(f"""
    <div class="mb-4 mt-10 pb-2 border-b {border_cls}">
        <span class="text-xs font-bold uppercase tracking-widest {text_cls}">Division {idx}</span>
        <h2 class="text-2xl font-black text-white">{wc}kg Weight Class + Human Baselines</h2>
    </div>
    {standings_html}
    {matrix_html}
        """)

        gen_sorted = sorted(
            [s for s in st.values() if not s.is_baseline],
            key=lambda s: (s.win_pct, s.wins, s.total_destruction_dealt),
            reverse=True,
        )
        cards = [_render_robot_card(s.name, robot_meta[s.name], s) for s in gen_sorted]
        profiles_html.append(f"""
    <section id="profiles-{wc}" class="mb-12 mt-14">
        <div class="mb-6 pb-2 border-b {border_cls}">
            <h2 class="text-2xl font-black text-white">🔍 {wc}kg Robot Profiles &amp; Schematics</h2>
            <p class="text-xs text-slate-400 mt-1">Sorted by {wc}kg tournament win rate. Every component is 100% power/spin/pressure supplied.</p>
        </div>
        {''.join(cards)}
    </section>
        """)

    first_wc = weight_classes[0]
    base_sorted = sorted(
        [stats_by_class[first_wc][n] for n in BASELINE_AUTOMATA if n in stats_by_class[first_wc]],
        key=lambda s: (s.win_pct, s.wins),
        reverse=True,
    )
    cards_base = [
        _render_robot_card(
            s.name,
            robot_meta[s.name],
            stats_by_class[first_wc][s.name],
            extra_badges=[
                (f"In {wc}kg", stats_by_class[wc][s.name])
                for wc in weight_classes[1:]
                if s.name in stats_by_class[wc]
            ],
        )
        for s in base_sorted
    ]

    wc_label = " / ".join(f"{wc}kg" for wc in weight_classes)

    html_doc = f"""<!DOCTYPE html>
<html lang="en" class="dark">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Robot Battles - Weight-Class Evolutionary Optimization & Matchup Analysis</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        body {{ background-color: #0b0f17; color: #cbd5e1; font-family: ui-sans-serif, system-ui, -apple-system, sans-serif; }}
        .custom-scroll::-webkit-scrollbar {{ width: 6px; height: 6px; }}
        .custom-scroll::-webkit-scrollbar-track {{ background: #0f172a; }}
        .custom-scroll::-webkit-scrollbar-thumb {{ background: #334155; border-radius: 3px; }}
    </style>
</head>
<body class="p-4 sm:p-6 lg:p-10 max-w-7xl mx-auto custom-scroll">
    <!-- Header -->
    <header class="mb-8 pb-6 border-b border-slate-800 flex flex-wrap items-center justify-between gap-6">
        <div>
            <div class="flex items-center gap-3">
                <span class="text-3xl">🤖⚔️</span>
                <h1 class="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">Robot Battles Optimization Report</h1>
            </div>
            <p class="text-slate-400 mt-2 text-sm max-w-3xl leading-relaxed">
                Separate weight-class tournaments evaluating <strong>{total_gen} synthesized robots</strong> across
                <strong>{wc_label}</strong> (covering <strong>all 14 weapons</strong> in every division) against same-weight peers
                plus all {n_base} human-defined baseline automata &mdash; with <strong>{bouts_per_pair} bouts per pairing</strong>,
                full supply validation, and Total Destruction scoring (1.0 per destroyed card, 0.5 per damaged card).
            </p>
        </div>
        <div class="flex flex-wrap gap-3">
            <div class="bg-slate-800/80 border border-slate-700 px-4 py-3 rounded-xl text-center">
                <div class="text-xs text-slate-400 uppercase font-bold">Classes</div>
                <div class="text-xl font-black text-purple-400 font-mono">{wc_label}</div>
            </div>
            <div class="bg-slate-800/80 border border-slate-700 px-4 py-3 rounded-xl text-center">
                <div class="text-xs text-slate-400 uppercase font-bold">Bouts / Pair</div>
                <div class="text-2xl font-black text-cyan-400 font-mono">{bouts_per_pair}</div>
            </div>
            <div class="bg-slate-800/80 border border-slate-700 px-4 py-3 rounded-xl text-center">
                <div class="text-xs text-slate-400 uppercase font-bold">Total Bouts</div>
                <div class="text-2xl font-black text-amber-400 font-mono">{total_bouts:,}</div>
            </div>
        </div>
    </header>

    <!-- Navigation / Table of Contents -->
    <nav class="bg-slate-900 border border-slate-800 rounded-xl p-4 mb-8 flex flex-wrap items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
        <span>Jump to:</span>
        {''.join(nav_links)}
        <a href="#profiles-base" class="px-3 py-1.5 rounded-lg bg-amber-950/70 text-amber-300 border border-amber-800/60 hover:bg-amber-900/70 transition-colors">Human Baselines</a>
    </nav>

    <!-- WEIGHT CLASS TOURNAMENTS -->
    {''.join(divisions_html)}

    <!-- ROBOT PROFILES -->
    {''.join(profiles_html)}

    <section id="profiles-base" class="mb-12 mt-14">
        <div class="mb-6 pb-2 border-b border-amber-900/60">
            <h2 class="text-2xl font-black text-white">🧭 Human-Defined Baseline Automata</h2>
            <p class="text-xs text-slate-400 mt-1">Reference robots competed across all divisions (primary stats show {first_wc}kg pool; side badges show win % in heavier divisions).</p>
        </div>
        {''.join(cards_base)}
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


def load_tournament_pools(
    weight_classes: Optional[List[int]] = None,
) -> Tuple[Dict[int, Dict[str, str]], Dict[str, Dict[str, Any]]]:
    """Loads generated robots split by weight class plus the 7 human baselines in every pool."""
    if weight_classes is None:
        weight_classes = list(WEIGHT_CLASSES)

    json_path = REPO_ROOT / "automata" / "generated_automata.json"
    with open(json_path, "r", encoding="utf-8") as f:
        gen_meta_list = json.load(f)

    robot_meta: Dict[str, Dict[str, Any]] = {}
    pools: Dict[int, Dict[str, str]] = {wc: {} for wc in weight_classes}

    for m in gen_meta_list:
        name = m["name"]
        csv_txt = read_saved_robot(name)
        if not csv_txt:
            continue
        robot_meta[name] = m
        wc = int(m.get("weight_limit", 45))
        if wc in pools:
            pools[wc][name] = csv_txt

    catalog = load_all_cards()
    for bname in BASELINE_AUTOMATA:
        csv_txt = read_saved_robot(bname)
        if not csv_txt:
            continue
        for wc in weight_classes:
            pools[wc][bname] = csv_txt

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
                "requirements": comp.requirements,
                "outputs": comp.outputs,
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

    return pools, robot_meta


def _serialize_standings(stats: Dict[str, RobotStats]) -> List[Dict[str, Any]]:
    return [
        {
            "rank": idx + 1,
            "name": s.name,
            "weight_class": s.weight_class,
            "style": s.style,
            "is_baseline": s.is_baseline,
            "matches": s.matches,
            "wins": s.wins,
            "losses": s.losses,
            "draws": s.draws,
            "win_pct": round(s.win_pct, 1),
            "vs_baseline_win_pct": round(s.vs_baseline_win_pct, 1),
            "ko_pct": round(s.ko_pct, 1),
            "total_destruction_dealt": round(s.total_destruction_dealt, 1),
            "total_destruction_taken": round(s.total_destruction_taken, 1),
            "avg_destruction_dealt": round(s.avg_destruction_dealt, 2),
            "avg_destruction_taken": round(s.avg_destruction_taken, 2),
            "head_to_head": {opp: dict(rec) for opp, rec in s.head_to_head.items()},
        }
        for idx, s in enumerate(sorted(stats.values(), key=lambda x: (x.win_pct, x.wins, x.total_destruction_dealt), reverse=True))
    ]


def main():
    parser = argparse.ArgumentParser(description="Robot Battles Weight-Class Tournaments & Visualized Report")
    parser.add_argument("--bouts", type=int, default=16, help="Bouts per robot pairing (default: 16, min 15 recommended)")
    parser.add_argument("--rounds", type=int, default=20, help="Max rounds per match (default: 20)")
    parser.add_argument("--classes", type=int, nargs="+", default=WEIGHT_CLASSES, help="Weight classes to run (default: 45 50 55 60)")
    parser.add_argument("--workers", type=int, default=None, help="Parallel worker processes")
    parser.add_argument("--seed", type=int, default=42, help="Base RNG seed for reproducibility")
    parser.add_argument("--output", type=str, default="scripts/output/robot_evolution_report.html", help="HTML report output path")
    args = parser.parse_args()

    if args.bouts < 15:
        print(f"Warning: --bouts={args.bouts} is below 15; running with requested value anyway.")

    pools, robot_meta = load_tournament_pools(args.classes)
    summary_str = ", ".join(f"{wc}kg ({len(pools[wc])} robots)" for wc in args.classes)
    print(f"Loaded pools: {summary_str}.")

    stats_by_class: Dict[int, Dict[str, RobotStats]] = {}
    results_by_class: Dict[int, List[MatchResult]] = {}

    for idx, wc in enumerate(args.classes):
        st, res = run_tournament(
            robot_csvs=pools[wc],
            robot_meta=robot_meta,
            matches_per_pair=args.bouts,
            max_rounds=args.rounds,
            label=f"Weight {wc}kg + Baselines",
            workers=args.workers,
            seed=args.seed + idx * 5000000,
        )
        stats_by_class[wc] = st
        results_by_class[wc] = res

    res_json_path = REPO_ROOT / "scripts" / "output" / "tournament_results.json"
    res_json_path.parent.mkdir(parents=True, exist_ok=True)
    payload: Dict[str, Any] = {
        "bouts_per_pair": args.bouts,
        "weight_classes": list(args.classes),
        "total_bouts": sum(len(r) for r in results_by_class.values()),
    }
    for wc in args.classes:
        payload[f"weight_{wc}"] = {
            "field_size": len(pools[wc]),
            "total_bouts": len(results_by_class[wc]),
            "standings": _serialize_standings(stats_by_class[wc]),
        }
    with open(res_json_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    print(f"Saved tournament results JSON to: {res_json_path}")

    out_html = Path(args.output)
    if not out_html.is_absolute():
        out_html = REPO_ROOT / out_html
    build_html_report(
        robot_meta=robot_meta,
        stats_by_class=stats_by_class,
        results_by_class=results_by_class,
        bouts_per_pair=args.bouts,
        output_path=out_html,
    )


if __name__ == "__main__":
    main()
