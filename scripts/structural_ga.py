"""
structural_ga.py

True Evolutionary / Structural Genetic Algorithm for Combat Robotics Game.

Evolves full physical robot layouts (chassis, weapon choices, weapon positions &
orientations, dual weapons, redundant weapon/drive motors, redundant batteries,
0kg relays/protectors/belts/pulleys/ESCs, forks vs wedges vs top plates vs
wraparound/ablative armor, self-righting mechanisms, and automata AI archetypes)
strictly enforcing all physical & game rules:
  - Weight limit per weight class (45, 50, 55, 60 kg)
  - Chassis polygon containment & anti-stacking non-overlap checks
  - Physical card-edge adjacency power/spin/pressure graphs
  - Active left & right drive, active weapons, active self-righting pressure
  - Canonical card-center weapon-template clearance (no invertible drive,
    other weapons, or other self-righters inside a weapon's template)

Uses MAP-Elites / per-weapon niche preservation alongside open-meta elitism
so evolution discovers both:
  1. Unconstrained overall meta champions (and potential rules exploits), and
  2. The strongest structural layout for every weapon in cardDefinitions/weapons.csv.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import copy
import hashlib
import html
import json
import math
import os
import random
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from builder.server.data import (
    CARD_HEIGHT_MM,
    CARD_WIDTH_MM,
    CHASSIS_TEMPLATES,
    boxes_touch,
    compute_card_box,
    compute_connections,
    load_all_cards,
    parse_robot_csv,
    read_saved_robot,
    serialize_robot_csv,
)
from playtest.engine.automata import ARCHETYPE_TABLES
from playtest.engine.field import validate_weapon_template_clearance
from scripts.generate_all_blueprints import get_blueprints
from scripts.robot_builder_util import (
    CardPlacement,
    RobotBlueprint,
    build_and_validate_robot,
    card_inside_chassis,
)
from scripts.robot_evolution import (
    BASELINE_AUTOMATA,
    _simulate_pair_worker,
    generate_svg_layout,
)

ALL_ARCHETYPES: List[str] = list(ARCHETYPE_TABLES.keys())
CARD_AREA_MM2: float = CARD_WIDTH_MM * CARD_HEIGHT_MM
GRID_STEP_MM: float = 10.0

# ---------------------------------------------------------------------------
# Dynamic Card Catalog Categorization (stays synced with CSV edits)
# ---------------------------------------------------------------------------


@dataclass
class CardPools:
    catalog: Dict[str, Any]
    by_name: Dict[str, Dict[str, Any]]
    chassis: List[str]
    weapons: List[str]
    batteries: List[str]
    motors: List[str]
    servos: List[str]
    wheels: List[str]
    invertible_wheels: List[str]
    wedges: List[str]
    forks: List[str]
    armor_plates: List[str]
    power_relays: List[str]   # E -> E (Wires, Heavy Gauge Wire, Power Switch Protector, Simple ESC)
    spin_relays: List[str]    # S -> S (Belt, Timing Pulley)
    self_righters: List[str]

    @classmethod
    def from_catalog(cls, catalog: Optional[Dict[str, Any]] = None) -> "CardPools":
        if catalog is None:
            catalog = load_all_cards()
        by_name = catalog["by_name"]
        chassis = [c["name"] for c in catalog["chassis"]]
        weapons = [c["name"] for c in catalog["weapons"]]
        batteries, motors, servos, wheels, inv_wheels = [], [], [], [], []
        wedges, forks, armor_plates, power_relays, spin_relays, self_righters = (
            [], [], [], [], [], []
        )

        for c in catalog["components"]:
            name = c["name"]
            req = (c.get("requirements") or "").upper()
            out = (c.get("outputs") or "").upper()
            kw = (c.get("keywords") or "").lower()

            if not req and "E" in out:
                batteries.append(name)
            elif "E" in req and "E" in out:
                power_relays.append(name)
            elif "S" in req and "S" in out:
                spin_relays.append(name)
            elif "E" in req and "S" in out:
                motors.append(name)
            elif "E" in req and "P" in out:
                servos.append(name)
            elif "S" in req and "D" in out:
                wheels.append(name)
                if "invertible" in kw:
                    inv_wheels.append(name)
            elif "self-right" in kw:
                self_righters.append(name)
            elif "wedge" in kw:
                wedges.append(name)
            elif "forks" in kw:
                forks.append(name)
            else:
                armor_plates.append(name)

        # Sort by weight ascending for predictable tier upgrades/downgrades
        def by_wt(names: List[str]) -> List[str]:
            return sorted(names, key=lambda n: (by_name[n]["weight"], by_name[n].get("durability", 0), n))

        return cls(
            catalog=catalog,
            by_name=by_name,
            chassis=chassis,
            weapons=weapons,
            batteries=by_wt(batteries),
            motors=by_wt(motors),
            servos=by_wt(servos),
            wheels=by_wt(wheels),
            invertible_wheels=by_wt(inv_wheels),
            wedges=by_wt(wedges),
            forks=by_wt(forks),
            armor_plates=by_wt(armor_plates),
            power_relays=by_wt(power_relays),
            spin_relays=by_wt(spin_relays),
            self_righters=by_wt(self_righters),
        )


def parse_resource_counts(spec: str) -> Dict[str, int]:
    """Parses strings like 'SSSSSS', '10E', 'SSSPP', 'XE' into resource counts."""
    counts: Dict[str, int] = defaultdict(int)
    s = (spec or "").strip().upper()
    i = 0
    while i < len(s):
        if s[i].isdigit():
            j = i
            while j < len(s) and s[j].isdigit():
                j += 1
            num = int(s[i:j])
            if j < len(s):
                counts[s[j]] += num
                i = j + 1
            else:
                break
        elif s[i] == "X":
            # Wildcard relay like XE or XS
            if i + 1 < len(s) and s[i + 1].isalpha():
                counts[f"X{s[i + 1]}"] += 1
                i += 2
            else:
                i += 1
        elif s[i].isalpha():
            counts[s[i]] += 1
            i += 1
        else:
            i += 1
    return dict(counts)


# ---------------------------------------------------------------------------
# Geometry, Anti-Stacking Overlap, and Spatial Placement Engine
# ---------------------------------------------------------------------------


def point_in_polygon(x: float, y: float, poly: Sequence[Sequence[float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def box_overlap_area(
    b1: Tuple[float, float, float, float],
    b2: Tuple[float, float, float, float],
) -> float:
    ox = min(b1[2], b2[2]) - max(b1[0], b2[0])
    oy = min(b1[3], b2[3]) - max(b1[1], b2[1])
    if ox <= 0.0 or oy <= 0.0:
        return 0.0
    return ox * oy


def max_card_overlap_ratio(
    box: Tuple[float, float, float, float],
    existing_boxes: Sequence[Tuple[float, float, float, float]],
) -> float:
    worst = 0.0
    for eb in existing_boxes:
        ratio = box_overlap_area(box, eb) / CARD_AREA_MM2
        if ratio > worst:
            worst = ratio
    return worst


def box_inside_chassis_strict(
    box: Tuple[float, float, float, float],
    chassis_tpl: str,
    is_weapon: bool = False,
) -> bool:
    """
    Checks both bounding box containment (matching card_inside_chassis) AND
    polygon center containment (preventing cards floating outside Triangle shoulders).
    """
    if not card_inside_chassis(box, chassis_tpl, margin=12.0):
        return False
    tpl = CHASSIS_TEMPLATES.get(chassis_tpl, CHASSIS_TEMPLATES["Square"])
    poly = tpl["points"]
    cx = 0.5 * (box[0] + box[2])
    cy = 0.5 * (box[1] + box[3])
    if point_in_polygon(cx, cy, poly):
        return True
    # Allow weapons and front perimeter wedges/forks to protrude slightly forward out the front edge
    if is_weapon and point_in_polygon(cx, cy + 28.0, poly):
        return True
    # Allow perimeter cards whose inner half/bottom edge lies solidly inside the polygon
    mid_x = tpl["bounds"]["x"] + tpl["bounds"]["width"] * 0.5
    if (
        point_in_polygon(cx, box[3] - 4.0, poly)
        and point_in_polygon(max(box[0] + 4.0, min(box[2] - 4.0, mid_x)), box[3] - 4.0, poly)
    ):
        return True
    return False


def snap10(val: float) -> float:
    return round(val / GRID_STEP_MM) * GRID_STEP_MM


def find_touching_slot(
    target_box: Tuple[float, float, float, float],
    chassis_tpl: str,
    existing_boxes: Sequence[Tuple[float, float, float, float]],
    rng: random.Random,
    is_weapon: bool = False,
    prefer_side: Optional[str] = None,
    max_overlap_ratio: float = 0.18,
    extra_touch_box: Optional[Tuple[float, float, float, float]] = None,
) -> Optional[Tuple[float, float, int]]:
    """
    Searches valid 10mm-grid positions (x, y, rot) physically touching `target_box`
    (and optionally `extra_touch_box`) inside `chassis_tpl` with overlap <= max_overlap_ratio.
    """
    tx0, ty0, tx1, ty1 = target_box
    candidates: List[Tuple[float, float, float, int]] = []  # (score, x, y, rot)

    rots = [0, 90, 180, 270]
    rng.shuffle(rots)

    # Search bounding window around target_box
    x_start = snap10(tx0 - CARD_HEIGHT_MM - 10.0)
    x_end = snap10(tx1 + 10.0)
    y_start = snap10(ty0 - CARD_HEIGHT_MM - 10.0)
    y_end = snap10(ty1 + 10.0)

    for rot in rots:
        y = y_start
        while y <= y_end:
            x = x_start
            while x <= x_end:
                box = compute_card_box(x, y, rot)
                if boxes_touch(box, target_box, tolerance=2.5):
                    if extra_touch_box is None or boxes_touch(box, extra_touch_box, tolerance=2.5):
                        if box_inside_chassis_strict(box, chassis_tpl, is_weapon=is_weapon):
                            ov = max_card_overlap_ratio(box, existing_boxes)
                            if ov <= max_overlap_ratio:
                                cx = 0.5 * (box[0] + box[2])
                                cy = 0.5 * (box[1] + box[3])
                                score = ov * 10.0 + rng.uniform(0.0, 0.35)
                                if prefer_side == "front":
                                    score += cy * 0.005
                                elif prefer_side == "rear":
                                    score -= cy * 0.005
                                elif prefer_side == "left":
                                    score += cx * 0.005
                                elif prefer_side == "right":
                                    score -= cx * 0.005
                                elif prefer_side == "center":
                                    tpl_b = CHASSIS_TEMPLATES.get(chassis_tpl, CHASSIS_TEMPLATES["Square"])["bounds"]
                                    mid_x = tpl_b["x"] + tpl_b["width"] * 0.5
                                    score += abs(cx - mid_x) * 0.006
                                candidates.append((score, x, y, rot))
                x += GRID_STEP_MM
            y += GRID_STEP_MM

    if not candidates:
        return None
    candidates.sort(key=lambda t: t[0])
    top_k = candidates[: max(1, min(4, len(candidates)))]
    _, bx, by, brot = rng.choice(top_k)
    return bx, by, brot


def find_free_slot(
    chassis_tpl: str,
    existing_boxes: Sequence[Tuple[float, float, float, float]],
    rng: random.Random,
    zone: str = "any",
    is_weapon: bool = False,
    max_overlap_ratio: float = 0.18,
    rotations: Sequence[int] = (0, 90),
) -> Optional[Tuple[float, float, int]]:
    """Finds a valid non-overlapping 10mm-grid slot in a requested chassis zone."""
    tpl = CHASSIS_TEMPLATES.get(chassis_tpl, CHASSIS_TEMPLATES["Square"])
    b = tpl["bounds"]
    x_min = snap10(b["x"])
    x_max = snap10(b["x"] + b["width"] - CARD_WIDTH_MM)
    y_min = snap10(b["y"] - (20.0 if is_weapon else 0.0))
    y_max = snap10(b["y"] + b["height"] - CARD_WIDTH_MM)
    mid_x = b["x"] + b["width"] * 0.5
    mid_y = b["y"] + b["height"] * 0.5

    candidates: List[Tuple[float, float, float, int]] = []
    for rot in rotations:
        y = y_min
        while y <= y_max:
            x = x_min
            while x <= x_max:
                box = compute_card_box(x, y, rot)
                if not box_inside_chassis_strict(box, chassis_tpl, is_weapon=is_weapon):
                    x += GRID_STEP_MM
                    continue
                ov = max_card_overlap_ratio(box, existing_boxes)
                if ov > max_overlap_ratio:
                    x += GRID_STEP_MM
                    continue
                cx = 0.5 * (box[0] + box[2])
                cy = 0.5 * (box[1] + box[3])

                zone_pen = 0.0
                if zone == "front":
                    zone_pen = (cy - b["y"]) * 0.02
                elif zone == "front_left":
                    zone_pen = (cy - b["y"]) * 0.02 + max(0.0, cx - mid_x) * 0.03
                elif zone == "front_right":
                    zone_pen = (cy - b["y"]) * 0.02 + max(0.0, mid_x - cx) * 0.03
                elif zone == "rear":
                    zone_pen = (b["y"] + b["height"] - cy) * 0.02
                elif zone == "left":
                    zone_pen = (cx - b["x"]) * 0.025 + abs(cy - mid_y) * 0.005
                elif zone == "right":
                    zone_pen = (b["x"] + b["width"] - cx) * 0.025 + abs(cy - mid_y) * 0.005
                elif zone == "center":
                    zone_pen = abs(cx - mid_x) * 0.015 + abs(cy - mid_y) * 0.015

                score = ov * 12.0 + zone_pen + rng.uniform(0.0, 0.5)
                candidates.append((score, x, y, rot))
                x += GRID_STEP_MM
            y += GRID_STEP_MM

    if not candidates:
        return None
    candidates.sort(key=lambda t: t[0])
    top_k = candidates[: max(1, min(6, len(candidates)))]
    _, bx, by, brot = rng.choice(top_k)
    return bx, by, brot


# ---------------------------------------------------------------------------
# Genome & Strict Physical Validation
# ---------------------------------------------------------------------------


@dataclass
class Genome:
    name: str
    chassis_name: str
    weight_limit: int
    placements: List[CardPlacement]
    automata_style: str
    generation: int = 0
    origin_seed: str = ""
    mutations: List[str] = field(default_factory=list)
    csv_text: str = ""
    fitness: float = 0.0
    win_pct: float = 0.0
    avg_dest_dealt: float = 0.0
    avg_dest_taken: float = 0.0
    ko_pct: float = 0.0
    primary_weapon: str = "None"
    total_weight: int = 0
    drive_str: str = ""

    def clone(self, new_name: Optional[str] = None) -> "Genome":
        return Genome(
            name=new_name or self.name,
            chassis_name=self.chassis_name,
            weight_limit=self.weight_limit,
            placements=[
                CardPlacement(p.id, p.card, p.x, p.y, p.rotation, list(p.connections))
                for p in self.placements
            ],
            automata_style=self.automata_style,
            generation=self.generation,
            origin_seed=self.origin_seed,
            mutations=list(self.mutations),
        )

    def to_blueprint(self) -> RobotBlueprint:
        return RobotBlueprint(
            name=self.name,
            chassis_name=self.chassis_name,
            weight_limit=self.weight_limit,
            style="Evolved",
            objectives=f"Evolved gen {self.generation} from {self.origin_seed}: {', '.join(self.mutations[-5:])}",
            automata_style=self.automata_style,
            placements=self.placements,
        )

    def structural_hash(self) -> str:
        items = sorted(
            (p.card, int(round(p.x / 10.0)), int(round(p.y / 10.0)), p.rotation % 360)
            for p in self.placements
        )
        key = f"{self.chassis_name}|{self.automata_style}|{items}"
        return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def next_placement_id(placements: Sequence[CardPlacement]) -> str:
    used = set()
    for p in placements:
        try:
            used.add(int(p.id))
        except ValueError:
            pass
    nid = 2
    while nid in used:
        nid += 1
    return str(nid)


def total_blueprint_weight(genome: Genome, by_name: Dict[str, Dict[str, Any]]) -> int:
    wt = int(by_name[genome.chassis_name]["weight"])
    for p in genome.placements:
        wt += int(by_name[p.card]["weight"])
    return wt


def recompute_genome_connections(genome: Genome) -> None:
    cards_raw = [
        {"id": str(p.id), "location": f"chassis:{p.x:.1f},{p.y:.1f},{p.rotation}"}
        for p in genome.placements
    ]
    conns = compute_connections(cards_raw)
    for p in genome.placements:
        p.connections = [str(cid) for cid in conns.get(str(p.id), [])]


def check_anti_stacking(
    placements: Sequence[CardPlacement],
    max_overlap_ratio: float = 0.30,
) -> Optional[str]:
    """Prevents cards from stacking on top of each other (card-stacking exploit)."""
    boxes = [compute_card_box(p.x, p.y, p.rotation) for p in placements]
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            ratio = box_overlap_area(boxes[i], boxes[j]) / CARD_AREA_MM2
            if ratio > max_overlap_ratio:
                return (
                    f"Cards '{placements[i].card}' (#{placements[i].id}) and "
                    f"'{placements[j].card}' (#{placements[j].id}) stack ({ratio*100:.0f}% overlap)"
                )
    return None


def validate_genome(
    genome: Genome,
    pools: CardPools,
    max_overlap_ratio: float = 0.30,
    require_weapon: bool = True,
) -> Tuple[bool, List[str]]:
    """
    Strictly validates physical & game rules on `genome`.
    Populates `genome.csv_text`, `genome.primary_weapon`, `genome.total_weight`, `genome.drive_str` on pass.
    """
    by_name = pools.by_name
    if genome.chassis_name not in by_name:
        return False, [f"Invalid chassis {genome.chassis_name}"]

    # Anti-stacking check
    stack_err = check_anti_stacking(genome.placements, max_overlap_ratio=max_overlap_ratio)
    if stack_err:
        return False, [stack_err]

    # Strict chassis polygon containment for every card
    chassis_tpl = by_name[genome.chassis_name]["template"]
    for p in genome.placements:
        if p.card not in by_name:
            return False, [f"Unknown card {p.card}"]
        box = compute_card_box(p.x, p.y, p.rotation)
        is_w = by_name[p.card]["type"] == "weapon"
        if not box_inside_chassis_strict(box, chassis_tpl, is_weapon=is_w):
            return False, [f"Card {p.card} (#{p.id}) outside chassis polygon"]

    # Recompute exact physical connections
    recompute_genome_connections(genome)

    # Full engine validation (weight, drive, power chains, self-right P, template clearance)
    ok, errs, csv_text, state = build_and_validate_robot(genome.to_blueprint(), pools.catalog)
    if not ok or state is None:
        return False, errs

    weaps = [c.name for c in state.components.values() if c.card_type == "weapon" and c.is_active]
    if require_weapon and not weaps:
        return False, ["No active weapon"]

    # Must not have an excessive number of 0kg relay cards (prevents 0kg card-spam exploits)
    zero_wt_count = sum(1 for p in genome.placements if by_name[p.card]["weight"] == 0)
    if zero_wt_count > 4:
        return False, [f"Too many 0kg relay cards ({zero_wt_count} > 4)"]

    genome.csv_text = csv_text
    genome.primary_weapon = weaps[0] if weaps else "None"
    genome.total_weight = total_blueprint_weight(genome, by_name)
    genome.drive_str = f"{state.left_drive_max}L/{state.right_drive_max}R"
    return True, []


# ---------------------------------------------------------------------------
# Weight Trimming & Power Repair Helpers
# ---------------------------------------------------------------------------


def trim_to_weight(genome: Genome, pools: CardPools, rng: random.Random) -> bool:
    """
    Sheds non-essential weight (plates, extra wedges, wedge tier downgrades, extra forks,
    excess batteries/motors) so structurally useful mutations survive weight limits.
    """
    by_name = pools.by_name
    for _ in range(16):
        over = total_blueprint_weight(genome, by_name) - genome.weight_limit
        if over <= 0:
            return True

        # 1. Remove ablative plates first (TPU, Aluminum)
        removable = [
            p for p in genome.placements
            if p.card in ("TPU Plate", "Aluminum Plate")
        ]
        if removable:
            # Prefer exact match or smallest >= over
            pick = min(removable, key=lambda p: abs(by_name[p.card]["weight"] - over))
            genome.placements.remove(pick)
            continue

        # 2. Downgrade a wedge tier (AR500 -> Steel -> Titanium)
        downgradable_wedges = [
            p for p in genome.placements if p.card in ("AR500 Wedge", "Steel Wedge")
        ]
        if downgradable_wedges:
            pick = rng.choice(downgradable_wedges)
            pick.card = "Steel Wedge" if pick.card == "AR500 Wedge" else "Titanium Wedge"
            continue

        # 3. Drop Titanium Top Plate or UHMW Wraparound Armor or Forks/Horns or a second wedge
        wedges = [p for p in genome.placements if p.card in pools.wedges]
        extras = [
            p for p in genome.placements
            if p.card in ("Titanium Top Plate", "UHMW Wraparound Armor", "Forks", "Titanium Horns")
        ]
        if len(wedges) >= 2:
            extras.append(wedges[-1])
        if extras:
            pick = rng.choice(extras)
            genome.placements.remove(pick)
            continue

        # 4. Drop single wedge if still overweight
        if wedges:
            genome.placements.remove(wedges[0])
            continue

        # 5. Downgrade Banebots T81 Heavy Wheels (3kg) -> High Grip (2kg) or Snap (1kg)
        heavy_wheels = [p for p in genome.placements if p.card == "Banebots T81 Heavy Wheels"]
        if heavy_wheels:
            rng.choice(heavy_wheels).card = rng.choice(["High Grip Tires", "Snap Wheels"])
            continue

        # 6. Downgrade Galaxy 1000 3S (6kg) -> Tattu 450 4S (5kg)
        big_bats = [p for p in genome.placements if p.card == "Galaxy 1000 3S"]
        if big_bats:
            rng.choice(big_bats).card = "Tattu 450 4S"
            continue

        return False
    return total_blueprint_weight(genome, by_name) <= genome.weight_limit


def pad_spare_weight(genome: Genome, pools: CardPools, rng: random.Random) -> None:
    """Optionally spends spare weight on useful armor, forks, top plate, or wedge upgrades."""
    by_name = pools.by_name
    chassis_tpl = by_name[genome.chassis_name]["template"]

    for _ in range(4):
        spare = genome.weight_limit - total_blueprint_weight(genome, by_name)
        if spare <= 0:
            break

        # Upgrade an existing wedge tier if spare >= 1
        upgradable_wedges = [p for p in genome.placements if p.card in ("Titanium Wedge", "Steel Wedge")]
        if upgradable_wedges and rng.random() < 0.35:
            pick = rng.choice(upgradable_wedges)
            pick.card = "Steel Wedge" if pick.card == "Titanium Wedge" else "AR500 Wedge"
            continue

        # Add a piece of armor/ground game that fits spare weight
        options = [
            c for c in (
                pools.wedges + pools.forks + pools.armor_plates
            )
            if by_name[c]["weight"] <= spare
        ]
        if not options:
            break
        card = rng.choice(options)
        existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
        zone = "front" if (card in pools.wedges or card in pools.forks) else rng.choice(
            ["front", "left", "right", "rear", "center"]
        )
        slot = find_free_slot(chassis_tpl, existing_boxes, rng, zone=zone, max_overlap_ratio=0.16)
        if slot is None:
            break
        x, y, rot = slot
        genome.placements.append(CardPlacement(next_placement_id(genome.placements), card, x, y, rot))


def _choose_suppliers_for_weapon(
    weapon_name: str,
    pools: CardPools,
    rng: random.Random,
    prefer_redundant: bool = False,
) -> List[str]:
    """Selects 1 or 2 motors/servos capable of supplying `weapon_name`'s S and P requirements."""
    reqs = parse_resource_counts(pools.by_name[weapon_name].get("requirements", ""))
    need_s = reqs.get("S", 0)
    need_p = reqs.get("P", 0)
    chosen: List[str] = []

    if need_s > 0:
        # Motor supply options sorted by S output
        motor_out = {
            m: parse_resource_counts(pools.by_name[m].get("outputs", "")).get("S", 0)
            for m in pools.motors
        }
        single_ok = [m for m, s in motor_out.items() if s >= need_s]
        pair_ok = [
            (m1, m2)
            for i, m1 in enumerate(pools.motors)
            for m2 in pools.motors[i:]
            if motor_out[m1] + motor_out[m2] >= need_s
            and pools.by_name[m1]["weight"] + pools.by_name[m2]["weight"] <= 9
        ]
        # Prefer redundant pairs where each motor alone is strong or combined exceeds need_s
        redundant_pairs = [
            (m1, m2)
            for (m1, m2) in pair_ok
            if motor_out[m1] + motor_out[m2] > need_s or not single_ok
        ]
        if (prefer_redundant or not single_ok) and pair_ok:
            pool = redundant_pairs if (prefer_redundant and redundant_pairs) else pair_ok
            m1, m2 = rng.choice(pool)
            chosen.extend([m1, m2])
        elif single_ok:
            chosen.append(rng.choice(single_ok))

    if need_p > 0:
        servo_out = {
            sv: parse_resource_counts(pools.by_name[sv].get("outputs", "")).get("P", 0)
            for sv in pools.servos
        }
        single_ok = [sv for sv, p in servo_out.items() if p >= need_p]
        pair_ok = [
            (s1, s2)
            for i, s1 in enumerate(pools.servos)
            for s2 in pools.servos[i:]
            if servo_out[s1] + servo_out[s2] >= need_p
            and pools.by_name[s1]["weight"] + pools.by_name[s2]["weight"] <= 8
        ]
        if (prefer_redundant or not single_ok) and pair_ok:
            s1, s2 = rng.choice(pair_ok)
            chosen.extend([s1, s2])
        elif single_ok:
            chosen.append(rng.choice(single_ok))

    return chosen


