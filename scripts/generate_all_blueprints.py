"""
generate_all_blueprints.py

Constructs and verifies the 20 combat robot blueprints:
10 for Weight Limit 45, and 10 for Weight Limit 50.
"""

from __future__ import annotations
import sys
from pathlib import Path
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from typing import Dict, List
from scripts.robot_builder_util import CardPlacement, RobotBlueprint, build_and_validate_robot
from builder.server.data import load_all_cards

def get_blueprints() -> List[RobotBlueprint]:
    blueprints = []

    # ==========================================
    # WEIGHT LIMIT 45 (10 ROBOTS)
    # ==========================================

    # 1. Velocity_45 (Fast - Rammer) [Wide Chassis]
    blueprints.append(RobotBlueprint(
        name="Velocity_45",
        chassis_name="Nautiloid Drum Chassis",
        weight_limit=45,
        style="Fast",
        objectives="High-speed interceptor designed to outmaneuver opponents, exploit open flanks, and deliver rapid vertical strikes.",
        automata_style="Fast Flanker",
        placements=[
            CardPlacement("2", "Vertical Spinner", 180.0, 20.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 170.0, 80.0, 90),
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
            CardPlacement("14", "Titanium Horns", 50.0, 40.0, 0),
            CardPlacement("15", "Titanium Horns", 320.0, 40.0, 0),
            CardPlacement("16", "TPU Plate", 20.0, 130.0, 180),
            CardPlacement("17", "TPU Plate", 340.0, 130.0, 180),
        ]
    ))

    # 2. Razor_45 (Fast - Flanker) [Triangle Chassis]
    blueprints.append(RobotBlueprint(
        name="Razor_45",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=45,
        style="Fast",
        objectives="Swift agile flanker equipped with an invertible titanium blade to punish exposed wheels and side armor.",
        automata_style="Fast Flanker",
        placements=[
            CardPlacement("2", "Titanium Spinner Blade", 190.0, 10.0, 0),
            CardPlacement("3", "D2830 Weapon Motor", 190.0, 70.0, 0),
            CardPlacement("4", "Tattu 450 4S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "22mm Beetle Gearmotor", 100.0, 150.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 270.0, 150.0, 0),
            CardPlacement("8", "Banebots Compliant Wheels", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "Banebots Compliant Wheels", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "Titanium Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "Titanium Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "TPU Plate", 20.0, 160.0, 0),
            CardPlacement("15", "TPU Plate", 340.0, 160.0, 0),
            CardPlacement("16", "TPU Plate", 130.0, 240.0, 90),
            CardPlacement("17", "TPU Plate", 230.0, 240.0, 90),
        ]
    ))

    # 3. Oblivion_45 (All Offense - Spin Strike) [Triangle Chassis]
    blueprints.append(RobotBlueprint(
        name="Oblivion_45",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=45,
        style="All Offense",
        objectives="Maximum kinetic energy destruction. Spins up the heavy Bloodsport Bar and executes devastating charge attacks.",
        automata_style="Spin Strike",
        placements=[
            CardPlacement("2", "Bloodsport Bar", 190.0, 10.0, 0),
            CardPlacement("3", "D2830 Weapon Motor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "22mm Beetle Gearmotor", 100.0, 150.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 270.0, 150.0, 0),
            CardPlacement("8", "Banebots Compliant Wheels", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots Compliant Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "Banebots Compliant Wheels", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots Compliant Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "Titanium Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "Titanium Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "TPU Plate", 20.0, 160.0, 0),
            CardPlacement("15", "TPU Plate", 340.0, 160.0, 0),
            CardPlacement("16", "TPU Plate", 180.0, 240.0, 90),
        ]
    ))

    # 4. Maelstrom_45 (All Offense - Kinetic Dominator) [Square Chassis]
    blueprints.append(RobotBlueprint(
        name="Maelstrom_45",
        chassis_name="Viper Wedge Chassis",
        weight_limit=45,
        style="All Offense",
        objectives="Overwhelming forward horizontal spinner delivering continuous high-impact spin hits to tear apart opposing armor.",
        automata_style="Kinetic Dominator",
        placements=[
            CardPlacement("2", "Horizontal Spinner", 190.0, -10.0, 0),
            CardPlacement("3", "D2830 Weapon Motor", 180.0, 50.0, 90),
            CardPlacement("4", "Tattu 450 4S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "Banebots T81 Heavy Wheels", 140.0, 170.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 240.0, 170.0, 0),
            CardPlacement("10", "Titanium Wedge", 100.0, 20.0, 90),
            CardPlacement("11", "Titanium Wedge", 260.0, 20.0, 90),
            CardPlacement("12", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("13", "Aluminum Plate", 180.0, 180.0, 90),
        ]
    ))

    # 5. Bastion_45 (Heavy Defence - Iron Wall) [Square Chassis]
    blueprints.append(RobotBlueprint(
        name="Bastion_45",
        chassis_name="Viper Wedge Chassis",
        weight_limit=45,
        style="Heavy Defence",
        objectives="Impervious frontal bunker clad in dual AR500 wedges to absorb weapons, deflect kinetic energy, and pin opponents.",
        automata_style="Iron Wall",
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

    # 6. Aegis_45 (Heavy Defence - Defensive Counter) [Triangle Chassis]
    blueprints.append(RobotBlueprint(
        name="Aegis_45",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=45,
        style="Heavy Defence",
        objectives="Armored triangular wedge designed to blunt incoming assaults and retaliate with an overhead beater counter.",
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
            CardPlacement("13", "TPU Plate", 20.0, 160.0, 0),
            CardPlacement("14", "TPU Plate", 340.0, 160.0, 0),
        ]
    ))

    # 7. Vanguard_45 (Mixed - Adaptive Balanced) [Square Chassis]
    blueprints.append(RobotBlueprint(
        name="Vanguard_45",
        chassis_name="Viper Wedge Chassis",
        weight_limit=45,
        style="Mixed",
        objectives="Balanced all-around combatant capable of aggressive spin combat, wedge defense, and consistent mobility.",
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
            CardPlacement("16", "TPU Plate", 270.0, 140.0, 0),
        ]
    ))

    # 8. Eclipse_45 (Mixed - Wide Sweep) [Wide Chassis]
    blueprints.append(RobotBlueprint(
        name="Eclipse_45",
        chassis_name="Nautiloid Drum Chassis",
        weight_limit=45,
        style="Mixed",
        objectives="Wide-profile invertible drum spinner sweeping opponents into its high-speed drum with titanium guide horns.",
        automata_style="Adaptive Balanced",
        placements=[
            CardPlacement("2", "Scarab Drum", 180.0, 20.0, 0),
            CardPlacement("3", "Repeat 2207 Hubmotor", 170.0, 80.0, 90),
            CardPlacement("4", "Tattu 450 4S", 170.0, 120.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 170.0, 160.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 110.0, 140.0, 90),
            CardPlacement("7", "22mm Beetle Gearmotor", 230.0, 140.0, 90),
            CardPlacement("8", "Banebots Compliant Wheels", 100.0, 80.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 100.0, 170.0, 0),
            CardPlacement("10", "Banebots Compliant Wheels", 260.0, 80.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 260.0, 170.0, 0),
            CardPlacement("12", "Titanium Horns", 50.0, 40.0, 0),
            CardPlacement("13", "Titanium Horns", 320.0, 40.0, 0),
            CardPlacement("14", "Titanium Top Plate", 170.0, 200.0, 90),
            CardPlacement("15", "TPU Plate", 20.0, 130.0, 180),
            CardPlacement("16", "TPU Plate", 340.0, 130.0, 180),
        ]
    ))

    # 9. Pincer_45 (Control - Grapple & Grind) [Square Chassis]
    blueprints.append(RobotBlueprint(
        name="Pincer_45",
        chassis_name="Viper Wedge Chassis",
        weight_limit=45,
        style="Control/Grappler",
        objectives="Grapples opposing robots with a crushing claw, seizing control of movement, and dragging them into hazards.",
        automata_style="Grapple & Grind",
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
            CardPlacement("12", "Titanium Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "Titanium Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("15", "Aluminum Plate", 180.0, 180.0, 90),
        ]
    ))

    # 10. Trebuchet_45 (Control - Flipper Pin) [Square Chassis]
    blueprints.append(RobotBlueprint(
        name="Trebuchet_45",
        chassis_name="Viper Wedge Chassis",
        weight_limit=45,
        style="Control/Grappler",
        objectives="High-power wedge flipper that wedges under rivals, flips them over, and pins them against perimeter barriers.",
        automata_style="Flipper Pin",
        placements=[
            CardPlacement("2", "Four-Bar Lifter", 190.0, -10.0, 0),
            CardPlacement("3", "25kg High Voltage Servo", 180.0, 50.0, 90),
            CardPlacement("4", "Tattu 450 4S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "Snap Wheels", 110.0, 70.0, 90),
            CardPlacement("9", "Snap Wheels", 250.0, 70.0, 90),
            CardPlacement("10", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("11", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("12", "Titanium Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "Titanium Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("15", "TPU Plate", 180.0, 180.0, 90),
        ]
    ))

    # ==========================================
    # WEIGHT LIMIT 50 (10 ROBOTS)
    # ==========================================

    # 11. Thunderbolt_50 (Fast - Rammer) [Wide Chassis]
    blueprints.append(RobotBlueprint(
        name="Thunderbolt_50",
        chassis_name="Nautiloid Drum Chassis",
        weight_limit=50,
        style="Fast",
        objectives="Supersonic wide interceptor carrying 7 drive points per side to dictate arena positioning and out-turn adversaries.",
        automata_style="Fast Flanker",
        placements=[
            CardPlacement("2", "Vertical Spinner", 180.0, 20.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 170.0, 80.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 170.0, 120.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 170.0, 160.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 110.0, 140.0, 90),
            CardPlacement("7", "22mm Beetle Gearmotor", 230.0, 140.0, 90),
            CardPlacement("8", "High Grip Tires", 100.0, 80.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 100.0, 170.0, 0),
            CardPlacement("10", "High Grip Tires", 260.0, 80.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 260.0, 170.0, 0),
            CardPlacement("12", "Titanium Wedge", 100.0, 30.0, 0),
            CardPlacement("13", "Titanium Wedge", 260.0, 30.0, 0),
            CardPlacement("14", "Titanium Horns", 50.0, 40.0, 0),
            CardPlacement("15", "Titanium Horns", 320.0, 40.0, 0),
            CardPlacement("16", "Titanium Top Plate", 170.0, 200.0, 90),
            CardPlacement("17", "TPU Plate", 20.0, 130.0, 180),
        ]
    ))

    # 12. Tempest_50 (Fast - Flanker) [Triangle Chassis]
    blueprints.append(RobotBlueprint(
        name="Tempest_50",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=50,
        style="Fast",
        objectives="High-speed triangular blitz fighter armed with spinning titanium blades and heavy traction tires for relentless flanking.",
        automata_style="Fast Flanker",
        placements=[
            CardPlacement("2", "Titanium Spinner Blade", 190.0, 10.0, 0),
            CardPlacement("3", "D2830 Weapon Motor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "22mm Beetle Gearmotor", 100.0, 150.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 270.0, 150.0, 0),
            CardPlacement("8", "High Grip Tires", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("10", "High Grip Tires", 310.0, 120.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("12", "Titanium Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "Titanium Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "Titanium Top Plate", 180.0, 210.0, 90),
            CardPlacement("15", "TPU Plate", 20.0, 160.0, 0),
            CardPlacement("16", "TPU Plate", 340.0, 160.0, 0),
            CardPlacement("17", "TPU Plate", 180.0, 250.0, 90),
        ]
    ))

    # 13. Devastator_50 (All Offense - Spin Strike) [Triangle Chassis]
    blueprints.append(RobotBlueprint(
        name="Devastator_50",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=50,
        style="All Offense",
        objectives="Monolithic heavy spinner utilizing the Chonk Key Blade (X^2 scaling) backed by high-capacity LiPo packs for catastrophic hits.",
        automata_style="Spin Strike",
        placements=[
            CardPlacement("2", "Chonk Key Blade", 190.0, 10.0, 0),
            CardPlacement("3", "D2830 Weapon Motor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Tattu 450 4S", 220.0, 130.0, 270),
            CardPlacement("6", "Repeat 2207 Hubmotor", 100.0, 160.0, 0),
            CardPlacement("7", "Repeat 2207 Hubmotor", 270.0, 170.0, 0),
            CardPlacement("8", "Banebots Compliant Wheels", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 220.0, 0),
            CardPlacement("10", "Banebots Compliant Wheels", 310.0, 130.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 220.0, 0),
            CardPlacement("12", "Titanium Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "Titanium Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 250.0, 90),
            CardPlacement("15", "TPU Plate", 20.0, 160.0, 0),
            CardPlacement("16", "TPU Plate", 340.0, 160.0, 0),
        ]
    ))

    # 14. Cataclysm_50 (All Offense - Kinetic Dominator) [Triangle Chassis]
    blueprints.append(RobotBlueprint(
        name="Cataclysm_50",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=50,
        style="All Offense",
        objectives="Long-reach Bloodsport Bar spinning weapon with reinforced steel wedges to shrug off head-on impacts.",
        automata_style="Kinetic Dominator",
        placements=[
            CardPlacement("2", "Bloodsport Bar", 190.0, 10.0, 0),
            CardPlacement("3", "D2830 Weapon Motor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Tattu 450 4S", 220.0, 130.0, 270),
            CardPlacement("6", "22mm Beetle Gearmotor", 100.0, 150.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 270.0, 150.0, 0),
            CardPlacement("8", "Banebots Compliant Wheels", 60.0, 120.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 70.0, 220.0, 0),
            CardPlacement("10", "Banebots Compliant Wheels", 310.0, 130.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 310.0, 220.0, 0),
            CardPlacement("12", "Steel Wedge", 110.0, 40.0, 0),
            CardPlacement("13", "Steel Wedge", 270.0, 40.0, 0),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 250.0, 90),
        ]
    ))

    # 15. Colossus_50 (Heavy Defence - Iron Wall) [Square Chassis]
    blueprints.append(RobotBlueprint(
        name="Colossus_50",
        chassis_name="Viper Wedge Chassis",
        weight_limit=50,
        style="Heavy Defence",
        objectives="Impenetrable heavyweight fortress lined with dual AR500 wedges and rear steel reinforcements to absorb any weapon hit.",
        automata_style="Iron Wall",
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
            CardPlacement("14", "Aluminum Plate", 90.0, 140.0, 0),
        ]
    ))

    # 16. Juggernaut_50 (Heavy Defence - Defensive Counter) [Triangle Chassis]
    blueprints.append(RobotBlueprint(
        name="Juggernaut_50",
        chassis_name="SSP 2.0 Billet Chassis",
        weight_limit=50,
        style="Heavy Defence",
        objectives="Armored juggernaut combining AR500 frontal armor, titanium lid, self-righting capability, and a punishing beater bar.",
        automata_style="Defensive Counter",
        placements=[
            CardPlacement("2", "Beater Bar", 190.0, 10.0, 0),
            CardPlacement("3", "22mm Beetle Gearmotor", 190.0, 70.0, 0),
            CardPlacement("4", "Galaxy 1000 3S", 140.0, 130.0, 270),
            CardPlacement("5", "Galaxy 300 3S", 220.0, 130.0, 270),
            CardPlacement("6", "22mm Beetle Gearmotor", 100.0, 150.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 270.0, 150.0, 0),
            CardPlacement("8", "Banebots T81 Heavy Wheels", 70.0, 210.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 310.0, 210.0, 0),
            CardPlacement("10", "AR500 Wedge", 110.0, 40.0, 0),
            CardPlacement("11", "AR500 Wedge", 270.0, 40.0, 0),
            CardPlacement("12", "Titanium Top Plate", 180.0, 210.0, 90),
            CardPlacement("13", "UHMW Wraparound Armor", 180.0, 250.0, 90),
            CardPlacement("14", "Self righting arm", 180.0, 170.0, 90),
        ]
    ))

    # 17. Centurion_50 (Mixed - Adaptive Balanced) [Square Chassis]
    blueprints.append(RobotBlueprint(
        name="Centurion_50",
        chassis_name="Viper Wedge Chassis",
        weight_limit=50,
        style="Mixed",
        objectives="Veteran hybrid war machine blending high horizontal kinetic impact with titanium deflection wedges and solid 4-wheel drive.",
        automata_style="Adaptive Balanced",
        placements=[
            CardPlacement("2", "Horizontal Spinner", 190.0, -10.0, 0),
            CardPlacement("3", "D2830 Weapon Motor", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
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
            CardPlacement("15", "Titanium Top Plate", 180.0, 180.0, 90),
            CardPlacement("16", "TPU Plate", 90.0, 140.0, 0),
        ]
    ))

    # 18. Chimera_50 (Mixed - Wide Sweep) [Wide Chassis]
    blueprints.append(RobotBlueprint(
        name="Chimera_50",
        chassis_name="Nautiloid Drum Chassis",
        weight_limit=50,
        style="Mixed",
        objectives="Wide-format combatant with the NightWing AR500 disc bypassing perimeter armor and shredding unarmored drive systems.",
        automata_style="Adaptive Balanced",
        placements=[
            CardPlacement("2", "NightWing AR500 Disc", 180.0, 20.0, 0),
            CardPlacement("3", "Repeat 2207 Hubmotor", 170.0, 80.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 170.0, 120.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 170.0, 160.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 110.0, 140.0, 90),
            CardPlacement("7", "22mm Beetle Gearmotor", 230.0, 140.0, 90),
            CardPlacement("8", "High Grip Tires", 100.0, 80.0, 0),
            CardPlacement("9", "Banebots T81 Heavy Wheels", 100.0, 170.0, 0),
            CardPlacement("10", "High Grip Tires", 260.0, 80.0, 0),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 260.0, 170.0, 0),
            CardPlacement("12", "Titanium Horns", 50.0, 40.0, 0),
            CardPlacement("13", "Titanium Horns", 320.0, 40.0, 0),
            CardPlacement("14", "UHMW Wraparound Armor", 170.0, 200.0, 90),
            CardPlacement("15", "Titanium Top Plate", 20.0, 130.0, 180),
            CardPlacement("16", "TPU Plate", 340.0, 130.0, 180),
            CardPlacement("17", "TPU Plate", 180.0, 30.0, 90),
        ]
    ))

    # 19. Kraken_50 (Control - Grapple & Grind) [Square Chassis]
    blueprints.append(RobotBlueprint(
        name="Kraken_50",
        chassis_name="Viper Wedge Chassis",
        weight_limit=50,
        style="Control/Grappler",
        objectives="Dominant hydraulic crusher clamping opponents in an inescapable grip, neutralizing enemy drive, and ramming walls.",
        automata_style="Grapple & Grind",
        placements=[
            CardPlacement("2", "Crushing Claw", 190.0, -10.0, 0),
            CardPlacement("3", "25kg High Voltage Servo", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("9", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 110.0, 70.0, 90),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 250.0, 70.0, 90),
            CardPlacement("12", "Titanium Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "Titanium Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("15", "Titanium Top Plate", 180.0, 180.0, 90),
            CardPlacement("16", "TPU Plate", 90.0, 140.0, 0),
        ]
    ))

    # 20. Catapult_50 (Control - Flipper Pin) [Square Chassis]
    blueprints.append(RobotBlueprint(
        name="Catapult_50",
        chassis_name="Viper Wedge Chassis",
        weight_limit=50,
        style="Control/Grappler",
        objectives="Relentless heavyweight flipper sporting steel deflection wedges, high-torque lifter arm, and self-righting backup.",
        automata_style="Flipper Pin",
        placements=[
            CardPlacement("2", "Four-Bar Lifter", 190.0, -10.0, 0),
            CardPlacement("3", "25kg High Voltage Servo", 180.0, 50.0, 90),
            CardPlacement("4", "Galaxy 1000 3S", 180.0, 90.0, 90),
            CardPlacement("5", "Galaxy 300 3S", 180.0, 130.0, 90),
            CardPlacement("6", "22mm Beetle Gearmotor", 140.0, 110.0, 0),
            CardPlacement("7", "22mm Beetle Gearmotor", 240.0, 110.0, 0),
            CardPlacement("8", "High Grip Tires", 140.0, 170.0, 0),
            CardPlacement("9", "High Grip Tires", 240.0, 170.0, 0),
            CardPlacement("10", "Banebots T81 Heavy Wheels", 110.0, 70.0, 90),
            CardPlacement("11", "Banebots T81 Heavy Wheels", 250.0, 70.0, 90),
            CardPlacement("12", "Steel Wedge", 100.0, 20.0, 90),
            CardPlacement("13", "Steel Wedge", 260.0, 20.0, 90),
            CardPlacement("14", "UHMW Wraparound Armor", 180.0, 240.0, 90),
            CardPlacement("15", "Self righting arm", 180.0, 180.0, 90),
        ]
    ))

    return blueprints

if __name__ == '__main__':
    catalog = load_all_cards()
    bps = get_blueprints()
    print(f'Validating {len(bps)} blueprints...')
    all_ok = True
    for bp in bps:
        ok, errs, csv_t, state = build_and_validate_robot(bp, catalog)
        if not ok:
            all_ok = False
            print(f'FAIL: {bp.name} (Limit {bp.weight_limit})')
            for e in errs:
                print(f'   {e}')
        else:
            w = [c.name for c in state.components.values() if c.card_type == 'weapon' and c.is_active]
            print(f'PASS: {bp.name:16} Style={bp.style:16} Wt={state.total_weight:>2}/{bp.weight_limit} Drive={state.left_drive_max}L/{state.right_drive_max}R Weap={w}')
    if all_ok:
        print('>>> ALL 20 BLUEPRINTS PASSED!')
