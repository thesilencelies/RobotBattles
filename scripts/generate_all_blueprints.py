"""
generate_all_blueprints.py

Constructs and verifies 30 combat robot blueprints:
15 for Weight Limit 45, and 15 for Weight Limit 50,
ensuring all 14 weapons in cardDefinitions/weapons.csv are represented
in BOTH weight classes with 100% active supply chains (including pressure
supply for all self-righting arms) under the latest rebalanced weights.
"""

from __future__ import annotations
import sys
from pathlib import Path
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from typing import List
from scripts.robot_builder_util import CardPlacement, RobotBlueprint, build_and_validate_robot
from builder.server.data import load_all_cards


def get_blueprints() -> List[RobotBlueprint]:
    blueprints: List[RobotBlueprint] = []

    # ==========================================
    # WEIGHT LIMIT 45 (15 ROBOTS — ALL 14 WEAPONS)
    # ==========================================

    # 1. Velocity_45 (Fast - Vertical Spinner) [Wide: wt 3]
    blueprints.append(RobotBlueprint(
        name="Velocity_45",
        chassis_name="Nautiloid Drum Chassis",
        weight_limit=45,
        style="Fast",
        objectives="High-speed wide interceptor combining dual titanium wedges and guide horns with rapid vertical spinner strikes.",
        automata_style="Fast Rammer",
        placements=[
            CardPlacement("2", "Vertical Spinner", 180.0, 20.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 170.0, 80.0, 90),
            CardPlacement("4", "Galaxy 300 3S", 170.0, 120.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 170.0, 160.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 110.0, 140.0, 90),
            CardPlacement("7", "22mm Beetle Gearmotor", 230.0, 140.0, 90),
            CardPlacement("8", "Snap Wheels", 100.0, 80.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 100.0, 170.0, 0),
            CardPlacement("10", "Snap Wheels", 260.0, 80.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 260.0, 170.0, 0),
            CardPlacement("12", "Titanium Wedge", 100.0, 30.0, 0),
            CardPlacement("13", "Titanium Wedge", 260.0, 30.0, 0),
            CardPlacement("14", "Titanium Horns", 50.0, 40.0, 0),
            CardPlacement("15", "Titanium Horns", 320.0, 40.0, 0),
        ]
    ))

    # 2. Razor_45 (Fast - Titanium Spinner Blade) [Triangle: wt 3]
    blueprints.append(RobotBlueprint(
        name="Razor_45",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=45,
        style="Fast",
        objectives="Swift agile flanker equipped with an invertible titanium spinner blade and full invertible drive.",
        automata_style="Fast Rammer",
        placements=[
            CardPlacement("2", "Titanium Spinner Blade", 190.0, 10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 190.0, 70.0, 0),
            CardPlacement("4", "Tattu 450 4S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "22mm Beetle Gearmotor", 100.0, 150.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 270.0, 150.0, 0),
            CardPlacement("8", "Snap Wheels", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "Snap Wheels", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "Titanium Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "Titanium Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
        ]
    ))

    # 3. Reaper_45 (Fast - Cronos Scythe) [Triangle: wt 3] — NEW
    # 3 + 4(Cronos Scythe,4S,Self-right) + 3(22mm,3E->4S) + 4(G300,6E) + 4(G300,6E) + 6(2x22mm,3E->4S)
    # + 2(2xSnap,1S) + 4(2xHighGrip,3S) = 30 -> 5L/5R drive! (1L/1R inv + Self-right!)
    # 15 left: 2xTiWedge(8) + UHMW(3) + TiTop(3) + TPU(1) = 45!
    blueprints.append(RobotBlueprint(
        name="Reaper_45",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=45,
        style="Fast",
        objectives="High-tempo pronged scythe hunter that slices flanks with Cronos Scythe (+2 throw) and self-rights cleanly.",
        automata_style="Fast Flanker",
        placements=[
            CardPlacement("2", "Cronos Scythe", 190.0, 10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 300 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "22mm Beetle Gearmotor", 100.0, 150.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 270.0, 150.0, 0),
            CardPlacement("8", "Snap Wheels", 60.0, 120.0, 0),
            CardPlacement("9", "High Grip Tires", 70.0, 210.0, 0),
            CardPlacement("10", "Snap Wheels", 310.0, 120.0, 0),
            CardPlacement("11", "High Grip Tires", 310.0, 210.0, 0),
            CardPlacement("12", "Titanium Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "Titanium Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "Titanium Top Plate", 180.0, 200.0, 90),
            CardPlacement("15", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("16", "TPU Plate", 20.0, 160.0, 0),
        ]
    ))

    # 4. Oblivion_45 (All Offense - Bloodsport Bar) [Triangle: wt 3]
    blueprints.append(RobotBlueprint(
        name="Oblivion_45",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=45,
        style="All Offense",
        objectives="Maximum kinetic energy destruction. Spins up the heavy Bloodsport Bar backed by titanium horns and servo-powered self-righting.",
        automata_style="Kinetic Dominator",
        placements=[
            CardPlacement("2", "Bloodsport Bar", 190.0, 10.0, 0),
            CardPlacement("3", "D2830 Weapon Motor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 300 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "22mm Beetle Gearmotor", 100.0, 150.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 270.0, 150.0, 0),
            CardPlacement("8", "High Grip Tires", 70.0, 200.0, 0),
            CardPlacement("9", "High Grip Tires", 310.0, 200.0, 0),
            CardPlacement("10", "Titanium Horns", 110.0, 40.0, 0),
            CardPlacement("11", "Titanium Horns", 270.0, 40.0, 0),
            CardPlacement("12", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("13", "Self righting arm", 180.0, 210.0, 90),
        ]
    ))

    # 5. Maelstrom_45 (All Offense - Horizontal Spinner) [Square: wt 2]
    blueprints.append(RobotBlueprint(
        name="Maelstrom_45",
        chassis_name="Viper Wedge Chassis",
        weight_limit=45,
        style="All Offense",
        objectives="Overwhelming forward horizontal spinner delivering continuous high-impact spin hits with invertible 4-wheel drive.",
        automata_style="Spin Strike",
        placements=[
            CardPlacement("2", "Horizontal Spinner", 190.0, -10.0, 0),
            CardPlacement("3", "Repeat 2207 Hubmotor", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 300 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "Snap Wheels", 110.0, 70.0, 90),
            CardPlacement("9", "Snap Wheels", 250.0, 70.0, 90),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 140.0, 170.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 240.0, 170.0, 0),
            CardPlacement("12", "Titanium Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "Titanium Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "Aluminum Plate", 180.0, 240.0, 90),
        ]
    ))

    # 6. Goliath_45 (All Offense - Chonk Key Blade) [Triangle: wt 3]
    blueprints.append(RobotBlueprint(
        name="Goliath_45",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=45,
        style="All Offense",
        objectives="Compact 45-pt apex spinner wielding the exponential Chonk Key Blade (X^2 scaling) with dedicated servo self-righting.",
        automata_style="Spin Strike",
        placements=[
            CardPlacement("2", "Chonk Key Blade", 190.0, 10.0, 0),
            CardPlacement("3", "D2830 Weapon Motor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 300 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "22mm Beetle Gearmotor", 100.0, 150.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 270.0, 150.0, 0),
            CardPlacement("8", "High Grip Tires", 70.0, 200.0, 0),
            CardPlacement("9", "High Grip Tires", 310.0, 200.0, 0),
            CardPlacement("10", "Titanium Wedge", 110.0, 40.0, 0),
            CardPlacement("11", "Titanium Wedge", 270.0, 40.0, 0),
            CardPlacement("12", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("13", "Self righting arm", 180.0, 210.0, 90),
        ]
    ))

    # 7. Bastion_45 (Heavy Defence - Single Tooth Disc) [Square: wt 2]
    # 2 + 2(STD,4S) + 3(22mm) + 5(T450) + 4(G300) + 6(2x22mm) + 6(2xT81) = 28
    # 17 left: 2xAR500 Wedge(12) + UHMW(3) + Aluminum Plate(2) = 45!
    blueprints.append(RobotBlueprint(
        name="Bastion_45",
        chassis_name="Viper Wedge Chassis",
        weight_limit=45,
        style="Heavy Defence",
        objectives="Impervious frontal bunker clad in dual AR500 wedges to absorb weapons, deflect kinetic energy, and counter-throw.",
        automata_style="Defensive Counter",
        placements=[
            CardPlacement("2", "Single Tooth Disc", 190.0, -10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 180.0, 50.0, 90),
            CardPlacement("4", "Tattu 450 4S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "Banebots T81 Heavy Wheels", 140.0, 170.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 240.0, 170.0, 0),
            CardPlacement("10", "AR500 Wedge", 100.0, 20.0, 90),
            CardPlacement("11", "AR500 Wedge", 260.0, 20.0, 90),
            CardPlacement("12", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("13", "Aluminum Plate", 180.0, 180.0, 90),
        ]
    ))

    # 8. Aegis_45 (Heavy Defence - Beater Bar) [Triangle: wt 3]
    # 3 + 4(BeaterBar,4S) + 3(22mm) + 5(T450) + 4(G300) + 6(2x22mm) + 6(2xT81) = 31
    # 14 left: 2xSteel Wedge(10) + Titanium Top Plate(3) + TPU Plate(1) = 45!
    blueprints.append(RobotBlueprint(
        name="Aegis_45",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=45,
        style="Heavy Defence",
        objectives="Armored triangular wedge built to blunt incoming assaults and retaliate with scaling Beater Bar throws.",
        automata_style="Defensive Counter",
        placements=[
            CardPlacement("2", "Beater Bar", 190.0, 10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 190.0, 70.0, 0),
            CardPlacement("4", "Tattu 450 4S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "22mm Beetle Gearmotor", 100.0, 150.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 270.0, 150.0, 0),
            CardPlacement("8", "Banebots T81 Heavy Wheels", 70.0, 200.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 310.0, 200.0, 0),
            CardPlacement("10", "Steel Wedge", 110.0, 40.0, 0),
            CardPlacement("11", "Steel Wedge", 270.0, 40.0, 0),
            CardPlacement("12", "Titanium Top Plate", 180.0, 210.0, 90),
        ]
    ))

    # 9. Vanguard_45 (Mixed - Beater Bar) [Square: wt 2]
    blueprints.append(RobotBlueprint(
        name="Vanguard_45",
        chassis_name="Viper Wedge Chassis",
        weight_limit=45,
        style="Mixed",
        objectives="Balanced all-around combatant capable of aggressive spin-throw combat, wedge defense, and consistent 4WD mobility.",
        automata_style="Adaptive Balanced",
        placements=[
            CardPlacement("2", "Beater Bar", 190.0, -10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 180.0, 50.0, 90),
            CardPlacement("4", "Tattu 450 4S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "Snap Wheels", 110.0, 70.0, 90),
            CardPlacement("9", "Snap Wheels", 250.0, 70.0, 90),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 140.0, 170.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 240.0, 170.0, 0),
            CardPlacement("12", "Titanium Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "Titanium Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("15", "TPU Plate", 90.0, 140.0, 0),
        ]
    ))

    # 10. Eclipse_45 (Mixed - Scarab Drum) [Wide: wt 3]
    # 3 + 5(ScarabDrum,5S) + 4(R2207,4E->5S) + 5(T450,8E) + 4(G300,6E) = 21 [14E]
    # Drive: 2x22mm(6, 6E->4S) + 2xSnap(2, 1S) + 2xT81(6, 3S) = 14 -> 4L/4R inv! [Total E: 10 <= 14]
    # Subtotal = 35 -> 10 left: 2xTiWedge(8) + 2xTPU(2) = 45!
    blueprints.append(RobotBlueprint(
        name="Eclipse_45",
        chassis_name="Nautiloid Drum Chassis",
        weight_limit=45,
        style="Mixed",
        objectives="Wide-profile invertible drum spinner combining durable Scarab Drum hits with dual titanium wedges and 4WD.",
        automata_style="Defensive Counter",
        placements=[
            CardPlacement("2", "Scarab Drum", 180.0, 20.0, 0),
            CardPlacement("3", "Repeat 2207 Hubmotor", 170.0, 80.0, 90),
            CardPlacement("4", "Tattu 450 4S", 170.0, 120.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 170.0, 160.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 110.0, 140.0, 90),
            CardPlacement("7", "22mm Beetle Gearmotor", 230.0, 140.0, 90),
            CardPlacement("8", "Snap Wheels", 100.0, 80.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 100.0, 170.0, 0),
            CardPlacement("10", "Snap Wheels", 260.0, 80.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 260.0, 170.0, 0),
            CardPlacement("12", "Titanium Wedge", 100.0, 30.0, 0),
            CardPlacement("13", "Titanium Wedge", 260.0, 30.0, 0),
            CardPlacement("14", "TPU Plate", 20.0, 130.0, 180),
            CardPlacement("15", "TPU Plate", 340.0, 130.0, 180),
        ]
    ))

    # 11. Specter_45 (Mixed - NightWing AR500 Disc) [Square: wt 2] — NEW
    # 2 + 4(NightWing,5S) + 4(R2207,4E->5S) + 5(T450,8E) + 4(G300,6E) = 19 [14E]
    # Drive: 2x22mm(6, 6E->4S) + 2xSnap(2, 1S) + 2xT81(6, 3S) = 14 -> 4L/4R inv!
    # Subtotal = 33 -> 12 left: 2xTiWedge(8) + UHMW(3) + TPU(1) = 45!
    blueprints.append(RobotBlueprint(
        name="Specter_45",
        chassis_name="Viper Wedge Chassis",
        weight_limit=45,
        style="Mixed",
        objectives="Armor-bypassing NightWing AR500 Disc platform on an agile square chassis with invertible 4WD and titanium wedges.",
        automata_style="Adaptive Balanced",
        placements=[
            CardPlacement("2", "NightWing AR500 Disc", 190.0, -10.0, 0),
            CardPlacement("3", "Repeat 2207 Hubmotor", 180.0, 50.0, 90),
            CardPlacement("4", "Tattu 450 4S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "Snap Wheels", 110.0, 70.0, 90),
            CardPlacement("9", "Snap Wheels", 250.0, 70.0, 90),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 140.0, 170.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 240.0, 170.0, 0),
            CardPlacement("12", "Titanium Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "Titanium Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("15", "TPU Plate", 180.0, 180.0, 90),
        ]
    ))

    # 12. Valkyrie_45 (Mixed - Hammer Saw) [Triangle: wt 3] — NEW
    # 3 + 3(HammerSaw,SSSPP) + 3(22mm,3E->4S) + 3(15kgServo,2E->2P) + 6(G1000,10E) + 3(G120,4E) = 21 [14E]
    # Drive: 2x22mm(6, 6E->4S) + 2xHighGrip(4, 3S->4D) + 2xSnap(2, 1S->1D inv) = 12 -> 5L/5R (1L/1R inv + HammerSaw Self-right!)
    # Total E: 3+2+6 = 11 <= 14!
    # Subtotal = 33 -> 12 left: 2xTiWedge(8) + UHMW(3) + TPU(1) = 45!
    blueprints.append(RobotBlueprint(
        name="Valkyrie_45",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=45,
        style="Mixed",
        objectives="Aggressive overhead Hammer Saw striker bypassing frontal armor to snipe fragile internal batteries.",
        automata_style="Defensive Counter",
        placements=[
            CardPlacement("2", "Hammer Saw", 190.0, 20.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 170.0, 70.0, 0),
            CardPlacement("4", "15kg Analog Servo", 210.0, 70.0, 0),
            CardPlacement("5", "Galaxy 1000 3S", 190.0, 120.0, 0),
            CardPlacement("6", "Galaxy 120", 180.0, 180.0, 90),
            CardPlacement("7", "22mm Beetle Gearmotor", 150.0, 130.0, 0),
            CardPlacement("8", "22mm Beetle Gearmotor", 230.0, 130.0, 0),
            CardPlacement("9", "Snap Wheels", 110.0, 110.0, 0),
            CardPlacement("10", "Snap Wheels", 270.0, 110.0, 0),
            CardPlacement("11", "High Grip Tires", 120.0, 180.0, 0),
            CardPlacement("12", "High Grip Tires", 260.0, 180.0, 0),
            CardPlacement("13", "Titanium Wedge", 110.0, 40.0, 0),
            CardPlacement("14", "Titanium Wedge", 270.0, 40.0, 0),
            CardPlacement("15", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("16", "TPU Plate", 20.0, 160.0, 0),
        ]
    ))

    # 13. Pincer_45 (Control - Crushing Claw) [Square: wt 2]
    # 2 + 2(CrushingClaw,6P) + 5(25kgHV,5E->6P) + 5(T450,8E) + 4(G300,6E) = 18 [14E]
    # Drive: 2x22mm(6, 6E->4S) + 2xSnap(2, 1S) + 2xHighGrip(4, 3S) = 12 -> 5L/5R (1L/1R inv)
    # Subtotal = 30 -> 15 left: 2xSteelWedge(10) + UHMW(3) + Aluminum Plate(2) = 45!
    blueprints.append(RobotBlueprint(
        name="Pincer_45",
        chassis_name="Viper Wedge Chassis",
        weight_limit=45,
        style="Control/Grappler",
        objectives="Heavily armored hydraulic crusher clamping rivals with its 7-damage overhead Crushing Claw and steel wedges.",
        automata_style="Flipper Pin",
        placements=[
            CardPlacement("2", "Crushing Claw", 190.0, -10.0, 0),
            CardPlacement("3", "25kg High Voltage Servo", 180.0, 50.0, 90),
            CardPlacement("4", "Tattu 450 4S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "Snap Wheels", 110.0, 70.0, 90),
            CardPlacement("9", "Snap Wheels", 250.0, 70.0, 90),
            CardPlacement("10", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("11", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("12", "Steel Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "Steel Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("15", "Aluminum Plate", 180.0, 180.0, 90),
        ]
    ))

    # 14. Trebuchet_45 (Control - Four-Bar Lifter) [Square: wt 2]
    # Now Four-Bar Lifter requires PPPP (4P) -> powered cleanly by 20kg Metal Gear Servo (wt 4, 3E->4P)!
    # 2 + 4(FourBar,4P) + 4(20kgServo,3E->4P) + 4(G300,6E) + 4(G300,6E) = 18 [12E]
    # Drive: 2x22mm(6, 6E->4S) + 2xSnap(2, 1S) + 2xHighGrip(4, 3S) = 12 -> 5L/5R [Total E: 9 <= 12]
    # Subtotal = 30 -> 15 left: 2xSteelWedge(10) + UHMW(3) + AluminumPlate(2) = 45!
    blueprints.append(RobotBlueprint(
        name="Trebuchet_45",
        chassis_name="Viper Wedge Chassis",
        weight_limit=45,
        style="Control/Grappler",
        objectives="High-efficiency wedge flipper pairing a 20kg servo-driven Four-Bar Lifter with dual steel wedges to control and throw rivals.",
        automata_style="Flipper Pin",
        placements=[
            CardPlacement("2", "Four-Bar Lifter", 190.0, -10.0, 0),
            CardPlacement("3", "20kg Metal Gear Servo", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 300 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "Snap Wheels", 110.0, 70.0, 90),
            CardPlacement("9", "Snap Wheels", 250.0, 70.0, 90),
            CardPlacement("10", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("11", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("12", "Steel Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "Steel Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("15", "Aluminum Plate", 180.0, 180.0, 90),
        ]
    ))

    # 15. Mantis_45 (Control - Lifter Claw) [Square: wt 2] — NEW
    # Lifter Claw: wt 2, req PPP (3P), Forks;Self-right, "Deals no damage. Always inverts."
    # Powered by 20kg Metal Gear Servo (wt 4, 3E->4P) — with 1P spare to ALSO power a backup Self righting arm? Or just Lifter Claw!
    # 2 + 2(LifterClaw,3P) + 4(20kgServo,3E->4P) + 5(T450,8E) + 4(G300,6E) = 17 [14E]
    # Drive: 2x22mm(6, 6E->4S) + 2xSnap(2, 1S) + 2xHighGrip(4, 3S) = 12 -> 5L/5R!
    # Subtotal = 29 -> 16 left: 2xAR500 Wedge(12) + UHMW(3) + TPU(1) = 45!
    blueprints.append(RobotBlueprint(
        name="Mantis_45",
        chassis_name="Viper Wedge Chassis",
        weight_limit=45,
        style="Control/Grappler",
        objectives="Relentless fork-claw inverter built to flip adversaries onto their backs every contact with Lifter Claw behind AR500 armor.",
        automata_style="Grapple & Grind",
        placements=[
            CardPlacement("2", "Lifter Claw", 190.0, -10.0, 0),
            CardPlacement("3", "20kg Metal Gear Servo", 180.0, 50.0, 90),
            CardPlacement("4", "Tattu 450 4S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "Snap Wheels", 110.0, 70.0, 90),
            CardPlacement("9", "Snap Wheels", 250.0, 70.0, 90),
            CardPlacement("10", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("11", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("12", "AR500 Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "AR500 Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("15", "TPU Plate", 180.0, 180.0, 90),
        ]
    ))

    # ==========================================
    # WEIGHT LIMIT 50 (15 ROBOTS — ALL 14 WEAPONS)
    # ==========================================

    # 16. Thunderbolt_50 (Fast - Vertical Spinner) [Wide: wt 3]
    # 3 + 2(VS,3S) + 3(22mm,3E->4S) + 6(G1000,10E) + 4(G300,6E) = 18 [16E]
    # Drive: 2xD2830(10, 10E->6S) + 2xHighGrip(4, 3S) + 2xT81(6, 3S inv) = 20 -> 7L/7R (3L/3R inv)! [13E <= 16E]
    # Subtotal = 38 -> 12 left: 2xTiWedge(8) + UHMW(3) + TPU(1) = 50!
    blueprints.append(RobotBlueprint(
        name="Thunderbolt_50",
        chassis_name="Nautiloid Drum Chassis",
        weight_limit=50,
        style="Fast",
        objectives="Supersonic wide interceptor carrying 7 drive points per side to dictate arena positioning and land vertical spinner throws.",
        automata_style="Adaptive Balanced",
        placements=[
            CardPlacement("2", "Vertical Spinner", 180.0, 20.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 170.0, 80.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 170.0, 120.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 170.0, 160.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 110.0, 140.0, 90),
            CardPlacement("7", "D2830 Weapon Motor", 230.0, 140.0, 90),
            CardPlacement("8", "High Grip Tires", 100.0, 80.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 100.0, 170.0, 0),
            CardPlacement("10", "High Grip Tires", 260.0, 80.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 260.0, 170.0, 0),
            CardPlacement("12", "Titanium Wedge", 100.0, 30.0, 0),
            CardPlacement("13", "Titanium Wedge", 260.0, 30.0, 0),
            CardPlacement("14", "UHMW Wraparound Armor", 170.0, 200.0, 90),
        ]
    ))

    # 17. Tempest_50 (Fast - Titanium Spinner Blade) [Triangle: wt 3]
    blueprints.append(RobotBlueprint(
        name="Tempest_50",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=50,
        style="Fast",
        objectives="High-speed triangular blitz fighter armed with a 3XW Titanium Spinner Blade and 7L/7R heavy traction drive.",
        automata_style="Adaptive Balanced",
        placements=[
            CardPlacement("2", "Titanium Spinner Blade", 190.0, 10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "D2830 Weapon Motor", 100.0, 150.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 270.0, 150.0, 0),
            CardPlacement("8", "High Grip Tires", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "High Grip Tires", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "Titanium Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "Titanium Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "TPU Plate", 180.0, 240.0, 90),
        ]
    ))

    # 18. Harbinger_50 (Fast - Cronos Scythe) [Triangle: wt 3] — NEW
    # 3 + 4(CronosScythe,4S) + 3(22mm,3E->4S) + 6(G1000,10E) + 4(G300,6E) = 20 [16E]
    # Drive: 2xD2830(10, 10E->6S) + 2xHighGrip(4, 3S) + 2xT81(6, 3S inv) = 20 -> 7L/7R (3L/3R inv + Self-right!)
    # Subtotal = 40 -> 10 left: 2xSteelWedge(10) = 50!
    blueprints.append(RobotBlueprint(
        name="Harbinger_50",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=50,
        style="Fast",
        objectives="Blitzing 7L/7R Cronos Scythe striker with dual steel wedges to out-turn opponents and launch high-throw pronged hits.",
        automata_style="Fast Flanker",
        placements=[
            CardPlacement("2", "Cronos Scythe", 190.0, 10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "D2830 Weapon Motor", 100.0, 150.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 270.0, 150.0, 0),
            CardPlacement("8", "High Grip Tires", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "High Grip Tires", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "Steel Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "Steel Wedge", 270.0, 40.0, 0),
        ]
    ))

    # 19. Devastator_50 (All Offense - Chonk Key Blade) [Triangle: wt 3]
    blueprints.append(RobotBlueprint(
        name="Devastator_50",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=50,
        style="All Offense",
        objectives="Monolithic heavy spinner utilizing the Chonk Key Blade (X^2 scaling) backed by dual high-capacity LiPos and invertible 4WD.",
        automata_style="Spin Strike",
        placements=[
            CardPlacement("2", "Chonk Key Blade", 190.0, 10.0, 0),
            CardPlacement("3", "D2830 Weapon Motor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "22mm Beetle Gearmotor", 100.0, 150.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 270.0, 150.0, 0),
            CardPlacement("8", "Snap Wheels", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "Snap Wheels", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "Titanium Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "Titanium Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "Aluminum Plate", 180.0, 250.0, 90),
        ]
    ))

    # 20. Cataclysm_50 (All Offense - Bloodsport Bar) [Triangle: wt 3]
    blueprints.append(RobotBlueprint(
        name="Cataclysm_50",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=50,
        style="All Offense",
        objectives="Long-reach Bloodsport Bar (Large Circle) spinner paired with reinforced titanium wedges and invertible 4WD.",
        automata_style="Spin Strike",
        placements=[
            CardPlacement("2", "Bloodsport Bar", 190.0, 10.0, 0),
            CardPlacement("3", "D2830 Weapon Motor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "22mm Beetle Gearmotor", 100.0, 150.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 270.0, 150.0, 0),
            CardPlacement("8", "Snap Wheels", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "Snap Wheels", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "Titanium Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "Titanium Wedge", 270.0, 40.0, 0),
        ]
    ))

    # 21. Colossus_50 (Heavy Defence - Single Tooth Disc) [Square: wt 2]
    # 2 + 2(STD,4S) + 3(22mm) + 6(G1000) + 4(G300) + 6(2x22mm) + 6(2xT81) = 29
    # 21 left: 2xAR500Wedge(12) + SteelWedge(5) + UHMW(3) + TPU(1) = 50!
    blueprints.append(RobotBlueprint(
        name="Colossus_50",
        chassis_name="Viper Wedge Chassis",
        weight_limit=50,
        style="Heavy Defence",
        objectives="Impenetrable heavyweight fortress lined with dual AR500 wedges and steel rear plating to absorb heavy weapon hits.",
        automata_style="Defensive Counter",
        placements=[
            CardPlacement("2", "Single Tooth Disc", 190.0, -10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "Banebots T81 Heavy Wheels", 140.0, 170.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 240.0, 170.0, 0),
            CardPlacement("10", "AR500 Wedge", 100.0, 20.0, 90),
            CardPlacement("11", "AR500 Wedge", 260.0, 20.0, 90),
            CardPlacement("12", "Steel Wedge", 180.0, 180.0, 90),
            CardPlacement("13", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("14", "TPU Plate", 90.0, 140.0, 0),
        ]
    ))

    # 22. Juggernaut_50 (Heavy Defence - Beater Bar) [Triangle: wt 3]
    # 3 + 4(BeaterBar,4S) + 3(22mm) + 4(G300) + 4(G300) + 6(2x22mm) + 6(2xT81) + 2(MicroServo) + 1(SelfRightArm) = 33 [10E <= 12E]
    # 17 left: 2xAR500Wedge(12) + TitaniumTopPlate(3) + AluminumPlate(2) = 50!
    blueprints.append(RobotBlueprint(
        name="Juggernaut_50",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=50,
        style="Heavy Defence",
        objectives="Armored juggernaut combining AR500 frontal armor, titanium lid, servo-driven self-righting arm, and a punishing beater bar.",
        automata_style="Iron Wall",
        placements=[
            CardPlacement("2", "Beater Bar", 190.0, 10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 300 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "22mm Beetle Gearmotor", 100.0, 150.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 270.0, 150.0, 0),
            CardPlacement("8", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("10", "AR500 Wedge", 110.0, 40.0, 0),
            CardPlacement("11", "AR500 Wedge", 270.0, 40.0, 0),
            CardPlacement("12", "Titanium Top Plate", 115.0, 215.0, 90),
            CardPlacement("13", "TPU Plate", 180.0, 250.0, 90),
            CardPlacement("14", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 210.0, 90),
        ]
    ))

    # 23. Paladin_50 (Heavy Defence - Beater Bar) [Square: wt 2]
    blueprints.append(RobotBlueprint(
        name="Paladin_50",
        chassis_name="Viper Wedge Chassis",
        weight_limit=50,
        style="Heavy Defence",
        objectives="Square-chassis armored brawler combining dual AR500 wedges, overhead lid, wraparound rear armor, and scaling Beater Bar throws.",
        automata_style="Iron Wall",
        placements=[
            CardPlacement("2", "Beater Bar", 190.0, -10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 300 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "Snap Wheels", 110.0, 70.0, 90),
            CardPlacement("9", "Snap Wheels", 250.0, 70.0, 90),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 140.0, 170.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 240.0, 170.0, 0),
            CardPlacement("12", "AR500 Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "AR500 Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("15", "Titanium Top Plate", 180.0, 180.0, 90),
        ]
    ))

    # 24. Centurion_50 (Mixed - Horizontal Spinner) [Square: wt 2]
    blueprints.append(RobotBlueprint(
        name="Centurion_50",
        chassis_name="Viper Wedge Chassis",
        weight_limit=50,
        style="Mixed",
        objectives="Veteran hybrid war machine blending high horizontal kinetic impact (2XWW) with steel deflection wedges and invertible 4WD.",
        automata_style="Defensive Counter",
        placements=[
            CardPlacement("2", "Horizontal Spinner", 190.0, -10.0, 0),
            CardPlacement("3", "Repeat 2207 Hubmotor", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "Snap Wheels", 110.0, 70.0, 90),
            CardPlacement("9", "Snap Wheels", 250.0, 70.0, 90),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 140.0, 170.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 240.0, 170.0, 0),
            CardPlacement("12", "Steel Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "Steel Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
        ]
    ))

    # 25. Chimera_50 (Mixed - NightWing AR500 Disc) [Wide: wt 3]
    # 3 + 4(NightWing,5S) + 4(R2207,4E->5S) + 6(G1000,10E) + 4(G300,6E) = 21 [16E]
    # Drive: 2xD2830(10, 10E->6S) + 2xHighGrip(4, 3S) + 2xT81(6, 3S inv) = 20 -> 7L/7R (3L/3R inv)! [14E <= 16E]
    # Subtotal = 41 -> 9 left: 2xTiWedge(8) + TPU(1) = 50!
    blueprints.append(RobotBlueprint(
        name="Chimera_50",
        chassis_name="Nautiloid Drum Chassis",
        weight_limit=50,
        style="Mixed",
        objectives="Wide-format combatant pairing the upgraded NightWing AR500 Disc (2XWW, Dur 5) with 7L/7R drive and titanium wedges.",
        automata_style="Balanced",
        placements=[
            CardPlacement("2", "NightWing AR500 Disc", 180.0, 20.0, 0),
            CardPlacement("3", "Repeat 2207 Hubmotor", 170.0, 80.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 170.0, 120.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 170.0, 160.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 110.0, 140.0, 90),
            CardPlacement("7", "D2830 Weapon Motor", 230.0, 140.0, 90),
            CardPlacement("8", "High Grip Tires", 100.0, 80.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 100.0, 170.0, 0),
            CardPlacement("10", "High Grip Tires", 260.0, 80.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 260.0, 170.0, 0),
            CardPlacement("12", "Titanium Wedge", 100.0, 30.0, 0),
            CardPlacement("13", "Titanium Wedge", 260.0, 30.0, 0),
            CardPlacement("14", "TPU Plate", 170.0, 200.0, 90),
        ]
    ))

    # 26. Avalanche_50 (Mixed - Scarab Drum) [Wide: wt 3] — NEW
    # 3 + 5(ScarabDrum,5S) + 4(R2207,4E->5S) + 6(G1000,10E) + 4(G300,6E) = 22 [16E]
    # Drive: 2x22mm(6, 6E->4S) + 2xSnap(2, 1S) + 2xT81(6, 3S inv) = 14 -> 4L/4R inv! [10E <= 16E]
    # Subtotal = 36 -> 14 left: 2xSteelWedge(10) + UHMW(3) + TPU(1) = 50!
    blueprints.append(RobotBlueprint(
        name="Avalanche_50",
        chassis_name="Nautiloid Drum Chassis",
        weight_limit=50,
        style="Mixed",
        objectives="Heavyweight invertible Scarab Drum tank armored with dual steel wedges to outlast spinners and throw rivals into walls.",
        automata_style="Adaptive Balanced",
        placements=[
            CardPlacement("2", "Scarab Drum", 180.0, 20.0, 0),
            CardPlacement("3", "Repeat 2207 Hubmotor", 170.0, 80.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 170.0, 120.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 170.0, 160.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 110.0, 140.0, 90),
            CardPlacement("7", "22mm Beetle Gearmotor", 230.0, 140.0, 90),
            CardPlacement("8", "Snap Wheels", 100.0, 80.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 100.0, 170.0, 0),
            CardPlacement("10", "Snap Wheels", 260.0, 80.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 260.0, 170.0, 0),
            CardPlacement("12", "Steel Wedge", 100.0, 30.0, 0),
            CardPlacement("13", "Steel Wedge", 260.0, 30.0, 0),
            CardPlacement("14", "UHMW Wraparound Armor", 170.0, 200.0, 90),
            CardPlacement("15", "TPU Plate", 20.0, 130.0, 180),
        ]
    ))

    # 27. Executioner_50 (Mixed - Hammer Saw) [Triangle: wt 3] — NEW
    # 3 + 3(HammerSaw,SSSPP) + 3(22mm,3E->4S) + 3(15kgServo,2E->2P) + 6(G1000,10E) + 4(G300,6E) = 22 [16E]
    # Drive: 2x22mm(6, 6E->4S) + 2xHighGrip(4, 3S) + 2xSnap(2, 1S inv) = 12 -> 5L/5R (1L/1R inv + Self-right!) [11E <= 16E]
    # Subtotal = 34 -> 16 left: 2xSteelWedge(10) + TitaniumTopPlate(3) + UHMW(3) = 50!
    blueprints.append(RobotBlueprint(
        name="Executioner_50",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=50,
        style="Mixed",
        objectives="Heavily armored Hammer Saw specialist protected by dual steel wedges and a titanium lid while delivering 7-dmg overhead strikes.",
        automata_style="Defensive Counter",
        placements=[
            CardPlacement("2", "Hammer Saw", 190.0, 20.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 170.0, 70.0, 0),
            CardPlacement("4", "15kg Analog Servo", 210.0, 70.0, 0),
            CardPlacement("5", "Galaxy 1000 3S", 190.0, 120.0, 0),
            CardPlacement("6", "Galaxy 300 3S", 180.0, 180.0, 90),
            CardPlacement("7", "22mm Beetle Gearmotor", 150.0, 130.0, 0),
            CardPlacement("8", "22mm Beetle Gearmotor", 230.0, 130.0, 0),
            CardPlacement("9", "Snap Wheels", 110.0, 110.0, 0),
            CardPlacement("10", "Snap Wheels", 270.0, 110.0, 0),
            CardPlacement("11", "High Grip Tires", 120.0, 180.0, 0),
            CardPlacement("12", "High Grip Tires", 260.0, 180.0, 0),
            CardPlacement("13", "Steel Wedge", 110.0, 40.0, 0),
            CardPlacement("14", "Steel Wedge", 270.0, 40.0, 0),
            CardPlacement("15", "Titanium Top Plate", 115.0, 215.0, 90),
            CardPlacement("16", "UHMW Wraparound Armor", 180.0, 240.0, 90),
        ]
    ))

    # 28. Kraken_50 (Control - Crushing Claw) [Square: wt 2]
    # 2 + 2(CrushingClaw,6P,7dmg) + 5(25kgHV,5E->6P) + 6(G1000,10E) + 4(G300,6E) = 19 [16E]
    # Drive: 2xD2830(10, 10E->6S) + 2xHighGrip(4, 3S) + 2xT81(6, 3S inv) = 20 -> 7L/7R (3L/3R inv)! [15E <= 16E]
    # Subtotal = 39 -> 11 left: 2xTiWedge(8) + UHMW(3) = 50!
    blueprints.append(RobotBlueprint(
        name="Kraken_50",
        chassis_name="Viper Wedge Chassis",
        weight_limit=50,
        style="Control/Grappler",
        objectives="Dominant 7L/7R hydraulic crusher clamping opponents with its 7-damage Crushing Claw and driving them into arena hazards.",
        automata_style="Grapple & Grind",
        placements=[
            CardPlacement("2", "Crushing Claw", 190.0, -10.0, 0),
            CardPlacement("3", "25kg High Voltage Servo", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 140.0, 110.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 240.0, 110.0, 0),
            CardPlacement("8", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("9", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 110.0, 70.0, 90),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 250.0, 70.0, 90),
            CardPlacement("12", "Titanium Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "Titanium Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
        ]
    ))

    # 29. Catapult_50 (Control - Four-Bar Lifter) [Square: wt 2]
    # Uses 20kg Metal Gear Servo (wt 4, 3E->4P) for Four-Bar Lifter (4P) + Micro Servo (wt 2, 1E->1P) for backup Self righting arm (1P)!
    # 2 + 4(FourBar,4P) + 4(20kgServo,3E->4P) + 5(T450,8E) + 4(G300,6E) = 19 [14E]
    # Drive: 2x22mm(6, 6E->4S) + 2xSnap(2, 1S) + 2xT81(6, 3S inv) = 14 -> 4L/4R inv!
    # SR backup: MicroServo(2, 1E->1P) + SelfRightArm(1, 1P) = 3 [Total E: 3+6+1=10 <= 14]
    # Subtotal = 36 -> 14 left: 2xSteelWedge(10) + UHMW(3) + TPU(1) = 50!
    blueprints.append(RobotBlueprint(
        name="Catapult_50",
        chassis_name="Viper Wedge Chassis",
        weight_limit=50,
        style="Control/Grappler",
        objectives="Relentless heavyweight flipper sporting dual steel wedges, a 20kg servo Four-Bar Lifter, and an independent servo-powered self-righting backup.",
        automata_style="Flipper Pin",
        placements=[
            CardPlacement("2", "Four-Bar Lifter", 190.0, -10.0, 0),
            CardPlacement("3", "20kg Metal Gear Servo", 180.0, 50.0, 90),
            CardPlacement("4", "Tattu 450 4S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "Snap Wheels", 110.0, 70.0, 90),
            CardPlacement("9", "Snap Wheels", 250.0, 70.0, 90),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 140.0, 170.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 240.0, 170.0, 0),
            CardPlacement("12", "Steel Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "Steel Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 210.0, 90),
            CardPlacement("16", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("17", "TPU Plate", 90.0, 140.0, 0),
        ]
    ))

    # 30. Scorpion_50 (Control - Lifter Claw) [Square: wt 2] — NEW
    # Lifter Claw (wt 2, 3P, Always inverts, Forks;Self-right) + 20kg Metal Gear Servo (wt 4, 3E->4P)
    # 2 + 2(LifterClaw,3P) + 4(20kgServo,3E->4P) + 6(G1000,10E) + 4(G300,6E) = 18 [16E]
    # Drive: 2xD2830(10, 10E->6S) + 2xHighGrip(4, 3S) + 2xT81(6, 3S inv) = 20 -> 7L/7R (3L/3R inv)! [13E <= 16E]
    # Subtotal = 38 -> 12 left: 2xSteelWedge(10) + AluminumPlate(2) = 50!
    blueprints.append(RobotBlueprint(
        name="Scorpion_50",
        chassis_name="Viper Wedge Chassis",
        weight_limit=50,
        style="Control/Grappler",
        objectives="High-speed 7L/7R control specialist using Lifter Claw to guarantee opponent inversions behind heavy steel wedges.",
        automata_style="Grapple & Grind",
        placements=[
            CardPlacement("2", "Lifter Claw", 190.0, -10.0, 0),
            CardPlacement("3", "20kg Metal Gear Servo", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 140.0, 110.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 240.0, 110.0, 0),
            CardPlacement("8", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("9", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 110.0, 70.0, 90),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 250.0, 70.0, 90),
            CardPlacement("12", "Steel Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "Steel Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "Aluminum Plate", 180.0, 240.0, 90),
        ]
    ))

    # ==========================================
    # WEIGHT LIMIT 55 (14 ROBOTS — ALL 14 WEAPONS)
    # ==========================================

    # 31. Vortex_55 (Fast - Vertical Spinner) [Wide: wt 3]
    # 3 + 3(VS,3S) + 3(22mm,3E->4S) + 6(G1000,10E) + 4(G300,6E) + 10(2xD2830,10E->6S) + 4(2xHighGrip) + 6(2xT81) = 39 [13E <= 16E]
    # 16 left: 2xSteelWedge(10) + UHMW(3) + TiTop(3) = 55!
    blueprints.append(RobotBlueprint(
        name="Vortex_55",
        chassis_name="Nautiloid Drum Chassis",
        weight_limit=55,
        style="Fast",
        objectives="Wide-chassis 7L/7R vertical spinner leveraging doubled side flip resistance, dual steel wedges, and top lid armor.",
        automata_style="Adaptive Balanced",
        placements=[
            CardPlacement("2", "Vertical Spinner", 180.0, 20.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 170.0, 80.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 170.0, 120.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 170.0, 160.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 110.0, 140.0, 90),
            CardPlacement("7", "D2830 Weapon Motor", 230.0, 140.0, 90),
            CardPlacement("8", "High Grip Tires", 100.0, 80.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 100.0, 170.0, 0),
            CardPlacement("10", "High Grip Tires", 260.0, 80.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 260.0, 170.0, 0),
            CardPlacement("12", "Steel Wedge", 100.0, 30.0, 0),
            CardPlacement("13", "Steel Wedge", 260.0, 30.0, 0),
            CardPlacement("14", "UHMW Wraparound Armor", 170.0, 200.0, 90),
            CardPlacement("15", "Titanium Top Plate", 20.0, 130.0, 180),
        ]
    ))

    # 32. Zephyr_55 (Fast - Titanium Spinner Blade) [Triangle: wt 3]
    # 3 + 5(TiBlade,4S) + 3(22mm,3E->4S) + 6(G1000) + 4(G300) + 10(2xD2830) + 4(2xHG) + 6(2xT81) = 41 [13E <= 16E]
    # 14 left: 2xSteelWedge(10) + UHMW(3) + TPU(1) = 55!
    blueprints.append(RobotBlueprint(
        name="Zephyr_55",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=55,
        style="Fast",
        objectives="High-velocity 7L/7R triangular flanker pairing the 3XW Titanium Spinner Blade with steel wedges and wraparound rear armor.",
        automata_style="Adaptive Balanced",
        placements=[
            CardPlacement("2", "Titanium Spinner Blade", 190.0, 10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "D2830 Weapon Motor", 100.0, 150.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 270.0, 150.0, 0),
            CardPlacement("8", "High Grip Tires", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "High Grip Tires", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "Steel Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "Steel Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("15", "TPU Plate", 20.0, 160.0, 0),
        ]
    ))

    # 33. Wraith_55 (Fast - Cronos Scythe) [Triangle: wt 3]
    # 3 + 4(Cronos,4S) + 3(22mm) + 6(G1000) + 4(G300) + 10(2xD2830) + 4(2xHG) + 6(2xT81) = 40 [13E <= 16E]
    # 15 left: 2xAR500Wedge(12) + UHMW(3) = 55!
    blueprints.append(RobotBlueprint(
        name="Wraith_55",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=55,
        style="Fast",
        objectives="Armored 7L/7R Cronos Scythe interceptor shielded by dual AR500 wedges and wraparound rear protection.",
        automata_style="Fast Flanker",
        placements=[
            CardPlacement("2", "Cronos Scythe", 190.0, 10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "D2830 Weapon Motor", 100.0, 150.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 270.0, 150.0, 0),
            CardPlacement("8", "High Grip Tires", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "High Grip Tires", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "AR500 Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "AR500 Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
        ]
    ))

    # 34. Ragnarok_55 (All Offense - Bloodsport Bar) [Triangle: wt 3]
    # 3 + 10(Bloodsport,6S) + 5(D2830,5E->6S) + 6(G1000,10E) + 5(T450,8E) = 29 [18E]
    # Drive: 2x22mm(6, 6E->4S) + 2xSnap(2) + 2xT81(6) = 14 -> 4L/4R inv!
    # SR: MicroServo(2, 1E->1P) + SelfRightArm(1, 1P) = 3 [Total E: 5+6+1=12 <= 18]
    # Subtotal = 46 -> 9 left: 2xTiWedge(8) + TPU(1) = 55!
    # Or drop T450(5)->G300(4) [16E >= 12E] -> 10 left: 2xSteelWedge(10) = 55!!
    blueprints.append(RobotBlueprint(
        name="Ragnarok_55",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=55,
        style="All Offense",
        objectives="Apex 55kg kinetic juggernaut swinging the Large-Circle Bloodsport Bar behind dual steel wedges with servo self-righting.",
        automata_style="Spin Strike",
        placements=[
            CardPlacement("2", "Bloodsport Bar", 190.0, 10.0, 0),
            CardPlacement("3", "D2830 Weapon Motor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "22mm Beetle Gearmotor", 100.0, 150.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 270.0, 150.0, 0),
            CardPlacement("8", "Snap Wheels", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "Snap Wheels", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "Steel Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "Steel Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 210.0, 90),
        ]
    ))

    # 35. Titan_55 (All Offense - Chonk Key Blade) [Triangle: wt 3]
    # 3 + 8(ChonkKey,6S) + 5(D2830,5E) + 6(G1000) + 4(G300) + 6(2x22mm) + 2(2xSnap) + 6(2xT81) + 2(MicroServo) + 1(SR) = 43 [12E <= 16E]
    # 12 left: 2xAR500Wedge(12) = 55!
    blueprints.append(RobotBlueprint(
        name="Titan_55",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=55,
        style="All Offense",
        objectives="Heavyweight Chonk Key Blade destroyer armored with dual AR500 wedges, invertible 4WD, and servo-powered self-righting.",
        automata_style="Adaptive Balanced",
        placements=[
            CardPlacement("2", "Chonk Key Blade", 190.0, 10.0, 0),
            CardPlacement("3", "D2830 Weapon Motor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "22mm Beetle Gearmotor", 100.0, 150.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 270.0, 150.0, 0),
            CardPlacement("8", "Snap Wheels", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "Snap Wheels", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "AR500 Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "AR500 Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 210.0, 90),
        ]
    ))

    # 36. Cyclone_55 (All Offense - Horizontal Spinner) [Square: wt 2]
    # 2 + 7(HorizSpin,5S) + 4(R2207,4E->5S) + 6(G1000,10E) + 5(T450,8E) = 24 [18E]
    # Drive: 2xD2830(10, 10E->6S) + 2xHG(4) + 2xT81(6) = 20 -> 7L/7R (3L/3R inv)! [14E <= 18E]
    # Subtotal = 44 -> 11 left: 2xTiWedge(8) + UHMW(3) = 55!
    blueprints.append(RobotBlueprint(
        name="Cyclone_55",
        chassis_name="Viper Wedge Chassis",
        weight_limit=55,
        style="All Offense",
        objectives="High-speed 7L/7R horizontal spinner delivering 2XWW kinetic strikes backed by titanium wedges and wraparound rear armor.",
        automata_style="Spin Strike",
        placements=[
            CardPlacement("2", "Horizontal Spinner", 190.0, -10.0, 0),
            CardPlacement("3", "Repeat 2207 Hubmotor", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Tattu 450 4S", 180.0, 130.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 140.0, 110.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 240.0, 110.0, 0),
            CardPlacement("8", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("9", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 110.0, 70.0, 90),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 250.0, 70.0, 90),
            CardPlacement("12", "Titanium Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "Titanium Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
        ]
    ))

    # 37. Fortress_55 (Heavy Defence - Single Tooth Disc) [Square: wt 2]
    # 2 + 2(STD,4S) + 3(22mm) + 6(G1000) + 4(G300) + 6(2x22mm) + 2(2xSnap) + 6(2xT81) + 2(MicroServo) + 1(SR) = 34 [10E <= 16E]
    # 21 left: 2xAR500Wedge(12) + TitaniumTopPlate(3) + UHMW(3) + SteelWedge? (no, 3 left -> 3xTPU or TiTop+UHMW+TiHorns/Alum+TPU)
    # 12(2xAR500) + 3(TiTop) + 3(UHMW) + 2(Alum) + 1(TPU) = 21 -> 55!
    blueprints.append(RobotBlueprint(
        name="Fortress_55",
        chassis_name="Viper Wedge Chassis",
        weight_limit=55,
        style="Heavy Defence",
        objectives="Multi-layered 55kg armored citadel featuring dual AR500 wedges, titanium lid, wraparound rear armor, and redundant servo self-righting.",
        automata_style="Iron Wall",
        placements=[
            CardPlacement("2", "Single Tooth Disc", 190.0, -10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "Snap Wheels", 110.0, 70.0, 90),
            CardPlacement("9", "Snap Wheels", 250.0, 70.0, 90),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 140.0, 170.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 240.0, 170.0, 0),
            CardPlacement("12", "AR500 Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "AR500 Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 210.0, 90),
            CardPlacement("16", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("17", "Titanium Top Plate", 90.0, 140.0, 0),
            CardPlacement("18", "Aluminum Plate", 270.0, 140.0, 0),
            CardPlacement("19", "TPU Plate", 100.0, 220.0, 90),
        ]
    ))

    # 38. Brawler_55 (Heavy Defence - Beater Bar) [Triangle: wt 3]
    # 3 + 5(BeaterBar,4S) + 3(22mm,3E) + 6(G1000) + 5(T450) = 22 [18E]
    # Drive: 2xD2830(10, 10E) + 2xHG(4) + 2xT81(6) = 20 -> 7L/7R (3L/3R inv)! [13E <= 18E]
    # Subtotal = 42 -> 13 left: 2xAR500Wedge(12) + TPU(1) = 55!
    # Or with G300(4) [16E >= 14E]: +1 wt -> 14 left -> 2xAR500(12) + Alum(2) = 55, OR MicroServo(2)+SR(1)+2xSteelWedge(10)+TPU(1) = 55!
    blueprints.append(RobotBlueprint(
        name="Brawler_55",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=55,
        style="Heavy Defence",
        objectives="High-torque 7L/7R Beater Bar brawler clad in dual AR500 wedges to bully spinners and deliver scaling throw strikes.",
        automata_style="Iron Wall",
        placements=[
            CardPlacement("2", "Beater Bar", 190.0, 10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "D2830 Weapon Motor", 100.0, 150.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 270.0, 150.0, 0),
            CardPlacement("8", "High Grip Tires", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "High Grip Tires", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "AR500 Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "AR500 Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "Aluminum Plate", 180.0, 240.0, 90),
        ]
    ))

    # 39. Glacier_55 (Mixed - Scarab Drum) [Wide: wt 3]
    # 3 + 5(ScarabDrum,5S) + 4(R2207,4E->5S) + 6(G1000) + 4(G300) + 10(2xD2830) + 4(2xHG) + 6(2xT81) = 42 [14E <= 16E]
    # 13 left: 2xSteelWedge(10) + UHMW(3) = 55!
    blueprints.append(RobotBlueprint(
        name="Glacier_55",
        chassis_name="Nautiloid Drum Chassis",
        weight_limit=55,
        style="Mixed",
        objectives="7L/7R wide-chassis Scarab Drum bruiser capitalizing on doubled side flip resistance, dual steel wedges, and high-absorption drum hits.",
        automata_style="Defensive Counter",
        placements=[
            CardPlacement("2", "Scarab Drum", 180.0, 20.0, 0),
            CardPlacement("3", "Repeat 2207 Hubmotor", 170.0, 80.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 170.0, 120.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 170.0, 160.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 110.0, 140.0, 90),
            CardPlacement("7", "D2830 Weapon Motor", 230.0, 140.0, 90),
            CardPlacement("8", "High Grip Tires", 100.0, 80.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 100.0, 170.0, 0),
            CardPlacement("10", "High Grip Tires", 260.0, 80.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 260.0, 170.0, 0),
            CardPlacement("12", "Steel Wedge", 100.0, 30.0, 0),
            CardPlacement("13", "Steel Wedge", 260.0, 30.0, 0),
            CardPlacement("14", "UHMW Wraparound Armor", 170.0, 200.0, 90),
        ]
    ))

    # 40. Phantom_55 (Mixed - NightWing AR500 Disc) [Square: wt 2]
    # 2 + 4(NightWing,5S) + 4(R2207,4E) + 6(G1000) + 4(G300) + 10(2xD2830) + 4(2xHG) + 6(2xT81) = 40 [14E <= 16E]
    # 15 left: 2xAR500Wedge(12) + UHMW(3) = 55!
    blueprints.append(RobotBlueprint(
        name="Phantom_55",
        chassis_name="Viper Wedge Chassis",
        weight_limit=55,
        style="Mixed",
        objectives="7L/7R armor-bypassing NightWing AR500 Disc striker fortified with dual AR500 wedges and wraparound rear protection.",
        automata_style="Adaptive Balanced",
        placements=[
            CardPlacement("2", "NightWing AR500 Disc", 190.0, -10.0, 0),
            CardPlacement("3", "Repeat 2207 Hubmotor", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 140.0, 110.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 240.0, 110.0, 0),
            CardPlacement("8", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("9", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 110.0, 70.0, 90),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 250.0, 70.0, 90),
            CardPlacement("12", "AR500 Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "AR500 Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
        ]
    ))

    # 41. Inquisitor_55 (Mixed - Hammer Saw) [Triangle: wt 3]
    # 3 + 3(HammerSaw,SSSPP,Spin3) + 3(22mm,3E) + 3(15kgServo,2E) + 6(G1000,10E) + 5(T450,8E) = 23 [18E]
    # Drive: 2xD2830(10, 10E) + 2xHG(4) + 2xT81(6) = 20 -> 7L/7R (3L/3R inv + Self-right!) [15E <= 18E]
    # Subtotal = 43 -> 12 left: 2xSteelWedge(10) + AluminumPlate(2) = 55!
    # Note: check touching on Triangle Hammer Saw layout!
    # HammerSaw (190,20,0), 22mm(170,70,0), 15kg(210,70,0), G1000(190,120,0), T450(180,180,90)
    # Drive D2830 at (150,130,0) and (230,130,0) touch both G1000(190,120,0) & T450(180,180,90)!
    # Wheels: T81 at (110,110,0) & (270,110,0); HG at (120,180,0) & (260,180,0)
    blueprints.append(RobotBlueprint(
        name="Inquisitor_55",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=55,
        style="Mixed",
        objectives="7L/7R overhead Hammer Saw (Spin up 3) hunter shielded by dual steel wedges to execute devastating 9-damage vertical slams.",
        automata_style="Defensive Counter",
        placements=[
            CardPlacement("2", "Hammer Saw", 190.0, 20.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 170.0, 70.0, 0),
            CardPlacement("4", "15kg Analog Servo", 210.0, 70.0, 0),
            CardPlacement("5", "Galaxy 1000 3S", 190.0, 120.0, 0),
            CardPlacement("6", "Tattu 450 4S", 180.0, 180.0, 90),
            CardPlacement("7", "D2830 Weapon Motor", 150.0, 130.0, 0),
            CardPlacement("8", "D2830 Weapon Motor", 230.0, 130.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 110.0, 110.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 270.0, 110.0, 0),
            CardPlacement("11", "High Grip Tires", 120.0, 180.0, 0),
            CardPlacement("12", "High Grip Tires", 260.0, 180.0, 0),
            CardPlacement("13", "Steel Wedge", 110.0, 40.0, 0),
            CardPlacement("14", "Steel Wedge", 270.0, 40.0, 0),
            CardPlacement("15", "Aluminum Plate", 180.0, 240.0, 90),
        ]
    ))

    # 42. Leviathan_55 (Control - Crushing Claw) [Square: wt 2]
    # 2 + 2(CrushingClaw,6P) + 5(25kgHV,5E->6P) + 6(G1000) + 5(T450) = 20 [18E]
    # Drive: 2xD2830(10, 10E) + 2xHG(4) + 2xT81(6) = 20 -> 7L/7R (3L/3R inv)!
    # SR: MicroServo(2, 1E->1P) + SelfRightArm(1, 1P) = 3 [16E <= 18E]
    # Subtotal = 43 -> 12 left: 2xAR500Wedge(12) = 55!
    blueprints.append(RobotBlueprint(
        name="Leviathan_55",
        chassis_name="Viper Wedge Chassis",
        weight_limit=55,
        style="Control/Grappler",
        objectives="Armored 7L/7R heavyweight crusher pairing AR500 wedges, a 7-damage Crushing Claw, and independent servo self-righting.",
        automata_style="Flipper Pin",
        placements=[
            CardPlacement("2", "Crushing Claw", 190.0, -10.0, 0),
            CardPlacement("3", "25kg High Voltage Servo", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Tattu 450 4S", 180.0, 130.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 140.0, 110.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 240.0, 110.0, 0),
            CardPlacement("8", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("9", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 110.0, 70.0, 90),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 250.0, 70.0, 90),
            CardPlacement("12", "AR500 Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "AR500 Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 210.0, 90),
        ]
    ))

    # 43. Ballista_55 (Control - Four-Bar Lifter) [Square: wt 2]
    # 2 + 4(FourBar,4P) + 4(20kgServo,3E->4P) + 6(G1000) + 4(G300) = 20 [16E]
    # Drive: 2xD2830(10, 10E) + 2xHG(4) + 2xT81(6) = 20 -> 7L/7R (3L/3R inv)!
    # SR: MicroServo(2, 1E->1P) + SelfRightArm(1, 1P) = 3 [14E <= 16E]
    # Subtotal = 43 -> 12 left: 2xAR500Wedge(12) = 55!
    blueprints.append(RobotBlueprint(
        name="Ballista_55",
        chassis_name="Viper Wedge Chassis",
        weight_limit=55,
        style="Control/Grappler",
        objectives="7L/7R heavy flipper combining dual AR500 wedges, a 20kg servo Four-Bar Lifter, and servo-powered self-righting backup.",
        automata_style="Flipper Pin",
        placements=[
            CardPlacement("2", "Four-Bar Lifter", 190.0, -10.0, 0),
            CardPlacement("3", "20kg Metal Gear Servo", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 140.0, 110.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 240.0, 110.0, 0),
            CardPlacement("8", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("9", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 110.0, 70.0, 90),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 250.0, 70.0, 90),
            CardPlacement("12", "AR500 Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "AR500 Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 210.0, 90),
        ]
    ))

    # 44. Hydra_55 (Control - Lifter Claw) [Square: wt 2]
    # 2 + 2(LifterClaw,3P) + 4(20kgServo,3E->4P) + 6(G1000) + 4(G300) = 18 [16E]
    # Drive: 2xD2830(10, 10E) + 2xHG(4) + 2xT81(6) = 20 -> 7L/7R (3L/3R inv)! [13E <= 16E]
    # Subtotal = 38 -> 17 left: 2xAR500Wedge(12) + TitaniumTopPlate(3) + AluminumPlate(2) = 55!
    blueprints.append(RobotBlueprint(
        name="Hydra_55",
        chassis_name="Viper Wedge Chassis",
        weight_limit=55,
        style="Control/Grappler",
        objectives="Fortified 7L/7R Lifter Claw inverter wrapped in dual AR500 wedges and a titanium overhead lid to shut down Hammer Saws and Crushers.",
        automata_style="Flipper Pin",
        placements=[
            CardPlacement("2", "Lifter Claw", 190.0, -10.0, 0),
            CardPlacement("3", "20kg Metal Gear Servo", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 140.0, 110.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 240.0, 110.0, 0),
            CardPlacement("8", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("9", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 110.0, 70.0, 90),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 250.0, 70.0, 90),
            CardPlacement("12", "AR500 Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "AR500 Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "Titanium Top Plate", 180.0, 180.0, 90),
            CardPlacement("15", "Aluminum Plate", 180.0, 240.0, 90),
        ]
    ))

    # ==========================================
    # WEIGHT LIMIT 60 (14 ROBOTS — ALL 14 WEAPONS)
    # ==========================================

    # 45. Hyperion_60 (Fast - Vertical Spinner) [Wide: wt 3]
    # 3 + 3(VS) + 3(22mm) + 6(G1000) + 4(G300) + 10(2xD2830) + 4(2xHG) + 6(2xT81) + 2(MicroServo) + 1(SR) = 42 [14E <= 16E]
    # 18 left: 2xAR500Wedge(12) + TitaniumTopPlate(3) + UHMW(3) = 60!
    blueprints.append(RobotBlueprint(
        name="Hyperion_60",
        chassis_name="Nautiloid Drum Chassis",
        weight_limit=60,
        style="Fast",
        objectives="60kg wide-chassis speedster combining 7L/7R drive, AR500 wedges, titanium lid, wraparound armor, and servo self-righting.",
        automata_style="Adaptive Balanced",
        placements=[
            CardPlacement("2", "Vertical Spinner", 180.0, 20.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 170.0, 80.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 170.0, 120.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 170.0, 160.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 110.0, 140.0, 90),
            CardPlacement("7", "D2830 Weapon Motor", 230.0, 140.0, 90),
            CardPlacement("8", "High Grip Tires", 100.0, 80.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 100.0, 170.0, 0),
            CardPlacement("10", "High Grip Tires", 260.0, 80.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 260.0, 170.0, 0),
            CardPlacement("12", "AR500 Wedge", 100.0, 30.0, 0),
            CardPlacement("13", "AR500 Wedge", 260.0, 30.0, 0),
            CardPlacement("14", "Micro Servo", 145.0, 200.0, 90),
            CardPlacement("15", "Self righting arm", 210.0, 200.0, 90),
            CardPlacement("16", "Titanium Top Plate", 20.0, 130.0, 180),
            CardPlacement("17", "UHMW Wraparound Armor", 340.0, 130.0, 180),
        ]
    ))

    # 46. Supernova_60 (Fast - Titanium Spinner Blade) [Triangle: wt 3]
    # 3 + 5(TiBlade) + 3(22mm) + 6(G1000) + 5(T450) + 10(2xD2830) + 4(2xHG) + 6(2xT81) = 42 [13E <= 18E]
    # 18 left: 2xAR500Wedge(12) + TitaniumTopPlate(3) + UHMW(3) = 60!
    blueprints.append(RobotBlueprint(
        name="Supernova_60",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=60,
        style="Fast",
        objectives="Full-armor 7L/7R Titanium Spinner Blade apex flanker carrying dual AR500 wedges, titanium lid, and wraparound rear armor.",
        automata_style="Adaptive Balanced",
        placements=[
            CardPlacement("2", "Titanium Spinner Blade", 190.0, 10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Tattu 450 4S", 220.0, 130.0, 270),
            CardPlacement("6", "D2830 Weapon Motor", 100.0, 150.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 270.0, 150.0, 0),
            CardPlacement("8", "High Grip Tires", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "High Grip Tires", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "AR500 Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "AR500 Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "Titanium Top Plate", 180.0, 200.0, 90),
            CardPlacement("15", "UHMW Wraparound Armor", 180.0, 240.0, 90),
        ]
    ))

    # 47. Revenant_60 (Fast - Cronos Scythe) [Triangle: wt 3]
    # 3 + 4(Cronos) + 3(22mm) + 6(G1000) + 4(G300) + 10(2xD2830) + 4(2xHG) + 6(2xT81) + 2(MicroServo) + 1(SR) = 43 [14E <= 16E]
    # 17 left: 2xAR500Wedge(12) + TitaniumTopPlate(3) + AluminumPlate(2) = 60!
    blueprints.append(RobotBlueprint(
        name="Revenant_60",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=60,
        style="Fast",
        objectives="60kg 7L/7R Cronos Scythe hunter fortified with AR500 wedges, titanium top lid, and backup servo self-righting.",
        automata_style="Adaptive Balanced",
        placements=[
            CardPlacement("2", "Cronos Scythe", 190.0, 10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "D2830 Weapon Motor", 100.0, 150.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 270.0, 150.0, 0),
            CardPlacement("8", "High Grip Tires", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "High Grip Tires", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "AR500 Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "AR500 Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 210.0, 90),
            CardPlacement("16", "Titanium Top Plate", 115.0, 215.0, 90),
            CardPlacement("17", "Aluminum Plate", 180.0, 250.0, 90),
        ]
    ))

    # 48. Apocalypse_60 (All Offense - Bloodsport Bar) [Triangle: wt 3]
    # 3 + 10(Bloodsport) + 5(D2830) + 6(G1000) + 6(G1000) = 30 [20E!]
    # Drive: 2xD2830(10, 10E) + 2xHG(4) + 2xT81(6) = 20 -> 7L/7R (3L/3R inv)! [15E <= 20E]
    # Subtotal = 50 -> 10 left: 2xSteelWedge(10) = 60!
    # Or with MicroServo(2)+SR(1): drop 1 G1000(6)->T450(5) [18E >= 16E], 2xTiWedge(8) -> 3+10+5+6+5+10+4+6+2+1+8 = 60!!
    blueprints.append(RobotBlueprint(
        name="Apocalypse_60",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=60,
        style="All Offense",
        objectives="60kg 7L/7R Bloodsport Bar juggernaut uniting Large-Circle devastation with titanium wedges, invertible wheels, and servo self-righting.",
        automata_style="Kinetic Dominator",
        placements=[
            CardPlacement("2", "Bloodsport Bar", 190.0, 10.0, 0),
            CardPlacement("3", "D2830 Weapon Motor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Tattu 450 4S", 220.0, 130.0, 270),
            CardPlacement("6", "D2830 Weapon Motor", 100.0, 150.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 270.0, 150.0, 0),
            CardPlacement("8", "High Grip Tires", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "High Grip Tires", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "Titanium Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "Titanium Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 210.0, 90),
        ]
    ))

    # 49. Behemoth_60 (All Offense - Chonk Key Blade) [Triangle: wt 3]
    # 3 + 8(ChonkKey) + 5(D2830) + 6(G1000) + 5(T450) + 10(2xD2830) + 4(2xHG) + 6(2xT81) + 2(MicroServo) + 1(SR) = 50 [16E <= 18E]
    # 10 left: 2xSteelWedge(10) = 60!
    blueprints.append(RobotBlueprint(
        name="Behemoth_60",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=60,
        style="All Offense",
        objectives="60kg 7L/7R Chonk Key Blade titan protected by dual steel wedges and independent servo self-righting.",
        automata_style="Kinetic Dominator",
        placements=[
            CardPlacement("2", "Chonk Key Blade", 190.0, 10.0, 0),
            CardPlacement("3", "D2830 Weapon Motor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Tattu 450 4S", 220.0, 130.0, 270),
            CardPlacement("6", "D2830 Weapon Motor", 100.0, 150.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 270.0, 150.0, 0),
            CardPlacement("8", "High Grip Tires", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "High Grip Tires", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "Steel Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "Steel Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 210.0, 90),
        ]
    ))

    # 50. Hurricane_60 (All Offense - Horizontal Spinner) [Square: wt 2]
    # 2 + 7(HorizSpin) + 4(R2207,4E) + 6(G1000) + 5(T450) + 10(2xD2830) + 4(2xHG) + 6(2xT81) = 44 [14E <= 18E]
    # 16 left: 2xAR500Wedge(12) + UHMW(3) + TPU(1) = 60!
    blueprints.append(RobotBlueprint(
        name="Hurricane_60",
        chassis_name="Viper Wedge Chassis",
        weight_limit=60,
        style="All Offense",
        objectives="60kg 7L/7R Horizontal Spinner storm armed with dual AR500 wedges and wraparound armor for unstoppable trading.",
        automata_style="Spin Strike",
        placements=[
            CardPlacement("2", "Horizontal Spinner", 190.0, -10.0, 0),
            CardPlacement("3", "Repeat 2207 Hubmotor", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Tattu 450 4S", 180.0, 130.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 140.0, 110.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 240.0, 110.0, 0),
            CardPlacement("8", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("9", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 110.0, 70.0, 90),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 250.0, 70.0, 90),
            CardPlacement("12", "AR500 Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "AR500 Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("15", "TPU Plate", 180.0, 180.0, 90),
        ]
    ))

    # 51. Citadel_60 (Heavy Defence - Single Tooth Disc) [Square: wt 2]
    # 2 + 2(STD) + 3(22mm) + 6(G1000) + 4(G300) + 10(2xD2830) + 4(2xHG) + 6(2xT81) + 2(MicroServo) + 1(SR) = 40 [14E <= 16E]
    # 20 left: 2xAR500Wedge(12) + TitaniumTopPlate(3) + UHMW(3) + AluminumPlate(2) = 60!
    blueprints.append(RobotBlueprint(
        name="Citadel_60",
        chassis_name="Viper Wedge Chassis",
        weight_limit=60,
        style="Heavy Defence",
        objectives="60kg 7L/7R armored fortress packing dual AR500 wedges, titanium lid, wraparound armor, and redundant servo self-righting.",
        automata_style="Defensive Counter",
        placements=[
            CardPlacement("2", "Single Tooth Disc", 190.0, -10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 140.0, 110.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 240.0, 110.0, 0),
            CardPlacement("8", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("9", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 110.0, 70.0, 90),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 250.0, 70.0, 90),
            CardPlacement("12", "AR500 Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "AR500 Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 210.0, 90),
            CardPlacement("16", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("17", "Titanium Top Plate", 90.0, 140.0, 0),
            CardPlacement("18", "Aluminum Plate", 270.0, 140.0, 0),
        ]
    ))

    # 52. Overlord_60 (Heavy Defence - Beater Bar) [Triangle: wt 3]
    # 3 + 5(BeaterBar) + 3(22mm) + 6(G1000) + 4(G300) + 10(2xD2830) + 4(2xHG) + 6(2xT81) + 2(MicroServo) + 1(SR) = 44 [14E <= 16E]
    # 16 left: 2xAR500Wedge(12) + TitaniumTopPlate(3) + TPU(1) = 60!
    blueprints.append(RobotBlueprint(
        name="Overlord_60",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=60,
        style="Heavy Defence",
        objectives="60kg 7L/7R Beater Bar dreadnought equipped with dual AR500 wedges, titanium lid, and independent servo self-righting.",
        automata_style="Defensive Counter",
        placements=[
            CardPlacement("2", "Beater Bar", 190.0, 10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "D2830 Weapon Motor", 100.0, 150.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 270.0, 150.0, 0),
            CardPlacement("8", "High Grip Tires", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "High Grip Tires", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "AR500 Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "AR500 Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 210.0, 90),
            CardPlacement("16", "Titanium Top Plate", 115.0, 215.0, 90),
            CardPlacement("17", "TPU Plate", 180.0, 250.0, 90),
        ]
    ))

    # 53. Monolith_60 (Mixed - Scarab Drum) [Wide: wt 3]
    # 3 + 5(ScarabDrum) + 4(R2207) + 6(G1000) + 4(G300) + 10(2xD2830) + 4(2xHG) + 6(2xT81) = 42 [14E <= 16E]
    # 18 left: 2xAR500Wedge(12) + TitaniumTopPlate(3) + UHMW(3) = 60!
    blueprints.append(RobotBlueprint(
        name="Monolith_60",
        chassis_name="Nautiloid Drum Chassis",
        weight_limit=60,
        style="Mixed",
        objectives="60kg wide-chassis Scarab Drum bastion fortified with dual AR500 wedges, titanium lid, wraparound armor, and 7L/7R drive.",
        automata_style="Defensive Counter",
        placements=[
            CardPlacement("2", "Scarab Drum", 180.0, 20.0, 0),
            CardPlacement("3", "Repeat 2207 Hubmotor", 170.0, 80.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 170.0, 120.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 170.0, 160.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 110.0, 140.0, 90),
            CardPlacement("7", "D2830 Weapon Motor", 230.0, 140.0, 90),
            CardPlacement("8", "High Grip Tires", 100.0, 80.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 100.0, 170.0, 0),
            CardPlacement("10", "High Grip Tires", 260.0, 80.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 260.0, 170.0, 0),
            CardPlacement("12", "AR500 Wedge", 100.0, 30.0, 0),
            CardPlacement("13", "AR500 Wedge", 260.0, 30.0, 0),
            CardPlacement("14", "UHMW Wraparound Armor", 170.0, 200.0, 90),
            CardPlacement("15", "Titanium Top Plate", 20.0, 130.0, 180),
        ]
    ))

    # 54. Warden_60 (Mixed - NightWing AR500 Disc) [Square: wt 2]
    # 2 + 4(NightWing) + 4(R2207) + 6(G1000) + 5(T450) + 10(2xD2830) + 4(2xHG) + 6(2xT81) = 41 [14E <= 18E]
    # 19 left: 2xAR500Wedge(12) + TitaniumTopPlate(3) + UHMW(3) + TPU(1) = 60!
    blueprints.append(RobotBlueprint(
        name="Warden_60",
        chassis_name="Viper Wedge Chassis",
        weight_limit=60,
        style="Mixed",
        objectives="60kg 7L/7R NightWing AR500 Disc specialist encased in AR500 wedges, titanium lid, and wraparound armor.",
        automata_style="Wide Sweep",
        placements=[
            CardPlacement("2", "NightWing AR500 Disc", 190.0, -10.0, 0),
            CardPlacement("3", "Repeat 2207 Hubmotor", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Tattu 450 4S", 180.0, 130.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 140.0, 110.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 240.0, 110.0, 0),
            CardPlacement("8", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("9", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 110.0, 70.0, 90),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 250.0, 70.0, 90),
            CardPlacement("12", "AR500 Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "AR500 Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "Titanium Top Plate", 180.0, 180.0, 90),
            CardPlacement("15", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("16", "TPU Plate", 90.0, 140.0, 0),
        ]
    ))

    # 55. Sovereign_60 (Mixed - Hammer Saw) [Triangle: wt 3]
    # 3 + 3(HammerSaw,SSSPP) + 3(22mm,3E) + 3(15kg,2E) + 6(G1000) + 5(T450) + 10(2xD2830) + 4(2xHG) + 6(2xT81) = 43 [15E <= 18E]
    # 17 left: 2xAR500Wedge(12) + TitaniumTopPlate(3) + AluminumPlate(2) = 60!
    blueprints.append(RobotBlueprint(
        name="Sovereign_60",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=60,
        style="Mixed",
        objectives="60kg 7L/7R Hammer Saw apex predator combining Spin-3 overhead lethality with dual AR500 wedges and a titanium top lid.",
        automata_style="Defensive Counter",
        placements=[
            CardPlacement("2", "Hammer Saw", 190.0, 20.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 170.0, 70.0, 0),
            CardPlacement("4", "15kg Analog Servo", 210.0, 70.0, 0),
            CardPlacement("5", "Galaxy 1000 3S", 190.0, 120.0, 0),
            CardPlacement("6", "Tattu 450 4S", 180.0, 180.0, 90),
            CardPlacement("7", "D2830 Weapon Motor", 150.0, 130.0, 0),
            CardPlacement("8", "D2830 Weapon Motor", 230.0, 130.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 110.0, 110.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 270.0, 110.0, 0),
            CardPlacement("11", "High Grip Tires", 120.0, 180.0, 0),
            CardPlacement("12", "High Grip Tires", 260.0, 180.0, 0),
            CardPlacement("13", "AR500 Wedge", 110.0, 40.0, 0),
            CardPlacement("14", "AR500 Wedge", 270.0, 40.0, 0),
            CardPlacement("15", "Titanium Top Plate", 115.0, 215.0, 90),
            CardPlacement("16", "Aluminum Plate", 180.0, 240.0, 90),
        ]
    ))

    # 56. Gargantuan_60 (Control - Crushing Claw) [Square: wt 2]
    # 2 + 2(CrushingClaw) + 5(25kgHV,5E) + 6(G1000) + 5(T450) + 10(2xD2830) + 4(2xHG) + 6(2xT81) + 2(MicroServo) + 1(SR) = 43 [16E <= 18E]
    # 17 left: 2xAR500Wedge(12) + TitaniumTopPlate(3) + AluminumPlate(2) = 60!
    blueprints.append(RobotBlueprint(
        name="Gargantuan_60",
        chassis_name="Viper Wedge Chassis",
        weight_limit=60,
        style="Control/Grappler",
        objectives="60kg 7L/7R apex hydraulic crusher protected by dual AR500 wedges, titanium lid, and independent servo self-righting.",
        automata_style="Flipper Pin",
        placements=[
            CardPlacement("2", "Crushing Claw", 190.0, -10.0, 0),
            CardPlacement("3", "25kg High Voltage Servo", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Tattu 450 4S", 180.0, 130.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 140.0, 110.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 240.0, 110.0, 0),
            CardPlacement("8", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("9", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 110.0, 70.0, 90),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 250.0, 70.0, 90),
            CardPlacement("12", "AR500 Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "AR500 Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 210.0, 90),
            CardPlacement("16", "Titanium Top Plate", 90.0, 140.0, 0),
            CardPlacement("17", "Aluminum Plate", 180.0, 240.0, 90),
        ]
    ))

    # 57. Siege_60 (Control - Four-Bar Lifter) [Square: wt 2]
    # 2 + 4(FourBar,4P) + 4(20kgServo,3E) + 6(G1000) + 4(G300) + 10(2xD2830) + 4(2xHG) + 6(2xT81) + 2(MicroServo) + 1(SR) = 43 [14E <= 16E]
    # 17 left: 2xAR500Wedge(12) + TitaniumTopPlate(3) + AluminumPlate(2) = 60!
    blueprints.append(RobotBlueprint(
        name="Siege_60",
        chassis_name="Viper Wedge Chassis",
        weight_limit=60,
        style="Control/Grappler",
        objectives="60kg 7L/7R heavy siege flipper combining dual AR500 wedges, titanium lid, Four-Bar Lifter, and servo self-righting.",
        automata_style="Flipper Pin",
        placements=[
            CardPlacement("2", "Four-Bar Lifter", 190.0, -10.0, 0),
            CardPlacement("3", "20kg Metal Gear Servo", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 140.0, 110.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 240.0, 110.0, 0),
            CardPlacement("8", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("9", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 110.0, 70.0, 90),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 250.0, 70.0, 90),
            CardPlacement("12", "AR500 Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "AR500 Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 210.0, 90),
            CardPlacement("16", "Titanium Top Plate", 90.0, 140.0, 0),
            CardPlacement("17", "Aluminum Plate", 180.0, 240.0, 90),
        ]
    ))

    # 58. Manticore_60 (Control - Lifter Claw) [Square: wt 2]
    # 2 + 2(LifterClaw,3P) + 4(20kgServo,3E) + 6(G1000) + 4(G300) + 10(2xD2830) + 4(2xHG) + 6(2xT81) + 2(MicroServo) + 1(SR) = 41 [14E <= 16E]
    # 19 left: 2xAR500Wedge(12) + TitaniumTopPlate(3) + UHMW(3) + TPU(1) = 60!
    blueprints.append(RobotBlueprint(
        name="Manticore_60",
        chassis_name="Viper Wedge Chassis",
        weight_limit=60,
        style="Control/Grappler",
        objectives="60kg 7L/7R Lifter Claw control fortress pairing dual AR500 wedges, titanium lid, wraparound armor, and redundant servo self-righting.",
        automata_style="Flipper Pin",
        placements=[
            CardPlacement("2", "Lifter Claw", 190.0, -10.0, 0),
            CardPlacement("3", "20kg Metal Gear Servo", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "D2830 Weapon Motor", 140.0, 110.0, 0),
            CardPlacement("7", "D2830 Weapon Motor", 240.0, 110.0, 0),
            CardPlacement("8", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("9", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 110.0, 70.0, 90),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 250.0, 70.0, 90),
            CardPlacement("12", "AR500 Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "AR500 Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "Micro Servo", 180.0, 170.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 210.0, 90),
            CardPlacement("16", "Titanium Top Plate", 90.0, 140.0, 0),
            CardPlacement("17", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("18", "TPU Plate", 270.0, 140.0, 0),
        ]
    ))

    return blueprints


if __name__ == '__main__':
    catalog = load_all_cards()
    bps = get_blueprints()
    print(f'Validating {len(bps)} blueprints...')
    all_ok = True
    weaps_by_class = {45: set(), 50: set(), 55: set(), 60: set()}
    for bp in bps:
        ok, errs, csv_t, state = build_and_validate_robot(bp, catalog)
        if not ok:
            all_ok = False
            print(f'FAIL: {bp.name} (Limit {bp.weight_limit})')
            for e in errs:
                print(f'   {e}')
        else:
            w = [c.name for c in state.components.values() if c.card_type == 'weapon' and c.is_active]
            weaps_by_class.setdefault(bp.weight_limit, set()).update(w)
            print(f'PASS: {bp.name:16} Style={bp.style:16} Wt={state.total_weight:>2}/{bp.weight_limit} Drive={state.left_drive_max}L/{state.right_drive_max}R Weap={w}')
    all_weapons = {k for k, v in catalog["by_name"].items() if v.get("type") == "weapon"}
    all_covered = True
    for wc in sorted(weaps_by_class.keys()):
        missing = sorted(all_weapons - weaps_by_class[wc])
        if missing:
            all_covered = False
        print(f'Weapon coverage Wt-{wc}: {len(weaps_by_class[wc])}/{len(all_weapons)} (missing: {missing})')
    if all_ok and all_covered:
        print(f'>>> ALL {len(bps)} BLUEPRINTS PASSED WITH 100% WEAPON COVERAGE IN ALL 4 WEIGHT CLASSES!')