def _attach_suppliers_to_weapon(
    genome: Genome,
    weapon_p: CardPlacement,
    suppliers: List[str],
    pools: CardPools,
    rng: random.Random,
) -> bool:
    """Places motor/servo cards touching `weapon_p` and bridges to a battery if needed."""
    by_name = pools.by_name
    chassis_tpl = by_name[genome.chassis_name]["template"]
    wbox = compute_card_box(weapon_p.x, weapon_p.y, weapon_p.rotation)
    bat_boxes = [
        compute_card_box(p.x, p.y, p.rotation)
        for p in genome.placements
        if p.card in pools.batteries
    ]

    placed_sup: List[CardPlacement] = []
    for sup_name in suppliers:
        existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
        slot = None
        # First try placing touching BOTH weapon and an existing battery!
        rng.shuffle(bat_boxes)
        for bbox in bat_boxes:
            slot = find_touching_slot(
                wbox, chassis_tpl, existing_boxes, rng,
                extra_touch_box=bbox, max_overlap_ratio=0.22,
            )
            if slot is not None:
                break
        # Fallback: place touching weapon, then bridge to battery with Wires/Heavy Gauge Wire/PSP
        if slot is None:
            slot = find_touching_slot(
                wbox, chassis_tpl, existing_boxes, rng,
                prefer_side="center", max_overlap_ratio=0.22,
            )
        if slot is None:
            return False
        sx, sy, srot = slot
        sp = CardPlacement(next_placement_id(genome.placements), sup_name, sx, sy, srot)
        genome.placements.append(sp)
        placed_sup.append(sp)

        # If this supplier doesn't touch any battery, try bridging with a 0kg power relay
        sbox = compute_card_box(sp.x, sp.y, sp.rotation)
        touches_bat = any(boxes_touch(sbox, bb) for bb in bat_boxes)
        if not touches_bat and bat_boxes:
            relay_card = rng.choice(["Heavy Gauge Wire", "Power Switch Protector", "Wires"])
            ex_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
            for bb in bat_boxes:
                rslot = find_touching_slot(
                    sbox, chassis_tpl, ex_boxes, rng,
                    extra_touch_box=bb, max_overlap_ratio=0.22,
                )
                if rslot is not None:
                    rx, ry, rrot = rslot
                    genome.placements.append(
                        CardPlacement(next_placement_id(genome.placements), relay_card, rx, ry, rrot)
                    )
                    touches_bat = True
                    break
            # If still not bridged, add a compact Galaxy 120 / Galaxy 300 3S battery touching the motor!
            if not touches_bat:
                bat_card = rng.choice(["Galaxy 120", "Galaxy 300 3S"])
                bslot = find_touching_slot(
                    sbox, chassis_tpl, ex_boxes, rng,
                    prefer_side="center", max_overlap_ratio=0.22,
                )
                if bslot is not None:
                    bx, by, brot = bslot
                    genome.placements.append(
                        CardPlacement(next_placement_id(genome.placements), bat_card, bx, by, brot)
                    )
    return bool(placed_sup)


# ---------------------------------------------------------------------------
# 12 Structural Mutation Operators + Structural Crossover
# ---------------------------------------------------------------------------


def mutate_weapon_power_redundancy(genome: Genome, pools: CardPools, rng: random.Random) -> Tuple[bool, str]:
    """
    Experiments with making weapons more reliable:
      (a) Add a redundant backup motor/servo touching the weapon,
      (b) Split a large weapon motor into two smaller motors,
      (c) Insert a 0kg Power Switch Protector / Heavy Gauge Wire / Belt / Timing Pulley / Simple ESC
          touching a weapon motor or battery.
    """
    by_name = pools.by_name
    chassis_tpl = by_name[genome.chassis_name]["template"]
    weapons = [p for p in genome.placements if by_name[p.card]["type"] == "weapon"]
    if not weapons:
        return False, ""
    wp = rng.choice(weapons)
    wbox = compute_card_box(wp.x, wp.y, wp.rotation)
    reqs = parse_resource_counts(by_name[wp.card].get("requirements", ""))

    mode = rng.choice(["add_backup_supplier", "split_motor", "add_relay_or_esc"])

    if mode == "add_backup_supplier":
        # Add an extra motor or servo directly touching the weapon for true redundancy!
        if reqs.get("S", 0) > 0:
            sup = rng.choice(pools.motors[:4])  # Brushless, N20, 22mm, Repeat 2207
        elif reqs.get("P", 0) > 0:
            sup = rng.choice(pools.servos[:3])
        else:
            return False, ""
        ok = _attach_suppliers_to_weapon(genome, wp, [sup], pools, rng)
        if not ok:
            return False, ""
        trim_to_weight(genome, pools, rng)
        return True, f"redundant_motor({sup})"

    if mode == "split_motor" and reqs.get("S", 0) > 0:
        # Find motors currently touching this weapon and replace with a redundant pair
        touching_motors = [
            p for p in genome.placements
            if p.card in pools.motors and boxes_touch(compute_card_box(p.x, p.y, p.rotation), wbox)
        ]
        # Avoid deleting motors that also touch wheels
        wheel_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements if p.card in pools.wheels]
        pure_weapon_motors = [
            m for m in touching_motors
            if not any(boxes_touch(compute_card_box(m.x, m.y, m.rotation), wb) for wb in wheel_boxes)
        ]
        if not pure_weapon_motors:
            return False, ""
        for m in pure_weapon_motors:
            genome.placements.remove(m)
        new_sups = _choose_suppliers_for_weapon(wp.card, pools, rng, prefer_redundant=True)
        # Filter to S suppliers only (keep existing P servos untouched)
        s_sups = [s for s in new_sups if s in pools.motors]
        if not s_sups:
            return False, ""
        if not _attach_suppliers_to_weapon(genome, wp, s_sups, pools, rng):
            return False, ""
        trim_to_weight(genome, pools, rng)
        return True, f"split_weapon_motors({'+'.join(s_sups)})"

    # mode == "add_relay_or_esc": add a 0kg/1kg relay or protector bridging core components
    relay_choices = pools.power_relays + pools.spin_relays
    relay = rng.choice(relay_choices)
    if relay in pools.spin_relays:
        anchors = [p for p in genome.placements if p.card in pools.motors or by_name[p.card]["type"] == "weapon"]
    else:
        anchors = [p for p in genome.placements if p.card in pools.batteries or p.card in pools.motors]
    if not anchors:
        return False, ""
    anchor = rng.choice(anchors)
    abox = compute_card_box(anchor.x, anchor.y, anchor.rotation)
    existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
    slot = find_touching_slot(abox, chassis_tpl, existing_boxes, rng, max_overlap_ratio=0.18)
    if slot is None:
        return False, ""
    rx, ry, rrot = slot
    genome.placements.append(CardPlacement(next_placement_id(genome.placements), relay, rx, ry, rrot))
    trim_to_weight(genome, pools, rng)
    return True, f"add_relay({relay})"


def mutate_weapon_position(genome: Genome, pools: CardPools, rng: random.Random) -> Tuple[bool, str]:
    """
    Permutes weapon position & orientation (front-center, front-left, front-right,
    pushed forward for extra reach, tucked back for safety, flank 90/270, or rear 180)
    and re-attaches its weapon-only suppliers so power stays intact!
    """
    by_name = pools.by_name
    chassis_tpl = by_name[genome.chassis_name]["template"]
    weapons = [p for p in genome.placements if by_name[p.card]["type"] == "weapon"]
    if not weapons:
        return False, ""
    wp = rng.choice(weapons)
    old_box = compute_card_box(wp.x, wp.y, wp.rotation)

    # Identify pure weapon suppliers (touching weapon, not touching wheels or self-righter)
    wheel_or_sr_boxes = [
        compute_card_box(p.x, p.y, p.rotation)
        for p in genome.placements
        if p.card in pools.wheels or p.card in pools.self_righters
    ]
    pure_sups = [
        p for p in genome.placements
        if (p.card in pools.motors or p.card in pools.servos)
        and boxes_touch(compute_card_box(p.x, p.y, p.rotation), old_box)
        and not any(boxes_touch(compute_card_box(p.x, p.y, p.rotation), wb) for wb in wheel_or_sr_boxes)
    ]

    # Decide new zone & rotation
    style = rng.choice([
        ("front_offset", 0),
        ("front_reach", 0),
        ("front_tuck", 0),
        ("left_flank", 270),
        ("right_flank", 90),
        ("rear", 180),
    ])
    kind, target_rot = style
    tpl_bounds = CHASSIS_TEMPLATES[chassis_tpl]["bounds"]

    # Temporarily remove wp & pure_sups to search clean slots
    sup_names = [s.card for s in pure_sups]
    genome.placements.remove(wp)
    for s in pure_sups:
        genome.placements.remove(s)

    existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]

    new_slot: Optional[Tuple[float, float, int]] = None
    if kind == "front_reach":
        nx = wp.x + rng.choice([-20.0, -10.0, 0.0, 10.0, 20.0])
        ny = max(snap10(tpl_bounds["y"] - 20.0), wp.y - rng.choice([10.0, 20.0]))
        box = compute_card_box(nx, ny, 0)
        if box_inside_chassis_strict(box, chassis_tpl, is_weapon=True) and max_card_overlap_ratio(box, existing_boxes) <= 0.20:
            new_slot = (nx, ny, 0)
    elif kind == "front_tuck":
        nx = wp.x + rng.choice([-20.0, -10.0, 0.0, 10.0, 20.0])
        ny = wp.y + rng.choice([10.0, 20.0])
        box = compute_card_box(nx, ny, 0)
        if box_inside_chassis_strict(box, chassis_tpl, is_weapon=True) and max_card_overlap_ratio(box, existing_boxes) <= 0.20:
            new_slot = (nx, ny, 0)
    elif kind == "front_offset":
        zone = rng.choice(["front_left", "front_right", "front"])
        new_slot = find_free_slot(chassis_tpl, existing_boxes, rng, zone=zone, is_weapon=True, rotations=(0,))
    elif kind == "left_flank":
        new_slot = find_free_slot(chassis_tpl, existing_boxes, rng, zone="left", is_weapon=True, rotations=(270,))
    elif kind == "right_flank":
        new_slot = find_free_slot(chassis_tpl, existing_boxes, rng, zone="right", is_weapon=True, rotations=(90,))
    elif kind == "rear":
        new_slot = find_free_slot(chassis_tpl, existing_boxes, rng, zone="rear", is_weapon=True, rotations=(180,))

    if new_slot is None:
        return False, ""

    wp.x, wp.y, wp.rotation = new_slot
    genome.placements.append(wp)

    if sup_names:
        if not _attach_suppliers_to_weapon(genome, wp, sup_names, pools, rng):
            return False, ""

    trim_to_weight(genome, pools, rng)
    return True, f"move_weapon({wp.card}->{kind}@{int(wp.x)},{int(wp.y)},r{wp.rotation})"


def mutate_weapon_swap(
    genome: Genome,
    pools: CardPools,
    rng: random.Random,
    pin_weapon: Optional[str] = None,
) -> Tuple[bool, str]:
    """Swaps primary weapon to another weapon and adapts its motor/servo power train."""
    if pin_weapon is not None:
        return False, ""
    by_name = pools.by_name
    weapons = [p for p in genome.placements if by_name[p.card]["type"] == "weapon"]
    if not weapons:
        return False, ""
    wp = rng.choice(weapons)
    choices = [w for w in pools.weapons if w != wp.card]
    new_w = rng.choice(choices)

    old_box = compute_card_box(wp.x, wp.y, wp.rotation)
    wheel_or_sr_boxes = [
        compute_card_box(p.x, p.y, p.rotation)
        for p in genome.placements
        if p.card in pools.wheels or p.card in pools.self_righters
    ]
    pure_sups = [
        p for p in genome.placements
        if (p.card in pools.motors or p.card in pools.servos)
        and boxes_touch(compute_card_box(p.x, p.y, p.rotation), old_box)
        and not any(boxes_touch(compute_card_box(p.x, p.y, p.rotation), wb) for wb in wheel_or_sr_boxes)
    ]
    for s in pure_sups:
        genome.placements.remove(s)

    wp.card = new_w
    sups = _choose_suppliers_for_weapon(new_w, pools, rng, prefer_redundant=(rng.random() < 0.35))
    if not _attach_suppliers_to_weapon(genome, wp, sups, pools, rng):
        return False, ""
    if not trim_to_weight(genome, pools, rng):
        return False, ""
    pad_spare_weight(genome, pools, rng)
    return True, f"swap_weapon({new_w})"


def mutate_add_or_remove_second_weapon(
    genome: Genome,
    pools: CardPools,
    rng: random.Random,
    pin_weapon: Optional[str] = None,
) -> Tuple[bool, str]:
    """Tests dual-weapon layouts (front + secondary offset/flank/rear weapon) or trims back to 1 weapon."""
    by_name = pools.by_name
    chassis_tpl = by_name[genome.chassis_name]["template"]
    weapons = [p for p in genome.placements if by_name[p.card]["type"] == "weapon"]

    if len(weapons) >= 2 and rng.random() < 0.6:
        # Remove secondary weapon (preserve pinned weapon if set)
        removable = [w for w in weapons if w.card != pin_weapon] or weapons[1:]
        rem = rng.choice(removable)
        rbox = compute_card_box(rem.x, rem.y, rem.rotation)
        genome.placements.remove(rem)
        # Also remove pure suppliers of rem
        other_boxes = [
            compute_card_box(p.x, p.y, p.rotation)
            for p in genome.placements
            if by_name[p.card]["type"] == "weapon" or p.card in pools.wheels or p.card in pools.self_righters
        ]
        for p in list(genome.placements):
            if (p.card in pools.motors or p.card in pools.servos) and boxes_touch(compute_card_box(p.x, p.y, p.rotation), rbox):
                if not any(boxes_touch(compute_card_box(p.x, p.y, p.rotation), ob) for ob in other_boxes):
                    genome.placements.remove(p)
        pad_spare_weight(genome, pools, rng)
        return True, f"drop_2nd_weapon({rem.card})"

    if len(weapons) >= 2:
        return False, ""

    # Add a compact secondary weapon (<= 4 kg) on a clear flank/rear/offset front slot
    compact_weapons = [w for w in pools.weapons if by_name[w]["weight"] <= 4]
    sec_w = rng.choice(compact_weapons)
    zone, rot = rng.choice([("rear", 180), ("left", 270), ("right", 90), ("front_left", 0), ("front_right", 0)])
    existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
    slot = find_free_slot(chassis_tpl, existing_boxes, rng, zone=zone, is_weapon=True, rotations=(rot,))
    if slot is None:
        return False, ""
    wx, wy, wrot = slot
    wp2 = CardPlacement(next_placement_id(genome.placements), sec_w, wx, wy, wrot)
    genome.placements.append(wp2)
    sups = _choose_suppliers_for_weapon(sec_w, pools, rng, prefer_redundant=False)
    if not _attach_suppliers_to_weapon(genome, wp2, sups, pools, rng):
        return False, ""
    if not trim_to_weight(genome, pools, rng):
        return False, ""
    return True, f"add_2nd_weapon({sec_w}@{zone})"


def mutate_battery_redundancy(genome: Genome, pools: CardPools, rng: random.Random) -> Tuple[bool, str]:
    """Mutates battery sizing or adds a redundant backup battery / protector."""
    by_name = pools.by_name
    chassis_tpl = by_name[genome.chassis_name]["template"]
    bats = [p for p in genome.placements if p.card in pools.batteries]
    if not bats:
        return False, ""

    action = rng.choice(["upgrade_or_swap", "add_redundant_battery", "protect_battery"])
    if action == "upgrade_or_swap":
        bp = rng.choice(bats)
        choices = [b for b in pools.batteries if b != bp.card]
        bp.card = rng.choice(choices)
        if not trim_to_weight(genome, pools, rng):
            return False, ""
        pad_spare_weight(genome, pools, rng)
        return True, f"swap_battery({bp.card})"

    if action == "add_redundant_battery":
        # Add an extra Galaxy 120 or Galaxy 300 3S touching a motor or existing battery
        new_bat = rng.choice(["Galaxy 120", "Galaxy 300 3S", "Tattu 450 4S"])
        anchors = [p for p in genome.placements if p.card in pools.motors or p.card in pools.servos]
        if not anchors:
            return False, ""
        anchor = rng.choice(anchors)
        abox = compute_card_box(anchor.x, anchor.y, anchor.rotation)
        existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
        slot = find_touching_slot(abox, chassis_tpl, existing_boxes, rng, max_overlap_ratio=0.18)
        if slot is None:
            return False, ""
        bx, by, brot = slot
        genome.placements.append(CardPlacement(next_placement_id(genome.placements), new_bat, bx, by, brot))
        if not trim_to_weight(genome, pools, rng):
            return False, ""
        return True, f"add_backup_battery({new_bat})"

    # protect_battery: place a Power Switch Protector or Heavy Gauge Wire touching battery
    bp = rng.choice(bats)
    bbox = compute_card_box(bp.x, bp.y, bp.rotation)
    existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
    prot = rng.choice(["Power Switch Protector", "Heavy Gauge Wire", "Simple ESC"])
    slot = find_touching_slot(bbox, chassis_tpl, existing_boxes, rng, max_overlap_ratio=0.18)
    if slot is None:
        return False, ""
    px, py, prot_rot = slot
    genome.placements.append(CardPlacement(next_placement_id(genome.placements), prot, px, py, prot_rot))
    if not trim_to_weight(genome, pools, rng):
        return False, ""
    return True, f"battery_protector({prot})"


def mutate_drive_train(genome: Genome, pools: CardPools, rng: random.Random) -> Tuple[bool, str]:
    """Mutates wheel types, drive motors, adds redundant drive motors, or toggles 2WD/4WD."""
    by_name = pools.by_name
    chassis_tpl = by_name[genome.chassis_name]["template"]
    wheels = [p for p in genome.placements if p.card in pools.wheels]
    if not wheels:
        return False, ""

    action = rng.choice(["swap_wheel_pair", "swap_single_wheel", "swap_drive_motor", "add_redundant_drive_motor"])
    if action == "swap_wheel_pair":
        # Swap all wheels of one type to another wheel type (maintaining symmetry)
        cur_type = rng.choice(list({w.card for w in wheels}))
        new_type = rng.choice([w for w in pools.wheels if w != cur_type])
        for w in wheels:
            if w.card == cur_type:
                w.card = new_type
        if not trim_to_weight(genome, pools, rng):
            return False, ""
        pad_spare_weight(genome, pools, rng)
        return True, f"wheels({cur_type}->{new_type})"

    if action == "swap_single_wheel":
        w = rng.choice(wheels)
        w.card = rng.choice([wc for wc in pools.wheels if wc != w.card])
        if not trim_to_weight(genome, pools, rng):
            return False, ""
        return True, f"wheel_single({w.card})"

    wheel_boxes = [compute_card_box(w.x, w.y, w.rotation) for w in wheels]
    drive_motors = [
        p for p in genome.placements
        if p.card in pools.motors and any(boxes_touch(compute_card_box(p.x, p.y, p.rotation), wb) for wb in wheel_boxes)
    ]
    if not drive_motors:
        return False, ""

    if action == "swap_drive_motor":
        cur_m = rng.choice(list({m.card for m in drive_motors}))
        new_m = rng.choice([m for m in pools.motors if m != cur_m])
        for m in drive_motors:
            if m.card == cur_m:
                m.card = new_m
        if not trim_to_weight(genome, pools, rng):
            return False, ""
        pad_spare_weight(genome, pools, rng)
        return True, f"drive_motors({cur_m}->{new_m})"

    # add_redundant_drive_motor: add an extra compact motor touching a drive wheel and battery
    target_w = rng.choice(wheels)
    wbox = compute_card_box(target_w.x, target_w.y, target_w.rotation)
    bat_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements if p.card in pools.batteries]
    existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
    slot = None
    for bb in bat_boxes:
        slot = find_touching_slot(wbox, chassis_tpl, existing_boxes, rng, extra_touch_box=bb, max_overlap_ratio=0.22)
        if slot is not None:
            break
    if slot is None:
        return False, ""
    mx, my, mrot = slot
    mcard = rng.choice(["Brushless Motor", "N20 Spark Gearmotor", "22mm Beetle Gearmotor"])
    genome.placements.append(CardPlacement(next_placement_id(genome.placements), mcard, mx, my, mrot))
    if not trim_to_weight(genome, pools, rng):
        return False, ""
    return True, f"redundant_drive_motor({mcard})"


def mutate_ground_game(genome: Genome, pools: CardPools, rng: random.Random) -> Tuple[bool, str]:
    """
    Explores ground-game configurations:
      - Wedge -> Forks / Titanium Horns (exploiting 'forks always raise wedges'!)
      - Dual wedges -> Single wedge + Forks/Horns/Armor
      - Add Forks/Horns or Wedge to front/flanks/rear
      - Upgrade/downgrade wedge tier
    """
    by_name = pools.by_name
    chassis_tpl = by_name[genome.chassis_name]["template"]
    wedges = [p for p in genome.placements if p.card in pools.wedges]
    forks = [p for p in genome.placements if p.card in pools.forks]

    action = rng.choice([
        "wedge_to_forks",
        "single_wedge_plus_forks",
        "add_forks",
        "forks_to_wedge",
        "add_or_upgrade_wedge",
        "drop_wedge",
    ])

    if action == "wedge_to_forks" and wedges:
        wp = rng.choice(wedges)
        wp.card = rng.choice(pools.forks)  # Forks or Titanium Horns
        pad_spare_weight(genome, pools, rng)
        return True, f"wedge_to_{wp.card}"

    if action == "single_wedge_plus_forks" and len(wedges) >= 2:
        # Keep 1 heavy wedge for front side-redirect, swap the 2nd wedge to Forks/Titanium Horns!
        wedges[0].card = rng.choice(["Steel Wedge", "AR500 Wedge"])
        wedges[1].card = rng.choice(pools.forks)
        trim_to_weight(genome, pools, rng)
        pad_spare_weight(genome, pools, rng)
        return True, f"1wedge_plus_{wedges[1].card}"

    if action == "add_forks":
        fcard = rng.choice(pools.forks)
        existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
        zone = rng.choice(["front", "front_left", "front_right"])
        slot = find_free_slot(chassis_tpl, existing_boxes, rng, zone=zone, max_overlap_ratio=0.18, rotations=(0,))
        if slot is None:
            return False, ""
        fx, fy, frot = slot
        genome.placements.append(CardPlacement(next_placement_id(genome.placements), fcard, fx, fy, frot))
        if not trim_to_weight(genome, pools, rng):
            return False, ""
        return True, f"add_{fcard}"

    if action == "forks_to_wedge" and forks:
        fp = rng.choice(forks)
        fp.card = rng.choice(pools.wedges)
        if not trim_to_weight(genome, pools, rng):
            return False, ""
        return True, f"forks_to_{fp.card}"

    if action == "add_or_upgrade_wedge":
        if wedges and rng.random() < 0.5:
            wp = rng.choice(wedges)
            wp.card = rng.choice([w for w in pools.wedges if w != wp.card])
            if not trim_to_weight(genome, pools, rng):
                return False, ""
            return True, f"wedge_tier({wp.card})"
        wcard = rng.choice(pools.wedges)
        zone = rng.choice(["front", "front_left", "front_right", "left", "right", "rear"])
        rot = {"front": 0, "front_left": 0, "front_right": 0, "left": 270, "right": 90, "rear": 180}[zone]
        existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
        slot = find_free_slot(chassis_tpl, existing_boxes, rng, zone=zone, max_overlap_ratio=0.18, rotations=(rot, 0, 90))
        if slot is None:
            return False, ""
        wx, wy, wrot = slot
        genome.placements.append(CardPlacement(next_placement_id(genome.placements), wcard, wx, wy, wrot))
        if not trim_to_weight(genome, pools, rng):
            return False, ""
        return True, f"add_wedge({wcard}@{zone})"

    if action == "drop_wedge" and wedges:
        rem = rng.choice(wedges)
        genome.placements.remove(rem)
        pad_spare_weight(genome, pools, rng)
        return True, f"drop_wedge({rem.card})"

    return False, ""


def mutate_armor_and_counters(genome: Genome, pools: CardPools, rng: random.Random) -> Tuple[bool, str]:
    """Toggles Titanium Top Plate (anti-overhead), UHMW Wraparound Armor, Aluminum/TPU plates."""
    by_name = pools.by_name
    chassis_tpl = by_name[genome.chassis_name]["template"]
    plates = [p for p in genome.placements if p.card in pools.armor_plates]

    action = rng.choice(["add_top_plate", "add_uhmw", "add_plate", "swap_plate", "drop_plate"])

    if action == "add_top_plate":
        # Overhead counter against Crushing Claw & Hammer Saw!
        existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
        slot = find_free_slot(chassis_tpl, existing_boxes, rng, zone=rng.choice(["center", "rear", "left", "right"]), max_overlap_ratio=0.18)
        if slot is None:
            return False, ""
        x, y, rot = slot
        genome.placements.append(CardPlacement(next_placement_id(genome.placements), "Titanium Top Plate", x, y, rot))
        if not trim_to_weight(genome, pools, rng):
            return False, ""
        return True, "add_top_plate"

    if action == "add_uhmw":
        existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
        zone = rng.choice(["rear", "left", "right", "front"])
        slot = find_free_slot(chassis_tpl, existing_boxes, rng, zone=zone, max_overlap_ratio=0.18)
        if slot is None:
            return False, ""
        x, y, rot = slot
        genome.placements.append(CardPlacement(next_placement_id(genome.placements), "UHMW Wraparound Armor", x, y, rot))
        if not trim_to_weight(genome, pools, rng):
            return False, ""
        return True, f"add_uhmw@{zone}"

    if action == "add_plate":
        pcard = rng.choice(["Aluminum Plate", "TPU Plate"])
        existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
        zone = rng.choice(["front", "left", "right", "rear"])
        slot = find_free_slot(chassis_tpl, existing_boxes, rng, zone=zone, max_overlap_ratio=0.18)
        if slot is None:
            return False, ""
        x, y, rot = slot
        genome.placements.append(CardPlacement(next_placement_id(genome.placements), pcard, x, y, rot))
        if not trim_to_weight(genome, pools, rng):
            return False, ""
        return True, f"add_{pcard}"

    if action == "swap_plate" and plates:
        pp = rng.choice(plates)
        pp.card = rng.choice([c for c in pools.armor_plates if c != pp.card])
        if not trim_to_weight(genome, pools, rng):
            return False, ""
        return True, f"swap_armor({pp.card})"

    if action == "drop_plate" and plates:
        rem = rng.choice(plates)
        genome.placements.remove(rem)
        pad_spare_weight(genome, pools, rng)
        return True, f"drop_armor({rem.card})"

    return False, ""


def mutate_self_righting(genome: Genome, pools: CardPools, rng: random.Random) -> Tuple[bool, str]:
    """Adds a Self righting arm + Micro Servo touching a battery, or removes an existing one."""
    by_name = pools.by_name
    chassis_tpl = by_name[genome.chassis_name]["template"]
    srs = [p for p in genome.placements if p.card in pools.self_righters]

    if srs:
        # Remove self-righting arm (and pure Micro Servo if not powering a weapon)
        sr = srs[0]
        sr_box = compute_card_box(sr.x, sr.y, sr.rotation)
        genome.placements.remove(sr)
        w_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements if by_name[p.card]["type"] == "weapon"]
        for p in list(genome.placements):
            if p.card == "Micro Servo" and boxes_touch(compute_card_box(p.x, p.y, p.rotation), sr_box):
                if not any(boxes_touch(compute_card_box(p.x, p.y, p.rotation), wb) for wb in w_boxes):
                    genome.placements.remove(p)
        pad_spare_weight(genome, pools, rng)
        return True, "remove_srimech"

    # Add Micro Servo touching a battery, then Self righting arm touching that servo
    bats = [p for p in genome.placements if p.card in pools.batteries]
    if not bats:
        return False, ""
    bat = rng.choice(bats)
    bbox = compute_card_box(bat.x, bat.y, bat.rotation)
    existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
    sv_slot = find_touching_slot(bbox, chassis_tpl, existing_boxes, rng, prefer_side="rear", max_overlap_ratio=0.20)
    if sv_slot is None:
        return False, ""
    svx, svy, svrot = sv_slot
    sv = CardPlacement(next_placement_id(genome.placements), "Micro Servo", svx, svy, svrot)
    genome.placements.append(sv)

    sv_box = compute_card_box(sv.x, sv.y, sv.rotation)
    existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
    sr_slot = find_touching_slot(sv_box, chassis_tpl, existing_boxes, rng, prefer_side="rear", max_overlap_ratio=0.20)
    if sr_slot is None:
        return False, ""
    srx, sry, srrot = sr_slot
    genome.placements.append(CardPlacement(next_placement_id(genome.placements), "Self righting arm", srx, sry, srrot))
    if not trim_to_weight(genome, pools, rng):
        return False, ""
    return True, "add_srimech"


def mutate_reposition_card(genome: Genome, pools: CardPools, rng: random.Random) -> Tuple[bool, str]:
    """Perturbs position/rotation of an armor, wedge, fork, or relay card on the 10mm grid."""
    by_name = pools.by_name
    chassis_tpl = by_name[genome.chassis_name]["template"]
    movable = [
        p for p in genome.placements
        if p.card in (pools.wedges + pools.forks + pools.armor_plates + pools.power_relays + pools.spin_relays)
    ]
    if not movable:
        return False, ""
    target = rng.choice(movable)
    others = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements if p is not target]

    if rng.random() < 0.5:
        # Local nudge
        dx = rng.choice([-30.0, -20.0, -10.0, 0.0, 10.0, 20.0, 30.0])
        dy = rng.choice([-30.0, -20.0, -10.0, 0.0, 10.0, 20.0, 30.0])
        nrot = rng.choice([target.rotation, (target.rotation + 90) % 360])
        nx, ny = snap10(target.x + dx), snap10(target.y + dy)
        box = compute_card_box(nx, ny, nrot)
        if box_inside_chassis_strict(box, chassis_tpl) and max_card_overlap_ratio(box, others) <= 0.18:
            target.x, target.y, target.rotation = nx, ny, nrot
            return True, f"nudge({target.card})"
    else:
        # Relocate to a new zone
        zone = rng.choice(["front", "front_left", "front_right", "left", "right", "rear"])
        slot = find_free_slot(chassis_tpl, others, rng, zone=zone, max_overlap_ratio=0.18)
        if slot is not None:
            target.x, target.y, target.rotation = slot
            return True, f"relocate({target.card}->{zone})"
    return False, ""


def mutate_chassis(genome: Genome, pools: CardPools, rng: random.Random) -> Tuple[bool, str]:
    """
    Re-homes a robot's weapon + ground-game/armor package onto a different chassis template
    by using a structurally valid drive/battery core on the target chassis and mounting
    this genome's weapons, suppliers, wedges, forks, and armor cleanly onto it.
    """
    by_name = pools.by_name
    other_chassis = [c for c in pools.chassis if c != genome.chassis_name]
    new_chassis = rng.choice(other_chassis)
    new_tpl = by_name[new_chassis]["template"]

    # Pick a clean drive+battery core blueprint matching the target chassis
    donor_bps = [
        bp for bp in get_blueprints()
        if bp.chassis_name == new_chassis and bp.weight_limit <= genome.weight_limit + 5
    ]
    if not donor_bps:
        donor_bps = [bp for bp in get_blueprints() if bp.chassis_name == new_chassis]
    if not donor_bps:
        return False, ""
    donor = rng.choice(donor_bps)

    # Extract weapon(s) and armor/ground-game cards from current genome
    orig_weapons = [p.card for p in genome.placements if by_name[p.card]["type"] == "weapon"]
    gg_set = set(pools.wedges + pools.forks + pools.armor_plates)
    orig_armor = [p.card for p in genome.placements if p.card in gg_set]
    if not orig_weapons:
        return False, ""

    # Start from donor's drive + battery core (drop donor's weapons, pure weapon suppliers, armor)
    donor_weap_boxes = [
        compute_card_box(p.x, p.y, p.rotation)
        for p in donor.placements
        if by_name[p.card]["type"] == "weapon"
    ]
    donor_wheel_boxes = [
        compute_card_box(p.x, p.y, p.rotation)
        for p in donor.placements
        if p.card in pools.wheels
    ]
    core: List[CardPlacement] = []
    for p in donor.placements:
        if by_name[p.card]["type"] == "weapon" or p.card in gg_set:
            continue
        # Drop pure weapon motors/servos from donor
        pbox = compute_card_box(p.x, p.y, p.rotation)
        if (p.card in pools.motors or p.card in pools.servos):
            touches_w = any(boxes_touch(pbox, wb) for wb in donor_weap_boxes)
            touches_wh = any(boxes_touch(pbox, whb) for whb in donor_wheel_boxes)
            if touches_w and not touches_wh and p.card != "Micro Servo":
                continue
        core.append(CardPlacement(p.id, p.card, p.x, p.y, p.rotation))

    genome.chassis_name = new_chassis
    genome.placements = core

    # Mount primary weapon at donor's primary weapon slot (or front-center)
    donor_primary = next((p for p in donor.placements if by_name[p.card]["type"] == "weapon"), None)
    if donor_primary is not None:
        wp = CardPlacement(
            next_placement_id(genome.placements),
            orig_weapons[0],
            donor_primary.x,
            donor_primary.y,
            donor_primary.rotation,
        )
    else:
        existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
        slot = find_free_slot(new_tpl, existing_boxes, rng, zone="front", is_weapon=True, rotations=(0,))
        if slot is None:
            return False, ""
        wp = CardPlacement(next_placement_id(genome.placements), orig_weapons[0], slot[0], slot[1], slot[2])
    genome.placements.append(wp)

    sups = _choose_suppliers_for_weapon(wp.card, pools, rng, prefer_redundant=(rng.random() < 0.35))
    if not _attach_suppliers_to_weapon(genome, wp, sups, pools, rng):
        return False, ""

    # Re-attach armor / wedges / forks into open slots on new chassis
    rng.shuffle(orig_armor)
    for acard in orig_armor:
        existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in genome.placements]
        zone = "front" if (acard in pools.wedges or acard in pools.forks) else rng.choice(["rear", "left", "right", "center"])
        slot = find_free_slot(new_tpl, existing_boxes, rng, zone=zone, max_overlap_ratio=0.18)
        if slot is not None:
            genome.placements.append(CardPlacement(next_placement_id(genome.placements), acard, slot[0], slot[1], slot[2]))

    if not trim_to_weight(genome, pools, rng):
        return False, ""
    pad_spare_weight(genome, pools, rng)
    return True, f"chassis({new_tpl})"


def mutate_automata_style(genome: Genome, pools: CardPools, rng: random.Random) -> Tuple[bool, str]:
    choices = [a for a in ALL_ARCHETYPES if a != genome.automata_style]
    genome.automata_style = rng.choice(choices)
    return True, f"ai({genome.automata_style})"


def crossover_genomes(
    parent_a: Genome,
    parent_b: Genome,
    pools: CardPools,
    rng: random.Random,
    pin_weapon: Optional[str] = None,
) -> Optional[Genome]:
    """
    Structural crossover: inherits core layout/chassis/drive from Parent A, and
    transplants ground-game/armor package + AI style (or weapon + power package) from Parent B.
    """
    by_name = pools.by_name
    child = parent_a.clone()
    # Keep origin_seed concise across deep multi-generation crossovers (deduplicated root seeds, max 4)
    ancestors = []
    for raw_seed in (parent_a.origin_seed, parent_b.origin_seed):
        for tok in raw_seed.split("x"):
            if tok and tok not in ancestors:
                ancestors.append(tok)
    child.origin_seed = "x".join(ancestors[:4])
    chassis_tpl = by_name[child.chassis_name]["template"]

    # Transplant Parent B's armor & ground-game cards (wedges, forks, top plate, UHMW, plates)
    gg_set = set(pools.wedges + pools.forks + pools.armor_plates)
    child.placements = [p for p in child.placements if p.card not in gg_set]
    b_armor = [p for p in parent_b.placements if p.card in gg_set]
    rng.shuffle(b_armor)

    for bp in b_armor:
        existing_boxes = [compute_card_box(p.x, p.y, p.rotation) for p in child.placements]
        # Prefer same zone (front/rear/left/right)
        b_tpl = by_name[parent_b.chassis_name]["template"]
        bb = CHASSIS_TEMPLATES[b_tpl]["bounds"]
        rel_y = (bp.y - bb["y"]) / max(1.0, bb["height"])
        rel_x = (bp.x - bb["x"]) / max(1.0, bb["width"])
        if rel_y < 0.35:
            zone = "front_left" if rel_x < 0.45 else ("front_right" if rel_x > 0.55 else "front")
        elif rel_y > 0.65:
            zone = "rear"
        else:
            zone = "left" if rel_x < 0.5 else "right"
        slot = find_free_slot(chassis_tpl, existing_boxes, rng, zone=zone, max_overlap_ratio=0.18)
        if slot is not None:
            x, y, rot = slot
            child.placements.append(CardPlacement(next_placement_id(child.placements), bp.card, x, y, rot))

    if rng.random() < 0.5:
        child.automata_style = parent_b.automata_style

    if not trim_to_weight(child, pools, rng):
        return None
    pad_spare_weight(child, pools, rng)
    ok, _ = validate_genome(child, pools)
    if not ok:
        return None
    if pin_weapon is not None and child.primary_weapon != pin_weapon:
        return None
    child.mutations.append(f"crossover({parent_b.name})")
    return child


def apply_random_mutation(
    parent: Genome,
    pools: CardPools,
    rng: random.Random,
    pin_weapon: Optional[str] = None,
    max_attempts: int = 12,
) -> Optional[Genome]:
    """Applies 1-2 structural mutation operators and validates the resulting child."""
    weighted_ops = [
        (mutate_ground_game, 2.5),
        (mutate_weapon_power_redundancy, 2.2),
        (mutate_armor_and_counters, 2.0),
        (mutate_weapon_position, 1.8),
        (mutate_drive_train, 1.6),
        (mutate_battery_redundancy, 1.5),
        (mutate_reposition_card, 1.2),
        (mutate_self_righting, 1.0),
        (mutate_automata_style, 1.0),
        (mutate_add_or_remove_second_weapon, 0.9),
        (mutate_chassis, 0.8),
    ]
    if pin_weapon is None:
        weighted_ops.append((mutate_weapon_swap, 1.2))

    ops = [o for o, _ in weighted_ops]
    wts = [w for _, w in weighted_ops]

    for _ in range(max_attempts):
        child = parent.clone()
        n_muts = 1 if rng.random() < 0.72 else 2
        applied: List[str] = []
        for _ in range(n_muts):
            op = rng.choices(ops, weights=wts, k=1)[0]
            if op in (mutate_weapon_swap, mutate_add_or_remove_second_weapon):
                changed, tag = op(child, pools, rng, pin_weapon=pin_weapon)
            else:
                changed, tag = op(child, pools, rng)
            if changed and tag:
                applied.append(tag)
        if not applied:
            continue
        ok, _ = validate_genome(child, pools)
        if not ok:
            continue
        if pin_weapon is not None and child.primary_weapon != pin_weapon:
            continue
        child.mutations.extend(applied)
        return child
    return None


# ---------------------------------------------------------------------------
# Structural Pattern Analytics
# ---------------------------------------------------------------------------


def analyze_genome_features(genome: Genome, pools: CardPools) -> Dict[str, Any]:
    """Extracts interpretable structural design features for reporting."""
    by_name = pools.by_name
    weaps = [p for p in genome.placements if by_name[p.card]["type"] == "weapon"]
    wedges = [p for p in genome.placements if p.card in pools.wedges]
    forks = [p for p in genome.placements if p.card in pools.forks]
    top_plates = [p for p in genome.placements if p.card == "Titanium Top Plate"]
    uhmws = [p for p in genome.placements if p.card == "UHMW Wraparound Armor"]
    relays = [p for p in genome.placements if p.card in (pools.power_relays + pools.spin_relays)]
    bats = [p for p in genome.placements if p.card in pools.batteries]
    srs = [p for p in genome.placements if p.card in pools.self_righters]

    # Check if any weapon has redundant supply (> required S or > required P, or >=2 suppliers)
    has_redundant_weap_supply = False
    weapon_positions: List[str] = []
    tpl = by_name[genome.chassis_name]["template"]
    b = CHASSIS_TEMPLATES[tpl]["bounds"]
    mid_x = b["x"] + b["width"] * 0.5

    for wp in weaps:
        wbox = compute_card_box(wp.x, wp.y, wp.rotation)
        reqs = parse_resource_counts(by_name[wp.card].get("requirements", ""))
        need_s = reqs.get("S", 0)
        need_p = reqs.get("P", 0)
        sup_s = 0
        sup_p = 0
        sup_count = 0
        for p in genome.placements:
            if p.card in pools.motors or p.card in pools.servos:
                if boxes_touch(compute_card_box(p.x, p.y, p.rotation), wbox):
                    outs = parse_resource_counts(by_name[p.card].get("outputs", ""))
                    if need_s > 0 and outs.get("S", 0) > 0:
                        sup_s += outs["S"]
                        sup_count += 1
                    if need_p > 0 and outs.get("P", 0) > 0:
                        sup_p += outs["P"]
                        sup_count += 1
        if (need_s > 0 and sup_s > need_s and sup_count >= 2) or (need_p > 0 and sup_p > need_p and sup_count >= 2):
            has_redundant_weap_supply = True

        cx = 0.5 * (wbox[0] + wbox[2])
        if wp.rotation % 360 == 180:
            weapon_positions.append("rear")
        elif wp.rotation % 360 in (90, 270):
            weapon_positions.append("flank")
        elif abs(cx - mid_x) > 35.0:
            weapon_positions.append("front_offset")
        else:
            weapon_positions.append("front_center")

    return {
        "chassis_template": tpl,
        "weapon_count": len(weaps),
        "weapons": [w.card for w in weaps],
        "weapon_positions": weapon_positions,
        "wedge_count": len(wedges),
        "has_forks": len(forks) > 0,
        "fork_count": len(forks),
        "has_top_plate": len(top_plates) > 0,
        "has_uhmw": len(uhmws) > 0,
        "has_relays": len(relays) > 0,
        "relays": [r.card for r in relays],
        "battery_count": len(bats),
        "has_srimech": len(srs) > 0,
        "has_redundant_weapon_supply": has_redundant_weap_supply,
    }


# ---------------------------------------------------------------------------
# Parallel Fitness Evaluation
# ---------------------------------------------------------------------------


def evaluate_population(
    population: List[Genome],
    opponents: List[Tuple[str, str, Optional[str]]],
    bouts_per_opp: int,
    max_rounds: int,
    seed: int,
    workers: int,
    executor: Optional[concurrent.futures.ProcessPoolExecutor] = None,
) -> None:
    """Evaluates every genome in `population` against `opponents` in parallel."""
    tasks = []
    task_meta = []  # (pop_idx, opp_name)
    for pi, g in enumerate(population):
        for oi, (oname, ocsv, oarch) in enumerate(opponents):
            if oname == g.name:
                continue
            tasks.append((
                g.csv_text,
                g.name,
                ocsv,
                oname,
                bouts_per_opp,
                max_rounds,
                seed + pi * 10007 + oi * 997,
                g.automata_style,
                oarch,
            ))
            task_meta.append((pi, oname))

    acc = [
        {"wins": 0.0, "draws": 0.0, "matches": 0, "ko": 0, "dd": 0.0, "dt": 0.0}
        for _ in population
    ]

    if workers <= 1:
        results_iter = map(_simulate_pair_worker, tasks)
        for (pi, _), pair_res in zip(task_meta, results_iter):
            gname = population[pi].name
            st = acc[pi]
            for res in pair_res:
                st["matches"] += 1
                st["dd"] += res.destruction_dealt_a
                st["dt"] += res.destruction_dealt_b
                if res.winner == gname:
                    st["wins"] += 1.0
                    if res.is_ko:
                        st["ko"] += 1
                elif res.winner is None:
                    st["draws"] += 1.0
    elif executor is not None:
        for (pi, _), pair_res in zip(task_meta, executor.map(_simulate_pair_worker, tasks, chunksize=4)):
            gname = population[pi].name
            st = acc[pi]
            for res in pair_res:
                st["matches"] += 1
                st["dd"] += res.destruction_dealt_a
                st["dt"] += res.destruction_dealt_b
                if res.winner == gname:
                    st["wins"] += 1.0
                    if res.is_ko:
                        st["ko"] += 1
                elif res.winner is None:
                    st["draws"] += 1.0
    else:
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
            for (pi, _), pair_res in zip(task_meta, ex.map(_simulate_pair_worker, tasks, chunksize=4)):
                gname = population[pi].name
                st = acc[pi]
                for res in pair_res:
                    st["matches"] += 1
                    st["dd"] += res.destruction_dealt_a
                    st["dt"] += res.destruction_dealt_b
                    if res.winner == gname:
                        st["wins"] += 1.0
                        if res.is_ko:
                            st["ko"] += 1
                    elif res.winner is None:
                        st["draws"] += 1.0

    for g, st in zip(population, acc):
        m = max(1, st["matches"])
        g.win_pct = (st["wins"] + 0.5 * st["draws"]) / m * 100.0
        g.ko_pct = st["ko"] / m * 100.0
        g.avg_dest_dealt = st["dd"] / m
        g.avg_dest_taken = st["dt"] / m
        # Fitness emphasizes win rate, with small tie-breaker for decisive destruction efficiency
        g.fitness = g.win_pct + 0.35 * (g.avg_dest_dealt - 0.5 * g.avg_dest_taken)


# ---------------------------------------------------------------------------
# Main Evolutionary Loop per Weight Class
# ---------------------------------------------------------------------------


def seed_genomes_for_class(
    weight_class: int,
    pools: CardPools,
    rng: random.Random,
    pop_size: int,
) -> Tuple[List[Genome], List[Genome]]:
    """Returns (original_seeds, initial_population) for `weight_class`."""
    bps = [bp for bp in get_blueprints() if bp.weight_limit == weight_class]
    seeds: List[Genome] = []
    for bp in bps:
        g = Genome(
            name=bp.name,
            chassis_name=bp.chassis_name,
            weight_limit=bp.weight_limit,
            placements=[
                CardPlacement(p.id, p.card, p.x, p.y, p.rotation, list(p.connections))
                for p in bp.placements
            ],
            automata_style=bp.automata_style,
            generation=0,
            origin_seed=bp.name,
            mutations=["seed"],
        )
        ok, errs = validate_genome(g, pools, max_overlap_ratio=0.55)
        if not ok:
            # Auto-trim overweight seeds (e.g. when A/B testing +weight card overrides)
            if trim_to_weight(g, pools, rng):
                ok, errs = validate_genome(g, pools, max_overlap_ratio=0.55)
        if ok:
            seeds.append(g)

    pop: List[Genome] = [s.clone() for s in seeds]
    seen_hashes: Set[str] = {g.structural_hash() for g in pop}
    for g in pop:
        validate_genome(g, pools, max_overlap_ratio=0.55)

    # Fill remainder of initial population with diverse mutated variants
    idx = 1
    attempts = 0
    while len(pop) < pop_size and attempts < pop_size * 15:
        attempts += 1
        parent = rng.choice(seeds)
        child = apply_random_mutation(parent, pools, rng, pin_weapon=None)
        if child is None:
            continue
        h = child.structural_hash()
        if h in seen_hashes:
            continue
        seen_hashes.add(h)
        child.name = f"Evo{weight_class}_g0_{idx}"
        child.generation = 0
        pop.append(child)
        idx += 1

    return seeds, pop


def run_ga_for_weight_class(
    weight_class: int,
    pools: CardPools,
    generations: int = 5,
    pop_size: int = 28,
    bouts_per_opp: int = 2,
    final_bouts: int = 8,
    max_rounds: int = 20,
    seed: int = 42,
    workers: int = 8,
    preserve_weapon_niches: bool = True,
) -> Dict[str, Any]:
    rng = random.Random(seed)
    t0 = time.time()

    # Load 7 human baselines as fixed benchmark opponents
    baseline_opps: List[Tuple[str, str, Optional[str]]] = []
    for bname in BASELINE_AUTOMATA:
        bcsv = read_saved_robot(bname)
        if bcsv:
            baseline_opps.append((bname, bcsv, None))

    seeds, population = seed_genomes_for_class(weight_class, pools, rng, pop_size)
    seed_opps: List[Tuple[str, str, Optional[str]]] = [
        (s.name, s.csv_text, s.automata_style) for s in seeds
    ]

    # Hall of fame + per-weapon MAP-Elites archive
    weapon_archive: Dict[str, Genome] = {}
    overall_hof: List[Genome] = []
    gen_history: List[Dict[str, Any]] = []
    child_counter = 1

    print(
        f"\n[Structural GA | {weight_class}kg] Starting: pop={len(population)}, "
        f"gens={generations}, bouts/opp={bouts_per_opp}, workers={workers}",
        flush=True,
    )

    pool_exec = concurrent.futures.ProcessPoolExecutor(max_workers=workers) if workers > 1 else None
    try:
      for gen in range(generations):
        gt0 = time.time()

        # Opponent pool: 7 baselines + 5 top elites from prior gen (or seeds on gen 0) + 4 random peers
        opp_pool: List[Tuple[str, str, Optional[str]]] = list(baseline_opps)
        if overall_hof:
            for e in overall_hof[:5]:
                opp_pool.append((e.name, e.csv_text, e.automata_style))
        else:
            for s in rng.sample(seeds, min(5, len(seeds))):
                opp_pool.append((s.name, s.csv_text, s.automata_style))
        peer_sample = rng.sample(population, min(4, len(population)))
        seen_opp_names = {o[0] for o in opp_pool}
        for p in peer_sample:
            if p.name not in seen_opp_names:
                opp_pool.append((p.name, p.csv_text, p.automata_style))
                seen_opp_names.add(p.name)

        evaluate_population(
            population,
            opp_pool,
            bouts_per_opp=bouts_per_opp,
            max_rounds=max_rounds,
            seed=seed + gen * 100003,
            workers=workers,
            executor=pool_exec,
        )

        population.sort(key=lambda g: g.fitness, reverse=True)

        # Update per-weapon MAP-Elites archive
        for g in population:
            w = g.primary_weapon
            if w not in weapon_archive or g.fitness > weapon_archive[w].fitness:
                weapon_archive[w] = copy.deepcopy(g)

        # Update overall Hall of Fame (deduplicated by structural hash)
        hof_by_hash = {g.structural_hash(): g for g in overall_hof}
        for g in population[:8]:
            h = g.structural_hash()
            if h not in hof_by_hash or g.fitness > hof_by_hash[h].fitness:
                hof_by_hash[h] = copy.deepcopy(g)
        overall_hof = sorted(hof_by_hash.values(), key=lambda g: g.fitness, reverse=True)[:10]

        best = population[0]
        mean_win = sum(g.win_pct for g in population) / len(population)
        mean_fit = sum(g.fitness for g in population) / len(population)
        feats_gen = [analyze_genome_features(g, pools) for g in population]
        gen_record = {
            "generation": gen,
            "best_name": best.name,
            "best_weapon": best.primary_weapon,
            "best_win_pct": round(best.win_pct, 2),
            "best_fitness": round(best.fitness, 2),
            "mean_win_pct": round(mean_win, 2),
            "mean_fitness": round(mean_fit, 2),
            "weapon_niches": len(weapon_archive),
            "pct_forks": round(sum(1 for f in feats_gen if f["has_forks"]) / len(feats_gen) * 100.0, 1),
            "pct_top_plate": round(sum(1 for f in feats_gen if f["has_top_plate"]) / len(feats_gen) * 100.0, 1),
            "pct_redundant_weapon": round(sum(1 for f in feats_gen if f["has_redundant_weapon_supply"]) / len(feats_gen) * 100.0, 1),
            "pct_relays": round(sum(1 for f in feats_gen if f["has_relays"]) / len(feats_gen) * 100.0, 1),
            "pct_single_wedge": round(sum(1 for f in feats_gen if f["wedge_count"] == 1) / len(feats_gen) * 100.0, 1),
            "elapsed_s": round(time.time() - gt0, 1),
        }
        gen_history.append(gen_record)
        print(
            f"  Gen {gen:3d} ({gen_record['elapsed_s']:4.1f}s): "
            f"best={best.name} [{best.primary_weapon}] {best.win_pct:.1f}% "
            f"| mean={mean_win:.1f}% | forks={gen_record['pct_forks']:.0f}% "
            f"topPlate={gen_record['pct_top_plate']:.0f}% redunWpn={gen_record['pct_redundant_weapon']:.0f}% "
            f"relays={gen_record['pct_relays']:.0f}% 1Wedge={gen_record['pct_single_wedge']:.0f}%",
            flush=True,
        )

        if gen == generations - 1:
            break

        # Build next generation: Elites + Weapon Niche Elites + Crossover/Mutated Offspring
        next_pop: List[Genome] = []
        seen_hashes: Set[str] = set()

        def try_add(cand: Genome) -> bool:
            h = cand.structural_hash()
            if h in seen_hashes:
                return False
            seen_hashes.add(h)
            next_pop.append(cand)
            return True

        # 1. Top 4 overall elites
        for e in population[:4]:
            try_add(copy.deepcopy(e))

        # 2. Per-weapon niche elites (keeps all 14 weapons actively evolving!)
        if preserve_weapon_niches:
            niche_list = sorted(weapon_archive.values(), key=lambda g: g.fitness, reverse=True)
            for ne in niche_list:
                if len(next_pop) < max(14, pop_size // 2):
                    try_add(copy.deepcopy(ne))

        # 3. Breed offspring via tournament selection + crossover + structural mutation
        def tourney_select() -> Genome:
            k = min(3, len(population))
            return max(rng.sample(population, k), key=lambda g: g.fitness)

        attempts = 0
        while len(next_pop) < pop_size and attempts < pop_size * 20:
            attempts += 1
            if rng.random() < 0.25 and len(population) >= 2:
                pa, pb = tourney_select(), tourney_select()
                child = crossover_genomes(pa, pb, pools, rng)
            else:
                # 40% mutate a weapon-niche elite (preserving its weapon to optimize every niche!),
                # 60% open mutation from tournament selection
                if preserve_weapon_niches and weapon_archive and rng.random() < 0.40:
                    parent = rng.choice(list(weapon_archive.values()))
                    child = apply_random_mutation(parent, pools, rng, pin_weapon=parent.primary_weapon)
                else:
                    parent = tourney_select()
                    child = apply_random_mutation(parent, pools, rng, pin_weapon=None)
            if child is None:
                continue
            child.name = f"Evo{weight_class}_g{gen+1}_{child_counter}"
            child.generation = gen + 1
            if try_add(child):
                child_counter += 1

        population = next_pop

      # Final apples-to-apples benchmark:
      # Evaluate all original seeds + overall_hof + per-weapon archive champions against
      # the full fixed benchmark suite (all original seeds + all 7 human baselines)!
      benchmark_opps = list(baseline_opps) + list(seed_opps)
      eval_candidates_map: Dict[str, Genome] = {}
      for s in seeds:
          eval_candidates_map[s.structural_hash()] = copy.deepcopy(s)
      for g in overall_hof[:6]:
          eval_candidates_map[g.structural_hash()] = copy.deepcopy(g)
      for g in weapon_archive.values():
          h = g.structural_hash()
          if h not in eval_candidates_map:
              eval_candidates_map[h] = copy.deepcopy(g)

      final_list = list(eval_candidates_map.values())
      print(
          f"  [Final Benchmark | {weight_class}kg] Evaluating {len(final_list)} seed+evolved candidates "
          f"vs {len(benchmark_opps)} benchmark opponents ({final_bouts} bouts/opp)...",
          flush=True,
      )
      evaluate_population(
          final_list,
          benchmark_opps,
          bouts_per_opp=final_bouts,
          max_rounds=max_rounds,
          seed=seed + 999999,
          workers=workers,
          executor=pool_exec,
      )
    finally:
        if pool_exec is not None:
            pool_exec.shutdown(wait=True)

    seed_names = {s.name for s in seeds}
    final_seeds = [g for g in final_list if g.name in seed_names]
    final_evolved = [g for g in final_list if g.name not in seed_names]

    final_seeds.sort(key=lambda g: g.win_pct, reverse=True)
    final_evolved.sort(key=lambda g: g.win_pct, reverse=True)

    # Best evolved per weapon vs seed per weapon
    seed_by_weapon: Dict[str, Genome] = {}
    for s in final_seeds:
        if s.primary_weapon not in seed_by_weapon or s.win_pct > seed_by_weapon[s.primary_weapon].win_pct:
            seed_by_weapon[s.primary_weapon] = s

    evolved_by_weapon: Dict[str, Genome] = {}
    for g in final_list:
        w = g.primary_weapon
        if w not in evolved_by_weapon or g.win_pct > evolved_by_weapon[w].win_pct:
            evolved_by_weapon[w] = g

    def serialize_genome(g: Genome) -> Dict[str, Any]:
        return {
            "name": g.name,
            "is_seed": g.name in seed_names,
            "chassis_name": g.chassis_name,
            "weight_limit": g.weight_limit,
            "total_weight": g.total_weight,
            "drive": g.drive_str,
            "primary_weapon": g.primary_weapon,
            "automata_style": g.automata_style,
            "generation": g.generation,
            "origin_seed": g.origin_seed,
            "mutations": g.mutations,
            "win_pct": round(g.win_pct, 2),
            "ko_pct": round(g.ko_pct, 2),
            "avg_dest_dealt": round(g.avg_dest_dealt, 2),
            "avg_dest_taken": round(g.avg_dest_taken, 2),
            "fitness": round(g.fitness, 2),
            "features": analyze_genome_features(g, pools),
            "parts": [p.card for p in g.placements],
            "csv_text": g.csv_text,
        }

    elapsed_total = round(time.time() - t0, 1)
    top_e = final_evolved[0] if final_evolved else final_seeds[0]
    top_s = final_seeds[0]
    print(
        f"  [Done | {weight_class}kg in {elapsed_total}s] "
        f"Top Seed: {top_s.name} ({top_s.win_pct:.1f}%) | "
        f"Top Evolved: {top_e.name} [{top_e.primary_weapon}] ({top_e.win_pct:.1f}%)"
    )

    return {
        "weight_class": weight_class,
        "elapsed_s": elapsed_total,
        "gen_history": gen_history,
        "seeds": [serialize_genome(g) for g in final_seeds],
        "evolved": [serialize_genome(g) for g in final_evolved],
        "best_per_weapon": {
            w: {
                "seed": serialize_genome(seed_by_weapon[w]) if w in seed_by_weapon else None,
                "best": serialize_genome(evolved_by_weapon[w]),
                "delta_win_pct": round(
                    evolved_by_weapon[w].win_pct - (seed_by_weapon[w].win_pct if w in seed_by_weapon else 0.0),
                    2,
                ),
            }
            for w in sorted(evolved_by_weapon.keys(), key=lambda k: evolved_by_weapon[k].win_pct, reverse=True)
        },
    }


# ---------------------------------------------------------------------------
# HTML Visual Report Generator
# ---------------------------------------------------------------------------


def _render_progression_svg(gen_history: List[Dict[str, Any]]) -> str:
    if not gen_history:
        return ""
    W, H = 480, 160
    pad_l, pad_r, pad_t, pad_b = 42, 16, 16, 28
    plot_w = W - pad_l - pad_r
    plot_h = H - pad_t - pad_b
    n = max(1, len(gen_history) - 1)

    def px(idx: int) -> float:
        return pad_l + (idx / n) * plot_w if len(gen_history) > 1 else pad_l + plot_w * 0.5

    def py(pct: float) -> float:
        return pad_t + plot_h * (1.0 - max(0.0, min(100.0, pct)) / 100.0)

    best_pts = " ".join(f"{px(i):.1f},{py(g['best_win_pct']):.1f}" for i, g in enumerate(gen_history))
    mean_pts = " ".join(f"{px(i):.1f},{py(g['mean_win_pct']):.1f}" for i, g in enumerate(gen_history))

    grid = []
    for pct in (0, 25, 50, 75, 100):
        y = py(pct)
        grid.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{W-pad_r}" y2="{y:.1f}" stroke="#2d3748" stroke-width="1"/>')
        grid.append(f'<text x="{pad_l-6}" y="{y+3:.1f}" text-anchor="end" fill="#94a3b8" font-size="9">{pct}%</text>')

    step = max(1, (len(gen_history) - 1) // 10) if len(gen_history) > 12 else 1
    xlabels = [
        f'<text x="{px(i):.1f}" y="{H-8}" text-anchor="middle" fill="#94a3b8" font-size="9">G{g["generation"]}</text>'
        for i, g in enumerate(gen_history)
        if i % step == 0 or i == len(gen_history) - 1
    ]

    return (
        f'<svg viewBox="0 0 {W} {H}" width="100%" style="max-width:520px;background:#0f172a;border-radius:8px;">'
        + "".join(grid)
        + "".join(xlabels)
        + f'<polyline fill="none" stroke="#38bdf8" stroke-width="2.2" points="{best_pts}"/>'
        + f'<polyline fill="none" stroke="#f59e0b" stroke-width="1.8" stroke-dasharray="4,3" points="{mean_pts}"/>'
        + f'<text x="{pad_l+8}" y="{pad_t+12}" fill="#38bdf8" font-size="10">Best Win%</text>'
        + f'<text x="{pad_l+80}" y="{pad_t+12}" fill="#f59e0b" font-size="10">Mean Win%</text>'
        + "</svg>"
    )


def build_ga_html_report(results: Dict[str, Any], out_path: Path) -> None:
    catalog = load_all_cards()

    def svg_for_csv(csv_text: str) -> str:
        parsed = parse_robot_csv(csv_text)
        # Re-hydrate card_data for generate_svg_layout
        by = catalog["by_name"]
        for c in parsed["placed_cards"]:
            c["card_data"] = by.get(c["card"], {})
        if isinstance(parsed.get("chassis"), str):
            parsed["chassis"] = by.get(parsed["chassis"], {"name": parsed["chassis"], "template": "Square"})
        elif isinstance(parsed.get("chassis"), dict) and "template" not in parsed["chassis"]:
            cname = parsed["chassis"].get("name") or parsed["chassis"].get("card", "Viper Wedge Chassis")
            parsed["chassis"] = by.get(cname, {"name": cname, "template": "Square"})
        return generate_svg_layout(parsed)

    sections = []
    for wc_key, block in results["classes"].items():
        wc = block["weight_class"]
        seeds = block["seeds"]
        evolved = block["evolved"]
        top_evolved = evolved[:8]

        # Feature comparison: Seeds vs Top Evolved (or per-weapon best evolved)
        def feat_summary(items: List[Dict[str, Any]]) -> Dict[str, float]:
            if not items:
                return {}
            n = len(items)
            return {
                "forks": sum(1 for x in items if x["features"]["has_forks"]) / n * 100.0,
                "top_plate": sum(1 for x in items if x["features"]["has_top_plate"]) / n * 100.0,
                "redundant_wpn": sum(1 for x in items if x["features"]["has_redundant_weapon_supply"]) / n * 100.0,
                "relays": sum(1 for x in items if x["features"]["has_relays"]) / n * 100.0,
                "single_wedge": sum(1 for x in items if x["features"]["wedge_count"] == 1) / n * 100.0,
                "dual_wedge": sum(1 for x in items if x["features"]["wedge_count"] >= 2) / n * 100.0,
                "dual_weapon": sum(1 for x in items if x["features"]["weapon_count"] >= 2) / n * 100.0,
                "non_front_center": sum(
                    1 for x in items if any(p != "front_center" for p in x["features"]["weapon_positions"])
                ) / n * 100.0,
            }

        sf = feat_summary(seeds)
        ef = feat_summary(top_evolved)

        # Per-weapon improvement table
        weapon_rows = []
        for w, entry in block["best_per_weapon"].items():
            sb = entry["seed"]
            bb = entry["best"]
            s_win = f"{sb['win_pct']:.1f}% ({sb['name']})" if sb else "—"
            delta = entry["delta_win_pct"]
            d_col = "#4ade80" if delta > 0.5 else ("#f87171" if delta < -0.5 else "#94a3b8")
            muts = ", ".join(bb["mutations"][-4:]) if not bb["is_seed"] else "seed (unchanged)"
            weapon_rows.append(
                f"<tr><td><strong>{html.escape(w)}</strong></td>"
                f"<td>{html.escape(s_win)}</td>"
                f"<td><strong>{bb['win_pct']:.1f}%</strong> ({html.escape(bb['name'])})</td>"
                f"<td style='color:{d_col};font-weight:700'>{delta:+.1f} pp</td>"
                f"<td>{bb['avg_dest_dealt']:.2f} / {bb['avg_dest_taken']:.2f}</td>"
                f"<td style='font-size:12px;color:#cbd5e1'>{html.escape(muts)}</td></tr>"
            )

        # Visual cards for top 6 evolved designs
        cards_html = []
        for g in top_evolved[:6]:
            svg = svg_for_csv(g["csv_text"])
            f = g["features"]
            badges = []
            if f["has_forks"]:
                badges.append("<span class='badge green'>Forks</span>")
            if f["has_top_plate"]:
                badges.append("<span class='badge blue'>Top Plate</span>")
            if f["has_redundant_weapon_supply"]:
                badges.append("<span class='badge purple'>Redundant Wpn Supply</span>")
            if f["has_relays"]:
                badges.append(f"<span class='badge amber'>Relays ({len(f['relays'])})</span>")
            if f["weapon_count"] >= 2:
                badges.append("<span class='badge red'>Dual Weapon</span>")
            badges.append(f"<span class='badge gray'>{f['wedge_count']} Wedge(s)</span>")
            parts_cnt = Counter(g["parts"])
            parts_str = ", ".join(f"{cnt}× {k}" if cnt > 1 else k for k, cnt in parts_cnt.most_common())
            cards_html.append(
                f"<div class='bot-card'>"
                f"<div class='bot-head'><div><strong>{html.escape(g['name'])}</strong> "
                f"<span class='muted'>({html.escape(g['primary_weapon'])} · {html.escape(g['chassis_name'])})</span></div>"
                f"<div class='win-pill'>{g['win_pct']:.1f}% Win</div></div>"
                f"<div class='badges'>{''.join(badges)}</div>"
                f"<div class='svg-wrap'>{svg}</div>"
                f"<div class='meta'><strong>Weight:</strong> {g['total_weight']}/{g['weight_limit']}kg · "
                f"<strong>Drive:</strong> {g['drive']} · <strong>AI:</strong> {html.escape(g['automata_style'])} · "
                f"<strong>Dest:</strong> {g['avg_dest_dealt']:.2f} dealt / {g['avg_dest_taken']:.2f} taken</div>"
                f"<div class='meta'><strong>Lineage:</strong> {html.escape(g['origin_seed'])} → {html.escape(' → '.join(g['mutations'][-6:]))}</div>"
                f"<div class='meta'><strong>Parts:</strong> {html.escape(parts_str)}</div>"
                f"</div>"
            )

        sections.append(
            f"<section class='wc-section'>"
            f"<h2>Weight Class {wc} kg</h2>"
            f"<div class='grid2'>"
            f"<div><h3>Fitness Progression</h3>{_render_progression_svg(block['gen_history'])}</div>"
            f"<div><h3>Structural Discoveries (Seeds vs Top {len(top_evolved)} Evolved)</h3>"
            f"<table><tr><th>Feature</th><th>Hand-Built Seeds</th><th>Top Evolved</th></tr>"
            f"<tr><td>Forks / Titanium Horns</td><td>{sf.get('forks',0):.0f}%</td><td><strong>{ef.get('forks',0):.0f}%</strong></td></tr>"
            f"<tr><td>Titanium Top Plate</td><td>{sf.get('top_plate',0):.0f}%</td><td><strong>{ef.get('top_plate',0):.0f}%</strong></td></tr>"
            f"<tr><td>Redundant Weapon Supply</td><td>{sf.get('redundant_wpn',0):.0f}%</td><td><strong>{ef.get('redundant_wpn',0):.0f}%</strong></td></tr>"
            f"<tr><td>0kg Protectors / Relays / ESC</td><td>{sf.get('relays',0):.0f}%</td><td><strong>{ef.get('relays',0):.0f}%</strong></td></tr>"
            f"<tr><td>Single Wedge / Dual+ Wedge</td><td>{sf.get('single_wedge',0):.0f}% / {sf.get('dual_wedge',0):.0f}%</td>"
            f"<td><strong>{ef.get('single_wedge',0):.0f}% / {ef.get('dual_wedge',0):.0f}%</strong></td></tr>"
            f"<tr><td>Offset / Flank / Rear Weapon</td><td>{sf.get('non_front_center',0):.0f}%</td><td><strong>{ef.get('non_front_center',0):.0f}%</strong></td></tr>"
            f"<tr><td>Dual-Weapon Builds</td><td>{sf.get('dual_weapon',0):.0f}%</td><td><strong>{ef.get('dual_weapon',0):.0f}%</strong></td></tr>"
            f"</table></div></div>"
            f"<h3>Best Evolved Build per Weapon (vs Hand-Built Seed)</h3>"
            f"<table><tr><th>Weapon</th><th>Seed Win%</th><th>Best Win%</th><th>Δ</th><th>Dest Dealt / Taken</th><th>Key Mutations</th></tr>"
            f"{''.join(weapon_rows)}</table>"
            f"<h3>Top Evolved Layouts ({wc} kg)</h3>"
            f"<div class='cards-grid'>{''.join(cards_html)}</div>"
            f"</section>"
        )

    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Structural GA Evolution Report</title>
<style>
body{{font-family:system-ui,-apple-system,sans-serif;background:#0b1120;color:#e2e8f0;margin:0;padding:24px;}}
h1,h2,h3{{color:#f8fafc;margin-top:0;}}
.wc-section{{background:#111827;border:1px solid #1f2937;border-radius:12px;padding:20px;margin-bottom:28px;}}
.grid2{{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-bottom:18px;}}
table{{width:100%;border-collapse:collapse;font-size:13px;margin-bottom:16px;}}
th,td{{padding:7px 10px;border-bottom:1px solid #1f2937;text-align:left;}}
th{{background:#1e293b;color:#cbd5e1;}}
.cards-grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(370px,1fr));gap:16px;}}
.bot-card{{background:#0f172a;border:1px solid #334155;border-radius:10px;padding:14px;}}
.bot-head{{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;}}
.win-pill{{background:#065f46;color:#6ee7b7;padding:3px 9px;border-radius:999px;font-weight:700;font-size:13px;}}
.muted{{color:#94a3b8;font-size:12px;}}
.badges{{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px;}}
.badge{{font-size:11px;padding:2px 8px;border-radius:999px;font-weight:600;}}
.badge.green{{background:#14532d;color:#86efac;}} .badge.blue{{background:#1e3a8a;color:#93c5fd;}}
.badge.purple{{background:#4c1d95;color:#d8b4fe;}} .badge.amber{{background:#78350f;color:#fcd34d;}}
.badge.red{{background:#7f1d1d;color:#fca5a5;}} .badge.gray{{background:#334155;color:#cbd5e1;}}
.svg-wrap{{margin:8px 0;text-align:center;}}
.meta{{font-size:12px;color:#cbd5e1;margin-top:4px;line-height:1.4;}}
</style></head><body>
<h1>Structural Genetic Algorithm — Combat Robotics Evolution Report</h1>
<p class="muted">Generations: {results['config']['generations']} · Pop size: {results['config']['pop_size']} ·
Eval bouts/opp: {results['config']['bouts_per_opp']} · Final benchmark bouts/opp: {results['config']['final_bouts']} ·
All candidates strictly validated for weight, chassis bounds, non-stacking, active power chains, and weapon-template clearance.</p>
{''.join(sections)}
</body></html>"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="Structural Genetic Algorithm for Combat Robotics Game")
    parser.add_argument("--classes", type=int, nargs="+", default=[45, 50, 55, 60], help="Weight classes to evolve")
    parser.add_argument("--generations", type=int, default=5, help="Generations per weight class (default: 5)")
    parser.add_argument("--pop-size", type=int, default=28, help="Population size per weight class (default: 28)")
    parser.add_argument("--bouts", type=int, default=2, help="Bouts per opponent during GA selection (default: 2)")
    parser.add_argument("--final-bouts", type=int, default=8, help="Bouts per opponent for final benchmark (default: 8)")
    parser.add_argument("--max-rounds", type=int, default=20, help="Max rounds per bout (default: 20)")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed")
    parser.add_argument("--workers", type=int, default=None, help="Parallel CPU workers")
    parser.add_argument("--no-niches", action="store_true", help="Disable per-weapon MAP-Elites preservation")
    parser.add_argument("--out-dir", type=str, default="scripts/output", help="Output directory")
    args = parser.parse_args()

    workers = args.workers or max(1, min(os.cpu_count() or 4, 12))
    pools = CardPools.from_catalog()

    t0 = time.time()
    all_results: Dict[str, Any] = {
        "config": {
            "classes": args.classes,
            "generations": args.generations,
            "pop_size": args.pop_size,
            "bouts_per_opp": args.bouts,
            "final_bouts": args.final_bouts,
            "max_rounds": args.max_rounds,
            "seed": args.seed,
            "preserve_weapon_niches": not args.no_niches,
        },
        "classes": {},
    }

    out_dir = Path(args.out_dir)
    bots_dir = out_dir / "ga_evolved_bots"
    bots_dir.mkdir(parents=True, exist_ok=True)

    for idx, wc in enumerate(args.classes):
        res = run_ga_for_weight_class(
            weight_class=wc,
            pools=pools,
            generations=args.generations,
            pop_size=args.pop_size,
            bouts_per_opp=args.bouts,
            final_bouts=args.final_bouts,
            max_rounds=args.max_rounds,
            seed=args.seed + idx * 7777,
            workers=workers,
            preserve_weapon_niches=not args.no_niches,
        )
        all_results["classes"][str(wc)] = res

        # Export top 6 evolved CSVs + best per weapon CSVs to scripts/output/ga_evolved_bots/
        saved = set()
        for g in res["evolved"][:6]:
            if g["name"] not in saved:
                (bots_dir / f"{g['name']}.csv").write_text(g["csv_text"], encoding="utf-8")
                saved.add(g["name"])
        for entry in res["best_per_weapon"].values():
            bb = entry["best"]
            if not bb["is_seed"] and bb["name"] not in saved:
                (bots_dir / f"{bb['name']}.csv").write_text(bb["csv_text"], encoding="utf-8")
                saved.add(bb["name"])

    all_results["total_elapsed_s"] = round(time.time() - t0, 1)

    json_path = out_dir / "ga_evolved_results.json"
    json_path.write_text(json.dumps(all_results, indent=2), encoding="utf-8")

    html_path = out_dir / "ga_evolution_report.html"
    build_ga_html_report(all_results, html_path)

    print(f"\nSaved GA JSON results to: {json_path}")
    print(f"Generated GA HTML report at: {html_path}")
    print(f"Exported evolved CSVs to: {bots_dir}")
    print(f"Total GA wall time: {all_results['total_elapsed_s']}s")


if __name__ == "__main__":
    main()
