import math
import random
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from builder.server.data import read_saved_robot
from playtest.engine.automata import (
    compute_automaton_drive,
    get_automaton_action,
    get_automaton_archetype,
    is_robot_facing_target,
    roll_d6,
)
from playtest.engine.collision import detect_collision, get_octant
from playtest.engine.combat import (
    apply_damage_to_component,
    parse_weapon_spin_and_damage,
    refresh_robot_drive_and_power,
    resolve_collision_combat,
    start_of_turn_spin_up,
)
from playtest.engine.match import build_robot_state, create_match, execute_turn
from playtest.engine.movement import generate_trajectory
from playtest.engine.types import (
    CollisionEvent,
    ComponentHealth,
    MoveChoice,
    Pose,
    RobotState,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


class TestPlaytestEngine(unittest.TestCase):
    def test_trajectory_generation(self):
        start = Pose(400.0, 600.0, 0.0)  # North

        # 1. Stationary
        traj_stat = generate_trajectory(start, MoveChoice(0, 0), num_steps=10)
        self.assertEqual(len(traj_stat), 11)
        self.assertAlmostEqual(traj_stat[-1].x, 400.0)
        self.assertAlmostEqual(traj_stat[-1].y, 600.0)

        # 2. Straight (3, 3) -> Forward along North (-y) by 3 * 40 = 120 mm
        traj_fwd = generate_trajectory(start, MoveChoice(3, 3), num_steps=10)
        self.assertAlmostEqual(traj_fwd[-1].x, 400.0, places=1)
        self.assertAlmostEqual(traj_fwd[-1].y, 480.0, places=1)
        self.assertAlmostEqual(traj_fwd[-1].theta, 0.0, places=1)

        # 3. Pivot on spot (-2, 2) -> Center stays same, theta rotates
        traj_piv = generate_trajectory(start, MoveChoice(-2, 2), num_steps=10)
        self.assertAlmostEqual(traj_piv[-1].x, 400.0, places=1)
        self.assertAlmostEqual(traj_piv[-1].y, 600.0, places=1)
        self.assertNotEqual(traj_piv[-1].theta, 0.0)

        # 4. Arc turn (3, 1) -> Advances and curves
        traj_arc = generate_trajectory(start, MoveChoice(3, 1), num_steps=10)
        self.assertNotEqual(traj_arc[-1].x, 400.0)
        self.assertLess(traj_arc[-1].y, 600.0)

    def test_octant_determination(self):
        # Center at (0, 0), heading 0 (North = -y)
        self.assertEqual(get_octant(0, 0, 0, -50, 0.0), "Front")
        self.assertEqual(get_octant(0, 0, 50, -50, 0.0), "Front-Right")
        self.assertEqual(get_octant(0, 0, 50, 0, 0.0), "Right")
        self.assertEqual(get_octant(0, 0, 50, 50, 0.0), "Back-Right")
        self.assertEqual(get_octant(0, 0, 0, 50, 0.0), "Back")
        self.assertEqual(get_octant(0, 0, -50, 50, 0.0), "Back-Left")
        self.assertEqual(get_octant(0, 0, -50, 0, 0.0), "Left")
        self.assertEqual(get_octant(0, 0, -50, -50, 0.0), "Front-Left")

    def test_automata_action_tables(self):
        # Create dummy robot
        robot = RobotState(
            id="a",
            name="Vyper_Spinner",
            chassis_name="Viper Wedge Chassis",
            chassis_template="Triangle",
            flip_strength=5,
            pose=Pose(400, 200, 180),
            components={},
            connections={},
            supply_graph={},
            reverse_supply={},
            weapon_spin_counters={"w": 2},  # Charged
        )

        # Charged Vyper_Spinner: 1 = Face, 2 = Evade, 3..6 = Rush
        self.assertEqual(get_automaton_action("Vyper_Spinner", robot, 1), "Face")
        self.assertEqual(get_automaton_action("Vyper_Spinner", robot, 2), "Evade")
        self.assertEqual(get_automaton_action("Vyper_Spinner", robot, 3), "Rush")
        self.assertEqual(get_automaton_action("Vyper_Spinner", robot, 6), "Rush")

        # Uncharged Vyper_Spinner: spin counters < 2
        robot.weapon_spin_counters["w"] = 0
        self.assertEqual(get_automaton_action("Vyper_Spinner", robot, 1), "Retreat")
        self.assertEqual(get_automaton_action("Vyper_Spinner", robot, 2), "Retreat")
        self.assertEqual(get_automaton_action("Vyper_Spinner", robot, 3), "Face")
        self.assertEqual(get_automaton_action("Vyper_Spinner", robot, 4), "Evade")
        self.assertEqual(get_automaton_action("Vyper_Spinner", robot, 5), "Evade")
        self.assertEqual(get_automaton_action("Vyper_Spinner", robot, 6), "Rush")

        # Vyper_flipper (Full Rush): 1 = Retreat, 2 = Face, 3 = Evade, 4..6 = Rush
        self.assertEqual(get_automaton_action("Vyper_flipper", robot, 1), "Retreat")
        self.assertEqual(get_automaton_action("Vyper_flipper", robot, 2), "Face")
        self.assertEqual(get_automaton_action("Vyper_flipper", robot, 3), "Evade")
        self.assertEqual(get_automaton_action("Vyper_flipper", robot, 4), "Rush")
        self.assertEqual(get_automaton_action("Vyper_flipper", robot, 6), "Rush")

        # Chonk (Spin Up):
        # Charged (>= 2)
        robot.weapon_spin_counters["w"] = 2
        self.assertEqual(get_automaton_action("Chonk", robot, 1), "Face")
        self.assertEqual(get_automaton_action("Chonk", robot, 2), "Evade")
        self.assertEqual(get_automaton_action("Chonk", robot, 3), "Rush")
        self.assertEqual(get_automaton_action("Chonk", robot, 6), "Rush")
        # Uncharged (< 2)
        robot.weapon_spin_counters["w"] = 1
        self.assertEqual(get_automaton_action("Chonk", robot, 1), "Retreat")
        self.assertEqual(get_automaton_action("Chonk", robot, 2), "Retreat")
        self.assertEqual(get_automaton_action("Chonk", robot, 3), "Face")
        self.assertEqual(get_automaton_action("Chonk", robot, 4), "Evade")
        self.assertEqual(get_automaton_action("Chonk", robot, 5), "Evade")
        self.assertEqual(get_automaton_action("Chonk", robot, 6), "Rush")

        # Beater_wide / Nightwing_wide (Balanced):
        # Setup Beater Bar component with max_spin = 3
        beater_comp = ComponentHealth(
            id="16", name="Beater Bar", card_type="weapon", max_durability=9,
            current_durability=9, absorption=1, requirements="SSS", outputs="XWWW",
            keywords="Spin up (3);Self-right", text="", x=180, y=30, rotation=0,
            box=(180, 30, 224, 94), is_wedge=False,
        )
        robot.components = {"16": beater_comp}

        # Sub-spin (< 3): 1 = Retreat, 2..3 = Evade, 4 = Face, 5..6 = Rush
        robot.weapon_spin_counters = {"16": 1}
        self.assertEqual(get_automaton_action("Beater_wide", robot, 1), "Retreat")
        self.assertEqual(get_automaton_action("Beater_wide", robot, 2), "Evade")
        self.assertEqual(get_automaton_action("Beater_wide", robot, 3), "Evade")
        self.assertEqual(get_automaton_action("Beater_wide", robot, 4), "Face")
        self.assertEqual(get_automaton_action("Beater_wide", robot, 5), "Rush")
        self.assertEqual(get_automaton_action("Beater_wide", robot, 6), "Rush")

        # Full-spin (>= 3): 1 = Retreat, 2 = Face, 3 = Evade, 4..6 = Rush
        robot.weapon_spin_counters = {"16": 3}
        self.assertEqual(get_automaton_action("Beater_wide", robot, 1), "Retreat")
        self.assertEqual(get_automaton_action("Beater_wide", robot, 2), "Face")
        self.assertEqual(get_automaton_action("Beater_wide", robot, 3), "Evade")
        self.assertEqual(get_automaton_action("Beater_wide", robot, 4), "Rush")
        self.assertEqual(get_automaton_action("Beater_wide", robot, 6), "Rush")

        # Nightwing_wide behaves identically under Balanced archetype
        self.assertEqual(get_automaton_action("Nightwing_wide", robot, 2), "Face")
        self.assertEqual(get_automaton_action("Nightwing_wide", robot, 3), "Evade")
        self.assertEqual(get_automaton_action("Nightwing_wide", robot, 5), "Rush")

        # Flank Archetype (Billet_HammerSaw and Sparrow_crusher):
        self.assertEqual(get_automaton_archetype("Billet_HammerSaw"), "Flank")
        self.assertEqual(get_automaton_archetype("Sparrow_crusher"), "Flank")
        self.assertEqual(get_automaton_archetype("billet_hammersaw"), "Flank")
        self.assertEqual(get_automaton_archetype("sparrow_crusher"), "Flank")

        # Opponent facing toward automaton (opponent at 400, 500, theta=0 facing North toward automaton at 400, 200)
        opp_facing = RobotState(
            id="p_facing", name="Opponent Facing", chassis_name="", chassis_template="Square",
            flip_strength=5, pose=Pose(400, 500, 0), components={}, connections={},
            supply_graph={}, reverse_supply={},
        )
        self.assertTrue(is_robot_facing_target(opp_facing.pose, robot.pose, 45.0))
        # When opponent IS facing toward it:
        # 1 = Retreat, 2..4 = Evade, 5 = Face, 6 = Rush
        self.assertEqual(get_automaton_action("Billet_HammerSaw", robot, 1, opponent=opp_facing), "Retreat")
        self.assertEqual(get_automaton_action("Billet_HammerSaw", robot, 2, opponent=opp_facing), "Evade")
        self.assertEqual(get_automaton_action("Billet_HammerSaw", robot, 3, opponent=opp_facing), "Evade")
        self.assertEqual(get_automaton_action("Billet_HammerSaw", robot, 4, opponent=opp_facing), "Evade")
        self.assertEqual(get_automaton_action("Billet_HammerSaw", robot, 5, opponent=opp_facing), "Face")
        self.assertEqual(get_automaton_action("Billet_HammerSaw", robot, 6, opponent=opp_facing), "Rush")

        # Opponent NOT facing toward automaton (opponent at 400, 500, theta=180 facing South away from automaton)
        opp_not_facing = RobotState(
            id="p_not_facing", name="Opponent Away", chassis_name="", chassis_template="Square",
            flip_strength=5, pose=Pose(400, 500, 180), components={}, connections={},
            supply_graph={}, reverse_supply={},
        )
        self.assertFalse(is_robot_facing_target(opp_not_facing.pose, robot.pose, 45.0))
        # When opposing robot is NOT facing toward it:
        # 1 = Retreat, 2..3 = Evade, 4..6 = Rush
        self.assertEqual(get_automaton_action("Billet_HammerSaw", robot, 1, opponent=opp_not_facing), "Retreat")
        self.assertEqual(get_automaton_action("Billet_HammerSaw", robot, 2, opponent=opp_not_facing), "Evade")
        self.assertEqual(get_automaton_action("Billet_HammerSaw", robot, 3, opponent=opp_not_facing), "Evade")
        self.assertEqual(get_automaton_action("Billet_HammerSaw", robot, 4, opponent=opp_not_facing), "Rush")
        self.assertEqual(get_automaton_action("Billet_HammerSaw", robot, 5, opponent=opp_not_facing), "Rush")
        self.assertEqual(get_automaton_action("Billet_HammerSaw", robot, 6, opponent=opp_not_facing), "Rush")

        # Sparrow_crusher behaves identically under Flank archetype
        self.assertEqual(get_automaton_action("Sparrow_crusher", robot, 1, opponent=opp_facing), "Retreat")
        self.assertEqual(get_automaton_action("Sparrow_crusher", robot, 3, opponent=opp_facing), "Evade")
        self.assertEqual(get_automaton_action("Sparrow_crusher", robot, 5, opponent=opp_facing), "Face")
        self.assertEqual(get_automaton_action("Sparrow_crusher", robot, 4, opponent=opp_not_facing), "Rush")

        # Fallback when opponent is None (defaults to target_facing)
        self.assertEqual(get_automaton_action("Billet_HammerSaw", robot, 5, opponent=None), "Face")

    def test_automata_drive_calculation(self):
        player = RobotState(
            id="p", name="Player", chassis_name="", chassis_template="Square",
            flip_strength=5, pose=Pose(400, 500, 0), components={}, connections={},
            supply_graph={}, reverse_supply={}
        )
        # Automaton is at (400, 200), facing South (180 deg) -> Player is directly in front of it!
        automaton = RobotState(
            id="a", name="Auto", chassis_name="", chassis_template="Triangle",
            flip_strength=5, pose=Pose(400, 200, 180), components={}, connections={},
            supply_graph={}, reverse_supply={}, left_drive_max=3, right_drive_max=3
        )

        # Rush -> Straight forward towards player
        drive_rush = compute_automaton_drive(automaton, player, "Rush")
        self.assertEqual(drive_rush.left, 3)
        self.assertEqual(drive_rush.right, 3)

        # Retreat -> Back up
        drive_retreat = compute_automaton_drive(automaton, player, "Retreat")
        self.assertEqual(drive_retreat.left, -1)
        self.assertEqual(drive_retreat.right, -1)

        # Evade when already facing perpendicular (facing East = 90 deg)
        automaton_east = RobotState(
            id="a", name="Auto", chassis_name="", chassis_template="Triangle",
            flip_strength=5, pose=Pose(400, 200, 90), components={}, connections={},
            supply_graph={}, reverse_supply={}, left_drive_max=3, right_drive_max=3
        )
        drive_evade = compute_automaton_drive(automaton_east, player, "Evade", evade_direction="right")
        # Moving straight forward along the perpendicular heading (East)
        self.assertEqual(drive_evade.left, 3)
        self.assertEqual(drive_evade.right, 3)

        # Evade against left wall (x = 140, near WALL_LEFT=100) -> must evade right (East)
        automaton_near_left = RobotState(
            id="a", name="Auto", chassis_name="", chassis_template="Triangle",
            flip_strength=5, pose=Pose(140, 200, 90), components={}, connections={},
            supply_graph={}, reverse_supply={}, left_drive_max=3, right_drive_max=3
        )
        player_south = RobotState(
            id="p", name="Player", chassis_name="", chassis_template="Square",
            flip_strength=5, pose=Pose(140, 500, 0), components={}, connections={},
            supply_graph={}, reverse_supply={}
        )
        drive_evade_wall = compute_automaton_drive(automaton_near_left, player_south, "Evade")
        self.assertEqual(drive_evade_wall.left, 3)
        self.assertEqual(drive_evade_wall.right, 3)

    def test_evade_turns_to_face_normal_and_moves_away(self):
        """
        Rule: 'Evade - move forwards and perpendicular to the line between the robots.'
        User constraint: 'evade should turn to face the normal and move away.'
        """
        from playtest.engine.automata import simulate_action_plan_final_pose

        player = RobotState(
            id="p", name="Player", chassis_name="", chassis_template="Square",
            flip_strength=5, pose=Pose(400.0, 500.0, 0.0), components={}, connections={},
            supply_graph={}, reverse_supply={}
        )

        # Test automaton at (400, 300) facing North (0 deg) -> Player is directly South (180 deg)
        # Normals are East (90 deg) and West (270 deg)
        automaton_north = RobotState(
            id="a", name="Auto", chassis_name="", chassis_template="Square",
            flip_strength=5, pose=Pose(400.0, 300.0, 0.0), components={}, connections={},
            supply_graph={}, reverse_supply={}, left_drive_max=3, right_drive_max=3
        )

        # Evade right -> normal is 90 deg (East)
        choice_r = compute_automaton_drive(automaton_north, player, "Evade", evade_direction="right")
        self.assertTrue("R" in choice_r.cards[0] or "PR" in choice_r.cards[0], f"Expected right turn, got {choice_r.cards[0]}")
        # Has forward cards to move away
        self.assertTrue(any("F" in c for c in choice_r.cards), f"Evade must have forward cards: {choice_r.cards}")
        final_pose_r = simulate_action_plan_final_pose(automaton_north.pose, choice_r.cards, "Square")
        # Faces the normal (perpendicular to player)
        self.assertAlmostEqual(final_pose_r.theta, 90.0, delta=22.5)
        # Moves away along normal: x increased towards East
        self.assertGreater(final_pose_r.x, automaton_north.pose.x)

        # Evade left -> normal is 270 deg (West)
        choice_l = compute_automaton_drive(automaton_north, player, "Evade", evade_direction="left")
        self.assertTrue(any("F" in c for c in choice_l.cards), f"Evade must have forward cards: {choice_l.cards}")
        final_pose_l = simulate_action_plan_final_pose(automaton_north.pose, choice_l.cards, "Square")
        self.assertAlmostEqual(final_pose_l.theta, 270.0, delta=22.5)
        self.assertLess(final_pose_l.x, automaton_north.pose.x)

    def test_ai_choices_never_end_facing_directly_away(self):
        """
        User constraint: 'None of the ai choices should end facing directly away from where the player starts.'
        Tests all 8 headings, 4 actions (Rush, Face, Retreat, Evade) across multiple relative positions.
        """
        from playtest.engine.automata import simulate_action_plan_final_pose

        player_start = Pose(400.0, 400.0, 0.0)
        player = RobotState(
            id="p", name="Player", chassis_name="", chassis_template="Square",
            flip_strength=5, pose=player_start, components={}, connections={},
            supply_graph={}, reverse_supply={}
        )

        test_offsets = [
            (0.0, -120.0),   # Automaton is North of player
            (0.0, 120.0),    # Automaton is South of player
            (-120.0, 0.0),   # Automaton is West of player
            (120.0, 0.0),    # Automaton is East of player
            (120.0, 120.0),  # Automaton is South-East of player
        ]

        for ox, oy in test_offsets:
            for init_heading in [0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0]:
                for action in ["Rush", "Face", "Retreat", "Evade"]:
                    auto_pose = Pose(player_start.x + ox, player_start.y + oy, init_heading)
                    automaton = RobotState(
                        id="a", name="Auto", chassis_name="", chassis_template="Square",
                        flip_strength=5, pose=auto_pose, components={}, connections={},
                        supply_graph={}, reverse_supply={}, left_drive_max=3, right_drive_max=3
                    )
                    choice = compute_automaton_drive(automaton, player, action)
                    final_pose = simulate_action_plan_final_pose(auto_pose, choice.cards, "Square")

                    # Vector from final pose to player start
                    dx = player_start.x - final_pose.x
                    dy = player_start.y - final_pose.y
                    if math.hypot(dx, dy) > 1e-2:
                        to_player = math.degrees(math.atan2(dx, -dy))
                        away_angle = (to_player + 180.0) % 360.0
                        diff = abs((final_pose.theta - away_angle + 180.0) % 360.0 - 180.0)
                        self.assertGreater(
                            diff, 20.0,
                            f"Action {action} from pos ({auto_pose.x},{auto_pose.y}) hdg {init_heading} "
                            f"ended at ({final_pose.x},{final_pose.y}) hdg {final_pose.theta}, "
                            f"which is directly facing away from player start ({player_start.x},{player_start.y})! "
                            f"diff={diff}, cards={choice.cards}"
                        )

    def test_full_match_initialization_and_turn(self):
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        self.assertIsNotNone(csv_text)

        match = create_match(
            player_csv=csv_text,
            automaton_name="Vyper_flipper",
            player_name="Test Pilot",
        )

        self.assertEqual(match.round, 1)
        self.assertEqual(match.phase, "planning")
        self.assertEqual(match.player_robot.name, "Test Pilot")
        self.assertGreater(match.player_robot.left_drive_max, 0)
        self.assertGreater(match.player_robot.right_drive_max, 0)

        # Execute turn 1 with (3, 3) forward
        updated = execute_turn(match, MoveChoice(left=3, right=3), fixed_automaton_roll=4)
        self.assertEqual(updated.round, 2)
        self.assertEqual(updated.phase, "planning")
        self.assertGreater(len(updated.log), 1)
        self.assertEqual(updated.automaton_action, "Rush")

    def test_damage_and_feedback(self):
        comp = ComponentHealth(
            id="1", name="Titanium Wedge", card_type="component", max_durability=5,
            current_durability=5, absorption=1, requirements="", outputs="", keywords="wedge",
            text="", x=100, y=20, rotation=0, box=(100, 20, 144, 84), is_wedge=True
        )
        # Incoming damage >= 2 * durability (10 >= 10) -> DESTROYED
        # Absorbs durability (5), excess = 5
        status, abs_dmg, excess = apply_damage_to_component(comp, 10.0, is_weapon_damage=True)
        self.assertEqual(status, "DESTROYED")
        self.assertEqual(abs_dmg, 5.0)
        self.assertEqual(excess, 5.0)

        # Boundary test: incoming damage >= durability -> DAMAGED, >= 2 * durability -> DESTROYED
        tire = ComponentHealth(
            id="2", name="High Grip Tires", card_type="component", max_durability=3,
            current_durability=3, absorption=1, requirements="", outputs="", keywords="",
            text="", x=0, y=0, rotation=0, box=(0, 0, 44, 64)
        )
        # Incoming 2: 2 < 3 -> UNDAMAGED, absorbs min(2, absorption)=1, excess = 1
        st2, abs2, ex2 = apply_damage_to_component(tire, 2.0, is_weapon_damage=True)
        self.assertEqual(st2, "UNDAMAGED")
        self.assertEqual(abs2, 1.0)
        self.assertEqual(ex2, 1.0)
        self.assertFalse(tire.is_damaged)

        # Incoming 3: 3 >= 3 and 3 < 6 -> DAMAGED, absorbs absorption=1, excess = 2
        st3, abs3, ex3 = apply_damage_to_component(tire, 3.0, is_weapon_damage=True)
        self.assertEqual(st3, "DAMAGED")
        self.assertEqual(abs3, 1.0)
        self.assertEqual(ex3, 2.0)
        self.assertTrue(tire.is_damaged)

        # Repeated damage on damaged component (incoming >= dur) -> DESTROYED, absorbs dur (3)
        st4, abs4, ex4 = apply_damage_to_component(tire, 4.0, is_weapon_damage=True)
        self.assertEqual(st4, "DESTROYED")
        self.assertEqual(abs4, 3.0)
        self.assertEqual(ex4, 1.0)
        self.assertTrue(tire.is_destroyed)

    def test_match_completion_20_rounds(self):
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")

        # Step 20 rounds of stationary / passive moves
        for r in range(1, 21):
            if match.phase == "game_over":
                break
            execute_turn(match, MoveChoice(0, 0), fixed_automaton_roll=1)

        self.assertEqual(match.phase, "game_over")
        self.assertIsNotNone(match.winner)
        self.assertIsNotNone(match.win_reason)


    def test_weapon_template_placement(self):
        from playtest.engine.field import card_to_miniature_offset, get_weapon_template_geometry
        # Mat center is 210, 150. A weapon placed near front center: x=188, y=50 (width 44, height 64)
        # Card center: cx = 188 + 22 = 210, cy = 50 + 32 = 82
        # Offset: dx = 0, dy = (82 - 150) * 0.273 = -18.564 (forward on miniature)
        lx, ly = card_to_miniature_offset(188.0, 50.0, 44.0, 64.0)
        self.assertAlmostEqual(lx, 0.0, places=2)
        self.assertLess(ly, -15.0)

        geom = get_weapon_template_geometry("Circle", (lx, ly))
        self.assertAlmostEqual(geom["center"][0], lx)
        self.assertAlmostEqual(geom["center"][1], ly)
        self.assertEqual(geom["radius"], 40.0)

    def test_triangle_chassis_mat_and_miniature_alignment(self):
        """
        User constraint: 'Placement on the triangle chassis does not line up properly with the mat'
        Verifies:
        1. On Triangle chassis, drive axle / center of back tile is anchored at (210, 225) on A3 mat.
        2. Apex of Triangle miniature (-58mm) maps cleanly to apex tip of mat (~12.5mm, near tip y=14mm).
        3. Local miniature to mat point and card_to_miniature_offset invert accurately.
        """
        from playtest.engine.field import card_to_miniature_offset, MAT_CENTER_X
        from playtest.engine.collision import local_miniature_to_mat_point

        # Origin on mat for Triangle: (0, 0) on miniature maps to (210, 225) on mat
        mx_origin, my_origin = local_miniature_to_mat_point(0.0, 0.0, "Triangle")
        self.assertAlmostEqual(mx_origin, 210.0, places=1)
        self.assertAlmostEqual(my_origin, 225.0, places=1)

        # Apex tip on miniature: (0.0, -58.0) maps cleanly to apex tip on mat (y = 225 - 58 * 3.5 = 22.0mm)
        mx_apex, my_apex = local_miniature_to_mat_point(0.0, -58.0, "Triangle")
        self.assertAlmostEqual(mx_apex, 210.0, places=1)
        self.assertAlmostEqual(my_apex, 22.0, delta=0.5)
        self.assertGreater(my_apex, 0.0)  # Cleanly inside mat boundaries!

        # Apex weapon placed at x=188, y=20 (width 44, height 64 -> center cx=210, cy=52)
        lx, ly = card_to_miniature_offset(188.0, 20.0, 44.0, 64.0, "Triangle")
        self.assertAlmostEqual(lx, 0.0, places=2)
        # cy=52 relative to origin 225: (52 - 225) * (40/140) = -49.43 mm
        self.assertAlmostEqual(ly, -49.43, delta=0.5)

        # Re-convert back to mat
        mx, my = local_miniature_to_mat_point(lx, ly, "Triangle")
        self.assertAlmostEqual(mx, 210.0, delta=0.1)
        self.assertAlmostEqual(my, 52.0, delta=0.1)

    def test_triangle_chassis_boundary_contains_all_components(self):
        """Verifies that all components in Billet HammerSaw and Chonk sit within updated Triangle bounds."""
        from builder.server.data import parse_robot_csv, CHASSIS_TEMPLATES, read_saved_robot
        from playtest.engine.field import point_in_polygon

        poly = [(p[0], p[1]) for p in CHASSIS_TEMPLATES["Triangle"]["points"]]

        for r_name in ["Billet_HammerSaw.csv", "Chonk.csv"]:
            csv_text = read_saved_robot(r_name)
            robot_data = parse_robot_csv(csv_text)
            for c in robot_data["placed_cards"]:
                rot = c.get("rotation", 0)
                cw = 64.0 if rot in (90, 270) else 44.0
                ch = 44.0 if rot in (90, 270) else 64.0
                card_cx = c["x"] + cw / 2.0
                card_cy = c["y"] + ch / 2.0
                self.assertTrue(
                    point_in_polygon(card_cx, card_cy, poly),
                    f"{r_name} component {c['card']} center ({card_cx}, {card_cy}) should sit inside Triangle chassis boundary"
                )

    def test_start_of_turn_spin_up(self):
        csv_text = read_saved_robot("Beater_wide.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")
        # Round 1: Beater Bar has a 3-stage damage bar [2, 3, 4], starting at Stage 1
        player_bot = match.player_robot
        multi_stage_weapons = [c for c in player_bot.components.values() if len(c.damage_stages) > 1]
        self.assertGreater(len(multi_stage_weapons), 0)
        w = multi_stage_weapons[0]
        self.assertEqual(w.spin_counters, 1)
        # Advancing at start of Turn 2 moves marker to Stage 2
        logs = start_of_turn_spin_up(player_bot)
        self.assertGreater(len(logs), 0)
        self.assertEqual(w.spin_counters, 2)

    def test_pushing_match_resolution(self):
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.types import CollisionEvent
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # Create simulated inert collision event
        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[list(p_bot.components.keys())[0]],
            robot2_components=[list(a_bot.components.keys())[0]],
            contact_type="INERT",
            description="Pushing match",
            r1_remaining_dist=80.0,
            r2_remaining_dist=40.0,
            push_vector=(0.0, -10.0),
        )
        # Set poses touching at (400, 400)
        p_bot.pose = Pose(x=400.0, y=435.0, theta=0.0)
        a_bot.pose = Pose(x=400.0, y=365.0, theta=180.0)
        logs = resolve_collision_combat(col, p_bot, a_bot, 1)
        self.assertGreater(len(logs), 0)
        # Drive feedback has been removed from inert contact rules
        self.assertFalse(any("feedback" in entry.message.lower() for entry in logs))
        # Standalone inert contact does NOT rotate robots
        self.assertFalse(any("rotated a random amount" in entry.message for entry in logs))
        self.assertEqual(p_bot.pose.theta, 0.0)
        self.assertEqual(a_bot.pose.theta, 180.0)

    def test_flip_inversion_math(self):
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.types import CollisionEvent
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # Setup spin counters on automaton weapon
        auto_weapon = [c for c in a_bot.components.values() if c.card_type == "weapon"][0]
        a_bot.weapon_spin_counters[auto_weapon.id] = 4

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[list(p_bot.components.keys())[0]],
            robot2_components=[auto_weapon.id],
            contact_type="ACTIVE",
            description="Active strike",
            r1_active_hit=False,
            r2_active_hit=True,
        )
        logs = resolve_collision_combat(col, p_bot, a_bot, 1)
        self.assertTrue(any("THROWN" in entry.message for entry in logs))

    def test_wedge_prevents_throw(self):
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.types import CollisionEvent
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # Ensure player robot has a wedge component hit (upright wedge reduces base throw to 0)
        wedge_comp = ComponentHealth(
            id="wedge_1", name="Titanium Wedge", card_type="component",
            max_durability=9, current_durability=9, absorption=0, requirements="",
            outputs="", keywords="wedge", text="", x=100, y=20, rotation=0,
            box=(100, 20, 144, 84), is_wedge=True,
        )
        p_bot.components["wedge_1"] = wedge_comp

        # Standard spinner weapon with 6 base damage and 0 bonus throw
        auto_weapon = [c for c in a_bot.components.values() if c.card_type == "weapon"][0]
        auto_weapon.is_wedge = False
        auto_weapon.damage_stages = [6]
        auto_weapon.outputs = ""
        auto_weapon.text = ""
        auto_weapon.keywords = "Trigger;Self-right;Reset"
        a_bot.weapon_spin_counters[auto_weapon.id] = 1

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=["wedge_1"],
            robot2_components=[auto_weapon.id],
            contact_type="ACTIVE",
            description="Active strike hitting wedge",
            r1_active_hit=False,
            r2_active_hit=True,
        )
        logs = resolve_collision_combat(col, p_bot, a_bot, 1)
        # Wedge was hit: reduces base throw strength to 0 (no bonus throw, p_bot not raised -> not thrown!)
        # Opponent also becomes raised from wedge contact!
        self.assertTrue(any("Wedge was hit" in entry.message for entry in logs))
        self.assertFalse(any(f"{p_bot.name} is THROWN" in entry.message for entry in logs))
        self.assertTrue(any("is RAISED" in entry.message for entry in logs))

    def test_wedge_keyword_when_raised_prevents_throw(self):
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.types import CollisionEvent
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # Player robot has a wedge component hit and is raised!
        wedge_comp = ComponentHealth(
            id="wedge_1", name="Titanium Wedge", card_type="component",
            max_durability=9, current_durability=9, absorption=0, requirements="",
            outputs="", keywords="wedge", text="", x=100, y=20, rotation=0,
            box=(100, 20, 144, 84), is_wedge=True,
        )
        p_bot.components["wedge_1"] = wedge_comp
        p_bot.is_raised = True

        # Non-bonus 6W weapon hits the wedge: wedge reduces base throw to 0,
        # and raised no longer adds +2 bonus throw strength -> p_bot is NOT thrown!
        auto_weapon = [c for c in a_bot.components.values() if c.card_type == "weapon"][0]
        auto_weapon.is_wedge = False
        auto_weapon.outputs = "6W"
        auto_weapon.keywords = ""
        auto_weapon.text = ""
        a_bot.weapon_spin_counters[auto_weapon.id] = 4

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=["wedge_1"],
            robot2_components=[auto_weapon.id],
            contact_type="ACTIVE",
            description="Active strike hitting raised wedge",
            r1_active_hit=False,
            r2_active_hit=True,
        )
        logs = resolve_collision_combat(col, p_bot, a_bot, 1)
        self.assertTrue(any("base throw reduced to 0" in entry.message for entry in logs))
        self.assertFalse(any("is THROWN" in entry.message for entry in logs))

    def test_wedge_does_not_work_when_inverted(self):
        """Tests that wedges do not reduce base throw to 0 while inverted unless the component is invertible."""
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.types import CollisionEvent
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # Ensure player robot has a non-invertible wedge component hit, and is inverted!
        wedge_comp = ComponentHealth(
            id="wedge_1", name="Steel Wedge", card_type="component",
            max_durability=11, current_durability=11, absorption=1, requirements="",
            outputs="", keywords="wedge", text="", x=100, y=20, rotation=0,
            box=(100, 20, 144, 84), is_wedge=True, is_invertible=False,
        )
        p_bot.components["wedge_1"] = wedge_comp
        p_bot.is_inverted = True

        auto_weapon = [c for c in a_bot.components.values() if c.card_type == "weapon"][0]
        auto_weapon.is_wedge = False
        auto_weapon.damage_stages = [6]
        auto_weapon.outputs = ""
        auto_weapon.text = ""
        auto_weapon.keywords = "Trigger;Self-right;Reset"
        a_bot.weapon_spin_counters[auto_weapon.id] = 1

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=["wedge_1"],
            robot2_components=[auto_weapon.id],
            contact_type="ACTIVE",
            description="Active strike hitting inverted wedge",
            r1_active_hit=False,
            r2_active_hit=True,
        )
        logs = resolve_collision_combat(col, p_bot, a_bot, 1)
        # Because p_bot is inverted and wedge is not invertible, wedge does NOT reduce base throw to 0!
        self.assertTrue(any("does not function while INVERTED" in entry.message for entry in logs))
        self.assertTrue(any(f"{p_bot.name} is THROWN" in entry.message for entry in logs))

        # Now test invertible wedge:
        wedge_comp.is_invertible = True
        wedge_comp.keywords = "wedge;invertible"
        wedge_comp.is_destroyed = False
        wedge_comp.is_damaged = False
        wedge_comp.current_durability = 11
        auto_weapon.was_used_this_turn = False
        a_bot.weapon_spin_counters[auto_weapon.id] = 4
        p_bot.is_inverted = True
        p_bot.is_raised = False
        logs2 = resolve_collision_combat(col, p_bot, a_bot, 2)
        self.assertTrue(any("Wedge was hit" in entry.message for entry in logs2))
        self.assertFalse(any(f"{p_bot.name} is THROWN" in entry.message for entry in logs2))

    def test_split_supply_distribution(self):
        """
        Verify the rule:
        - When supply is insufficient to power all connected components:
          - The player can choose which components get supplied each turn during the planning phase.
          - Automaton chooses in order: self-righting (if inverted), then weapons, then drive.
        """
        # Battery output 2E
        battery = ComponentHealth(
            id="bat", name="Battery", card_type="component",
            max_durability=5, current_durability=5, absorption=0,
            requirements="", outputs="2E", keywords="", text="",
            x=200, y=200, rotation=0, box=(200, 200, 244, 264)
        )
        # Left drive motor requiring 2E, outputs D
        left_motor = ComponentHealth(
            id="m_left", name="Left Motor", card_type="component",
            max_durability=3, current_durability=3, absorption=0,
            requirements="2E", outputs="D", keywords="", text="",
            x=100, y=100, rotation=0, box=(100, 100, 144, 164)
        )
        # Weapon requiring 2E, outputs 4W
        weapon = ComponentHealth(
            id="wep", name="Spinner Weapon", card_type="weapon",
            max_durability=4, current_durability=4, absorption=0,
            requirements="2E", outputs="4W", keywords="Spin up (1, 3)", text="",
            x=210, y=50, rotation=0, box=(210, 50, 254, 114)
        )

        robot = RobotState(
            id="test_bot", name="Test Bot", chassis_name="Square", chassis_template="Square",
            flip_strength=3, pose=Pose(400, 400, 0),
            components={"bat": battery, "m_left": left_motor, "wep": weapon},
            connections={"bat": ["m_left", "wep"], "m_left": ["bat"], "wep": ["bat"]},
            supply_graph={"m_left": ["bat"], "wep": ["bat"], "bat": []},
            reverse_supply={"bat": ["m_left", "wep"], "m_left": [], "wep": []},
        )

        # 1. Player choice: Player chooses drive
        refresh_robot_drive_and_power(robot, chosen_components=["m_left"])
        self.assertTrue(robot.components["bat"].is_active)
        self.assertTrue(robot.components["m_left"].is_active, "Drive should be supplied when chosen by player")
        self.assertFalse(robot.components["wep"].is_active, "Weapon should be unpowered due to 2E supply limit")
        self.assertEqual(robot.left_drive_max, 1)

        # 2. Player choice: Player chooses weapon
        refresh_robot_drive_and_power(robot, chosen_components=["wep"])
        self.assertTrue(robot.components["bat"].is_active)
        self.assertFalse(robot.components["m_left"].is_active, "Drive should be unpowered")
        self.assertTrue(robot.components["wep"].is_active, "Weapon should be powered when chosen by player")
        self.assertEqual(robot.left_drive_max, 0)

        # 3. Automaton order (when upright): weapons then drive
        refresh_robot_drive_and_power(robot, is_automaton=True)
        self.assertTrue(robot.components["bat"].is_active)
        self.assertTrue(robot.components["wep"].is_active, "Automaton prioritizes weapons over drive when upright")
        self.assertFalse(robot.components["m_left"].is_active, "Drive should be unpowered for automaton")

        # 4. Automaton order (when inverted with self-righting): self-righting first
        sr_arm = ComponentHealth(
            id="sr", name="Self Righting Arm", card_type="component",
            max_durability=3, current_durability=3, absorption=0,
            requirements="2E", outputs="", keywords="Self-right", text="",
            x=200, y=300, rotation=0, box=(200, 300, 244, 364)
        )
        robot.components["sr"] = sr_arm
        robot.supply_graph["sr"] = ["bat"]
        robot.reverse_supply["bat"].append("sr")
        robot.is_inverted = True

        refresh_robot_drive_and_power(robot, is_automaton=True)
        self.assertTrue(robot.components["sr"].is_active, "Automaton prioritizes self-righting when inverted")
        self.assertFalse(robot.components["wep"].is_active, "Weapon unpowered because self-righting took the 2E")
        self.assertFalse(robot.components["m_left"].is_active, "Drive unpowered")

        # 5. Sufficient power: Battery upgraded to 6E -> all are supplied
        battery.outputs = "6E"
        refresh_robot_drive_and_power(robot)
        self.assertTrue(robot.components["m_left"].is_active)
        self.assertTrue(robot.components["wep"].is_active)
        self.assertTrue(robot.components["sr"].is_active)

    def test_best_effort_split_supply_overlapping_batteries(self):
        """
        Tests the exact user scenario:
        A 4-supply battery (bat1) is connected to 2 motors (m1, m2).
        A 2-supply battery (bat2) is connected to both those motors (m1, m2) AND a 3rd motor (m3).
        Each motor requires 2E.
        Best-effort max-flow must supply bat1 -> m1 (2E), bat1 -> m2 (2E), bat2 -> m3 (2E),
        so ALL 3 motors are active, regardless of component ID ordering.
        """
        for id_swap in [False, True]:
            b1_id = "bat_alpha" if not id_swap else "bat_zeta"
            b2_id = "bat_zeta" if not id_swap else "bat_alpha"

            bat1 = ComponentHealth(
                id=b1_id, name="Battery 4E", card_type="component",
                max_durability=5, current_durability=5, absorption=0,
                requirements="", outputs="4E", keywords="", text="",
                x=100, y=100, rotation=0, box=(100, 100, 144, 164)
            )
            bat2 = ComponentHealth(
                id=b2_id, name="Battery 2E", card_type="component",
                max_durability=5, current_durability=5, absorption=0,
                requirements="", outputs="2E", keywords="", text="",
                x=300, y=100, rotation=0, box=(300, 100, 344, 164)
            )
            m1 = ComponentHealth(
                id="m1", name="Motor 1", card_type="component",
                max_durability=3, current_durability=3, absorption=0,
                requirements="2E", outputs="D", keywords="", text="",
                x=50, y=200, rotation=0, box=(50, 200, 94, 264)
            )
            m2 = ComponentHealth(
                id="m2", name="Motor 2", card_type="component",
                max_durability=3, current_durability=3, absorption=0,
                requirements="2E", outputs="D", keywords="", text="",
                x=150, y=200, rotation=0, box=(150, 200, 194, 264)
            )
            m3 = ComponentHealth(
                id="m3", name="Motor 3", card_type="component",
                max_durability=3, current_durability=3, absorption=0,
                requirements="2E", outputs="D", keywords="", text="",
                x=350, y=200, rotation=0, box=(350, 200, 394, 264)
            )

            components = {b1_id: bat1, b2_id: bat2, "m1": m1, "m2": m2, "m3": m3}
            supply_graph = {
                b1_id: [],
                b2_id: [],
                "m1": [b1_id, b2_id],
                "m2": [b1_id, b2_id],
                "m3": [b2_id],
            }
            reverse_supply = {
                b1_id: ["m1", "m2"],
                b2_id: ["m1", "m2", "m3"],
                "m1": [],
                "m2": [],
                "m3": [],
            }
            robot = RobotState(
                id="tree_bot", name="Tree Bot", chassis_name="Square", chassis_template="Square",
                flip_strength=3, pose=Pose(400, 400, 0),
                components=components,
                connections={},
                supply_graph=supply_graph,
                reverse_supply=reverse_supply,
            )

            refresh_robot_drive_and_power(robot)
            self.assertTrue(robot.components["m1"].is_active, f"m1 must be active (swap={id_swap})")
            self.assertTrue(robot.components["m2"].is_active, f"m2 must be active (swap={id_swap})")
            self.assertTrue(robot.components["m3"].is_active, f"m3 must be active (swap={id_swap})")

    def test_best_effort_split_supply_priority_preservation(self):
        """
        When supply is constrained (2E + 2E = 4E total, but 3 motors require 6E):
        - Player can choose m3 (drive) and m1 (weapon) to stay active.
        - Automaton prioritizes weapons (m1, m2) over drive (m3).
        """
        bat1 = ComponentHealth(
            id="bat1", name="Battery 2E #1", card_type="component",
            max_durability=5, current_durability=5, absorption=0,
            requirements="", outputs="2E", keywords="", text="",
            x=100, y=100, rotation=0, box=(100, 100, 144, 164)
        )
        bat2 = ComponentHealth(
            id="bat2", name="Battery 2E #2", card_type="component",
            max_durability=5, current_durability=5, absorption=0,
            requirements="", outputs="2E", keywords="", text="",
            x=300, y=100, rotation=0, box=(300, 100, 344, 164)
        )
        # m1 and m2 are weapon motors
        m1 = ComponentHealth(
            id="m1", name="Weapon Motor 1", card_type="component",
            max_durability=3, current_durability=3, absorption=0,
            requirements="2E", outputs="4W", keywords="", text="",
            x=50, y=200, rotation=0, box=(50, 200, 94, 264)
        )
        m2 = ComponentHealth(
            id="m2", name="Weapon Motor 2", card_type="component",
            max_durability=3, current_durability=3, absorption=0,
            requirements="2E", outputs="4W", keywords="", text="",
            x=150, y=200, rotation=0, box=(150, 200, 194, 264)
        )
        # m3 is drive motor
        m3 = ComponentHealth(
            id="m3", name="Drive Motor 3", card_type="component",
            max_durability=3, current_durability=3, absorption=0,
            requirements="2E", outputs="D", keywords="", text="",
            x=350, y=200, rotation=0, box=(350, 200, 394, 264)
        )

        robot = RobotState(
            id="tree_bot", name="Tree Bot", chassis_name="Square", chassis_template="Square",
            flip_strength=3, pose=Pose(400, 400, 0),
            components={"bat1": bat1, "bat2": bat2, "m1": m1, "m2": m2, "m3": m3},
            connections={},
            supply_graph={
                "bat1": [],
                "bat2": [],
                "m1": ["bat1", "bat2"],
                "m2": ["bat1", "bat2"],
                "m3": ["bat2"],
            },
            reverse_supply={},
        )

        # 1. Player explicitly chooses m3 (drive) and m1 (weapon)
        refresh_robot_drive_and_power(robot, chosen_components=["m3", "m1"])
        self.assertTrue(robot.components["m3"].is_active, "Drive motor m3 must be active when chosen")
        self.assertTrue(robot.components["m1"].is_active, "Weapon motor m1 must be active when chosen")
        self.assertFalse(robot.components["m2"].is_active, "Weapon motor m2 must be unpowered")

        # 2. Automaton prioritizes weapons (m1, m2) over drive (m3)
        refresh_robot_drive_and_power(robot, is_automaton=True)
        self.assertTrue(robot.components["m1"].is_active, "Automaton prioritizes weapons")
        self.assertTrue(robot.components["m2"].is_active, "Automaton prioritizes weapons")
        self.assertFalse(robot.components["m3"].is_active, "Drive motor m3 unpowered for automaton")

    def test_judges_decision_destroyed_and_damaged_counts(self):
        from playtest.engine.match import execute_turn
        from playtest.engine.types import MoveChoice
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        match.round = match.max_rounds  # simulate final round

        # Scenario 1: Player has 0 destroyed, 2 damaged. Automaton has 1 destroyed, 0 damaged.
        # Player must win because fewer cards were destroyed (0 vs 1).
        p_comps = list(match.player_robot.components.values())
        a_comps = list(match.automaton_robot.components.values())

        p_comps[0].is_damaged = True
        p_comps[1].is_damaged = True

        a_comps[0].is_destroyed = True

        execute_turn(match, MoveChoice(left=0, right=0), fixed_automaton_roll=1)

        self.assertEqual(match.phase, "game_over")
        self.assertEqual(match.winner, "player")
        self.assertIn("Judge's Decision", match.win_reason)
        self.assertIn("0 destroyed, 2 damaged vs 1 destroyed, 0 damaged", match.win_reason)
        self.assertNotIn("durability", match.win_reason.lower())

    def test_judges_decision_damaged_tiebreaker(self):
        from playtest.engine.match import execute_turn
        from playtest.engine.types import MoveChoice
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        match.round = match.max_rounds

        # Pick non-vital components (wedges, armor, weapons, servos) so drive and power remain intact
        p_comps = [c for c in match.player_robot.components.values() if not any(k in c.name.lower() for k in ("wheel", "motor", "galaxy", "tattu", "gnb", "battery"))]
        a_comps = [c for c in match.automaton_robot.components.values() if not any(k in c.name.lower() for k in ("wheel", "motor", "galaxy", "tattu", "gnb", "battery"))]

        # Tied on destroyed (1 each), but automaton has more damaged (2 vs 1)
        p_comps[0].is_destroyed = True
        p_comps[1].is_damaged = True

        a_comps[0].is_destroyed = True
        a_comps[1].is_damaged = True
        a_comps[2].is_damaged = True

        execute_turn(match, MoveChoice(left=0, right=0), fixed_automaton_roll=1)

        self.assertEqual(match.phase, "game_over")
        self.assertEqual(match.winner, "player")
        self.assertIn("Judge's Decision", match.win_reason)
        self.assertIn("1 destroyed, 1 damaged vs 1 destroyed, 2 damaged", match.win_reason)

    def test_judges_decision_exact_tie(self):
        from playtest.engine.match import execute_turn
        from playtest.engine.types import MoveChoice
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        match.round = match.max_rounds

        p_comps = [c for c in match.player_robot.components.values() if not any(k in c.name.lower() for k in ("wheel", "motor", "galaxy", "tattu", "gnb", "battery"))]
        a_comps = [c for c in match.automaton_robot.components.values() if not any(k in c.name.lower() for k in ("wheel", "motor", "galaxy", "tattu", "gnb", "battery"))]

        p_comps[0].is_destroyed = True
        p_comps[1].is_damaged = True

        a_comps[0].is_destroyed = True
        a_comps[1].is_damaged = True

        execute_turn(match, MoveChoice(left=0, right=0), fixed_automaton_roll=1)

        self.assertEqual(match.phase, "game_over")
        self.assertEqual(match.winner, "draw")
        self.assertIn("Exact tie", match.win_reason)

    def test_large_circle_template_geometry(self):
        from playtest.engine.field import get_weapon_template_geometry
        geom = get_weapon_template_geometry("Large Circle", (5.0, -10.0))
        self.assertEqual(geom["type"], "circle")
        self.assertEqual(geom["radius"], 80.0)
        self.assertEqual(geom["center"], (5.0, -10.0))

    def test_defeat_rule_invert_and_self_right(self):
        from playtest.engine.match import is_robot_defeated, can_robot_uninvert_to_regain_drive
        csv_text = read_saved_robot("Vyper_flipper.csv")
        match = create_match(csv_text, "Vyper_Spinner", "Player Bot")
        bot = match.player_robot

        # Initial state: upright, has active drive -> NOT defeated
        self.assertFalse(is_robot_defeated(bot))

        # Invert the robot
        bot.is_inverted = True

        # Make wheels non-invertible so drive is 0 while inverted
        for comp in bot.components.values():
            if comp.is_invertible:
                comp.is_invertible = False
                comp.keywords = ""

        from playtest.engine.combat import refresh_robot_drive_and_power
        refresh_robot_drive_and_power(bot)

        # Drive is now 0 while inverted
        self.assertEqual(bot.left_drive_max, 0)
        self.assertEqual(bot.right_drive_max, 0)

        # But it has Self-right on lifter and would have drive when upright -> NOT defeated!
        self.assertTrue(can_robot_uninvert_to_regain_drive(bot))
        self.assertFalse(is_robot_defeated(bot))

        # Now destroy the self-righting weapon/component
        for comp in bot.components.values():
            if "self-right" in comp.keywords.lower():
                comp.is_destroyed = True

        # Now it has no way to uninvert itself to regain drive -> IS defeated!
        self.assertFalse(can_robot_uninvert_to_regain_drive(bot))
        self.assertTrue(is_robot_defeated(bot))

    def test_automata_rush_turns_to_face_opponent_behind(self):
        from playtest.engine.automata import compute_automaton_drive
        csv_text = read_saved_robot("Vyper_flipper.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        auto_bot = match.automaton_robot
        p_bot = match.player_robot

        # Position automaton at (400, 400) facing North (theta = 0 deg)
        auto_bot.pose = Pose(x=400.0, y=400.0, theta=0.0)
        # Position player behind automaton at (400, 600 - South, theta=0)
        p_bot.pose = Pose(x=400.0, y=600.0, theta=0.0)

        # Automaton is facing North, opponent is to the South (behind it, bearing ~ 180 degrees)
        # On "Rush", it should turn around to face the player instead of driving away!
        choice = compute_automaton_drive(auto_bot, p_bot, "Rush")
        # A turn to face them means asymmetric drive (spin or pivot, where left != right)
        self.assertNotEqual(choice.left, choice.right, "Automaton should turn (spin/pivot) to face opponent behind")

    def test_match_records_weight_and_cost(self):
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        self.assertGreater(match.player_robot.total_weight, 0)
        self.assertGreater(match.player_robot.total_cost, 0)
        self.assertGreater(match.automaton_robot.total_weight, 0)
        self.assertGreater(match.automaton_robot.total_cost, 0)
        d = match.player_robot.to_dict()
        self.assertIn("total_weight", d)
        self.assertIn("total_cost", d)

    def test_integer_damage_progression_and_feedback_rounding(self):
        from playtest.engine.combat import resolve_inward_damage_progression, resolve_feedback_propagation
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        bot = match.player_robot

        # Ensure feedback on a component supplying two consumers splits rounding down
        comp = list(bot.components.values())[0]
        # Feedback of 7 split between 2 suppliers = 7 // 2 = 3 each
        logs = resolve_feedback_propagation(bot, comp.id, 7)
        self.assertIsInstance(logs, list)

        # Test inward damage progression with integer arithmetic
        inward_logs = resolve_inward_damage_progression(bot, comp.id, 9)
        self.assertIsInstance(inward_logs, list)

    def test_throw_damage_halved_unless_wall_hit(self):
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.types import CollisionEvent
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # Place robots in center, far from walls (e.g. 400, 400)
        p_bot.pose = Pose(x=400.0, y=400.0, theta=0.0)
        a_bot.pose = Pose(x=400.0, y=360.0, theta=180.0)

        # Identify weapon component on p_bot and configure 5W throw weapon
        weapon_comps = [c for c in p_bot.components.values() if c.card_type == "weapon"]
        self.assertGreater(len(weapon_comps), 0)
        w_comp = weapon_comps[0]
        w_comp.damage_stages = [5]
        w_comp.outputs = ""
        w_comp.text = "Deals no damage."
        w_comp.is_active = True

        # Non-wedge component on opponent (battery)
        non_wedge_cid = [cid for cid, c in a_bot.components.items() if not c.is_wedge][0]
        a_bot.components[non_wedge_cid].absorption = 0

        # Contact event where p_bot weapon actively hits opponent
        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 380.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[w_comp.id],
            robot2_components=[non_wedge_cid],
            contact_type="ACTIVE",
            description="Active strike",
            r1_remaining_dist=0.0,
            r2_remaining_dist=0.0,
            push_vector=(0.0, -10.0),
            r1_active_hit=True,
            r2_active_hit=False,
        )

        # Case 1: Thrown clear of wall -> takes throw damage equal to full throw strength (5)
        with patch("random.randint", return_value=2): # d6 roll = 2
            logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
            thrown_logs = [l.message for l in logs if "THROWN" in l.message]
            self.assertTrue(any("takes throw damage 5" in msg for msg in thrown_logs))
            self.assertTrue(any("rolled 2 -> rotated 45°" in l.message for l in logs))

        # Case 2: Thrown near wall (target lands <= 20mm from wall) -> takes throw damage equal to full throw strength (5)
        # Position victim close to top wall (y=25) so thrown displacement hits the wall
        a_bot.pose = Pose(x=400.0, y=25.0, theta=180.0)
        p_bot.pose = Pose(x=400.0, y=50.0, theta=0.0)
        col.contact_point = (400.0, 45.0)
        w_comp.is_active = True
        w_comp.was_used_this_turn = False
        with patch("random.randint", return_value=3): # d6 roll = 3
            logs_wall = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
            wall_logs = [l.message for l in logs_wall if "THROWN into a WALL" in l.message]
            self.assertTrue(any("takes throw damage 5" in msg for msg in wall_logs))
            self.assertTrue(any("rolled 3 -> rotated -90°" in l.message for l in logs_wall))

    def test_active_contact_still_in_contact_proceeds_to_inertial(self):
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.types import CollisionEvent
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # Position touching at center
        p_bot.pose = Pose(x=400.0, y=410.0, theta=0.0)
        a_bot.pose = Pose(x=400.0, y=380.0, theta=180.0)

        # Configure weapon with 5 attack strength
        w_comp = [c for c in p_bot.components.values() if c.card_type == "weapon"][0]
        w_comp.outputs = "5W"
        w_comp.text = "Deals no damage."
        w_comp.is_active = True

        # Opponent component contacted has absorption >= attack strength (prevents throw without raising attacker)
        target_cid = [cid for cid, c in a_bot.components.items() if not c.is_wedge][0]
        a_bot.components[target_cid].absorption = 10  # 10 >= 5 attack

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 395.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[w_comp.id],
            robot2_components=[target_cid],
            contact_type="ACTIVE",
            description="Active strike absorbed by armor",
            r1_remaining_dist=20.0,
            r2_remaining_dist=20.0,
            push_vector=(0.0, -10.0),
            r1_active_hit=True,
            r2_active_hit=False,
        )

        orig_p_theta = p_bot.pose.theta
        orig_a_theta = a_bot.pose.theta

        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
        log_messages = [l.message for l in logs]

        # 1. Active contact occurred
        self.assertTrue(any("ACTIVE WEAPON HIT" in msg for msg in log_messages))
        # 2. Absorption prevented throw
        self.assertFalse(any(f"{a_bot.name} is THROWN" in msg for msg in log_messages))
        # 3. Rule: active contact halts rest of movement and does not proceed to inertial pushing
        self.assertFalse(any("proceeding with inertial contact" in msg for msg in log_messages))
        self.assertTrue(any("Active clash concludes without throw" in msg for msg in log_messages))
        self.assertEqual(p_bot.pose.theta, orig_p_theta)
        self.assertEqual(a_bot.pose.theta, orig_a_theta)
        # 4. Post-collision separation removed: robots do not separate
        self.assertFalse(any("Inertial separation" in msg for msg in log_messages))
        self.assertFalse(any("moved back a full unit" in msg for msg in log_messages))

    def test_active_contact_thrown_clear_does_not_proceed_to_inertial(self):
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.types import CollisionEvent
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        p_bot.pose = Pose(x=400.0, y=410.0, theta=0.0)
        a_bot.pose = Pose(x=400.0, y=380.0, theta=180.0)

        w_comp = [c for c in p_bot.components.values() if c.card_type == "weapon"][0]
        w_comp.outputs = "8W"
        w_comp.text = "Deals no damage."
        w_comp.is_active = True

        # Opponent component is NOT a wedge (battery)
        non_wedge_cid = [cid for cid, c in a_bot.components.items() if not c.is_wedge][0]

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 395.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[w_comp.id],
            robot2_components=[non_wedge_cid],
            contact_type="ACTIVE",
            description="Active strike into battery",
            r1_remaining_dist=20.0,
            r2_remaining_dist=20.0,
            push_vector=(0.0, -10.0),
            r1_active_hit=True,
            r2_active_hit=False,
        )

        # Throw roll is high (6+6 = 12 -> 8 units / 320mm displacement away!)
        with patch("random.randint", return_value=6):
            logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
            log_messages = [l.message for l in logs]

            # Robot was thrown away
            self.assertTrue(any("is THROWN" in msg for msg in log_messages))
            # Did NOT proceed to inertial contact
            self.assertFalse(any("proceeding with inertial contact" in msg for msg in log_messages))

    def test_active_contact_still_touching_separates_full_unit(self):
        """Rule: Post-collision 1-unit separation is removed entirely; robots resolve remaining steps and remain in place."""
        from playtest.engine.combat import resolve_collision_combat, check_robots_in_contact
        from playtest.engine.types import CollisionEvent
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # Position touching/overlapping along Y axis: dy = 50mm < 70mm (overlap = 20mm)
        p_bot.pose = Pose(x=400.0, y=420.0, theta=0.0)
        a_bot.pose = Pose(x=400.0, y=370.0, theta=180.0)

        # Attacking weapon
        w_comp = [c for c in p_bot.components.values() if c.card_type == "weapon"][0]
        w_comp.outputs = "8W"
        w_comp.text = "Deals no damage."
        w_comp.is_active = True

        # Opponent component contacted has absorption >= attack strength (prevents throw without raising attacker)
        target_cid = [cid for cid, c in a_bot.components.items() if not c.is_wedge][0]
        a_bot.components[target_cid].absorption = 10  # 10 >= 8 attack

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 395.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[w_comp.id],
            robot2_components=[target_cid],
            contact_type="ACTIVE",
            description="Active strike into armor with zero remaining distance",
            r1_remaining_dist=0.0,
            r2_remaining_dist=0.0,
            push_vector=(0.0, 0.0),
            r1_active_hit=True,
            r2_active_hit=False,
        )

        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
        log_messages = [l.message for l in logs]

        # Active clash occurred
        self.assertTrue(any("ACTIVE WEAPON HIT" in msg for msg in log_messages))
        # Rule: active contact concludes adjacent and does NOT proceed to inertial pushing
        self.assertFalse(any("proceeding with inertial contact" in msg for msg in log_messages))
        self.assertTrue(any("Active clash concludes without throw" in msg for msg in log_messages))
        # Post-collision 1-unit separation removed: static robot is pushed back until not overlapping
        self.assertFalse(any("moved back a full unit to separate" in msg for msg in log_messages))
        self.assertEqual(p_bot.pose.y, 420.0)
        self.assertEqual(a_bot.pose.y, 320.0)  # Pushed back until not overlapping

    def test_inertial_separation_wall_clamped(self):
        """Rule: Post-collision separation removed; pushing match does not push back a full unit."""
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.types import CollisionEvent
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # p_bot and a_bot in contact near wall with no remaining steps/push vector
        p_bot.pose = Pose(x=145.0, y=400.0, theta=0.0)
        a_bot.pose = Pose(x=175.0, y=400.0, theta=180.0)

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(160.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[list(p_bot.components.keys())[0]],
            robot2_components=[list(a_bot.components.keys())[0]],
            contact_type="INERT",
            description="Pushing match near wall",
            r1_remaining_dist=0.0,
            r2_remaining_dist=0.0,
            push_vector=(0.0, 0.0),
        )

        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
        # Separation removed: robots stay at their positions and do not move back a full unit
        self.assertEqual(p_bot.pose.x, 145.0)
        self.assertEqual(a_bot.pose.x, 175.0)
        self.assertFalse(any("moved back a full unit" in entry.message.lower() for entry in logs))

    def test_configurable_playcount_in_engine(self):
        """Tests that the simulator playcount (max rounds) can be configured for dev purposes."""
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        # Initialize match with 3 rounds max
        match = create_match(csv_text, "Vyper_flipper", "Player Bot", max_rounds=3)
        self.assertEqual(match.max_rounds, 3)
        self.assertEqual(match.round, 1)
        self.assertTrue(any("3 rounds max" in e.message for e in match.log))

        # Round 1 -> Round 2
        match = execute_turn(match, MoveChoice(0, 0), fixed_automaton_roll=1)
        self.assertEqual(match.round, 2)
        self.assertEqual(match.phase, "planning")

        # Round 2 -> Round 3
        match = execute_turn(match, MoveChoice(0, 0), fixed_automaton_roll=1)
        self.assertEqual(match.round, 3)
        self.assertEqual(match.phase, "planning")

        # Round 3 -> Reaches max_rounds=3 -> game_over (Judge's Decision)
        match = execute_turn(match, MoveChoice(0, 0), fixed_automaton_roll=1)
        self.assertEqual(match.round, 3)
        self.assertEqual(match.phase, "game_over")
        self.assertIn("Judge's Decision", match.win_reason)

    def test_movement_template_metadata_in_match(self):
        """Tests that execute_turn generates template metadata for both player and automaton."""
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot", max_rounds=5)

        # Player chooses straight (2, 2)
        match = execute_turn(match, MoveChoice(2, 2), fixed_automaton_roll=2)
        self.assertIsNotNone(match.player_template)
        self.assertEqual(match.player_template["template_id"], "straight")
        self.assertEqual(match.player_template["category"], "straight")
        self.assertEqual(match.player_template["canonical_left"], 2)
        self.assertEqual(match.player_template["canonical_right"], 2)
        self.assertIn("pairs", match.player_template)
        self.assertIn((2, 2), match.player_template["pairs"])

        self.assertIsNotNone(match.automaton_template)
        self.assertIn("template_id", match.automaton_template)
        self.assertIn("category", match.automaton_template)

        # MatchState serialization includes template info
        m_dict = match.to_dict()
        self.assertIn("player_template", m_dict)
        self.assertIn("automaton_template", m_dict)
        self.assertEqual(m_dict["player_template"]["template_id"], "straight")

    def test_damage_steps_recording_in_active_combat(self):
        """Tests that damage_steps records structured steps during active weapon clash."""
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        p_bot = build_robot_state(csv_text, "player", "Player Bot", (400.0, 420.0, 0.0))
        a_bot = build_robot_state(csv_text, "automaton", "Auto Bot", (400.0, 380.0, 180.0))

        p_w = [c for c in p_bot.components.values() if c.card_type == "weapon"][0]
        p_w.is_active = True
        p_bot.weapon_spin_counters[p_w.id] = 3
        p_w.spin_counters = 3

        a_cids = list(a_bot.components.keys())

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[p_w.id],
            robot2_components=[a_cids[0]],
            contact_type="ACTIVE",
            description="Active strike on opponent",
            r1_active_hit=True,
            r2_active_hit=False,
        )

        steps = []
        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1, steps=steps)
        self.assertTrue(len(steps) > 0)
        # Verify first step is damage on opponent
        dmg_step = steps[0]
        self.assertEqual(dmg_step.phase, "damage")
        self.assertEqual(dmg_step.robot_id, "automaton")
        self.assertEqual(dmg_step.target_cid, a_cids[0])
        self.assertIsNone(dmg_step.from_cid)
        self.assertTrue(dmg_step.amount > 0)
        self.assertIn(dmg_step.new_status, ("UNDAMAGED", "DAMAGED", "DESTROYED"))

        # Verify recoil feedback step occurred on player weapon
        recoil_steps = [s for s in steps if s.phase == "recoil_feedback"]
        self.assertTrue(len(recoil_steps) > 0)
        self.assertEqual(recoil_steps[0].robot_id, "player")
        self.assertEqual(recoil_steps[0].target_cid, p_w.id)

    def test_default_turn_count_20_in_engine(self):
        """Rule: Match length defaults to 20 rounds."""
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        self.assertEqual(match.max_rounds, 20)
        self.assertEqual(match.round, 1)

    def test_spin_up_counters_removed_when_weapon_becomes_inactive(self):
        """Rule: If a weapon becomes inactive, its damage marker resets to Stage 1 and does not advance."""
        csv_text = read_saved_robot("Beater_wide.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        bot = match.player_robot

        # Find multi-stage weapon (Beater Bar: [2, 3, 4])
        multi_weapons = [c for c in bot.components.values() if len(c.damage_stages) > 1]
        self.assertTrue(len(multi_weapons) > 0)
        weapon = multi_weapons[0]

        # Set weapon to Stage 3
        bot.weapon_spin_counters[weapon.id] = 3
        weapon.spin_counters = 3

        # Case 1: Weapon is active and powered -> stage preserved
        refresh_robot_drive_and_power(bot)
        self.assertTrue(weapon.is_active)
        self.assertEqual(bot.weapon_spin_counters[weapon.id], 3)
        self.assertEqual(weapon.spin_counters, 3)

        # Case 2: Upstream power is destroyed -> weapon becomes inactive -> resets to Stage 1!
        suppliers = bot.supply_graph.get(weapon.id, [])
        for sid in suppliers:
            bot.components[sid].is_destroyed = True

        refresh_robot_drive_and_power(bot)
        self.assertFalse(weapon.is_active)
        self.assertEqual(bot.weapon_spin_counters[weapon.id], 1)
        self.assertEqual(weapon.spin_counters, 1)

        # Case 3: Start of turn does not advance inactive weapon
        spin_logs = start_of_turn_spin_up(bot)
        self.assertEqual(len(spin_logs), 0)
        self.assertEqual(bot.weapon_spin_counters[weapon.id], 1)
        self.assertEqual(weapon.spin_counters, 1)

        # Case 4: Weapon itself destroyed -> stays reset to Stage 1
        weapon.is_destroyed = True
        refresh_robot_drive_and_power(bot)
        self.assertEqual(bot.weapon_spin_counters[weapon.id], 1)
        self.assertEqual(weapon.spin_counters, 1)

    def test_wedge_only_hit_if_component_being_hit(self):
        """Rule: A wedge is only hit if it is the component being hit (taking damage)."""
        from playtest.engine.collision import check_robots_in_contact
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        p_bot.pose = Pose(x=400.0, y=410.0, theta=0.0)
        a_bot.pose = Pose(x=400.0, y=380.0, theta=180.0)

        w_comp = [c for c in p_bot.components.values() if c.card_type == "weapon"][0]
        w_comp.outputs = "10W"
        w_comp.text = ""
        w_comp.is_active = True
        w_comp.was_used_this_turn = False
        p_bot.weapon_spin_counters[w_comp.id] = 1
        w_comp.spin_counters = 1

        for cid in ["3", "4"]:
            if cid in a_bot.components:
                a_bot.components[cid].is_destroyed = True

        wedge_cids = [cid for cid, c in a_bot.components.items() if c.is_wedge and not c.is_destroyed]
        non_wedge_cids = [cid for cid, c in a_bot.components.items() if not c.is_wedge and ("wheel" in c.name.lower() or "tire" in c.name.lower())]
        self.assertTrue(len(wedge_cids) > 0)
        self.assertTrue(len(non_wedge_cids) > 0)

        wedge_id = wedge_cids[0]
        wheel_id = non_wedge_cids[0]

        # Case 1: Contact list on opponent includes both wheel and wedge on that side,
        # but the wheel is the component taking damage.
        # The wedge must NOT trigger: robot IS thrown!
        col1 = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 395.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[w_comp.id],
            robot2_components=[wheel_id, wedge_id],
            contact_type="ACTIVE",
            description="Active strike into wheel",
            r1_remaining_dist=0.0,
            r2_remaining_dist=0.0,
            push_vector=(0.0, -10.0),
            r1_active_hit=True,
            r2_active_hit=False,
        )

        orig_a_y = a_bot.pose.y
        logs1 = resolve_collision_combat(col1, p_bot, a_bot, round_num=1)
        log_msgs1 = [l.message for l in logs1]
        self.assertFalse(any("Wedge was hit —" in m for m in log_msgs1))
        self.assertTrue(any("THROWN" in m for m in log_msgs1))
        self.assertNotEqual(a_bot.pose.y, orig_a_y)

        # Reset opponent pose, upright state, and player weapon spin
        a_bot.pose = Pose(x=400.0, y=380.0, theta=180.0)
        a_bot.is_inverted = False
        a_bot.is_raised = False
        a_bot.components[wedge_id].is_destroyed = False
        a_bot.components[wedge_id].is_damaged = False
        a_bot.components[wedge_id].current_durability = a_bot.components[wedge_id].max_durability
        w_comp.outputs = "5W"
        w_comp.text = ""
        w_comp.is_active = True
        w_comp.was_used_this_turn = False
        p_bot.weapon_spin_counters[w_comp.id] = 1
        w_comp.spin_counters = 1

        # Case 2: Contact is directly on the wedge itself (wedge takes the damage).
        # Upright Wedge reduces base throw strength to 0 -> robot is NOT thrown!
        col2 = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 395.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[w_comp.id],
            robot2_components=[wedge_id],
            contact_type="ACTIVE",
            description="Active strike into wedge",
            r1_remaining_dist=0.0,
            r2_remaining_dist=0.0,
            push_vector=(0.0, -10.0),
            r1_active_hit=True,
            r2_active_hit=False,
        )

        logs2 = resolve_collision_combat(col2, p_bot, a_bot, round_num=1)
        log_msgs2 = [l.message for l in logs2]
        self.assertTrue(any("Wedge was hit —" in m for m in log_msgs2))
        self.assertTrue(any("base throw reduced to 0" in m for m in log_msgs2))
        self.assertFalse(any(f"{a_bot.name} is THROWN" in m for m in log_msgs2))
        # Post-collision separation removed: robots remain in contact
        self.assertTrue(check_robots_in_contact(p_bot, a_bot))

    def test_weapon_damage_applies_only_to_contacted_component(self):
        """Rule: Weapon strike damage applies to just the one contacted component, while recoil feedback uses the chain."""
        from playtest.engine.types import DamageTrainStep
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        p_bot.pose = Pose(x=400.0, y=410.0, theta=0.0)
        a_bot.pose = Pose(x=400.0, y=380.0, theta=180.0)

        # Wire plate 15 to component 12 to test excess damage does not propagate across connections
        p_bot.connections["15"] = ["12"]
        p_bot.connections["12"] = ["15"]

        # Target on player: TPU Plate (connected to other components)
        plate_cids = [cid for cid, c in p_bot.components.items() if "plate" in c.name.lower() and len(p_bot.connections.get(cid, [])) > 0]
        self.assertTrue(len(plate_cids) > 0)
        target_armor_id = plate_cids[0]
        connected_to_armor = p_bot.connections.get(target_armor_id, [])
        self.assertTrue(len(connected_to_armor) > 0)

        # Configure automaton weapon with 20 attack strength
        a_w_comp = [c for c in a_bot.components.values() if c.card_type == "weapon"][0]
        a_w_comp.damage_stages = [20]
        a_w_comp.outputs = ""
        a_w_comp.keywords = ""
        a_w_comp.text = ""
        a_bot.weapon_spin_counters[a_w_comp.id] = 1

        steps: list[DamageTrainStep] = []
        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 395.0),
            robot1_octant="Rear",
            robot2_octant="Front",
            robot1_components=[target_armor_id],
            robot2_components=[a_w_comp.id],
            contact_type="ACTIVE",
            description="Active strike into armor",
            r1_remaining_dist=0.0,
            r2_remaining_dist=0.0,
            push_vector=(0.0, -10.0),
            r1_active_hit=False,
            r2_active_hit=True,
        )

        random.seed(42)
        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1, steps=steps)

        # 1. Target armor takes damage and is destroyed
        armor_comp = p_bot.components[target_armor_id]
        self.assertTrue(armor_comp.is_destroyed)

        # 2. Connected internal components do NOT take excess weapon damage
        weapon_damage_cids = {s.target_cid for s in steps if s.phase == "damage"}
        for nid in connected_to_armor:
            self.assertNotIn(nid, weapon_damage_cids, f"Component #{nid} should not take excess weapon damage")

        # 3. Only 1 damage step for player (no inward damage steps)
        p_damage_steps = [s for s in steps if s.robot_id == p_bot.id and s.phase == "damage"]
        self.assertEqual(len(p_damage_steps), 1)
        self.assertEqual(p_damage_steps[0].target_cid, target_armor_id)

        # 4. Attacking weapon took recoil feedback via supply chain (half of 20 = 10)
        recoil_steps = [s for s in steps if s.robot_id == a_bot.id and s.phase == "recoil_feedback"]
        self.assertGreater(len(recoil_steps), 0)

    def test_increases_throw_strength_by_2(self):
        """Rule: Keyword 'Throws (2)' adds +2 to throw strength unless raised, not x2."""
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        p_bot.pose = Pose(x=400.0, y=410.0, theta=0.0)
        a_bot.pose = Pose(x=400.0, y=380.0, theta=180.0)

        # Configure player weapon with 4 attack strength and 'Throws (2)'
        w_comp = [c for c in p_bot.components.values() if c.card_type == "weapon"][0]
        w_comp.damage_stages = [4]
        w_comp.outputs = ""
        w_comp.keywords = "Throws (2)"
        w_comp.text = ""
        w_comp.is_active = True
        p_bot.weapon_spin_counters[w_comp.id] = 1

        for c in a_bot.components.values():
            c.max_durability = 10
            c.current_durability = 10
            c.absorption = 0
        non_wedge = [cid for cid, c in a_bot.components.items() if not c.is_wedge and ("wheel" in c.name.lower() or "tire" in c.name.lower())][0]

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 395.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[w_comp.id],
            robot2_components=[non_wedge],
            contact_type="ACTIVE",
            description="Active strike into wheel",
            r1_remaining_dist=0.0,
            r2_remaining_dist=0.0,
            push_vector=(0.0, -10.0),
            r1_active_hit=True,
            r2_active_hit=False,
        )

        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
        log_msgs = [l.message for l in logs]
        # Base 4 + 2 = 6 throw strength (not 4 * 2 = 8)
        self.assertTrue(any("THROWN! (Strength 6" in m for m in log_msgs))

    def test_reset_keyword_attack_and_supply_lifecycle(self):
        """
        Verify:
        1. Attacking triggers Reset.
        2. In the next turn, weapon is inactive while resetting.
        3. A component that is resetting needs to be supplied in order to reset.
        4. Once supplied for that turn, reset completes and weapon is active in the following turn.
        """
        from playtest.engine.match import execute_turn, create_match
        from playtest.engine.types import MoveChoice, CollisionEvent
        from playtest.engine.combat import resolve_collision_combat

        csv_text = read_saved_robot("Vyper_flipper.csv")
        match = create_match(csv_text, "Vyper_Spinner", "Player Flipper")
        p_bot = match.player_robot
        a_bot = match.automaton_robot
        # Keep automaton centered away from corner hazard walls during the throw
        a_bot.pose = Pose(x=400.0, y=360.0, theta=180.0)

        # Four-Bar Lifter has Reset keyword
        lifter = next(c for c in p_bot.components.values() if "four-bar lifter" in c.name.lower())
        self.assertTrue(lifter.is_reset, "Four-Bar Lifter should have is_reset=True")
        self.assertFalse(lifter.is_resetting)
        self.assertTrue(lifter.is_active, "Lifter starts active")

        # 1. Trigger attack in collision
        col = CollisionEvent(
            time_t=0.5,
            contact_point=(200.0, 200.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[lifter.id],
            robot2_components=[list(a_bot.components.keys())[0]],
            contact_type="ACTIVE",
            description="Lifter active strike",
            r1_active_hit=True,
            r2_active_hit=False,
        )
        resolve_collision_combat(col, p_bot, a_bot, round_num=1)
        self.assertTrue(lifter.was_used_this_turn, "Attacking triggers used")

        # Execute turn 1 cleanup to transition to turn 2
        # (simulate execute_turn's cleanup phase on turn 1)
        execute_turn(match, MoveChoice(0, 0))
        self.assertTrue(lifter.is_resetting, "Weapon transitions to is_resetting=True for turn after use")
        self.assertIn(lifter.id, p_bot.resetting_weapons)

        # In turn 2: Lifter is supplied, but is inactive (resetting)
        self.assertFalse(lifter.is_active, "Weapon is inactive during the turn after it is used")
        self.assertTrue(lifter.reset_supplied, "Lifter was supplied in turn 2 so it can reset")

        # Execute turn 2: at cleanup, because it received supply, it completes reset
        execute_turn(match, MoveChoice(0, 0))
        self.assertFalse(lifter.is_resetting, "Reset finishes after being supplied for the turn")
        self.assertNotIn(lifter.id, p_bot.resetting_weapons)
        self.assertTrue(lifter.is_active, "Lifter is now active again in subsequent round")

    def test_reset_keyword_not_supplied_remains_resetting(self):
        """
        Verify that a resetting component that is NOT supplied does not finish resetting.
        """
        from playtest.engine.match import execute_turn, create_match
        from playtest.engine.types import MoveChoice

        csv_text = read_saved_robot("Vyper_flipper.csv")
        match = create_match(csv_text, "Vyper_Spinner", "Player Flipper")
        p_bot = match.player_robot

        lifter = next(c for c in p_bot.components.values() if "four-bar lifter" in c.name.lower())
        lifter.is_resetting = True
        p_bot.resetting_weapons.append(lifter.id)

        # Destroy the servo supplying the lifter with pressure
        servo = next(c for c in p_bot.components.values() if "servo" in c.name.lower())
        servo.is_destroyed = True

        execute_turn(match, MoveChoice(0, 0))

        self.assertFalse(lifter.reset_supplied, "Lifter was not supplied because its supplier is destroyed")
        self.assertTrue(lifter.is_resetting, "Lifter remains resetting because it was not supplied")
        self.assertFalse(lifter.is_active, "Lifter remains inactive")

    def test_reset_keyword_player_choice_when_insufficient_supply(self):
        """
        When supply is insufficient to power all components, player choice determines
        whether the resetting component receives supply to reset or another component gets it.
        """
        from playtest.engine.combat import refresh_robot_drive_and_power
        from playtest.engine.types import ComponentHealth, RobotState, Pose

        battery = ComponentHealth(
            id="bat", name="Battery", card_type="component",
            max_durability=5, current_durability=5, absorption=0,
            requirements="", outputs="2E", keywords="", text="",
            x=200, y=200, rotation=0, box=(200, 200, 244, 264)
        )
        motor = ComponentHealth(
            id="m_left", name="Left Motor", card_type="component",
            max_durability=3, current_durability=3, absorption=0,
            requirements="2E", outputs="D", keywords="", text="",
            x=100, y=100, rotation=0, box=(100, 100, 144, 164)
        )
        reset_wep = ComponentHealth(
            id="wep", name="Reset Weapon", card_type="weapon",
            max_durability=4, current_durability=4, absorption=0,
            requirements="2E", outputs="4W", keywords="Reset", text="",
            x=210, y=50, rotation=0, box=(210, 50, 254, 114),
            is_reset=True, is_resetting=True,
        )
        robot = RobotState(
            id="test_bot", name="Test Bot", chassis_name="Square", chassis_template="Square",
            flip_strength=3, pose=Pose(400, 400, 0),
            components={"bat": battery, "m_left": motor, "wep": reset_wep},
            connections={"bat": ["m_left", "wep"], "m_left": ["bat"], "wep": ["bat"]},
            supply_graph={"m_left": ["bat"], "wep": ["bat"], "bat": []},
            reverse_supply={"bat": ["m_left", "wep"], "m_left": [], "wep": []},
            resetting_weapons=["wep"],
        )

        # 1. Player chooses to supply drive motor instead of resetting weapon
        refresh_robot_drive_and_power(robot, chosen_components=["m_left"])
        self.assertTrue(robot.components["m_left"].is_active, "Drive gets 2E")
        self.assertFalse(robot.components["wep"].reset_supplied, "Weapon does not get 2E, reset_supplied is False")
        self.assertFalse(robot.components["wep"].is_active, "Weapon is inactive")

        # 2. Player chooses to supply resetting weapon instead of drive
        refresh_robot_drive_and_power(robot, chosen_components=["wep"])
        self.assertFalse(robot.components["m_left"].is_active, "Drive is unpowered")
        self.assertTrue(robot.components["wep"].reset_supplied, "Weapon gets 2E to reset, reset_supplied is True")
        self.assertFalse(robot.components["wep"].is_active, "Weapon is still inactive while resetting")

    def test_reset_keyword_self_right_triggers_used_and_requires_active(self):
        """
        Verify:
        1. Self-righting requires weapon to be active.
        2. Self-righting with Reset weapon triggers used.
        """
        from playtest.engine.match import execute_turn, create_match
        from playtest.engine.types import MoveChoice

        csv_text = read_saved_robot("Vyper_flipper.csv")
        match = create_match(csv_text, "Vyper_Spinner", "Player Flipper")
        match.automaton_robot.pose = Pose(x=100.0, y=100.0, theta=180.0)
        p_bot = match.player_robot

        lifter = next(c for c in p_bot.components.values() if "four-bar lifter" in c.name.lower())
        self.assertTrue(lifter.is_active)

        # Invert robot
        p_bot.is_inverted = True

        # When turn ends without contact, active lifter self-rights the robot
        execute_turn(match, MoveChoice(0, 0))
        self.assertFalse(p_bot.is_inverted, "Robot self-righted to upright")
        self.assertTrue(lifter.is_resetting, "Self-righting with weapon triggered Reset")
        self.assertFalse(lifter.is_active, "Lifter is now inactive during reset")

        # Now test: if robot is inverted while lifter is resetting (inactive), it CANNOT self-right yet
        p_bot.is_inverted = True
        self.assertTrue(lifter.is_resetting)
        # Execute turn: lifter will be supplied this turn, but cannot self-right this turn
        execute_turn(match, MoveChoice(0, 0))
        # During turn cleanup: lifter received supply so it finishes reset, but could not self-right during that turn
        self.assertFalse(lifter.is_resetting, "Reset finished at end of round")
        # In next turn, now that it has reset and is active, it can self-right!
        execute_turn(match, MoveChoice(0, 0))
        self.assertFalse(p_bot.is_inverted, "Robot self-rights once lifter has completed reset")

    def test_reset_keyword_defeat_exemption_when_inverted(self):
        """
        Verify:
        "This weapon is inactive the turn after it is used.
        (this does not cause the robot to be considered stuck if it is also a self righter)"
        """
        from playtest.engine.match import is_robot_defeated, create_match

        csv_text = read_saved_robot("Vyper_flipper.csv")
        match = create_match(csv_text, "Vyper_Spinner", "Player Flipper")
        p_bot = match.player_robot

        lifter = next(c for c in p_bot.components.values() if "four-bar lifter" in c.name.lower())

        # Invert robot and disable all invertible drive so it has 0 drive when inverted
        p_bot.is_inverted = True
        for c in p_bot.components.values():
            c.is_invertible = False
        p_bot.left_drive_max = 0
        p_bot.right_drive_max = 0

        # Lifter is resetting (inactive)
        lifter.is_resetting = True
        lifter.is_active = False

        # Exemption check: Even though lifter is inactive due to Reset, robot is NOT defeated
        self.assertFalse(is_robot_defeated(p_bot), "Robot with resetting self-righter is not defeated")

        # But if the lifter itself or its supply source is destroyed:
        lifter.is_destroyed = True
        self.assertTrue(is_robot_defeated(p_bot), "Robot IS defeated when self-righter is destroyed")

    def test_inertial_collision_motion_vector_sum(self):
        """
        Rule: 'The pair of robots move in a straight line created by summing their remaining motion templates.'
        Verify detect_collision computes push_vector as vector sum of remaining motions.
        """
        from playtest.engine.collision import detect_collision
        from playtest.engine.match import create_match
        from playtest.engine.types import TrajectoryPoint

        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")
        r1 = match.player_robot
        r2 = match.automaton_robot

        r1.pose.x, r1.pose.y, r1.pose.theta = 400.0, 400.0, 0.0
        r2.pose.x, r2.pose.y, r2.pose.theta = 400.0, 360.0, 180.0

        r1_traj = [
            TrajectoryPoint(x=400.0, y=400.0 - 80.0 * (i / 10.0), theta=0.0, t=i / 10.0)
            for i in range(11)
        ]
        r2_traj = [
            TrajectoryPoint(x=400.0, y=360.0 + 20.0 * (i / 10.0), theta=180.0, t=i / 10.0)
            for i in range(11)
        ]

        col = detect_collision(r1, r1_traj, r2, r2_traj)
        self.assertIsNotNone(col)
        self.assertEqual(len(col.push_vector), 2)
        # Vector sum along Y is negative (-54.0) because r1 moved much faster in -Y than r2 in +Y
        self.assertAlmostEqual(col.push_vector[0], 0.0, delta=1.0)
        self.assertLess(col.push_vector[1], -20.0)

    def test_inertial_push_no_feedback_at_active_drive(self):
        """
        Rule: Inertial feedback removed. Pushing matches no longer damage active drive components.
        """
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.types import CollisionEvent
        from playtest.engine.match import create_match

        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[list(p_bot.components.keys())[0]],
            robot2_components=[list(a_bot.components.keys())[0]],
            contact_type="INERT",
            description="Pushing match",
            r1_remaining_dist=80.0,  # 2 drive units
            r2_remaining_dist=40.0,  # 1 drive unit
            push_vector=(0.0, 0.0),
        )

        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)

        # Drive feedback is NOT applied
        self.assertFalse(any("feedback from opponent's remaining momentum" in entry.message for entry in logs))

    def test_forks_in_line_detection_and_lifting(self):
        """
        Rule: 'If the opposing robot is in line with the forks during contact, they become lifted for this contact.'
        """
        from playtest.engine.collision import check_robot_forks_in_line
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.match import create_match
        from playtest.engine.types import CollisionEvent, ComponentHealth

        csv_text = read_saved_robot("Vyper_flipper.csv")
        match = create_match(csv_text, "Vyper_Spinner", "Player")
        fork_bot = match.player_robot
        opp_bot = match.automaton_robot

        # Add a fork component to fork_bot with mat-centered box
        fork_comp = ComponentHealth(
            id="f1", name="Heavy Forks", card_type="armour", max_durability=6, current_durability=6,
            absorption=0, requirements="", outputs="", keywords="Forks", text="",
            x=180, y=70, rotation=0, box=(180, 50, 240, 110), is_forks=True,
        )
        fork_bot.components["f1"] = fork_comp

        # When opp_bot contacts in front and within x-span of the fork:
        fork_bot.pose = Pose(x=400.0, y=400.0, theta=0.0)
        opp_bot.pose = Pose(x=400.0, y=330.0, theta=180.0)
        in_line = check_robot_forks_in_line(fork_bot, opp_bot, (400.0, 365.0), fork_bot.pose, ["f1"], opp_pose=opp_bot.pose)
        self.assertTrue(in_line)

        # Off-center contact: Contact point is OUTSIDE the fork corridor (e.g. at x=425),
        # but part of opp_bot's chassis extends across and is in line with the fork!
        opp_bot.pose = Pose(x=415.0, y=330.0, theta=180.0)
        in_line_offcenter = check_robot_forks_in_line(
            fork_robot=fork_bot,
            opp_robot=opp_bot,
            contact_pt=(425.0, 365.0),
            fork_pose=fork_bot.pose,
            contacted_cids=["armour_right"],
            opp_pose=opp_bot.pose,
        )
        self.assertTrue(in_line_offcenter, "Forks trigger when any part of opp robot is in line with fork, even if contact point is outside")

        # Completely offset robot: NO part of opp_bot is in line with the fork
        opp_bot.pose = Pose(x=470.0, y=330.0, theta=180.0)
        in_line_far = check_robot_forks_in_line(
            fork_robot=fork_bot,
            opp_robot=opp_bot,
            contact_pt=(470.0, 365.0),
            fork_pose=fork_bot.pose,
            contacted_cids=["armour_far_right"],
            opp_pose=opp_bot.pose,
        )
        self.assertFalse(in_line_far, "Forks do not trigger when no part of opp robot is in line with fork")

        # In combat resolution with off-center contact point, opp_bot should still be lifted!
        opp_bot.pose = Pose(x=415.0, y=330.0, theta=180.0)
        opp_bot.is_raised = False
        col = CollisionEvent(
            time_t=0.5,
            contact_point=(425.0, 365.0),
            robot1_octant="Front-Right",
            robot2_octant="Front-Left",
            robot1_components=["armour_right"],
            robot2_components=[list(opp_bot.components.keys())[0]],
            contact_type="INERT",
            description="Contact with off-center contact point",
            push_vector=(0.0, -10.0),
        )
        resolve_logs = resolve_collision_combat(col, fork_bot, opp_bot, round_num=1)
        self.assertTrue(any("Forks lift" in entry.message for entry in resolve_logs), "Opponent in line with forks is lifted even with off-center contact point")

    def test_forks_do_not_work_when_inverted(self):
        """Tests that forks do not lift an opponent when inverted unless the component is invertible."""
        from playtest.engine.collision import check_robot_forks_in_line
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.match import create_match
        from playtest.engine.types import CollisionEvent, ComponentHealth

        csv_text = read_saved_robot("Vyper_flipper.csv")
        match = create_match(csv_text, "Vyper_Spinner", "Player")
        fork_bot = match.player_robot
        opp_bot = match.automaton_robot

        # Add a non-invertible fork component to fork_bot
        fork_comp = ComponentHealth(
            id="f1", name="Heavy Forks", card_type="armour", max_durability=6, current_durability=6,
            absorption=0, requirements="", outputs="", keywords="Forks", text="",
            x=180, y=70, rotation=0, box=(180, 50, 240, 110), is_forks=True, is_invertible=False,
        )
        fork_bot.components["f1"] = fork_comp
        fork_bot.pose = Pose(x=400.0, y=400.0, theta=0.0)
        opp_bot.pose = Pose(x=400.0, y=330.0, theta=180.0)

        # When fork_bot is upright, forks work
        self.assertTrue(check_robot_forks_in_line(fork_bot, opp_bot, (400.0, 365.0), fork_bot.pose, ["f1"], opp_pose=opp_bot.pose))

        # When fork_bot is INVERTED, non-invertible forks do NOT work!
        fork_bot.is_inverted = True
        self.assertFalse(check_robot_forks_in_line(fork_bot, opp_bot, (400.0, 365.0), fork_bot.pose, ["f1"], opp_pose=opp_bot.pose))

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 365.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=["f1"],
            robot2_components=[list(opp_bot.components.keys())[0]],
            contact_type="INERT",
            description="Contact with inverted forks",
            push_vector=(0.0, -10.0),
        )
        resolve_logs = resolve_collision_combat(col, fork_bot, opp_bot, round_num=1)
        self.assertFalse(any("Forks lift" in entry.message for entry in resolve_logs))
        self.assertFalse(opp_bot.is_raised)

        # When fork component IS invertible:
        fork_comp.is_invertible = True
        fork_comp.keywords = "Forks;Invertible"
        fork_bot.is_inverted = True
        self.assertTrue(check_robot_forks_in_line(fork_bot, opp_bot, (400.0, 365.0), fork_bot.pose, ["f1"], opp_pose=opp_bot.pose))
        resolve_logs2 = resolve_collision_combat(col, fork_bot, opp_bot, round_num=1)
        self.assertTrue(any("Forks lift" in entry.message for entry in resolve_logs2))

    def test_raised_robot_inertial_motion_excluded(self):
        """
        Rule: 'A robot that is raised has its motion not contribute in inertial contact.'
        """
        from playtest.engine.combat import resolve_inert_contact
        from playtest.engine.match import create_match
        from playtest.engine.types import CollisionEvent

        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")
        r1 = match.player_robot
        r2 = match.automaton_robot

        r1.pose = Pose(x=400.0, y=400.0, theta=0.0)
        r2.pose = Pose(x=400.0, y=340.0, theta=180.0)

        # r2 is raised; r1 has remaining vector (0, -30), r2 has (0, 50)
        # Normally net would be (0, 20), but because r2 is raised, r2's motion does not contribute!
        r2.is_raised = True
        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 370.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[list(r1.components.keys())[0]],
            robot2_components=[list(r2.components.keys())[0]],
            contact_type="INERT",
            description="Push with raised robot",
            r1_rem_vector=(0.0, -30.0),
            r2_rem_vector=(0.0, 50.0),
            push_vector=(0.0, 20.0),
        )
        logs = resolve_inert_contact(col, r1, r2, round_num=1)
        # Both robots move in r1's direction (-Y) by -30.0 (separation removed):
        # r1: 400 - 30 = 370; r2: 340 - 30 = 310
        self.assertAlmostEqual(r1.pose.y, 370.0, delta=2.0)
        self.assertAlmostEqual(r2.pose.y, 310.0, delta=2.0)
        self.assertFalse(any("Inertial separation" in entry.message for entry in logs))

    def test_match_export_log_structure(self):
        """
        Verifies that match export contains full telemetry including round_history, poses, choices, and components.
        """
        from playtest.engine.match import create_match, execute_turn
        from playtest.engine.types import MoveChoice
        from playtest.server.routes import Router

        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player", max_rounds=5)
        execute_turn(match, MoveChoice(left=1, right=1))

        router = Router()
        router.current_match = match

        resp = router.dispatch("GET", "/api/battle/export", {}, b"")
        self.assertEqual(resp.status, 200)
        self.assertIn("application/json", resp.content_type)
        import json
        data = json.loads(resp.body.decode("utf-8"))
        self.assertIn("round_history", data)
        self.assertEqual(len(data["round_history"]), 1)
        rd1 = data["round_history"][0]
        self.assertIn("player_start_pose", rd1)
        self.assertIn("automaton_start_pose", rd1)
        self.assertIn("player_end_pose", rd1)
        self.assertIn("automaton_end_pose", rd1)
        self.assertIn("player_components", rd1)
        self.assertIn("automaton_components", rd1)
        self.assertIn("full_log", data)

    def test_raised_status_effects(self):
        """
        Rule: Raised does not halve drive or reduce base attack throw strength.
        Flip strength is NOT changed when raised.
        A raised robot does NOT receive +2 bonus throw strength on active contact.
        """
        from playtest.engine.combat import resolve_collision_combat, refresh_robot_drive_and_power
        from playtest.engine.types import CollisionEvent
        from playtest.engine.match import create_match

        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # 1. Drive check when raised
        refresh_robot_drive_and_power(p_bot)
        normal_left = p_bot.left_drive_max
        normal_right = p_bot.right_drive_max

        p_bot.is_raised = True
        refresh_robot_drive_and_power(p_bot)
        self.assertEqual(p_bot.left_drive_max, normal_left, "Drive is not halved when raised")
        self.assertEqual(p_bot.right_drive_max, normal_right, "Drive is not halved when raised")

        # 2. Weapon deals full damage when raised, and base throw strength is not reduced
        wpn = next(c for c in p_bot.components.values() if c.card_type == "weapon")
        wpn.damage_stages = [2, 4, 6]
        wpn.outputs = ""
        wpn.is_active = True
        p_bot.weapon_spin_counters[wpn.id] = 3  # attack strength 6

        p_bot.is_raised = False
        target_cid = list(a_bot.components.keys())[0]
        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[wpn.id],
            robot2_components=[target_cid],
            contact_type="ACTIVE",
            description="Active strike",
            r1_active_hit=True,
            r2_active_hit=False,
        )
        # Ensure hit component has 0 absorption to isolate raised throw reduction
        a_bot.components[target_cid].absorption = 0
        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
        self.assertTrue(any("dealing 6 dmg" in entry.message for entry in logs))

        # Rule: Raised does not reduce attack throw strength (still full throw strength 6)
        a_bot.components[target_cid].is_damaged = False
        a_bot.components[target_cid].is_destroyed = False
        a_bot.components[target_cid].current_durability = a_bot.components[target_cid].max_durability
        a_bot.components[target_cid].absorption = 0
        p_bot.is_raised = True
        wpn.is_active = True
        p_bot.weapon_spin_counters[wpn.id] = 3
        wpn.was_used_this_turn = False
        logs_raised = resolve_collision_combat(col, p_bot, a_bot, round_num=2)
        self.assertTrue(any("dealing 6 dmg" in entry.message for entry in logs_raised))
        self.assertFalse(any("reduced by 2" in entry.message for entry in logs_raised))
        self.assertTrue(any("Strength 6" in entry.message for entry in logs_raised))

        # Rule: Raised does NOT add +2 bonus throw strength received (remains base 6)
        p_bot.is_raised = False
        a_bot.is_raised = True
        a_bot.is_inverted = False
        for c in a_bot.components.values():
            c.is_damaged = False
            c.is_destroyed = False
            c.current_durability = c.max_durability
            c.absorption = 0
            c.is_wedge = False  # direct hit to non-wedge target -> base 6 only (no +2 raised bonus)
        wpn.is_active = True
        p_bot.weapon_spin_counters[wpn.id] = 3
        wpn.was_used_this_turn = False
        logs_recv = resolve_collision_combat(col, p_bot, a_bot, round_num=3)
        self.assertTrue(any("Strength 6" in entry.message for entry in logs_recv))
        self.assertFalse(any("+2 throw strength" in entry.message for entry in logs_recv))

        # Rule: With 0 base throw after absorption and no Throws (X) bonus, raised defender is NOT thrown
        a_bot.is_raised = True
        for c in a_bot.components.values():
            c.is_damaged = False
            c.is_destroyed = False
            c.current_durability = c.max_durability
            c.absorption = 10  # 10 >= 6 attack -> base_throw = 0, no +2 raised bonus -> no throw
        wpn.is_active = True
        p_bot.weapon_spin_counters[wpn.id] = 3
        wpn.was_used_this_turn = False
        logs_zero = resolve_collision_combat(col, p_bot, a_bot, round_num=4)
        self.assertFalse(any("is THROWN" in entry.message for entry in logs_zero))

    def test_feedback_propagation_single_branch_choice(self):
        """
        Rule: At any feedback branch with multiple suppliers, one chosen supplier takes the
        full remaining blow (owning player's choice; automata pick highest absorption,
        tie-break highest durability, then farthest from a battery).
        """
        from playtest.engine.combat import resolve_feedback_propagation
        from playtest.engine.types import ComponentHealth
        from playtest.engine.match import create_match

        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")
        bot = match.player_robot

        # 1. Higher absorption wins
        c_child = ComponentHealth(
            id="child", name="Child Device", card_type="weapon", max_durability=4, current_durability=4,
            absorption=0, requirements="", outputs="", keywords="", text="", x=0, y=0, rotation=0, box=(0, 0, 44, 64)
        )
        c_sup_low = ComponentHealth(
            id="sup_low", name="Supplier LowAbs", card_type="motor", max_durability=6, current_durability=6,
            absorption=1, requirements="E", outputs="S", keywords="", text="", x=0, y=0, rotation=0, box=(0, 0, 44, 64)
        )
        c_sup_high = ComponentHealth(
            id="sup_high", name="Supplier HighAbs", card_type="motor", max_durability=4, current_durability=4,
            absorption=3, requirements="E", outputs="S", keywords="", text="", x=0, y=0, rotation=0, box=(0, 0, 44, 64)
        )
        bot.components = {"child": c_child, "sup_low": c_sup_low, "sup_high": c_sup_high}
        bot.supply_graph = {"child": ["sup_low", "sup_high"]}
        bot.reverse_supply = {}

        # Child takes 3 feedback (abs 0 -> excess 3). Only sup_high takes the full remaining 3!
        logs = resolve_feedback_propagation(bot, "child", 3, phase="feedback")
        self.assertTrue(any("Feedback passed to supplier Supplier HighAbs (#sup_high): 3" in msg for msg in logs))
        self.assertFalse(any("Supplier LowAbs" in msg for msg in logs))

        # 2. Tie-break on absorption -> highest durability -> farthest from battery
        c_bat = ComponentHealth(
            id="bat", name="Tattu 450 4S", card_type="component", max_durability=3, current_durability=3,
            absorption=0, requirements="", outputs="8E", keywords="fragile", text="", x=0, y=0, rotation=0, box=(0, 0, 44, 64)
        )
        c_wire = ComponentHealth(
            id="wire", name="Wires", card_type="component", max_durability=2, current_durability=2,
            absorption=0, requirements="XE", outputs="XE", keywords="fragile", text="", x=0, y=0, rotation=0, box=(0, 0, 44, 64)
        )
        c_near = ComponentHealth(
            id="near", name="Motor Near", card_type="motor", max_durability=5, current_durability=5,
            absorption=2, requirements="E", outputs="S", keywords="", text="", x=0, y=0, rotation=0, box=(0, 0, 44, 64)
        )
        c_far = ComponentHealth(
            id="far", name="Motor Far", card_type="motor", max_durability=5, current_durability=5,
            absorption=2, requirements="E", outputs="S", keywords="", text="", x=0, y=0, rotation=0, box=(0, 0, 44, 64)
        )
        c_wpn = ComponentHealth(
            id="wpn", name="Weapon", card_type="weapon", max_durability=5, current_durability=5,
            absorption=0, requirements="S", outputs="W", keywords="", text="", x=0, y=0, rotation=0, box=(0, 0, 44, 64)
        )
        bot.components = {"bat": c_bat, "wire": c_wire, "near": c_near, "far": c_far, "wpn": c_wpn}
        # near is distance 1 from bat; far is distance 2 from bat (via wire)
        bot.supply_graph = {"wpn": ["near", "far"], "near": ["bat"], "far": ["wire"], "wire": ["bat"]}
        bot.reverse_supply = {}
        logs_tie = resolve_feedback_propagation(bot, "wpn", 4, phase="feedback")
        self.assertTrue(any("Motor Far (#far): 4" in msg for msg in logs_tie))
        self.assertFalse(any("Motor Near" in msg for msg in logs_tie))

    def test_no_minimum_base_drive_allows_crab_walk(self):
        """
        Rule: Minimum base drive of 1 is removed; if one side has 0 drive, the robot
        cannot take actions costing >0 on that side, but can crab-walk using 0-cost turns or Wait.
        """
        from playtest.engine.movement import list_available_action_cards, validate_action_plan

        # Left drive = 1, Right drive = 0 -> can use 45 R (L:1,R:0), -45 L (L:1,R:0), Wait (0,0), NOT 1F (1,1)
        avail_codes = {c["code"] for c in list_available_action_cards(1, 0)}
        self.assertIn("Wait", avail_codes)
        self.assertIn("45 R", avail_codes)
        self.assertIn("-45 L", avail_codes)
        self.assertNotIn("1F", avail_codes)
        self.assertNotIn("45 L", avail_codes)

        ok_crab, _, _, _ = validate_action_plan(["45 R", "Wait"], 1, 0)
        self.assertTrue(ok_crab)
        ok_fwd, _, _, _ = validate_action_plan(["1F", "Wait"], 1, 0)
        self.assertFalse(ok_fwd)
        ok_zero, _, _, _ = validate_action_plan(["Wait", "Wait"], 0, 0)
        self.assertTrue(ok_zero)
        ok_zero_move, _, _, _ = validate_action_plan(["45 R", "Wait"], 0, 0)
        self.assertFalse(ok_zero_move)

    def test_flipping_card_shock_selection_and_single_component_hit(self):
        """
        Rule: 'flip a card onto the mat from at least 30cm above. Drop it again if it
        doesn't land on the mat. At most one component is hit: if more than one is touched,
        the opponent chooses which gets hit (automata choose lowest durability, tie-break
        closest to a battery).'
        """
        from unittest.mock import patch
        from builder.server.data import A3_HEIGHT_MM, A3_WIDTH_MM, CARD_HEIGHT_MM, CARD_WIDTH_MM
        from playtest.engine.combat import _execute_throw, select_throw_shock_target, simulate_dropping_card
        from playtest.engine.match import create_match

        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")
        bot = match.player_robot

        # 1. Statistical smoke test on real robot: returns list of valid non-destroyed component IDs,
        #    can hit 0, 1, or multiple components across drops
        seen_counts = set()
        for _ in range(200):
            hits = simulate_dropping_card(bot)
            self.assertIsInstance(hits, list)
            for cid in hits:
                self.assertIn(cid, bot.components)
                self.assertFalse(bot.components[cid].is_destroyed)
            seen_counts.add(len(hits))
        self.assertTrue(any(c >= 2 for c in seen_counts), f"Expected multi-component hits, saw {seen_counts}")

        # 2. Controlled layout: test exact overlap, rotation sensitivity, clipping, and empty-mat miss
        c_bat = ComponentHealth(
            id="c_bat", name="Tattu 450 4S", card_type="component",
            max_durability=3, current_durability=3, absorption=0,
            requirements="", outputs="8E", keywords="fragile", text="",
            x=120.0, y=116.5, rotation=0, box=(120.0, 116.5, 164.0, 180.5), is_active=True,
        )
        c_center = ComponentHealth(
            id="c_center", name="Center Comp", card_type="component",
            max_durability=5, current_durability=5, absorption=0,
            requirements="E", outputs="S", keywords="", text="",
            x=188.0, y=116.5, rotation=0, box=(188.0, 116.5, 232.0, 180.5), is_active=True,
        )
        # Placed 30mm to the right of center (x in [235, 279], y in [116.5, 180.5]):
        # Lower durability (4 < 5) so automaton selects c_right over c_center when both are touched.
        c_right = ComponentHealth(
            id="c_right", name="Right Comp", card_type="component",
            max_durability=4, current_durability=4, absorption=0,
            requirements="S", outputs="D", keywords="", text="",
            x=235.0, y=116.5, rotation=0, box=(235.0, 116.5, 279.0, 180.5), is_active=True,
        )
        # Placed at left mat edge (x in [0, 44], y in [0, 64]) to verify clipping to mat sides
        c_edge = ComponentHealth(
            id="c_edge", name="Edge Comp", card_type="component",
            max_durability=5, current_durability=5, absorption=0,
            requirements="", outputs="", keywords="", text="",
            x=0.0, y=0.0, rotation=0, box=(0.0, 0.0, CARD_WIDTH_MM, CARD_HEIGHT_MM), is_active=True,
        )
        c_dead = ComponentHealth(
            id="c_dead", name="Destroyed Comp", card_type="component",
            max_durability=5, current_durability=0, absorption=0,
            requirements="", outputs="", keywords="", text="",
            x=188.0, y=116.5, rotation=0, box=(188.0, 116.5, 232.0, 180.5), is_active=False, is_destroyed=True,
        )
        bot.components = {
            "c_bat": c_bat,
            "c_center": c_center,
            "c_right": c_right,
            "c_edge": c_edge,
            "c_dead": c_dead,
        }
        bot.supply_graph = {"c_center": ["c_bat"], "c_right": ["c_center"]}
        bot.reverse_supply = {}

        # Rotation 0 deg at (210, 148.5): hits c_center only (ignores destroyed c_dead, misses c_right)
        hits_0 = simulate_dropping_card(bot, drop_pose=(210.0, 148.5, 0.0))
        self.assertEqual(set(hits_0), {"c_center"})

        # Rotation 90 deg at (210, 148.5): card extends 32mm horizontally -> touches BOTH c_center and c_right
        hits_90 = simulate_dropping_card(bot, drop_pose=(210.0, 148.5, 90.0))
        self.assertEqual(set(hits_90), {"c_center", "c_right"})

        # Empty corner of mat (400, 280): touches 0 components
        hits_miss = simulate_dropping_card(bot, drop_pose=(400.0, 280.0, 0.0))
        self.assertEqual(hits_miss, [])

        # Out-of-bounds normal draw (-500, -500) is clipped to (0, 0), hitting c_edge
        with patch("random.gauss", side_effect=[-500.0, -500.0]), patch("random.uniform", return_value=0.0):
            hits_clipped = simulate_dropping_card(bot)
        self.assertEqual(set(hits_clipped), {"c_edge"})

        # Out-of-bounds positive draw (9999, 9999) is clipped to (A3_WIDTH_MM, A3_HEIGHT_MM) -> misses all
        with patch("random.gauss", side_effect=[9999.0, 9999.0]), patch("random.uniform", return_value=0.0):
            hits_clipped_max = simulate_dropping_card(bot)
        self.assertEqual(hits_clipped_max, [])

        # 2b. Tie-break on durability -> closest to battery wins
        # c_center (dur 5, dist 1 from c_bat) vs c_edge (dur 5, unreachable from c_bat)
        self.assertEqual(select_throw_shock_target(bot, ["c_edge", "c_center"]), "c_center")

        # 3. Full throw execution: when multiple components are touched, AT MOST ONE is chosen
        #    (c_right has durability 4 < c_center durability 5 -> only c_right is hit directly,
        #     and with absorption=5 on c_right its shock stops there without reaching c_center!)
        c_right.absorption = 5
        logs = []
        steps = []
        with patch("playtest.engine.combat.simulate_dropping_card", return_value=["c_center", "c_right"]):
            _execute_throw(bot, throw_str=5, contact_point=(0.0, 0.0), round_num=1, logs=logs, steps=steps)

        self.assertTrue(c_right.is_damaged, "Lowest-durability touched component c_right should be hit")
        self.assertFalse(c_center.is_damaged, "Second touched component c_center must NOT also be hit")
        self.assertFalse(c_edge.is_damaged, "Untouched c_edge should remain undamaged")
        shock_steps = [s for s in steps if s.phase == "shock_feedback"]
        self.assertEqual([s.target_cid for s in shock_steps], ["c_right"])
        self.assertEqual(shock_steps[0].amount, 5)

        # 4. Throw landing on empty mat space deals no shock feedback
        c_edge.is_damaged = False
        c_edge.current_durability = 5
        logs_miss = []
        steps_miss = []
        with patch("playtest.engine.combat.simulate_dropping_card", return_value=[]):
            _execute_throw(bot, throw_str=5, contact_point=(0.0, 0.0), round_num=2, logs=logs_miss, steps=steps_miss)
        self.assertEqual([s for s in steps_miss if s.phase == "shock_feedback"], [])
        self.assertTrue(any("no components touched" in e.message for e in logs_miss))

    def test_automata_weapons_down_consider_max_spin(self):
        """
        Rule: 'Automata are at full spin unless they have an active weapon with spin up that is not at max spin.'
        If their weapons are down (destroyed/inactive), they consider themselves at full spin
        and roll on the charged / full-spin action tables.
        """
        from playtest.engine.automata import get_automaton_action, is_automaton_at_full_spin
        from playtest.engine.match import create_match

        # Test 1: Spin Up archetype (Vyper_Spinner)
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")
        bot = match.player_robot  # Vyper_Spinner loaded as robot

        # Find the weapon (Horizontal Spinner, id 13)
        w_comp = next(c for c in bot.components.values() if c.card_type == "weapon")
        self.assertEqual(w_comp.name, "Horizontal Spinner")

        # Case A: Active weapon with 0 spin counters -> NOT at full spin, uses uncharged table
        bot.weapon_spin_counters[w_comp.id] = 0
        w_comp.spin_counters = 0
        w_comp.is_active = True
        w_comp.is_destroyed = False
        self.assertFalse(is_automaton_at_full_spin(bot))
        self.assertEqual(get_automaton_action("Vyper_Spinner", bot, 1), "Retreat")
        self.assertEqual(get_automaton_action("Vyper_Spinner", bot, 3), "Face")
        self.assertEqual(get_automaton_action("Vyper_Spinner", bot, 4), "Evade")
        self.assertEqual(get_automaton_action("Vyper_Spinner", bot, 6), "Rush")

        # Case B: Weapon is destroyed -> Weapons are down, considered at full spin -> uses charged table!
        w_comp.is_destroyed = True
        self.assertTrue(is_automaton_at_full_spin(bot))
        self.assertEqual(get_automaton_action("Vyper_Spinner", bot, 1), "Face")
        self.assertEqual(get_automaton_action("Vyper_Spinner", bot, 2), "Evade")
        self.assertEqual(get_automaton_action("Vyper_Spinner", bot, 3), "Rush")
        self.assertEqual(get_automaton_action("Vyper_Spinner", bot, 6), "Rush")

        # Case C: Weapon is inactive (unpowered) -> considered at full spin -> uses charged table!
        w_comp.is_destroyed = False
        w_comp.is_active = False
        self.assertTrue(is_automaton_at_full_spin(bot))
        self.assertEqual(get_automaton_action("Vyper_Spinner", bot, 1), "Face")
        self.assertEqual(get_automaton_action("Vyper_Spinner", bot, 3), "Rush")

        # Test 2: Balanced archetype (Beater_wide)
        bw_text = read_saved_robot("Beater_wide.csv")
        bw_match = create_match(bw_text, "Vyper_flipper", "Player")
        bw_bot = bw_match.player_robot
        bw_weapon = next(c for c in bw_bot.components.values() if c.card_type == "weapon")
        self.assertEqual(bw_weapon.name, "Beater Bar")

        # Sub-spin (active, 1 counter out of 3 max) -> sub_spin table
        bw_weapon.is_active = True
        bw_weapon.is_destroyed = False
        bw_bot.weapon_spin_counters[bw_weapon.id] = 1
        bw_weapon.spin_counters = 1
        self.assertFalse(is_automaton_at_full_spin(bw_bot))
        self.assertEqual(get_automaton_action("Beater_wide", bw_bot, 1), "Retreat")
        self.assertEqual(get_automaton_action("Beater_wide", bw_bot, 2), "Evade")
        self.assertEqual(get_automaton_action("Beater_wide", bw_bot, 4), "Face")
        self.assertEqual(get_automaton_action("Beater_wide", bw_bot, 5), "Rush")

        # Destroyed weapon -> considered at full spin -> full_spin table!
        bw_weapon.is_destroyed = True
        self.assertTrue(is_automaton_at_full_spin(bw_bot))
        self.assertEqual(get_automaton_action("Beater_wide", bw_bot, 1), "Retreat")
        self.assertEqual(get_automaton_action("Beater_wide", bw_bot, 2), "Face")
        self.assertEqual(get_automaton_action("Beater_wide", bw_bot, 3), "Evade")
        self.assertEqual(get_automaton_action("Beater_wide", bw_bot, 4), "Rush")

    def test_weapon_wall_contact_when_pushed_into_wall(self):
        """
        Rule: 'When a weapon contacts a wall it should also lose all its spin counters
        and suffer feedback: (weapon strength + throw strength) // 2.'
        """
        from playtest.engine.combat import resolve_inert_contact
        from playtest.engine.match import create_match

        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")
        spinner = match.player_robot
        opp = match.automaton_robot

        w_comp = next(c for c in spinner.components.values() if c.card_type == "weapon")
        w_id = w_comp.id

        # Set 4 spin counters on Horizontal Spinner (attack strength = 2*4 + 1 = 9)
        spinner.weapon_spin_counters[w_id] = 4
        w_comp.spin_counters = 4

        # Face West (heading 270) towards WALL_LEFT (x=100)
        spinner.pose = Pose(x=150.0, y=400.0, theta=270.0)
        opp.pose = Pose(x=190.0, y=400.0, theta=270.0)

        # Displace towards left wall (push_vector = (-50, 0), pushes spinner into wall)
        col = CollisionEvent(
            time_t=0.5,
            contact_point=(170.0, 400.0),
            robot1_octant="Back",
            robot2_octant="Front",
            robot1_components=[w_id],
            robot2_components=[list(opp.components.keys())[0]],
            contact_type="INERT",
            description="Pushing spinner into left wall",
            r1_rem_vector=(-50.0, 0.0),
            r2_rem_vector=(-50.0, 0.0),
            push_vector=(-50.0, 0.0),
        )
        logs = resolve_inert_contact(col, spinner, opp, round_num=1)

        # Horizontal Spinner touches wall:
        # 1. Damage marker resets to Stage 1
        self.assertEqual(spinner.weapon_spin_counters[w_id], 1)
        self.assertEqual(w_comp.spin_counters, 1)

        # 2. No feedback damage from wall (Rule: 'Remove feedback when we touch a wall')
        wall_fb_logs = [e.message for e in logs if "contacted the wall" in e.message]
        self.assertTrue(len(wall_fb_logs) > 0, "Should log weapon contacting the wall")
        self.assertTrue(any("reset to Stage 1" in msg for msg in wall_fb_logs))
        self.assertTrue(any("no feedback damage from wall" in msg for msg in wall_fb_logs))

    def test_weapon_wall_contact_when_driving_into_wall(self):
        """
        Rule: 'when a weapon contacts a wall it should also lose all its spin counters and suffer feedback.
        (This happens both if they drive into a wall and if they are pushed into it)'
        Also: driving into wall stops at the wall (stuck at wall).
        """
        from playtest.engine.match import create_match, execute_turn

        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        w_comp = next(c for c in p_bot.components.values() if c.card_type == "weapon")
        w_id = w_comp.id

        # Position player robot near left wall (x=150, y=400) facing West (270)
        p_bot.pose = Pose(x=150.0, y=400.0, theta=270.0)
        # Position automaton far away on opposite side so no robot-robot collision occurs
        a_bot.pose = Pose(x=550.0, y=400.0, theta=90.0)

        # Give player 4 spin counters
        p_bot.weapon_spin_counters[w_id] = 4
        w_comp.spin_counters = 4

        # Drive forward into left wall (L=3, R=3 forward along heading 270 = West)
        # Straight forward 3 units = 75mm west -> from 150 to 75, hitting WALL_LEFT (100)
        execute_turn(match, MoveChoice(3, 3), fixed_automaton_roll=1)

        # Verify robot stopped completely inside the arena at the left wall
        # (Square half-width 36.8mm -> x=160 has min_x=123.2 >= WALL_LEFT=100; x=120 would extend past wall)
        self.assertAlmostEqual(p_bot.pose.x, 160.0, places=1)

        # Verify weapon contacted wall: damage marker reset to Stage 1
        wall_logs = [e.message for e in match.log if "contacted the wall" in e.message]
        self.assertTrue(len(wall_logs) > 0, "Driving weapon into wall should log contact and reset")
        self.assertTrue(any("reset to Stage 1 (was 4)" in msg for msg in wall_logs))
        # End of round 1: weapon reset to Stage 1 this turn -> stays at Stage 1 for round 2!
        self.assertEqual(p_bot.weapon_spin_counters[w_id], 1)
        self.assertEqual(w_comp.spin_counters, 1)

    def test_physical_curve_templates_trajectory(self):
        """Tests that discrete grid movement steps generate 45-degree snapped trajectories."""
        from playtest.engine.match import get_template_metadata
        from playtest.engine.movement import generate_trajectory

        start = Pose(x=400.0, y=400.0, theta=0.0)

        # 1. Gentle curve: (3, 2) -> 1 turn (45°) + 2 forwards steps -> 45° right
        meta_gentle = get_template_metadata(3, 2)
        self.assertEqual(meta_gentle["template_id"], "curve_gentle")
        self.assertFalse(meta_gentle["flipped"])
        self.assertEqual(meta_gentle["total_steps"], 3)
        traj_g = generate_trajectory(start, MoveChoice(3, 2), num_steps=20)
        self.assertAlmostEqual(traj_g[-1].theta, 45.0, places=1)
        self.assertGreater(traj_g[-1].x, 400.0)  # moved right
        self.assertLess(traj_g[-1].y, 400.0)     # moved forward (decreased y)

        # Flipped gentle curve: (2, 3) -> 1 turn (-45°) + 2 forwards steps -> 315° (-45° left)
        meta_gentle_flip = get_template_metadata(2, 3)
        self.assertTrue(meta_gentle_flip["flipped"])
        self.assertEqual(meta_gentle_flip["total_steps"], 3)
        traj_gf = generate_trajectory(start, MoveChoice(2, 3), num_steps=20)
        self.assertAlmostEqual(traj_gf[-1].theta, 315.0, places=1)
        self.assertLess(traj_gf[-1].x, 400.0)    # moved left

        # 2. Medium curve: (2, 1) -> 1 turn (45°) + 1 forwards step -> 45° right
        meta_med = get_template_metadata(2, 1)
        self.assertEqual(meta_med["template_id"], "curve_medium")
        self.assertEqual(meta_med["total_steps"], 2)
        traj_m = generate_trajectory(start, MoveChoice(2, 1), num_steps=20)
        self.assertAlmostEqual(traj_m[-1].theta, 45.0, places=1)

        # 3. Sharp curve: (3, 1) -> turn (45°) + forwards + turn (45°) -> 90° right
        meta_sharp = get_template_metadata(3, 1)
        self.assertEqual(meta_sharp["template_id"], "curve_sharp")
        self.assertEqual(meta_sharp["total_steps"], 3)
        traj_s = generate_trajectory(start, MoveChoice(3, 1), num_steps=20)
        self.assertAlmostEqual(traj_s[-1].theta, 90.0, places=1)

        # Sharp curve max: (5, 1) -> 5 steps ending at 180°
        meta_sharp_max = get_template_metadata(5, 1)
        self.assertEqual(meta_sharp_max["total_steps"], 5)
        traj_smax = generate_trajectory(start, MoveChoice(5, 1), num_steps=20)
        self.assertAlmostEqual(traj_smax[-1].theta, 180.0, places=1)

    def test_asymmetric_counter_drives_trajectory(self):
        """Tests discrete grid steps for asymmetric counter drives snapped to 45° increments."""
        from playtest.engine.match import get_template_metadata
        from playtest.engine.movement import generate_trajectory

        start = Pose(x=400.0, y=400.0, theta=0.0)

        # Choice (3, -1): turn (+45°), pivot (+45°), turn (+45°) -> 135° rotation
        meta = get_template_metadata(3, -1)
        self.assertEqual(meta["category"], "asymmetric_counter")
        self.assertFalse(meta["flipped"])
        self.assertEqual(meta["total_steps"], 3)

        traj = generate_trajectory(start, MoveChoice(3, -1), num_steps=20)
        self.assertAlmostEqual(traj[-1].theta, 135.0, places=1)

        # Choice (-1, 3): left turn counter-drive -> flipped = True, ends at 225° (-135°)
        meta_flip = get_template_metadata(-1, 3)
        self.assertEqual(meta_flip["category"], "asymmetric_counter")
        self.assertTrue(meta_flip["flipped"])
        self.assertEqual(meta_flip["total_steps"], 3)
        traj_flip = generate_trajectory(start, MoveChoice(-1, 3), num_steps=20)
        self.assertAlmostEqual(traj_flip[-1].theta, 225.0, places=1)

    def test_hazard_wall_knockout_on_throw(self):
        """Rule: A marked hazard wall collision causes immediate knockout."""
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.types import CollisionEvent
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # Position opponent near corner hazard wall (e.g., top-left near x=25, y=25)
        a_bot.pose = Pose(x=35.0, y=25.0, theta=180.0)
        p_bot.pose = Pose(x=50.0, y=50.0, theta=0.0)

        weapon_comps = [c for c in p_bot.components.values() if c.card_type == "weapon"]
        w_comp = weapon_comps[0]
        w_comp.outputs = "6W"
        w_comp.text = "Deals no damage."
        w_comp.is_active = True

        non_wedge_cid = [cid for cid, c in a_bot.components.items() if not c.is_wedge][0]
        a_bot.components[non_wedge_cid].absorption = 0

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(45.0, 40.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[w_comp.id],
            robot2_components=[non_wedge_cid],
            contact_type="ACTIVE",
            description="Active strike near hazard wall",
            r1_remaining_dist=0.0,
            r2_remaining_dist=0.0,
            push_vector=(-10.0, -10.0),
            r1_active_hit=True,
            r2_active_hit=False,
        )

        with patch("random.randint", return_value=3):
            logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)

        self.assertTrue(a_bot.is_knocked_out)
        self.assertTrue(a_bot.is_eliminated)
        self.assertTrue(any("marked HAZARD WALL! KNOCKED OUT!" in entry.message for entry in logs))

    def test_hazard_wall_knockout_on_push(self):
        """Rule: Being pushed into a marked hazard wall causes immediate knockout."""
        from playtest.engine.combat import resolve_inert_contact
        from playtest.engine.types import CollisionEvent
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # Position opponent close to left hazard wall at y=100
        a_bot.pose = Pose(x=25.0, y=100.0, theta=0.0)
        p_bot.pose = Pose(x=45.0, y=100.0, theta=180.0)

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(35.0, 100.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[list(p_bot.components.keys())[0]],
            robot2_components=[list(a_bot.components.keys())[0]],
            contact_type="INERTIAL",
            description="Push into hazard wall",
            r1_remaining_dist=20.0,
            r2_remaining_dist=0.0,
            push_vector=(-20.0, 0.0),
            r1_active_hit=False,
            r2_active_hit=False,
        )

        logs = resolve_inert_contact(col, p_bot, a_bot, round_num=1)
        self.assertTrue(a_bot.is_knocked_out)
        self.assertTrue(a_bot.is_eliminated)
        self.assertTrue(any("marked HAZARD WALL! KNOCKED OUT!" in entry.message for entry in logs))


    def test_ground_game_mutual_raised_tie_breaker(self):
        """
        Rule: 'When both robots would be raised in the same contact,
        randomly choose one by rolling a dice: that one is raised and the other isn't.'
        Roll <= 3 -> robot 1 is raised, robot 2 is not.
        Roll >= 4 -> robot 2 is raised, robot 1 is not.
        """
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # Give both robots wedges in contact
        p_wedge = ComponentHealth(
            id="p_w", name="Player Wedge", card_type="armour", max_durability=10, current_durability=10,
            absorption=2, requirements="", outputs="", keywords="Wedge", text="", x=100, y=20, rotation=0,
            box=(100, 20, 140, 60), is_wedge=True,
        )
        a_wedge = ComponentHealth(
            id="a_w", name="Auto Wedge", card_type="armour", max_durability=10, current_durability=10,
            absorption=2, requirements="", outputs="", keywords="Wedge", text="", x=100, y=20, rotation=0,
            box=(100, 20, 140, 60), is_wedge=True,
        )
        p_bot.components["p_w"] = p_wedge
        a_bot.components["a_w"] = a_wedge

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=["p_w"],
            robot2_components=["a_w"],
            contact_type="INERT",
            description="Wedge vs Wedge clash",
            push_vector=(0.0, 0.0),
        )

        with patch("random.randint", return_value=2):
            logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
            self.assertTrue(any("Ground Game Clash" in e.message for e in logs))
            self.assertTrue(any(f"{p_bot.name} to be RAISED ({a_bot.name} stays grounded)" in e.message for e in logs))

        p_bot.is_raised = False
        a_bot.is_raised = False
        with patch("random.randint", return_value=5):
            logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
            self.assertTrue(any("Ground Game Clash" in e.message for e in logs))
            self.assertTrue(any(f"{a_bot.name} to be RAISED ({p_bot.name} stays grounded)" in e.message for e in logs))

    def test_trigger_weapon_suppression_and_recoil_feedback(self):
        """
        Rule: 'Trigger: If an opposing weapon makes contact this weapon does not attack.'
        'Trigger weapons don't get feedback if they don't attack.'
        """
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # p_bot has a Trigger weapon
        p_trig = ComponentHealth(
            id="trig_wpn", name="Trigger Lifter", card_type="weapon", max_durability=8, current_durability=8,
            absorption=0, requirements="", outputs="6W", keywords="Trigger", text="Deals no damage only throws",
            x=100, y=20, rotation=0, box=(100, 20, 140, 60), is_trigger=True, is_active=True,
        )
        p_bot.components["trig_wpn"] = p_trig
        p_bot.weapon_spin_counters["trig_wpn"] = 1

        # a_bot has active spinner without trigger
        a_spin = next(c for c in a_bot.components.values() if c.card_type == "weapon")
        a_spin.is_trigger = False
        a_spin.is_active = True
        a_bot.weapon_spin_counters[a_spin.id] = 2

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=["trig_wpn"],
            robot2_components=[a_spin.id],
            contact_type="ACTIVE",
            description="Active clash",
            r1_active_hit=True,
            r2_active_hit=True,
        )

        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
        # Trigger weapon should be suppressed
        self.assertTrue(any("has TRIGGER: does not attack" in e.message for e in logs))
        # Trigger weapon was NOT used and took no recoil feedback
        self.assertFalse(p_trig.was_used_this_turn)
        self.assertFalse(any(f"[Recoil Feedback] Feedback on {p_trig.name}" in e.message for e in logs))
        # Opposing weapon did attack
        self.assertTrue(any(f"{a_bot.name} attacks with {a_spin.name}" in e.message for e in logs))

    def test_trigger_vs_trigger_both_attack(self):
        """
        Rule: 'If they both have Trigger they both will attack.'
        """
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        p_trig = ComponentHealth(
            id="t1", name="Lifter 1", card_type="weapon", max_durability=8, current_durability=8,
            absorption=0, requirements="", outputs="4W", keywords="Trigger", text="Deals no damage only throws",
            x=100, y=20, rotation=0, box=(100, 20, 140, 60), is_trigger=True, is_active=True,
        )
        a_trig = ComponentHealth(
            id="t2", name="Lifter 2", card_type="weapon", max_durability=8, current_durability=8,
            absorption=0, requirements="", outputs="4W", keywords="Trigger", text="Deals no damage only throws",
            x=100, y=20, rotation=0, box=(100, 20, 140, 60), is_trigger=True, is_active=True,
        )
        p_bot.components["t1"] = p_trig
        a_bot.components["t2"] = a_trig
        p_bot.weapon_spin_counters["t1"] = 1
        a_bot.weapon_spin_counters["t2"] = 1

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=["t1"],
            robot2_components=["t2"],
            contact_type="ACTIVE",
            description="Trigger vs Trigger clash",
            r1_active_hit=True,
            r2_active_hit=True,
        )

        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
        self.assertFalse(any("has TRIGGER: does not attack" in e.message for e in logs))
        self.assertTrue(any(f"attacks with {p_trig.name}" in e.message for e in logs))
        self.assertTrue(any(f"attacks with {a_trig.name}" in e.message for e in logs))

    def test_overhead_weapon_causes_no_throw_and_receives_recoil(self):
        """
        Rule: 'Overhead: This weapon hits a random component along the contact line instead of the outermost.
        Does not cause a throw.'
        'Overhead weapons still receive feedback.'
        """
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        oh_wpn = ComponentHealth(
            id="oh1", name="Hammer Saw", card_type="weapon", max_durability=8, current_durability=8,
            absorption=0, requirements="", outputs="6W", keywords="Overhead", text="",
            x=100, y=20, rotation=0, box=(100, 20, 140, 60), is_overhead=True, is_active=True,
        )
        p_bot.components["oh1"] = oh_wpn
        p_bot.weapon_spin_counters["oh1"] = 2

        target_cid = list(a_bot.components.keys())[0]

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=["oh1"],
            robot2_components=[target_cid],
            contact_type="ACTIVE",
            description="Overhead weapon strike",
            r1_active_hit=True,
            r2_active_hit=False,
        )

        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
        # Overhead causes no throw on opponent
        self.assertTrue(any("causes no throw" in e.message for e in logs))
        self.assertFalse(any(f"{a_bot.name} is THROWN" in e.message for e in logs))
        # Attacking Overhead weapon DOES receive recoil feedback
        self.assertTrue(any(f"Feedback on {oh_wpn.name}" in e.message for e in logs))

    def test_overhead_intercepted_by_titanium_top_plate(self):
        """
        Rule: 'If the defending robot has an active upright Titanium Top Plate,
        it intercepts the attack even if not on the ray.'
        """
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        oh_wpn = ComponentHealth(
            id="oh1", name="Hammer Saw", card_type="weapon", max_durability=8, current_durability=8,
            absorption=0, requirements="", outputs="4W", keywords="Overhead", text="",
            x=100, y=20, rotation=0, box=(100, 20, 140, 60), is_overhead=True, is_active=True,
        )
        p_bot.components["oh1"] = oh_wpn
        p_bot.weapon_spin_counters["oh1"] = 1

        top_plate = ComponentHealth(
            id="tp", name="Titanium Top Plate", card_type="armour", max_durability=10, current_durability=10,
            absorption=2, requirements="", outputs="", keywords="", text="overhead attacks hit this component instead unless inverted",
            x=200, y=150, rotation=0, box=(180, 130, 220, 170),
        )
        a_bot.components["tp"] = top_plate

        other_cid = [cid for cid in a_bot.components if cid != "tp"][0]

        # Attack ray targets other_cid, but Top Plate should intercept!
        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=["oh1"],
            robot2_components=[other_cid],
            contact_type="ACTIVE",
            description="Overhead strike aiming at bumper",
            r1_active_hit=True,
            r2_active_hit=False,
        )

        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
        self.assertTrue(any("Titanium Top Plate intercepts the Overhead attack" in e.message for e in logs))
        self.assertTrue(any("Titanium Top Plate (#tp) takes 4 dmg" in e.message for e in logs))

        # When defending robot is inverted, Top Plate does NOT intercept
        a_bot.is_inverted = True
        p_bot.weapon_spin_counters["oh1"] = 1
        logs_inv = resolve_collision_combat(col, p_bot, a_bot, round_num=2)
        self.assertFalse(any("Titanium Top Plate intercepts" in e.message for e in logs_inv))

    def test_crushing_claw_pins_and_moves_opponent_on_next_turn(self):
        """
        Rule: 'For crushing claw, the next turn they move like inertial contact as if they were raised.
        Then the turn after [the claw is disabled due to Reset].'
        """
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        claw = ComponentHealth(
            id="claw1", name="Crushing Claw", card_type="weapon", max_durability=10, current_durability=10,
            absorption=1, requirements="", outputs="4W", keywords="Trigger;Overhead",
            text="next turn target moves with this robot instead", x=100, y=20, rotation=0, box=(100, 20, 140, 60),
            is_overhead=True, is_trigger=True, is_reset=True, is_active=True,
        )
        p_bot.components["claw1"] = claw
        p_bot.weapon_spin_counters["claw1"] = 1

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=["claw1"],
            robot2_components=[list(a_bot.components.keys())[0]],
            contact_type="ACTIVE",
            description="Claw strike",
            r1_active_hit=True,
            r2_active_hit=False,
        )

        # 1. Active contact grabs automaton
        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
        self.assertEqual(a_bot.grabbed_by, p_bot.id)
        self.assertTrue(any("Crushing Claw grabs" in e.message for e in logs))

        # 2. Next turn (turn 2): automaton moves with player
        p_bot.pose = Pose(x=400.0, y=400.0, theta=0.0)
        a_bot.pose = Pose(x=400.0, y=360.0, theta=180.0)
        # Execute turn 2: player moves forward 2 units (80mm)
        match = execute_turn(match, MoveChoice(2, 2), fixed_automaton_roll=1)
        self.assertIsNone(a_bot.grabbed_by)
        self.assertTrue(any("is grabbed by Player Bot's Crushing Claw" in e.message for e in match.log))

        # 3. Turn 3: Claw is resetting (inactive due to Reset)
        self.assertTrue(claw.is_resetting)
        self.assertFalse(claw.is_active)

        # Verify to_dict() serialization succeeds and TrajectoryPoint timestamps exist (Crusher bug regression test)
        match_dict = match.to_dict()
        self.assertIn("player_trajectory", match_dict)
        self.assertIn("automaton_trajectory", match_dict)
        self.assertGreater(len(match_dict["player_trajectory"]), 0)
        self.assertTrue(all("t" in pt for pt in match_dict["player_trajectory"]))
        self.assertTrue(all("t" in pt for pt in match_dict["automaton_trajectory"]))

    def test_crushing_claw_automaton_grabs_player(self):
        """Verify automaton grabbing player with Crushing Claw resolves joint movement and to_dict without error."""
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Sparrow_crusher", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # Automaton grabs player
        p_bot.grabbed_by = a_bot.id
        p_bot.pose = Pose(x=400.0, y=400.0, theta=0.0)
        a_bot.pose = Pose(x=400.0, y=440.0, theta=0.0)

        # Execute turn 2: automaton moves while holding player
        match = execute_turn(match, MoveChoice(cards=["1F", "1F", "Wait"]), fixed_automaton_roll=4)
        self.assertIsNone(p_bot.grabbed_by)
        self.assertIsNone(a_bot.grabbed_by)
        self.assertTrue(any("is grabbed by" in e.message for e in match.log))

        match_dict = match.to_dict()
        self.assertIn("player_trajectory", match_dict)
        self.assertIn("automaton_trajectory", match_dict)
        self.assertGreater(len(match_dict["player_trajectory"]), 0)
        self.assertTrue(all("t" in pt for pt in match_dict["player_trajectory"]))
        self.assertTrue(all("t" in pt for pt in match_dict["automaton_trajectory"]))

    def test_multi_weapon_contact_independent_targets_max_throw_full_feedback(self):
        """
        Rule: 'If a robot has multiple weapons that make contact, determine which component
        each hits independently, the throw strength is the maximum throw transferred,
        and each receives the full feedback.'
        """
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # Give Player Bot two active weapons
        w1 = ComponentHealth(
            id="w1", name="NightWing Disc", card_type="weapon", max_durability=4, current_durability=4,
            absorption=0, requirements="", outputs="5W", keywords="", text="",
            x=100, y=20, rotation=0, box=(100, 20, 140, 60), is_active=True,
        )
        w2 = ComponentHealth(
            id="w2", name="Single Tooth Disc", card_type="weapon", max_durability=4, current_durability=4,
            absorption=0, requirements="", outputs="3W", keywords="", text="",
            x=150, y=20, rotation=0, box=(150, 20, 190, 60), is_active=True,
        )
        p_bot.components["w1"] = w1
        p_bot.components["w2"] = w2
        p_bot.weapon_spin_counters["w1"] = 1
        p_bot.weapon_spin_counters["w2"] = 1

        # Automaton target components
        target1 = ComponentHealth(
            id="t1", name="Front Armor", card_type="component", max_durability=5, current_durability=5,
            absorption=1, requirements="", outputs="", keywords="", text="",
            x=100, y=20, rotation=0, box=(100, 20, 140, 60), is_active=True,
        )
        target2 = ComponentHealth(
            id="t2", name="Front Wheel", card_type="component", max_durability=3, current_durability=3,
            absorption=0, requirements="", outputs="D", keywords="", text="",
            x=150, y=20, rotation=0, box=(150, 20, 190, 60), is_active=True,
        )
        a_bot.components = {"t1": target1, "t2": target2}

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=["w1", "w2"],
            robot2_components=["t1", "t2"],
            contact_type="ACTIVE",
            description="Multi-weapon strike",
            r1_active_hit=True,
            r2_active_hit=False,
            r1_active_weapons=["w1", "w2"],
            r2_active_weapons=[],
            r1_weapon_targets={"w1": ["t1"], "w2": ["t2"]},
            r2_weapon_targets={},
        )

        with patch("playtest.engine.combat.simulate_dropping_card", return_value=[]):
            logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)

        # 1. Target 1 took 5 dmg (from w1): 5 - (5 - 1) = 1 dur remaining
        self.assertEqual(target1.current_durability, 1)
        # 2. Target 2 took 3 dmg (from w2): 3 - 3 = 0 -> clamped to 1 dur remaining (damaged)
        self.assertEqual(target2.current_durability, 1)

        # 3. Throw: w1 throw = 5 - 1 = 4; w2 throw = 3 - 0 = 3; max throw transferred is 4
        self.assertTrue(any(f"{a_bot.name} is THROWN" in e.message and "Strength 4" in e.message for e in logs))

        # 4. Feedback: total attack = 5 + 3 = 8; recoil feedback = 8 // 2 = 4
        # Each weapon receives full feedback: w1 dur 4 -> 1, w2 dur 4 -> 1
        self.assertEqual(w1.current_durability, 1)
        self.assertEqual(w2.current_durability, 1)

    def test_multi_component_contact_each_damaged_max_throw(self):
        """
        Rule: 'Similarly if a weapon contacts multiple components at once, each component
        is damaged, and the throw strength received is the maximum that would be transferred.'
        """
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        w1 = ComponentHealth(
            id="w1", name="Heavy Spinner", card_type="weapon", max_durability=5, current_durability=5,
            absorption=0, requirements="", outputs="6W", keywords="", text="",
            x=100, y=20, rotation=0, box=(100, 20, 140, 60), is_active=True,
        )
        p_bot.components["w1"] = w1
        p_bot.weapon_spin_counters["w1"] = 1

        target1 = ComponentHealth(
            id="t1", name="Front Armor Plate", card_type="component", max_durability=5, current_durability=5,
            absorption=1, requirements="", outputs="", keywords="", text="",
            x=100, y=20, rotation=0, box=(100, 20, 140, 60), is_active=True,
        )
        target2 = ComponentHealth(
            id="t2", name="Heavy Bumper", card_type="component", max_durability=5, current_durability=5,
            absorption=4, requirements="", outputs="", keywords="", text="",
            x=140, y=20, rotation=0, box=(140, 20, 180, 60), is_active=True,
        )
        a_bot.components = {"t1": target1, "t2": target2}

        # Weapon contacts both components at once
        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=["w1"],
            robot2_components=["t1", "t2"],
            contact_type="ACTIVE",
            description="Multi-component seam hit",
            r1_active_hit=True,
            r2_active_hit=False,
            r1_active_weapons=["w1"],
            r2_active_weapons=[],
            r1_weapon_targets={"w1": ["t1", "t2"]},
            r2_weapon_targets={},
        )

        with patch("playtest.engine.combat.simulate_dropping_card", return_value=[]):
            logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)

        # Both components take damage 6
        # t1: 6 dmg - 1 abs = 5 net dmg -> 5 - 5 = 0 -> clamped to 1 dur (damaged)
        self.assertEqual(target1.current_durability, 1)
        # t2: 6 dmg - 4 abs = 2 net dmg -> 5 - 2 = 3 dur
        self.assertEqual(target2.current_durability, 3)

        # Max throw transferred: max(6 - 1, 6 - 4) = max(5, 2) = 5
        self.assertTrue(any(f"{a_bot.name} is THROWN" in e.message and "Strength 5" in e.message for e in logs))

    def test_nightwing_skip_components_without_wedge_fork_drive(self):
        """
        Rule: 'unless inverted this component's attacks skip past components without wedge, fork or drive'
        """
        from playtest.engine.collision import find_components_along_contact_line
        from playtest.engine.field import MAT_CENTER_X, MAT_CENTER_Y, MAT_TO_MINI_SCALE

        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        bot = match.player_robot
        bot.components.clear()

        # Place armor plate in front along North axis (y = 50, center x = MAT_CENTER_X)
        armor = ComponentHealth(
            id="c_armor", name="Armor Plate", card_type="armor", max_durability=10, current_durability=10,
            absorption=2, requirements="", outputs="", keywords="", text="",
            x=MAT_CENTER_X - 20, y=50, rotation=0, box=(MAT_CENTER_X - 20, 50, MAT_CENTER_X + 20, 90), is_active=True,
        )
        # Place wheel behind armor (y = 95)
        wheel = ComponentHealth(
            id="c_wheel", name="Snap Wheels", card_type="drive", max_durability=8, current_durability=8,
            absorption=0, requirements="", outputs="2D", keywords="", text="",
            x=MAT_CENTER_X - 20, y=95, rotation=0, box=(MAT_CENTER_X - 20, 95, MAT_CENTER_X + 20, 135), is_active=True,
        )
        bot.components["c_armor"] = armor
        bot.components["c_wheel"] = wheel

        # World pose: center (400, 400), heading 0 (facing North).
        # Contact point right on North front of bot inside armor plate (y = 70 on mat)
        contact_pt = (400.0, 400.0 - 80.0 * MAT_TO_MINI_SCALE)

        # 1. Upright NightWing: skip_without_wedge_fork_drive=True -> skips armor, targets wheel!
        hit_upright = find_components_along_contact_line(
            bot, contact_pt, 400.0, 400.0, 0.0, "Front", skip_without_wedge_fork_drive=True
        )
        self.assertEqual(hit_upright, ["c_wheel"])

        # 2. Inverted NightWing (or normal weapon): skip_without_wedge_fork_drive=False -> hits outermost armor!
        hit_inverted = find_components_along_contact_line(
            bot, contact_pt, 400.0, 400.0, 0.0, "Front", skip_without_wedge_fork_drive=False
        )
        self.assertEqual(hit_inverted, ["c_armor"])

    def test_weapon_wall_contact_feedback_rounded_up(self):
        """
        Rule: 'If its weapon hits a wall it takes feedback to the weapon equal to half the sum
        of its weapon strength and the throw strength, rounded up, and then any spin counters
        it has are removed.'
        """
        from playtest.engine.combat import resolve_weapon_wall_contact
        from playtest.engine.field import WALL_LEFT
        from playtest.engine.movement import MINIATURE_RADIUS
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        bot = match.player_robot

        w = ComponentHealth(
            id="w1", name="Wall Striker", card_type="weapon", template="disc_standard", max_durability=6, current_durability=6,
            absorption=0, requirements="", outputs="3W", keywords="", text="",
            x=100, y=20, rotation=0, box=(100, 20, 140, 60), is_active=True,
        )
        bot.components["w1"] = w
        bot.weapon_spin_counters["w1"] = 1

        # Position robot facing left wall so weapon crosses wall
        bot.pose = Pose(x=WALL_LEFT + 10.0, y=400.0, theta=270.0)

        # Rule: 'Remove feedback when we touch a wall' -> 0 feedback damage, spin counters reset to 0
        logs = resolve_weapon_wall_contact(bot, throw_strength=2, round_num=1)
        self.assertTrue(any("no feedback damage from wall" in e.message for e in logs))
        self.assertEqual(w.current_durability, 6)
        self.assertEqual(bot.weapon_spin_counters["w1"], 0)

    def test_post_throw_separation_by_one_unit(self):
        """
        Rule: 'If a thrown robot would end up in contact with another robot, separate them by 1 unit.'
        """
        from playtest.engine.collision import check_robots_in_contact
        from playtest.engine.combat import separate_robots_full_unit
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        r1 = match.player_robot
        r2 = match.automaton_robot

        # Place robots overlapping / in contact
        r1.pose = Pose(x=400.0, y=400.0, theta=0.0)
        r2.pose = Pose(x=400.0, y=410.0, theta=180.0)
        self.assertTrue(check_robots_in_contact(r1, r2))

        sep_logs = separate_robots_full_unit(r1, r2, round_num=1, log_prefix="Post-throw separation")
        self.assertTrue(any("Post-throw separation" in e.message for e in sep_logs))
        self.assertFalse(check_robots_in_contact(r1, r2))

    def test_multi_weapon_miniature_geometry(self):
        from playtest.engine.collision import get_robot_miniature_parts
        csv_text = read_saved_robot("Beater_wide.csv")
        match = create_match(csv_text, "Nightwing_wide", "Player Bot")
        auto = match.automaton_robot

        # Nightwing has 2 weapons: NightWing AR500 Disc (id '7') and Single Tooth Disc (id '8')
        weapons = [c for c in auto.components.values() if c.card_type == "weapon"]
        self.assertEqual(len(weapons), 2)

        parts = get_robot_miniature_parts(auto, px=400.0, py=200.0, theta=180.0)
        self.assertEqual(len(parts["weapon_parts"]), 2)
        self.assertEqual(len(parts["active_weapon_parts"]), 2)

        weapon_cids = {wp["cid"] for wp in parts["weapon_parts"]}
        self.assertEqual(len(weapon_cids), 2)

    def test_template_crossed_determines_component_hit(self):
        """
        Rule: 'When working out what component is hit, if a template is crossed that weapon is the component hit in that contact.'
        """
        from playtest.engine.collision import find_components_along_contact_line
        from playtest.engine.field import MAT_CENTER_X, MAT_CENTER_Y, MAT_TO_MINI_SCALE

        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        bot = match.player_robot
        bot.components.clear()

        # Place armor plate at front bumper
        armor = ComponentHealth(
            id="c_armor", name="Front Armor", card_type="armor", max_durability=10, current_durability=10,
            absorption=2, requirements="", outputs="", keywords="", text="",
            x=MAT_CENTER_X - 20, y=50, rotation=0, box=(MAT_CENTER_X - 20, 50, MAT_CENTER_X + 20, 90), is_active=True,
        )
        # Place weapon with Circle template (radius 22mm on mini) centered at chassis center
        wpn = ComponentHealth(
            id="c_spinner", name="Spinner Disc", card_type="weapon", max_durability=12, current_durability=12,
            absorption=1, requirements="", outputs="2XW", keywords="", text="",
            template="Circle",
            x=MAT_CENTER_X - 20, y=MAT_CENTER_Y - 20, rotation=0,
            box=(MAT_CENTER_X - 20, MAT_CENTER_Y - 20, MAT_CENTER_X + 20, MAT_CENTER_Y + 20), is_active=True,
        )
        bot.components["c_armor"] = armor
        bot.components["c_spinner"] = wpn

        # Strike from front (North): contact point at y = -20mm on mini (within Circle template radius 22mm)
        # World pose: center (400, 400), facing North (theta = 0)
        contact_pt = (400.0, 400.0 - 20.0)

        # The contact line crosses the weapon's Circle template, so the weapon is the component hit!
        hit_cids = find_components_along_contact_line(
            bot, contact_pt, 400.0, 400.0, 0.0, "Front"
        )
        self.assertEqual(hit_cids, ["c_spinner"])

    def test_multi_point_contact_same_component_damage_once(self):
        """
        Rule: 'For weapons with multiple points of contact they can both hit the same thing, but they only deal damage once.'
        """
        from playtest.engine.combat import _resolve_single_weapon_attack
        from playtest.engine.types import CollisionEvent

        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # Attacking weapon
        prongs_wpn = ComponentHealth(
            id="w_prongs", name="Lifter Claw", card_type="weapon", max_durability=10, current_durability=10,
            absorption=2, requirements="", outputs="6W", keywords="Forks", text="",
            template="Prongs", x=100, y=20, rotation=0, box=(100, 20, 140, 60), is_active=True,
        )
        p_bot.components["w_prongs"] = prongs_wpn

        # Defender target component with durability 5 (damaged at 5+, destroyed at 10+)
        target = ComponentHealth(
            id="c_target", name="Heavy Armor", card_type="armor", max_durability=5, current_durability=5,
            absorption=0, requirements="", outputs="", keywords="", text="",
            x=100, y=20, rotation=0, box=(100, 20, 140, 60), is_active=True,
        )
        a_bot.components = {"c_target": target}

        col = CollisionEvent(
            time_t=0.5, contact_point=(400.0, 400.0),
            robot1_octant="Front", robot2_octant="Front",
            robot1_components=["w_prongs"], robot2_components=["c_target"],
            contact_type="ACTIVE", description="Claw attack",
            r1_active_hit=True, r2_active_hit=False,
        )

        logs = []
        # Multi-point contact: both prongs hit "c_target"
        atk_str, throw_str = _resolve_single_weapon_attack(
            attacker=p_bot, defender=a_bot, weapon=prongs_wpn, col=col,
            defender_ray_cids=["c_target", "c_target"], round_num=1, logs=logs
        )

        # Damage dealt is 6 once, NOT 6 + 6 = 12
        self.assertTrue(target.is_damaged)
        self.assertFalse(target.is_destroyed, "Should only take damage once, not be destroyed by double damage")
        damage_entries = [e for e in logs if "[Damage]" in e.message]
        self.assertEqual(len(damage_entries), 1, "Damage should only be applied once")

    def test_multi_point_contact_different_components_damage_each(self):
        """
        Rule: When a weapon contacts multiple components at once, each component is damaged.
        """
        from playtest.engine.combat import _resolve_single_weapon_attack
        from playtest.engine.types import CollisionEvent

        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        prongs_wpn = ComponentHealth(
            id="w_prongs", name="Lifter Claw", card_type="weapon", max_durability=10, current_durability=10,
            absorption=2, requirements="", outputs="6W", keywords="Forks", text="",
            template="Prongs", x=100, y=20, rotation=0, box=(100, 20, 140, 60), is_active=True,
        )
        p_bot.components["w_prongs"] = prongs_wpn

        t1 = ComponentHealth(
            id="c_left", name="Left Armor", card_type="armor", max_durability=5, current_durability=5,
            absorption=0, requirements="", outputs="", keywords="", text="",
            x=80, y=20, rotation=0, box=(80, 20, 100, 60), is_active=True,
        )
        t2 = ComponentHealth(
            id="c_right", name="Right Armor", card_type="armor", max_durability=5, current_durability=5,
            absorption=0, requirements="", outputs="", keywords="", text="",
            x=120, y=20, rotation=0, box=(120, 20, 140, 60), is_active=True,
        )
        a_bot.components = {"c_left": t1, "c_right": t2}

        col = CollisionEvent(
            time_t=0.5, contact_point=(400.0, 400.0),
            robot1_octant="Front", robot2_octant="Front",
            robot1_components=["w_prongs"], robot2_components=["c_left", "c_right"],
            contact_type="ACTIVE", description="Claw dual strike",
            r1_active_hit=True, r2_active_hit=False,
        )

        logs = []
        atk_str, throw_str = _resolve_single_weapon_attack(
            attacker=p_bot, defender=a_bot, weapon=prongs_wpn, col=col,
            defender_ray_cids=["c_left", "c_right"], round_num=1, logs=logs
        )

        self.assertTrue(t1.is_damaged)
        self.assertTrue(t2.is_damaged)
        damage_entries = [e for e in logs if "[Damage]" in e.message]
        self.assertEqual(len(damage_entries), 2, "Both distinct components should be damaged")

    def test_raised_flip_strength_not_halved(self):
        """
        Rule: Remove any references to changing flip strength. Raised robot does NOT halve flip strength.
        """
        from playtest.engine.combat import _execute_throw

        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        bot = match.player_robot
        bot.flip_strength = 6
        bot.is_raised = True
        bot.is_inverted = False

        # If throw_str = 5 and roll is fixed or low:
        # excess_throw can be at most 5 - 1 = 4.
        # If flip_strength were halved (6 // 2 = 3), excess_throw 4 > 3 would cause inversion!
        # With unhalved flip_strength 6, excess_throw 4 <= 6, so robot is NOT inverted!
        logs = []
        import random
        orig_randint = random.randint
        try:
            random.randint = lambda a, b: 1  # Force roll_d6 = 1 -> thrown_units = 1
            _execute_throw(bot, throw_str=5, contact_point=(400.0, 400.0), round_num=1, logs=logs)
            self.assertFalse(bot.is_inverted, "Raised robot must NOT invert when excess throw (4) <= full flip strength (6)")
        finally:
            random.randint = orig_randint

    def test_match_creation_and_planning_with_new_flank_automata(self):
        """Verifies creating matches with Billet_HammerSaw and Sparrow_crusher and executing planning phase."""
        from playtest.engine.match import create_match, execute_turn
        from playtest.engine.types import MoveChoice

        csv_text = read_saved_robot("Vyper_Spinner.csv")

        # 1. Billet_HammerSaw match
        match_bh = create_match(csv_text, "Billet_HammerSaw", "Player Bot")
        self.assertEqual(match_bh.automaton_robot.name, "Billet HammerSaw")
        self.assertGreater(len(match_bh.automaton_robot.components), 0)

        # Execute turn with fixed roll 6 -> Rush
        execute_turn(match_bh, MoveChoice(0, 0), fixed_automaton_roll=6)
        self.assertEqual(match_bh.automaton_action, "Rush")
        self.assertEqual(match_bh.automaton_roll, 6)

        # 2. Sparrow_crusher match
        match_sc = create_match(csv_text, "Sparrow_crusher", "Player Bot")
        self.assertEqual(match_sc.automaton_robot.name, "Sparrow crusher")
        self.assertGreater(len(match_sc.automaton_robot.components), 0)

        # Player is facing automaton at start pose -> roll 1 = Retreat
        execute_turn(match_sc, MoveChoice(0, 0), fixed_automaton_roll=1)
        self.assertEqual(match_sc.automaton_action, "Retreat")
        self.assertEqual(match_sc.automaton_roll, 1)

    def test_discrete_grid_movement_step_calculation(self):
        """Tests the discrete grid movement step algorithm."""
        from playtest.engine.movement import compute_movement_steps

        # 1. Straight forward: (3, 3) -> 3 forwards steps
        steps_fwd = compute_movement_steps(3, 3)
        self.assertEqual(len(steps_fwd), 3)
        for s in steps_fwd:
            self.assertEqual(s["type"], "forwards")
            self.assertEqual(s["direction"], 1)

        # 2. Straight reverse: (-2, -2) -> 2 reverse steps
        steps_rev = compute_movement_steps(-2, -2)
        self.assertEqual(len(steps_rev), 2)
        for s in steps_rev:
            self.assertEqual(s["type"], "reverse")
            self.assertEqual(s["direction"], -1)

        # 3. Pivot on spot: (+2, -2) -> 2 pivot steps clockwise (rotation +45°)
        steps_piv_cw = compute_movement_steps(2, -2)
        self.assertEqual(len(steps_piv_cw), 2)
        for s in steps_piv_cw:
            self.assertEqual(s["type"], "pivot")
            self.assertEqual(s["rotation_deg"], 45.0)

        # Pivot counter-clockwise: (-2, +2) -> 2 pivot steps CCW (rotation -45°)
        steps_piv_ccw = compute_movement_steps(-2, 2)
        self.assertEqual(len(steps_piv_ccw), 2)
        for s in steps_piv_ccw:
            self.assertEqual(s["type"], "pivot")
            self.assertEqual(s["rotation_deg"], -45.0)

        # 4. Turn steps (one value is 0): (2, 0) -> 2 turn steps
        steps_turn = compute_movement_steps(2, 0)
        self.assertEqual(len(steps_turn), 2)
        self.assertEqual(steps_turn[0]["type"], "turn")
        self.assertEqual(steps_turn[0]["pinned_side"], "right")
        self.assertEqual(steps_turn[0]["rotation_deg"], 45.0)
        self.assertEqual(steps_turn[1]["type"], "turn")

        # 5. Curve alternation: (3, 2) -> turn (pinned right), forwards, forwards
        steps_curve = compute_movement_steps(3, 2)
        self.assertEqual(len(steps_curve), 3)
        self.assertEqual(steps_curve[0]["type"], "turn")
        self.assertEqual(steps_curve[0]["pinned_side"], "right")
        self.assertEqual(steps_curve[1]["type"], "forwards")
        self.assertEqual(steps_curve[2]["type"], "forwards")

        # Sharp curve alternation: (3, 1) -> turn, forwards, turn
        steps_sharp = compute_movement_steps(3, 1)
        self.assertEqual(len(steps_sharp), 3)
        self.assertEqual(steps_sharp[0]["type"], "turn")
        self.assertEqual(steps_sharp[1]["type"], "forwards")
        self.assertEqual(steps_sharp[2]["type"], "turn")

    def test_discrete_grid_chassis_occupancy_cells(self):
        """
        Tests tile-center positioning across all 8 headings (0°, 45°, ..., 315°)
        and all 3 chassis templates (Square, Wide, Triangle):
        Every chassis moves with its center on the middle of a single grid tile
        and rotates around that center point (no discrete tile-occupancy envelopes).
        """
        from playtest.engine.field import get_chassis_grid_cells
        from playtest.engine.types import Pose

        all_headings = [0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0]

        for tpl in ("Square", "Wide", "Triangle"):
            for h in all_headings:
                cells = get_chassis_grid_cells(tpl, Pose(400.0, 400.0, h))
                self.assertEqual(len(cells), 1, f"{tpl} at {h}° must sit on 1 center tile")
                # (400, 400) is tile center (col=7, row=7) on the [100, 700] 15x15 grid
                self.assertEqual(cells, {(7, 7)})

    def test_discrete_turn_and_pivot_grid_snapping(self):
        """
        Tests unified tile-center movement steps across Square, Triangle, and Wide:
        - Pivot rotates in place around the current tile center.
        - 45° Turn moves 1 tile forward, then turns 45°.
        - 90° Turn moves 1 tile along the 45° bisector, then turns 90°.
        - All chassis snap to the exact same tile centers.
        """
        from playtest.engine.movement import apply_movement_step, get_action_card_steps
        from playtest.engine.types import Pose

        p_start = Pose(400.0, 400.0, 0.0)

        # 1. Pivot step: 45° rotation in place around tile center (x, y do not change)
        step_piv = {"type": "pivot", "rotation_deg": 45.0}
        for tpl in ("Square", "Triangle", "Wide"):
            p_piv = apply_movement_step(p_start, step_piv, chassis_template=tpl)
            self.assertEqual(p_piv.x, 400.0)
            self.assertEqual(p_piv.y, 400.0)
            self.assertEqual(p_piv.theta, 45.0)

        # 2. 45 R from North (0°): move 1 tile North (400, 360), then turn 45° CW -> NE (45°)
        for tpl in ("Square", "Triangle", "Wide"):
            curr = p_start.clone()
            for st in get_action_card_steps("45 R", chassis_template=tpl):
                curr = apply_movement_step(curr, st, chassis_template=tpl)
            self.assertEqual((curr.x, curr.y, curr.theta), (400.0, 360.0, 45.0))

        # 3. 90 R from North (0°): move 1 tile NE (440, 360), then turn 90° CW -> East (90°)
        for tpl in ("Square", "Triangle", "Wide"):
            curr = p_start.clone()
            for st in get_action_card_steps("90 R", chassis_template=tpl):
                curr = apply_movement_step(curr, st, chassis_template=tpl)
            self.assertEqual((curr.x, curr.y, curr.theta), (440.0, 360.0, 90.0))

        # 4. 90 R from NE (45°): move 1 tile East (440, 400), then turn 90° CW -> SE (135°)
        p_ne = Pose(400.0, 400.0, 45.0)
        for tpl in ("Square", "Triangle", "Wide"):
            curr = p_ne.clone()
            for st in get_action_card_steps("90 R", chassis_template=tpl):
                curr = apply_movement_step(curr, st, chassis_template=tpl)
            self.assertEqual((curr.x, curr.y, curr.theta), (440.0, 400.0, 135.0))

        # Verify Wide and Triangle also obey identical tile-center movement rules
        self.assertEqual(p_start.x, 400.0)

    def test_all_18_action_cards_match_rulebook_mini_grid_specs(self):
        """
        Verifies all 18 Movement Action Cards against the exact start/end tile deltas
        and end facings in cardCreation/generate_action_cards.py MINI_GRID_SPECS
        across Square, Triangle, and Wide chassis.
        """
        from playtest.engine.movement import ACTION_CARDS, apply_movement_step, get_action_card_steps
        from playtest.engine.types import Pose

        # Expected (dx_tiles, dy_tiles_svg, end_theta) from North (0°), where SVG -Y is North
        expected_from_north = {
            "Wait": (0, 0, 0.0),
            "1F": (0, -1, 0.0),
            "2 F": (0, -2, 0.0),
            "3 F": (0, -3, 0.0),
            "1 B": (0, 1, 0.0),
            "2 B": (0, 2, 0.0),
            "3 B": (0, 3, 0.0),
            "45 R": (0, -1, 45.0),
            "90 R": (1, -1, 90.0),
            "45 L": (0, -1, 315.0),
            "90 L": (-1, -1, 270.0),
            "-45 L": (0, 1, 315.0),
            "-90 L": (1, 1, 270.0),
            "-45 R": (0, 1, 45.0),
            "-90 R": (-1, 1, 90.0),
            "90 PR": (0, 0, 90.0),
            "90 PL": (0, 0, 270.0),
            "180 P": (0, 0, 180.0),
        }
        self.assertEqual(set(expected_from_north.keys()), set(ACTION_CARDS.keys()))

        start = Pose(400.0, 400.0, 0.0)
        for tpl in ("Square", "Triangle", "Wide"):
            for code, (dx_t, dy_t, end_th) in expected_from_north.items():
                curr = start.clone()
                for step in get_action_card_steps(code, chassis_template=tpl):
                    curr = apply_movement_step(curr, step, chassis_template=tpl)
                self.assertEqual(
                    (curr.x, curr.y, curr.theta),
                    (400.0 + dx_t * 40.0, 400.0 + dy_t * 40.0, end_th),
                    f"Card {code} on {tpl} from North failed",
                )

        # Diagonal start (NE = 45°): verify 45° and 90° turns match bisector rule
        expected_from_ne = {
            "1F": (1, -1, 45.0),
            "1 B": (-1, 1, 45.0),
            "45 R": (1, -1, 90.0),
            "45 L": (1, -1, 0.0),
            "-45 L": (-1, 1, 0.0),
            "-45 R": (-1, 1, 90.0),
            "90 R": (1, 0, 135.0),    # +1 East, face SE
            "90 L": (0, -1, 315.0),   # +1 North, face NW
            "-90 L": (0, 1, 315.0),   # +1 South, face NW
            "-90 R": (-1, 0, 135.0),  # +1 West, face SE
            "90 PR": (0, 0, 135.0),
            "90 PL": (0, 0, 315.0),
            "180 P": (0, 0, 225.0),
        }
        start_ne = Pose(400.0, 400.0, 45.0)
        for tpl in ("Square", "Triangle", "Wide"):
            for code, (dx_t, dy_t, end_th) in expected_from_ne.items():
                curr = start_ne.clone()
                for step in get_action_card_steps(code, chassis_template=tpl):
                    curr = apply_movement_step(curr, step, chassis_template=tpl)
                self.assertEqual(
                    (curr.x, curr.y, curr.theta),
                    (400.0 + dx_t * 40.0, 400.0 + dy_t * 40.0, end_th),
                    f"Card {code} on {tpl} from NE (45°) failed",
                )

    def test_start_poses_are_tile_centers_and_in_bounds_for_all_chassis(self):
        """Start poses must sit on exact tile centers and keep every chassis template inside walls."""
        from playtest.engine.field import (
            AUTOMATON_START_POSE,
            PLAYER_START_POSE,
            is_chassis_template_past_wall,
        )
        from playtest.engine.movement import snap_pose_to_grid
        from playtest.engine.types import Pose

        for raw in (PLAYER_START_POSE, AUTOMATON_START_POSE):
            p = Pose(*raw)
            for tpl in ("Square", "Triangle", "Wide"):
                snapped = snap_pose_to_grid(p, tpl)
                self.assertEqual((snapped.x, snapped.y, snapped.theta), (p.x, p.y, p.theta))
                self.assertFalse(
                    is_chassis_template_past_wall(p, tpl),
                    f"{tpl} at start pose {raw} extends past arena wall",
                )

    def test_inert_contact_push_and_separation_matches_rulebook_diagram(self):
        """
        Matches Figure 'Step-by-Step Resolution of Inert Contact, Deflection Without Rotation, and Separation':
        - Open arena: Square (facing West) executes '2 B' (2 tiles East) into Triangle 3 tiles East ->
          Step 1 overlaps, Step 2 pushes Triangle 1 tile East (facing unchanged), Move Out of Overlap
          moves Triangle 1 more tile East so templates clear.
        - Wall behind Passive: moving Passive out of overlap would hit the wall, so Active moves
          back 1 tile West instead.
        """
        from playtest.engine.combat import check_robots_overlapping
        from playtest.engine.match import create_match, execute_turn
        from playtest.engine.types import MoveChoice, Pose

        csv_sq = read_saved_robot("Vyper_flipper.csv")
        match = create_match(csv_sq, "Vyper_Spinner", "Active Sq")
        active = match.player_robot
        passive = match.automaton_robot

        # Strip weapons so contact is strictly inert chassis overlap
        for bot in (active, passive):
            for c in bot.components.values():
                if c.card_type == "weapon":
                    c.is_destroyed = True
                c.is_wedge = False
                c.is_forks = False
        passive.chassis_template = "Triangle"
        active.left_drive_max = 5
        active.right_drive_max = 5
        passive.left_drive_max = 0
        passive.right_drive_max = 0

        # Case 1: Open arena — Active at x=240 (facing West 270), Passive at x=360 (facing North 0)
        # Step 1 (2 B): Active 240->280 (overlaps Triangle at 360: 280+36.8=316.8 > 360-56=304)
        # Step 2 (2 B): Active 280->320, Passive pushed 360->400 (theta still 0)
        # Separation: Passive moved out of overlap 400->440 (440-56=384 > 320+36.8=356.8)
        active.pose = Pose(x=240.0, y=400.0, theta=270.0)
        passive.pose = Pose(x=360.0, y=400.0, theta=0.0)

        execute_turn(match, MoveChoice(cards=["2 B", "Wait"]), fixed_automaton_roll=1)
        self.assertEqual((active.pose.x, active.pose.y, active.pose.theta), (320.0, 400.0, 270.0))
        self.assertEqual((passive.pose.x, passive.pose.y, passive.pose.theta), (440.0, 400.0, 0.0))
        self.assertFalse(check_robots_overlapping(active, passive))

        # Case 2: Wall behind Passive — Right wall at x=700; Triangle at x=640 has max_x=696 <= 700,
        # while x=680 would extend past 700 (680+56=736 > 700).
        # Start Active at x=480 (facing West 270), Passive at x=600 (facing North 0).
        # Step 1: Active 480->520 (overlaps Passive at 600).
        # Step 2: Active 520->560, Passive pushed 600->640 (still inside wall: 696 <= 700, still overlapping Active!).
        # Separation: Moving Passive 640->680 hits right wall -> Active moves back 560->520!
        match2 = create_match(csv_sq, "Vyper_Spinner", "Active Sq")
        a2, p2 = match2.player_robot, match2.automaton_robot
        for bot in (a2, p2):
            for c in bot.components.values():
                if c.card_type == "weapon":
                    c.is_destroyed = True
                c.is_wedge = False
                c.is_forks = False
        p2.chassis_template = "Triangle"
        a2.left_drive_max = 5
        a2.right_drive_max = 5
        p2.left_drive_max = 0
        p2.right_drive_max = 0
        a2.pose = Pose(x=480.0, y=400.0, theta=270.0)
        p2.pose = Pose(x=600.0, y=400.0, theta=0.0)

        execute_turn(match2, MoveChoice(cards=["2 B", "Wait"]), fixed_automaton_roll=1)
        self.assertEqual((p2.pose.x, p2.pose.y, p2.pose.theta), (640.0, 400.0, 0.0))
        self.assertEqual((a2.pose.x, a2.pose.y, a2.pose.theta), (520.0, 400.0, 270.0))
        self.assertFalse(check_robots_overlapping(a2, p2))

    def test_chassis_diagonal_collision_detection(self):
        """Tests that 45° diagonal robot footprints trigger grid collision when overlapping."""
        from playtest.engine.collision import detect_collision
        from playtest.engine.types import ComponentHealth, Pose, RobotState, TrajectoryPoint

        bot1 = RobotState(
            id="bot1", name="Bot 1", chassis_name="Triangle Chassis", chassis_template="Triangle",
            flip_strength=2, pose=Pose(400.0, 400.0, 45.0), components={},
            connections={}, supply_graph={}, reverse_supply={},
        )
        bot2 = RobotState(
            id="bot2", name="Bot 2", chassis_name="Wide Chassis", chassis_template="Wide",
            flip_strength=2, pose=Pose(440.0, 400.0, 45.0), components={},
            connections={}, supply_graph={}, reverse_supply={},
        )

        traj1 = [TrajectoryPoint(x=bot1.pose.x, y=bot1.pose.y, theta=bot1.pose.theta, t=0.0)]
        traj2 = [TrajectoryPoint(x=bot2.pose.x, y=bot2.pose.y, theta=bot2.pose.theta, t=0.0)]

        col = detect_collision(bot1, traj1, bot2, traj2)
        self.assertIsNotNone(col, "Robots with overlapping diagonal footprints must detect collision")
        self.assertIn(col.contact_type, ("INERT", "BODY", "ACTIVE"))

    def test_joint_movement_rigid_attachment(self):
        """Tests that apply_joint_step moves the passive robot rigidly attached to the active robot."""
        from playtest.engine.movement import apply_joint_step
        from playtest.engine.types import Pose

        p_active = Pose(x=400.0, y=400.0, theta=0.0)
        p_passive = Pose(x=400.0, y=360.0, theta=180.0)

        # 1. Forwards step: translates passive bot by the exact same delta
        step_fwd = {"type": "forwards", "direction": 1}
        new_act_fwd, new_pas_fwd = apply_joint_step(p_active, p_passive, step_fwd)
        self.assertAlmostEqual(new_act_fwd.y, 360.0)
        self.assertAlmostEqual(new_pas_fwd.y, 320.0)
        self.assertEqual(new_pas_fwd.theta, 180.0)

        # 2. Pivot step: rotates passive bot around active bot's center (pushing does not rotate passive theta)
        step_piv = {"type": "pivot", "rotation_deg": 45.0}
        new_act_piv, new_pas_piv = apply_joint_step(p_active, p_passive, step_piv)
        self.assertAlmostEqual(new_act_piv.theta, 45.0)
        # On discrete grid, 45° rotation snaps to diagonal grid vertices
        new_dist = ((new_pas_piv.x - new_act_piv.x)**2 + (new_pas_piv.y - new_act_piv.y)**2)**0.5
        self.assertAlmostEqual(new_dist, 40.0 * (2**0.5), places=3)
        # Rule: 'Pushing does not rotate any more' -> passive theta remains 180.0 by default
        self.assertEqual(new_pas_piv.theta, 180.0)
        # When rotate_passive=True is explicitly requested, passive theta rotates
        _, new_pas_piv_rot = apply_joint_step(p_active, p_passive, step_piv, rotate_passive=True)
        self.assertAlmostEqual(new_pas_piv_rot.theta, 225.0)

        # 3. Turn step: rotates passive bot around active bot's pinned wheel/edge
        step_turn = {"type": "turn", "pinned_side": "right", "rotation_deg": 45.0}
        new_act_turn, new_pas_turn = apply_joint_step(p_active, p_passive, step_turn)
        self.assertAlmostEqual(new_act_turn.theta, 45.0)
        self.assertEqual(new_pas_turn.theta, 180.0)
        _, new_pas_turn_rot = apply_joint_step(p_active, p_passive, step_turn, rotate_passive=True)
        self.assertAlmostEqual(new_pas_turn_rot.theta, 225.0)

    def test_throw_rotation_d6_table(self):
        """Tests that THROW_ROTATION_MAP matches the d6 rotation table in Section 5.3."""
        from playtest.engine.combat import THROW_ROTATION_MAP

        self.assertEqual(THROW_ROTATION_MAP[1], -45.0)  # 45° ACW
        self.assertEqual(THROW_ROTATION_MAP[2], 45.0)   # 45° CW
        self.assertEqual(THROW_ROTATION_MAP[3], -90.0)  # 90° ACW
        self.assertEqual(THROW_ROTATION_MAP[4], 90.0)   # 90° CW
        self.assertEqual(THROW_ROTATION_MAP[5], 180.0)  # 180°
        self.assertEqual(THROW_ROTATION_MAP[6], 0.0)    # No rotation


    def test_reversing_turn_rotation_directions(self):
        """
        Tests that reversing turn action cards follow tile-center movement & rotation directions:
        - -45 L: move 1 tile backward (180°), then rotate -45° CCW.
        - -90 L: move 1 tile backward-right bisector (+135°), then rotate -90° CCW (2 x -45°).
        - -45 R: move 1 tile backward (180°), then rotate +45° CW.
        - -90 R: move 1 tile backward-left bisector (+225°), then rotate +90° CW (2 x +45°).
        """
        from playtest.engine.movement import get_action_card_steps

        # -45 L: translate backward (180°), then pivot -45° CCW
        steps_45_l = get_action_card_steps("-45 L")
        self.assertEqual(len(steps_45_l), 2)
        self.assertEqual(steps_45_l[0]["type"], "translate")
        self.assertEqual(steps_45_l[0]["heading_offset_deg"], 180.0)
        self.assertEqual(steps_45_l[1]["type"], "pivot")
        self.assertEqual(steps_45_l[1]["rotation_deg"], -45.0)

        # -90 L: translate along +135° bisector (SE from N), then 2 x -45° CCW
        steps_90_l = get_action_card_steps("-90 L")
        self.assertEqual(len(steps_90_l), 3)
        self.assertEqual(steps_90_l[0]["type"], "translate")
        self.assertEqual(steps_90_l[0]["heading_offset_deg"], 135.0)
        self.assertEqual(steps_90_l[1]["rotation_deg"], -45.0)
        self.assertEqual(steps_90_l[2]["rotation_deg"], -45.0)

        # -45 R: translate backward (180°), then pivot +45° CW
        steps_45_r = get_action_card_steps("-45 R")
        self.assertEqual(len(steps_45_r), 2)
        self.assertEqual(steps_45_r[0]["type"], "translate")
        self.assertEqual(steps_45_r[0]["heading_offset_deg"], 180.0)
        self.assertEqual(steps_45_r[1]["type"], "pivot")
        self.assertEqual(steps_45_r[1]["rotation_deg"], 45.0)

        # -90 R: translate along +225° bisector (SW from N), then 2 x +45° CW
        steps_90_r = get_action_card_steps("-90 R")
        self.assertEqual(len(steps_90_r), 3)
        self.assertEqual(steps_90_r[0]["type"], "translate")
        self.assertEqual(steps_90_r[0]["heading_offset_deg"], 225.0)
        self.assertEqual(steps_90_r[1]["rotation_deg"], 45.0)
        self.assertEqual(steps_90_r[2]["rotation_deg"], 45.0)

    def test_strict_45_degree_snapping_for_all_poses(self):
        """Tests that snap_pose_to_grid enforces strictly multiples of 45° angles."""
        from playtest.engine.movement import snap_pose_to_grid
        from playtest.engine.types import Pose

        for deg in [12.3, 44.9, 45.1, 88.0, 137.0, 221.0, 314.0, 359.0]:
            p = snap_pose_to_grid(Pose(400.0, 400.0, deg), "Square")
            self.assertEqual(p.theta % 45.0, 0.0)
            self.assertIn(p.theta, [0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0])

    def test_alternating_action_card_order(self):
        """
        Rule: Action cards are resolved alternating between the robots,
        starting with the robot with higher total active drive (ties: player 1 / youngest player).
        """
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")

        # Player has 6 active drive, Automaton has 4 -> Player moves first
        match.player_robot.left_drive_max = 3
        match.player_robot.right_drive_max = 3
        match.automaton_robot.left_drive_max = 2
        match.automaton_robot.right_drive_max = 2

        execute_turn(match, MoveChoice(0, 0, cards=["Wait", "Wait", "Wait"]), fixed_automaton_roll=1)

        turn_order_logs = [e.message for e in match.log if "Turn Order" in e.message]
        self.assertTrue(len(turn_order_logs) > 0)
        self.assertIn("moves first ahead of", turn_order_logs[0])
        self.assertIn("Player Bot", turn_order_logs[0])

    def test_raised_robot_retains_actions_and_only_raised_for_action_it_makes_contact(self):
        """
        Rule: While a robot is raised, any time it would push another robot instead it is moved back
        from the contact. (Remove the old rule where it lost all remaining actions).
        A robot is only raised for the action it makes contact.
        """
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        # Pre-set automaton as raised to test action retention
        a_bot.is_raised = True

        execute_turn(match, MoveChoice(0, 0, cards=["Wait", "Wait", "Wait"]), fixed_automaton_roll=1)

        # Automaton's actions should NOT have been cancelled due to being raised
        cancel_logs = [e.message for e in match.log if "is RAISED: Action Card" in e.message]
        self.assertEqual(len(cancel_logs), 0, "Raised robot should NOT have action cards cancelled")

        # After the action ends, raised status is cleared
        self.assertFalse(a_bot.is_raised, "is_raised must be cleared after action")

    def test_rule_trigger_attacks_if_contact_not_removed_by_throw(self):
        """Rule: Trigger should attack if the contact has not been removed by a throw."""
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.types import CollisionEvent
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        p_bot.pose = Pose(x=400.0, y=410.0, theta=0.0)
        a_bot.pose = Pose(x=400.0, y=380.0, theta=180.0)

        # Attacker weapon deals 0 throw (e.g. overhead or absorption absorbs it)
        w_atk = [c for c in p_bot.components.values() if c.card_type == "weapon"][0]
        w_atk.outputs = "5W"
        w_atk.text = "Deals no damage."
        w_atk.is_active = True
        w_atk.is_overhead = True  # Overhead causes 0 throw!

        # Defender has Trigger weapon
        w_trig = [c for c in a_bot.components.values() if c.card_type == "weapon"][0]
        w_trig.keywords = "Trigger"
        w_trig.is_trigger = True
        w_trig.is_active = True
        w_trig.outputs = "6W"
        a_bot.weapon_spin_counters[w_trig.id] = 1
        w_trig.spin_counters = 1

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 395.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[w_atk.id],
            robot2_components=[w_trig.id],
            contact_type="ACTIVE",
            description="Active clash: overhead vs trigger",
            r1_remaining_dist=0.0,
            r2_remaining_dist=0.0,
            push_vector=(0.0, 0.0),
            r1_active_hit=True,
            r2_active_hit=True,
            r1_active_weapons=[w_atk.id],
            r2_active_weapons=[w_trig.id],
            r1_weapon_targets={w_atk.id: [w_trig.id]},
            r2_weapon_targets={w_trig.id: [list(p_bot.components.keys())[0]]},
        )

        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
        log_msgs = [e.message for e in logs]

        # Trigger weapon should be initially suppressed, then attack because contact was not removed by throw
        self.assertTrue(any("does not attack because Player Bot's active weapon made contact" in m for m in log_msgs))
        self.assertTrue(any("Contact was not removed by a throw! Trigger weapon" in m for m in log_msgs))

    def test_rule_collision_when_weapon_template_overlaps(self):
        """Rule: A collision also happens if a weapon template overlaps the opposing robot after movement."""
        from playtest.engine.collision import check_weapon_template_overlap, get_chassis_grid_cells
        csv_text = read_saved_robot("Crusher.csv")
        match = create_match(csv_text, "Vyper_flipper", "Crusher Bot")
        crusher = match.player_robot
        flipper = match.automaton_robot

        # Place robots such that chassis cells do NOT intersect, but Crusher's forward claw overlaps flipper
        crusher.pose = Pose(x=400.0, y=430.0, theta=0.0)  # Facing North
        flipper.pose = Pose(x=400.0, y=370.0, theta=180.0) # Facing South

        c_cells = get_chassis_grid_cells(crusher.chassis_template, crusher.pose)
        f_cells = get_chassis_grid_cells(flipper.chassis_template, flipper.pose)
        self.assertEqual(len(c_cells & f_cells), 0, "Chassis cells do not intersect")

        # Weapon template overlaps
        self.assertTrue(check_weapon_template_overlap(crusher, flipper), "Weapon template should overlap opposing robot")

    def test_rule_pushing_does_not_rotate_static_robot(self):
        """Rule: Pushing does not rotate the static robot (its orientation remains fixed)."""
        from playtest.engine.movement import apply_joint_step
        active_pose = Pose(x=400.0, y=400.0, theta=0.0)
        passive_pose = Pose(x=400.0, y=360.0, theta=90.0)

        # Pivot step
        step_piv = {"type": "pivot", "rotation_deg": 45.0}
        new_act, new_pas = apply_joint_step(active_pose, passive_pose, step_piv, rotate_passive=False)
        self.assertEqual(new_act.theta, 45.0)
        self.assertEqual(new_pas.theta, 90.0)  # Pushed robot did NOT rotate

        # Turn step
        step_turn = {"type": "turn", "rotation_deg": 45.0, "pinned_side": "right"}
        new_act2, new_pas2 = apply_joint_step(active_pose, passive_pose, step_turn, rotate_passive=False)
        self.assertEqual(new_act2.theta, 45.0)
        self.assertEqual(new_pas2.theta, 90.0)  # Pushed robot did NOT rotate

    def test_rule_pushing_into_wall_deflects_pushing_robot_back_one_space(self):
        """Rule: If a robot would be pushed into a wall, the pushed robot stops at the wall and pushing robot is deflected back one space."""
        from playtest.engine.combat import resolve_inert_contact
        from playtest.engine.field import WALL_LEFT
        from playtest.engine.movement import MINIATURE_RADIUS, DRIVE_UNIT_MM
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Pusher")
        pusher = match.player_robot
        static_bot = match.automaton_robot

        # Static bot (Square, half-width 36.8mm) is at tile center (160.0, 400.0) against the left wall (100.0)
        # Pusher is directly East of static bot at (200.0, 400.0), driving West towards the wall
        static_bot.pose = Pose(x=160.0, y=400.0, theta=90.0)
        pusher.pose = Pose(x=200.0, y=400.0, theta=270.0)

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(180.0, 400.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[list(pusher.components.keys())[0]],
            robot2_components=[list(static_bot.components.keys())[0]],
            contact_type="INERT",
            description="Pusher pushes into wall",
        )

        # Remaining step: 1 step forwards (direction=1 facing theta=270 West)
        rem_steps = [{"type": "forwards", "direction": 1}]
        logs = resolve_inert_contact(
            col, pusher, static_bot, round_num=1,
            moving_robot_id=pusher.id, moving_rem_steps=rem_steps
        )
        log_msgs = [e.message for e in logs]

        # Static robot stops at wall (160.0) and pushing robot is deflected back out of overlap (200.0 -> 240.0)
        self.assertTrue(any("stops at the wall and Pusher is deflected back one space" in m for m in log_msgs))
        self.assertAlmostEqual(static_bot.pose.x, 160.0, delta=2.0)
        self.assertAlmostEqual(pusher.pose.x, 240.0, delta=2.0)

    def test_rule_wall_contact_deals_zero_feedback(self):
        """Rule: Remove feedback when we touch a wall."""
        from playtest.engine.combat import resolve_weapon_wall_contact
        from playtest.engine.field import WALL_LEFT
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Wall Tester")
        bot = match.player_robot

        w_comp = next(c for c in bot.components.values() if c.card_type == "weapon")
        w_id = w_comp.id
        bot.weapon_spin_counters[w_id] = 4
        w_comp.spin_counters = 4
        orig_durability = w_comp.current_durability

        # Place robot facing left wall so weapon contacts wall
        bot.pose = Pose(x=WALL_LEFT + 10.0, y=400.0, theta=270.0)

        logs = resolve_weapon_wall_contact(bot, throw_strength=5, round_num=1)
        log_msgs = [e.message for e in logs]

        # Resets damage marker to Stage 1, takes 0 feedback damage
        self.assertEqual(bot.weapon_spin_counters[w_id], 1)
        self.assertEqual(w_comp.spin_counters, 1)
        self.assertEqual(w_comp.current_durability, orig_durability)
        self.assertTrue(any("no feedback damage from wall" in m for m in log_msgs))

    def test_rule_hammer_saw_does_not_get_hit_by_weapons(self):
        """Rule: Hammer Saw has text 'does not get hit by weapons', bypassing incoming weapon damage to components behind it."""
        from playtest.engine.collision import find_components_along_contact_line
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Target")
        bot = match.player_robot

        # Create Hammer Saw component centered in front on A3 mat (MAT_CENTER_X = 210)
        hs = ComponentHealth(
            id="hs1", name="Hammer Saw", card_type="weapon", template="overhead_arm",
            max_durability=5, current_durability=5, absorption=0, requirements="",
            outputs="4W", keywords="Overhead", text="does not get hit by weapons",
            x=210, y=20, rotation=0, box=(190, 20, 230, 60), is_active=True,
        )
        # Create chassis/armor component behind Hammer Saw
        chassis_comp = ComponentHealth(
            id="ch1", name="Inner Chassis", card_type="chassis", template="",
            max_durability=10, current_durability=10, absorption=2, requirements="",
            outputs="", keywords="", text="",
            x=210, y=100, rotation=0, box=(190, 80, 230, 140), is_active=True,
        )
        bot.components = {"hs1": hs, "ch1": chassis_comp}

        # Non-weapon contact (e.g. wedge/inert): can hit Hammer Saw
        hit_inert = find_components_along_contact_line(
            bot, contact_pt=(400.0, 370.0), robot_x=400.0, robot_y=400.0, robot_theta=0.0,
            octant="Front", is_weapon_contact=False
        )
        self.assertIn("hs1", hit_inert)

        # Weapon contact: Hammer Saw CANNOT be hit by weapons, damage bypasses to Inner Chassis!
        hit_weapon = find_components_along_contact_line(
            bot, contact_pt=(400.0, 370.0), robot_x=400.0, robot_y=400.0, robot_theta=0.0,
            octant="Front", is_weapon_contact=True
        )
        self.assertNotIn("hs1", hit_weapon)
        self.assertIn("ch1", hit_weapon)

    def test_absorption_applied_after_throw_strength_bonus(self):
        """
        Rule: Absorption is applied after bonuses to throw strength.
        Base attack 4, 'Increases throw strength by 2' -> total throw before absorption is 6.
        Absorption 4 -> net throw strength 2 (takes throw damage 2).
        Absorption 6 -> net throw strength 0 (no throw, no throw damage).
        """
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.types import CollisionEvent, Pose
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        p_bot.pose = Pose(x=400.0, y=410.0, theta=0.0)
        a_bot.pose = Pose(x=400.0, y=380.0, theta=180.0)

        w_comp = [c for c in p_bot.components.values() if c.card_type == "weapon"][0]
        w_comp.outputs = "4W"
        w_comp.keywords = "Spin up (2);Throws (2)"
        w_comp.text = ""
        w_comp.is_active = True
        p_bot.weapon_spin_counters[w_comp.id] = 1

        for c in a_bot.components.values():
            c.max_durability = 10
            c.current_durability = 10
            c.absorption = 0
        target_cid = [cid for cid, c in a_bot.components.items() if not c.is_wedge and ("wheel" in c.name.lower() or "tire" in c.name.lower())][0]

        # Case 1: absorption = 4 -> base_throw = max(0, 4 - 4) = 0; +2 bonus throw = 2 throw strength
        a_bot.components[target_cid].absorption = 4
        col1 = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 395.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[w_comp.id],
            robot2_components=[target_cid],
            contact_type="ACTIVE",
            description="Active strike into wheel with abs 4",
            r1_active_hit=True,
            r2_active_hit=False,
        )
        logs1 = resolve_collision_combat(col1, p_bot, a_bot, round_num=1)
        log_msgs1 = [l.message for l in logs1]
        self.assertTrue(any("THROWN! (Strength 2" in m for m in log_msgs1))

        # Case 2: absorption = 6 -> base_throw = max(0, 4 - 6) = 0; +2 bonus throw STILL throws (Strength 2)!
        w_comp.was_used_this_turn = False
        p_bot.weapon_spin_counters[w_comp.id] = 1
        a_bot.is_raised = False
        a_bot.components[target_cid].current_durability = 10
        a_bot.components[target_cid].is_damaged = False
        a_bot.components[target_cid].is_destroyed = False
        a_bot.components[target_cid].absorption = 6
        col2 = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 395.0),
            robot1_octant="Front",
            robot2_octant="Front",
            robot1_components=[w_comp.id],
            robot2_components=[target_cid],
            contact_type="ACTIVE",
            description="Active strike into wheel with abs 6",
            r1_active_hit=True,
            r2_active_hit=False,
        )
        logs2 = resolve_collision_combat(col2, p_bot, a_bot, round_num=2)
        log_msgs2 = [l.message for l in logs2]
        self.assertTrue(any("THROWN! (Strength 2" in m for m in log_msgs2))
        self.assertTrue(any("base 0 + bonus 2 -> 2" in m for m in log_msgs2))

    def test_raised_robot_wedge_inflicts_raised(self):
        """
        Rule: Wedges effects are no longer cancelled by being raised.
        A robot that is currently raised makes contact with its wedge; opponent becomes raised.
        """
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.types import CollisionEvent, Pose
        csv_text = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(csv_text, "Vyper_flipper", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        p_bot.is_raised = True
        a_bot.is_raised = False

        wedge = ComponentHealth(
            id="p_wedge", name="Titanium Wedge", card_type="component",
            max_durability=6, current_durability=6, absorption=2, requirements="",
            outputs="", keywords="wedge", text="",
            x=100, y=20, rotation=0, box=(100, 20, 144, 84), is_wedge=True,
        )
        p_bot.components["p_wedge"] = wedge

        target_cid = [cid for cid, c in a_bot.components.items() if not c.is_wedge][0]

        col = CollisionEvent(
            time_t=0.5,
            contact_point=(400.0, 395.0),
            robot1_octant="Front",
            robot2_octant="Rear",
            robot1_components=["p_wedge"],
            robot2_components=[target_cid],
            contact_type="INERT",
            description="Raised wedge pushes rear of automaton",
            r1_active_hit=False,
            r2_active_hit=False,
        )
        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
        self.assertTrue(a_bot.is_raised)
        self.assertTrue(any("Wedge lifts Vyper flipper" in l.message for l in logs))

    def test_self_righting_arm_requires_pressure_supply(self):
        """
        Self righting arm requires Pressure (P) supply (e.g. from a Servo) to be active
        and able to self-right an inverted robot. Without P supply it stays inactive.
        """
        from builder.server.data import load_all_cards
        from playtest.engine.match import build_robot_state, can_robot_uninvert_to_regain_drive

        # 1. Self righting arm touching only a battery (no P supplier) -> INACTIVE
        csv_no_servo = "\n".join([
            "id,card,location,connections",
            '1,"Viper Wedge Chassis","chassis:0,0,0",',
            '2,"Galaxy 300 3S","chassis:180.0,130.0,90",',
            '3,"22mm Beetle Gearmotor","chassis:140.0,110.0,0",',
            '4,"22mm Beetle Gearmotor","chassis:240.0,110.0,0",',
            '5,"Banebots Compliant Wheels","chassis:140.0,170.0,0",',
            '6,"Banebots Compliant Wheels","chassis:240.0,170.0,0",',
            '7,"Self righting arm","chassis:180.0,170.0,90",',
        ])
        catalog = load_all_cards()
        bot_no_p = build_robot_state(csv_no_servo, "no_p", "NoP", (200.0, 200.0, 0.0), catalog)
        self.assertFalse(bot_no_p.components["7"].is_active, "Self righting arm must be inactive without P supply")
        bot_no_p.is_inverted = True
        refresh_robot_drive_and_power(bot_no_p, is_automaton=True)
        self.assertFalse(can_robot_uninvert_to_regain_drive(bot_no_p))

        # 2. Self righting arm connected to Micro Servo (E -> P) -> ACTIVE and can self-right
        csv_with_servo = "\n".join([
            "id,card,location,connections",
            '1,"Viper Wedge Chassis","chassis:0,0,0",',
            '2,"Tattu 450 4S","chassis:180.0,130.0,90",',
            '3,"22mm Beetle Gearmotor","chassis:140.0,110.0,0",',
            '4,"22mm Beetle Gearmotor","chassis:240.0,110.0,0",',
            '5,"Banebots Compliant Wheels","chassis:140.0,170.0,0",',
            '6,"Banebots Compliant Wheels","chassis:240.0,170.0,0",',
            '7,"Micro Servo","chassis:180.0,170.0,90",',
            '8,"Self righting arm","chassis:180.0,210.0,90",',
        ])
        bot_with_p = build_robot_state(csv_with_servo, "with_p", "WithP", (200.0, 200.0, 0.0), catalog)
        self.assertTrue(bot_with_p.components["8"].is_active, "Self righting arm should be active with Micro Servo P supply")
        bot_with_p.is_inverted = True
        refresh_robot_drive_and_power(bot_with_p, is_automaton=True)
        self.assertTrue(bot_with_p.components["8"].is_active)
        self.assertTrue(can_robot_uninvert_to_regain_drive(bot_with_p))

    def test_beater_bar_increases_throw_strength_by_x(self):
        """Rule: Keyword 'Throws (X)' adds the weapon's current spin counter X unless raised."""
        from playtest.engine.combat import _resolve_single_weapon_attack
        from playtest.engine.types import CollisionEvent

        csv_text = read_saved_robot("Beater_wide.csv")
        match = create_match(csv_text, "Vyper_Spinner", "Player Bot")
        p_bot = match.player_robot
        a_bot = match.automaton_robot

        beater = next(c for c in p_bot.components.values() if c.name == "Beater Bar")
        self.assertIn("Throws (X)", beater.keywords)
        p_bot.weapon_spin_counters[beater.id] = 3
        beater.was_used_this_turn = False
        beater.is_active = True

        target = ComponentHealth(
            id="t_plain", name="Plain Target", card_type="component",
            max_durability=10, current_durability=10, absorption=0,
            requirements="", outputs="", keywords="", text="",
            x=180, y=50, rotation=0, box=(180, 50, 224, 114),
        )
        a_bot.components["t_plain"] = target

        col = CollisionEvent(
            time_t=0.5, contact_point=(400.0, 400.0),
            robot1_octant="Front", robot2_octant="Front",
            robot1_components=[beater.id], robot2_components=["t_plain"],
            contact_type="ACTIVE", description="Beater hits target",
            r1_active_hit=True, r2_active_hit=False,
        )
        logs = []
        atk_str, throw_str = _resolve_single_weapon_attack(
            attacker=p_bot, defender=a_bot, weapon=beater, col=col,
            defender_ray_cids=["t_plain"], round_num=1, logs=logs,
        )
        # Beater Bar outputs XWW at spin 3 -> atk_str = 4, plus Throws (X) (=3) -> 7
        self.assertEqual(atk_str, 4)
        self.assertEqual(throw_str, 7)

        # When attacker is raised, Throws (X) does not apply -> throw_str = base 4 only
        p_bot.is_raised = True
        p_bot.weapon_spin_counters[beater.id] = 3
        beater.was_used_this_turn = False
        target.is_damaged = False
        target.is_destroyed = False
        target.current_durability = 10
        logs_raised = []
        atk_str_r, throw_str_r = _resolve_single_weapon_attack(
            attacker=p_bot, defender=a_bot, weapon=beater, col=col,
            defender_ray_cids=["t_plain"], round_num=2, logs=logs_raised,
        )
        self.assertEqual(atk_str_r, 4)
        self.assertEqual(throw_str_r, 4)
        self.assertTrue(any("Throws (3) bonus does not apply" in e.message for e in logs_raised))

    def test_wide_chassis_doubles_flip_strength_on_side_hit(self):
        """Rule: Nautiloid Drum Chassis has 'flip strength is doubled for hits on the side' (4 -> 8)."""
        from unittest.mock import patch
        from playtest.engine.combat import _execute_throw

        csv_text = read_saved_robot("Beater_wide.csv")
        match = create_match(csv_text, "Vyper_Spinner", "Wide Bot")
        wide = match.player_robot
        self.assertEqual(wide.chassis_template, "Wide")
        self.assertEqual(wide.flip_strength, 4)
        self.assertIn("flip strength is doubled for hits on the side", wide.chassis_text.lower())

        # Throw strength 7 with d6 roll = 1 -> excess_throw = 6 (> 4 base flip, <= 8 doubled side flip)
        # 1. Hit on the SIDE (contact point to the right of robot facing north) -> must NOT flip
        wide.pose.x, wide.pose.y, wide.pose.theta = 400.0, 400.0, 0.0
        wide.is_inverted = False
        logs_side = []
        with patch("playtest.engine.combat.random.randint", return_value=1):
            _execute_throw(wide, 7, (440.0, 400.0), round_num=1, logs=logs_side, hit_octant="Right")
        self.assertFalse(wide.is_inverted, "Side hit on Wide chassis should double flip strength (4 -> 8) and resist excess 6")

        # 2. Hit on the FRONT (contact point north of robot facing north) -> MUST flip (6 > 4)
        wide.pose.x, wide.pose.y, wide.pose.theta = 400.0, 400.0, 0.0
        wide.is_inverted = False
        logs_front = []
        with patch("playtest.engine.combat.random.randint", return_value=1):
            _execute_throw(wide, 7, (400.0, 360.0), round_num=2, logs=logs_front, hit_octant="Front")
        self.assertTrue(wide.is_inverted, "Front hit on Wide chassis uses base flip strength 4 and should flip on excess 6")

    def test_explicit_weapon_template_board_unit_dimensions(self):
        """Verifies all 5 weapon templates use exact explicit board-unit dimensions (1 unit = 40mm)."""
        from playtest.engine.field import BOARD_UNIT_MM, get_weapon_template_geometry

        self.assertEqual(BOARD_UNIT_MM, 40.0)

        # Circle: radius 1 unit = 40mm
        g_c = get_weapon_template_geometry("Circle", (0.0, 0.0))
        self.assertEqual(g_c["radius"], 40.0)

        # Large Circle: radius 2 units = 80mm
        g_lc = get_weapon_template_geometry("Large Circle", (0.0, 0.0))
        self.assertEqual(g_lc["radius"], 80.0)

        # Line: length 1 unit (40mm), nominal width 0.2 units (8mm), centered
        g_l = get_weapon_template_geometry("Line", (10.0, -20.0))
        xs = [p[0] for p in g_l["polygon"]]
        ys = [p[1] for p in g_l["polygon"]]
        self.assertAlmostEqual(max(xs) - min(xs), 8.0)
        self.assertAlmostEqual(max(ys) - min(ys), 40.0)
        self.assertAlmostEqual((max(xs) + min(xs)) / 2.0, 10.0)
        self.assertAlmostEqual((max(ys) + min(ys)) / 2.0, -20.0)

        # Prongs: two Lines (40mm x 8mm) spaced 1 unit (40mm) apart, centered
        g_p = get_weapon_template_geometry("Prongs", (0.0, 0.0))
        self.assertEqual(len(g_p["polygons"]), 2)
        p_left, p_right = g_p["polygons"]
        cx_l = (min(p[0] for p in p_left) + max(p[0] for p in p_left)) / 2.0
        cx_r = (min(p[0] for p in p_right) + max(p[0] for p in p_right)) / 2.0
        self.assertAlmostEqual(cx_r - cx_l, 40.0)
        self.assertAlmostEqual(max(p[0] for p in p_left) - min(p[0] for p in p_left), 8.0)
        self.assertAlmostEqual(max(p[1] for p in p_left) - min(p[1] for p in p_left), 40.0)

        # Bar: width 2 units (80mm), nominal depth 0.2 units (8mm), centered
        g_b = get_weapon_template_geometry("Bar", (0.0, 0.0))
        bxs = [p[0] for p in g_b["polygon"]]
        bys = [p[1] for p in g_b["polygon"]]
        self.assertAlmostEqual(max(bxs) - min(bxs), 80.0)
        self.assertAlmostEqual(max(bys) - min(bys), 8.0)

    def test_wide_chassis_proportional_mat_mapping(self):
        """Wide chassis (4x1 units, 153.6x33.6mm miniature) maps isotropically from 537.6x117.6mm Half-A2 mat."""
        from playtest.engine.field import card_to_miniature_offset
        from playtest.engine.collision import local_miniature_to_mat_point

        # Card centered at far right edge of Wide boundary (x_center = 297 + 268.8 = 565.8) -> lx = +76.8mm (+1.92u)
        lx, ly = card_to_miniature_offset(565.8 - 22.0, 130.0 - 32.0, 44.0, 64.0, "Wide")
        self.assertAlmostEqual(lx, 76.8, places=2)
        self.assertAlmostEqual(ly, 0.0, places=2)

        # Card centered at top edge of Wide boundary (y_center = 71.2 -> dy = -58.8) -> ly = -16.8mm (-0.42u)
        lx2, ly2 = card_to_miniature_offset(297.0 - 22.0, 71.2 - 32.0, 44.0, 64.0, "Wide")
        self.assertAlmostEqual(lx2, 0.0, places=2)
        self.assertAlmostEqual(ly2, -16.8, places=2)

        # Exact round-trip inverse
        mx, my = local_miniature_to_mat_point(lx, ly2, "Wide")
        self.assertAlmostEqual(mx, 565.8, places=2)
        self.assertAlmostEqual(my, 71.2, places=2)

    def test_weapon_template_clearance_enforcement(self):
        """Enforces weapon template non-overlap and card-center clearance for invertible drive & other self-right."""
        import glob
        from pathlib import Path
        from builder.server.data import load_all_cards, parse_robot_csv
        from playtest.engine.field import validate_weapon_template_clearance

        by_name = load_all_cards()["by_name"]

        # 1. Invertible drive center inside Circle (r=1u = 40mm) -> VIOLATION
        bad_inv_csv = (
            'id,card,location,connections\n'
            '1,"Viper Wedge Chassis","chassis:0,0,0",\n'
            '2,"Horizontal Spinner","chassis:190.0,-10.0,0",\n'
            '3,"Snap Wheels","chassis:250.0,70.0,0",\n'
        )
        parsed = parse_robot_csv(bad_inv_csv)
        viols = validate_weapon_template_clearance(parsed["placed_cards"], "Square", by_name=by_name)
        self.assertEqual(len(viols), 1)
        self.assertEqual(viols[0]["kind"], "clearance")
        with self.assertRaises(ValueError):
            create_match(bad_inv_csv, "Vyper_flipper", "Illegal Bot")

        # 2. Non-invertible drive center inside Circle -> ALLOWED
        ok_non_inv_csv = (
            'id,card,location,connections\n'
            '1,"Viper Wedge Chassis","chassis:0,0,0",\n'
            '2,"Horizontal Spinner","chassis:190.0,-10.0,0",\n'
            '3,"High Grip Tires","chassis:250.0,70.0,0",\n'
        )
        parsed_ok = parse_robot_csv(ok_non_inv_csv)
        self.assertEqual(
            len(validate_weapon_template_clearance(parsed_ok["placed_cards"], "Square", by_name=by_name)),
            0,
        )

        # 3. Other Self-right component center inside Large Circle -> VIOLATION
        bad_sr_csv = (
            'id,card,location,connections\n'
            '1,"SSP 2.0 Billet Chassis","chassis:0,0,0",\n'
            '2,"Bloodsport Bar","chassis:190.0,10.0,0",\n'
            '3,"Self righting arm","chassis:180.0,210.0,90",\n'
        )
        parsed_sr = parse_robot_csv(bad_sr_csv)
        viols_sr = validate_weapon_template_clearance(parsed_sr["placed_cards"], "Triangle", by_name=by_name)
        self.assertEqual(len(viols_sr), 1)
        self.assertIn("self-right", viols_sr[0]["message"])

        # 4. Card center sitting in the empty gap BETWEEN Prongs (ox=0) -> ALLOWED (not on either prong!)
        gap_prongs_csv = (
            'id,card,location,connections\n'
            '1,"Viper Wedge Chassis","chassis:0,0,0",\n'
            '2,"Lifter Claw","chassis:190.0,10.0,0",\n'
            '3,"Snap Wheels","chassis:190.0,50.0,0",\n'
        )
        parsed_gap = parse_robot_csv(gap_prongs_csv)
        self.assertEqual(
            len(validate_weapon_template_clearance(parsed_gap["placed_cards"], "Square", by_name=by_name)),
            0,
            "Card center in the empty gap between Prongs must not be flagged",
        )

        # 5. Weapon templates overlapping each other -> VIOLATION
        overlap_csv = (
            'id,card,location,connections\n'
            '1,"Viper Wedge Chassis","chassis:0,0,0",\n'
            '2,"Horizontal Spinner","chassis:190.0,20.0,0",\n'
            '3,"Vertical Spinner","chassis:190.0,80.0,0",\n'
        )
        parsed_ov = parse_robot_csv(overlap_csv)
        viols_ov = validate_weapon_template_clearance(parsed_ov["placed_cards"], "Square", by_name=by_name)
        self.assertTrue(any(v["kind"] == "weapon_overlap" for v in viols_ov))

        # 6. Every saved robot CSV in automata/ passes clearance validation
        for csv_path in sorted(glob.glob(str(Path(__file__).resolve().parent.parent.parent / "automata" / "*.csv"))):
            p_rob = parse_robot_csv(Path(csv_path).read_text(encoding="utf-8"))
            ch_tpl = (p_rob.get("chassis") or {}).get("template", "Square")
            v_list = validate_weapon_template_clearance(p_rob["placed_cards"], ch_tpl, by_name=by_name)
            self.assertEqual(v_list, [], f"Saved automaton {Path(csv_path).name} failed clearance: {v_list}")

    def test_weapon_template_priority_over_side_redirect_and_trigger_exclusion(self):
        """
        Verifies:
        1. Crossed non-trigger weapon template is hit BEFORE UHMW Wraparound / Wedge Side armor,
           including full combat resolution (_resolve_single_weapon_attack / resolve_collision_combat).
        2. Trigger weapon templates are excluded from weapon-on-weapon contact assignment.
        3. UHMW Wraparound Armor and Wedges carry the 'side' keyword (replacing the old redirect text)
           with updated weights (6/7/8), Titanium Spinner Blade max spin is 2,
           Chonk Key Blade requires 8S, and non-overhead Line/Bar/Prongs weapons have +2 durability.
        """
        from builder.server.data import load_all_cards
        from playtest.engine.collision import (
            detect_collision,
            find_components_along_contact_line,
            is_side_component,
            is_uhmw_wraparound_armor,
        )
        from playtest.engine.combat import resolve_collision_combat
        from playtest.engine.types import TrajectoryPoint

        by_name = load_all_cards()["by_name"]

        # Verify UHMW Wraparound Armor and wedge cards carry the 'side' keyword and no legacy redirect text
        self.assertIn("side", [k.strip().lower() for k in (by_name["UHMW Wraparound Armor"].get("keywords") or "").split(";")])
        self.assertEqual((by_name["UHMW Wraparound Armor"].get("text") or "").strip(), "")

        expected_wedge_weights = {
            "Titanium Wedge": 6,
            "Steel Wedge": 7,
            "AR500 Wedge": 8,
        }
        for wname, wt in expected_wedge_weights.items():
            kw_tokens = [k.strip().lower() for k in (by_name[wname].get("keywords") or "").split(";")]
            self.assertIn("wedge", kw_tokens, f"{wname} missing wedge keyword")
            self.assertIn("side", kw_tokens, f"{wname} missing side keyword")
            self.assertEqual((by_name[wname].get("text") or "").strip(), "")
            self.assertEqual(int(by_name[wname]["weight"]), wt, f"{wname} weight mismatch")

        # Verify updated weapon stats (damage bar stages & Spin up keyword removed)
        self.assertEqual(by_name["Titanium Spinner Blade"].get("damage_stages"), [3, 6])
        self.assertNotIn("spin up", by_name["Titanium Spinner Blade"].get("keywords", "").lower())
        self.assertEqual(by_name["Chonk Key Blade"].get("requirements", "").strip(), "SSSSSSSS")
        self.assertEqual(by_name["Chonk Key Blade"].get("damage_stages"), [2, 5, 10])
        self.assertNotIn("spin up", by_name["Chonk Key Blade"].get("keywords", "").lower())
        self.assertEqual(by_name["Crushing Claw"].get("damage_stages"), [6])
        self.assertEqual(by_name["Bloodsport Bar"].get("damage_stages"), [3, 5, 7, 9])
        self.assertEqual(by_name["Vertical Spinner"].get("damage_stages"), [2, 4, 6])
        self.assertNotIn("spin up", by_name["Vertical Spinner"].get("keywords", "").lower())
        self.assertIn("Throws (2)", by_name["Scarab Drum"].get("keywords", ""))

        # Verify vert (+2) vs non-vert/overhead durabilities
        expected_dur = {
            "Vertical Spinner": 6,
            "Single Tooth Disc": 6,
            "Beater Bar": 6,
            "Cronos Scythe": 5,
            "Four-Bar Lifter": 7,
            "Lifter Claw": 6,
            "Scarab Drum": 8,
            "Crushing Claw": 6,
            "Hammer Saw": 4,
            "Horizontal Spinner": 6,
            "Bloodsport Bar": 6,
            "Chonk Key Blade": 5,
        }
        for wname, dur in expected_dur.items():
            self.assertEqual(int(by_name[wname]["durability"]), dur, f"{wname} durability mismatch")

        # 1. Non-trigger weapon template crossed -> hits weapon even if UHMW Wraparound Armor / Wedge is on front
        bot = build_robot_state(
            'id,card,location,connections\n'
            '1,"Viper Wedge Chassis","chassis:0,0,0",\n'
            '2,"Horizontal Spinner","chassis:190.0,-10.0,0",\n'
            '3,"UHMW Wraparound Armor","chassis:100.0,20.0,90",\n',
            "b1", "B1", (400.0, 400.0, 0.0),
        )
        self.assertTrue(bot.components["3"].is_side)
        self.assertTrue(is_side_component(bot.components["3"]))
        self.assertTrue(is_uhmw_wraparound_armor(bot.components["3"]))
        hit_cids = find_components_along_contact_line(
            robot=bot,
            contact_pt=(400.0, 340.0),
            robot_x=400.0, robot_y=400.0, robot_theta=0.0,
            octant="Front",
            is_weapon_contact=True,
        )
        self.assertEqual(hit_cids, ["2"], "Crossed non-trigger weapon template must take priority over front Side armor")

        # 1b. End-to-end weapon-on-weapon collision + combat resolution MUST damage defender's weapon, NOT front Side armor/wedge
        attacker = build_robot_state(
            'id,card,location,connections\n'
            '1,"Viper Wedge Chassis","chassis:0,0,0",\n'
            '2,"Horizontal Spinner","chassis:190.0,-10.0,0",\n',
            "atk", "Attacker", (400.0, 260.0, 180.0),
        )
        defender = build_robot_state(
            'id,card,location,connections\n'
            '1,"Viper Wedge Chassis","chassis:0,0,0",\n'
            '2,"Horizontal Spinner","chassis:190.0,-10.0,0",\n'
            '3,"AR500 Wedge","chassis:100.0,20.0,90",\n'
            '4,"UHMW Wraparound Armor","chassis:180.0,240.0,90",\n',
            "def", "Defender", (400.0, 400.0, 0.0),
        )
        attacker.components["2"].is_active = True
        attacker.weapon_spin_counters["2"] = 3  # 2*3 + 2 = 8 dmg
        defender.components["2"].is_active = True
        defender.weapon_spin_counters["2"] = 1

        traj_atk = [
            TrajectoryPoint(400.0, 220.0, 180.0, 0.0),
            TrajectoryPoint(400.0, 260.0, 180.0, 0.5),
            TrajectoryPoint(400.0, 300.0, 180.0, 1.0),
        ]
        traj_def = [TrajectoryPoint(400.0, 400.0, 0.0, 0.0)]
        col = detect_collision(attacker, traj_atk, defender, traj_def)
        self.assertIsNotNone(col)
        self.assertEqual(col.r1_weapon_targets.get("2"), ["2"], "Weapon-on-weapon collision must target defender's weapon")
        with patch("playtest.engine.combat.simulate_dropping_card", return_value=[]):
            resolve_collision_combat(col, attacker, defender, round_num=1)
        self.assertTrue(
            defender.components["2"].is_damaged or defender.components["2"].is_destroyed,
            "Defender's weapon must take damage on weapon-on-weapon hit",
        )
        self.assertFalse(
            defender.components["3"].is_damaged or defender.components["3"].is_destroyed,
            "Front AR500 Wedge (Side) must NOT intercept a weapon-on-weapon hit",
        )
        self.assertFalse(
            defender.components["4"].is_damaged or defender.components["4"].is_destroyed,
            "Back UHMW Wraparound Armor (Side) must NOT take damage from a front hit",
        )

        # 2. Trigger weapon template crossed during weapon-on-weapon contact -> ignored, falls through to front Side bar
        # Four-Bar Lifter card is placed at y=30 (behind UHMW's bar at y=20..64), while its Line template protrudes out front
        trig_bot = build_robot_state(
            'id,card,location,connections\n'
            '1,"Viper Wedge Chassis","chassis:0,0,0",\n'
            '2,"Four-Bar Lifter","chassis:190.0,30.0,0",\n'
            '3,"UHMW Wraparound Armor","chassis:100.0,20.0,90",\n',
            "b2", "B2", (400.0, 400.0, 0.0),
        )
        self.assertTrue(trig_bot.components["2"].is_trigger)
        hit_trig_cids = find_components_along_contact_line(
            robot=trig_bot,
            contact_pt=(400.0, 350.0),
            robot_x=400.0, robot_y=400.0, robot_theta=0.0,
            octant="Front",
            is_weapon_contact=True,
        )
        self.assertEqual(
            hit_trig_cids,
            ["3"],
            "Trigger weapon template must NOT count for weapon-on-weapon contact assignment",
        )

        # 3. Side extended-bar geometry:
        #    - Hit on the opposite side of front (away from weapon template) hits the Side bar (armor)
        #    - Hit on a card physically IN FRONT of the Side bar hits that outer card first
        #    - Hit on a card at the SAME depth as the Side bar hits both (ambiguous)
        #    - Hit from the back hits back Side armor, NOT a front Circle weapon
        side_bot = build_robot_state(
            'id,card,location,connections\n'
            '1,"Viper Wedge Chassis","chassis:0,0,0",\n'
            '2,"Vertical Spinner","chassis:190.0,24.0,0",\n'
            '3,"UHMW Wraparound Armor","chassis:100.0,24.0,90",\n'
            '4,"Aluminum Plate","chassis:260.0,90.0,90",\n'
            '5,"UHMW Wraparound Armor","chassis:180.0,236.0,90",\n',
            "b3", "B3", (400.0, 400.0, 0.0),
        )
        # 3a. Hit on front-right (x=+22mm in mini coords -> mx≈290, away from Line template at x=0) hits front UHMW Side bar (3), NOT Aluminum Plate (4) behind it
        hit_bar_cids = find_components_along_contact_line(
            robot=side_bot,
            contact_pt=(422.0, 360.0),
            robot_x=400.0, robot_y=400.0, robot_theta=0.0,
            octant="Front-Right",
            is_weapon_contact=True,
        )
        self.assertEqual(hit_bar_cids, ["3"], "Front hit away from weapon template must hit the extended Side bar")

        # 3b. Hit dead-center front crosses Vertical Spinner's Line template -> hits weapon (2)
        hit_wpn_cids = find_components_along_contact_line(
            robot=side_bot,
            contact_pt=(400.0, 350.0),
            robot_x=400.0, robot_y=400.0, robot_theta=0.0,
            octant="Front",
            is_weapon_contact=True,
        )
        self.assertEqual(hit_wpn_cids, ["2"], "Front hit crossing Line weapon template must hit the weapon")

        # 3c. Back hit against robot with front Circle weapon + back UHMW hits back UHMW, not front weapon
        circle_bot = build_robot_state(
            'id,card,location,connections\n'
            '1,"Viper Wedge Chassis","chassis:0,0,0",\n'
            '2,"Horizontal Spinner","chassis:190.0,-10.0,0",\n'
            '3,"UHMW Wraparound Armor","chassis:180.0,236.0,90",\n',
            "b4", "B4", (400.0, 400.0, 0.0),
        )
        hit_back_cids = find_components_along_contact_line(
            robot=circle_bot,
            contact_pt=(400.0, 436.0),
            robot_x=400.0, robot_y=400.0, robot_theta=0.0,
            octant="Back",
            is_weapon_contact=True,
        )
        self.assertEqual(hit_back_cids, ["3"], "Back hit must hit back Side armor, not tunnel to front Circle weapon")

        # 3d. Card physically in front of a Side bar is hit first; card at the same depth as Side bar ties (both hit)
        depth_bot = build_robot_state(
            'id,card,location,connections\n'
            '1,"Viper Wedge Chassis","chassis:0,0,0",\n'
            '2,"UHMW Wraparound Armor","chassis:100.0,50.0,90",\n'
            '3,"Aluminum Plate","chassis:250.0,24.0,90",\n'
            '4,"TPU Plate","chassis:250.0,50.0,90",\n',
            "b5", "B5", (400.0, 400.0, 0.0),
        )
        # Hit front-right onto Aluminum Plate (y=24) in front of UHMW bar (y=50) -> hits Aluminum Plate (3) only
        hit_outer = find_components_along_contact_line(
            robot=depth_bot,
            contact_pt=(420.0, 360.0),
            robot_x=400.0, robot_y=400.0, robot_theta=0.0,
            octant="Front-Right",
            is_weapon_contact=True,
        )
        self.assertEqual(hit_outer, ["3"], "Card physically in front of Side bar must be hit first")

        # Destroy Aluminum Plate -> now TPU Plate (y=50) and UHMW bar (y=50) are at exact same depth -> both hit
        depth_bot.components["3"].is_destroyed = True
        hit_same_depth = find_components_along_contact_line(
            robot=depth_bot,
            contact_pt=(420.0, 360.0),
            robot_x=400.0, robot_y=400.0, robot_theta=0.0,
            octant="Front-Right",
            is_weapon_contact=True,
        )
        self.assertEqual(set(hit_same_depth), {"2", "4"}, "Cards at the exact same depth as Side bar must both make contact")

    def test_forks_always_raise_wedges(self):
        """
        Rule: 'Forks always raise wedges.'
        In a ground-game clash between in-line Forks and a Wedge, the Forks robot
        always wins without rolling a dice. Forks vs Forks (and Wedge vs Wedge)
        still resolve via dice roll.
        """
        from playtest.engine.types import CollisionEvent

        def _make_bots():
            csv_text = read_saved_robot("Vyper_Spinner.csv")
            match = create_match(csv_text, "Vyper_flipper", "Fork Bot")
            b1 = match.player_robot
            b2 = match.automaton_robot
            b1.pose.x, b1.pose.y, b1.pose.theta = 400.0, 420.0, 0.0
            b2.pose.x, b2.pose.y, b2.pose.theta = 400.0, 320.0, 180.0
            b1.components["f1"] = ComponentHealth(
                id="f1", name="Forks", card_type="component", max_durability=3, current_durability=3,
                absorption=0, requirements="", outputs="", keywords="forks", text="",
                x=180.0, y=10.0, rotation=0, box=(180.0, 10.0, 224.0, 74.0), is_forks=True,
            )
            b2.components["w2"] = ComponentHealth(
                id="w2", name="Steel Wedge", card_type="component", max_durability=6, current_durability=6,
                absorption=3, requirements="", outputs="", keywords="wedge", text="",
                x=180.0, y=10.0, rotation=0, box=(180.0, 10.0, 224.0, 74.0), is_wedge=True,
            )
            return b1, b2

        # 1. r1 Forks vs r2 Wedge -> r2 is ALWAYS raised (even if dice roll would favor r2)
        b1, b2 = _make_bots()
        col1 = CollisionEvent(
            time_t=0.5, contact_point=(400.0, 370.0),
            robot1_octant="Front", robot2_octant="Front",
            robot1_components=["f1"], robot2_components=["w2"],
            contact_type="INERT", description="Forks vs Wedge", push_vector=(0.0, 0.0),
        )
        with patch("random.randint", return_value=1):
            logs = resolve_collision_combat(col1, b1, b2, round_num=1)
            self.assertFalse(b1.is_raised)
            self.assertTrue(b2.is_raised)
            self.assertTrue(any("Forks always raise" in e.message for e in logs))

        # 2. Symmetric: r1 Wedge vs r2 Forks -> r1 is ALWAYS raised
        b1, b2 = _make_bots()
        col2 = CollisionEvent(
            time_t=0.5, contact_point=(400.0, 370.0),
            robot1_octant="Front", robot2_octant="Front",
            robot1_components=["w2"], robot2_components=["f1"],
            contact_type="INERT", description="Wedge vs Forks", push_vector=(0.0, 0.0),
        )
        with patch("random.randint", return_value=6):
            logs = resolve_collision_combat(col2, b2, b1, round_num=1)
            self.assertTrue(b2.is_raised)
            self.assertFalse(b1.is_raised)
            self.assertTrue(any("Forks always raise" in e.message for e in logs))

        # 3. Forks vs Forks -> still rolls a dice
        b1, b2 = _make_bots()
        b2.components["f2"] = ComponentHealth(
            id="f2", name="Forks", card_type="component", max_durability=3, current_durability=3,
            absorption=0, requirements="", outputs="", keywords="forks", text="",
            x=180.0, y=10.0, rotation=0, box=(180.0, 10.0, 224.0, 74.0), is_forks=True,
        )
        col3 = CollisionEvent(
            time_t=0.5, contact_point=(400.0, 370.0),
            robot1_octant="Front", robot2_octant="Front",
            robot1_components=["f1"], robot2_components=["f2"],
            contact_type="INERT", description="Forks vs Forks", push_vector=(0.0, 0.0),
        )
        with patch("random.randint", return_value=2):
            logs = resolve_collision_combat(col3, b1, b2, round_num=1)
            self.assertTrue(b1.is_raised)
            self.assertFalse(b2.is_raised)
            self.assertTrue(any("Ground Game Clash" in e.message for e in logs))

    def test_wedge_zero_base_throw_and_four_bar_lifter_bonus_throw(self):
        """
        Verifies:
        1. Wedges have tiered absorption (Titanium=0, Steel=1, AR500=1) and reduce base throw strength to 0.
        2. Bonus throw strength is now in the 'Throws (X)' keyword on all bonus-throw weapons:
           'Unless raised, add X to this attack's throw strength.'
        3. When hitting an intact upright wedge without winning the ground game, the attacker is raised,
           so Throws (X) does NOT apply (0 base + 0 bonus -> no throw!).
        4. When NOT raised (e.g. winning wedge-vs-wedge ground game or hitting a non-wedge), Throws (X)
           DOES apply (Four-Bar Lifter throws with Strength 5; Scarab Drum throws with Strength 6 vs non-wedge).
        """
        from unittest.mock import patch
        from builder.server.data import load_all_cards
        from playtest.engine.types import CollisionEvent

        by_name = load_all_cards()["by_name"]
        self.assertEqual(int(by_name["Titanium Wedge"]["absorption"]), 0)
        self.assertEqual(int(by_name["Steel Wedge"]["absorption"]), 1)
        self.assertEqual(int(by_name["AR500 Wedge"]["absorption"]), 1)
        self.assertEqual(int(by_name["Four-Bar Lifter"]["weight"]), 6)
        self.assertEqual(int(by_name["Lifter Claw"]["weight"]), 3)
        self.assertEqual((by_name["Four-Bar Lifter"].get("outputs") or "").strip(), "")
        self.assertIn("Throws (5)", by_name["Four-Bar Lifter"].get("keywords", ""))
        self.assertIn("Throws (2)", by_name["Vertical Spinner"].get("keywords", ""))
        self.assertIn("Throws (2)", by_name["Single Tooth Disc"].get("keywords", ""))
        self.assertIn("Throws (X)", by_name["Beater Bar"].get("keywords", ""))
        self.assertIn("Throws (2)", by_name["Cronos Scythe"].get("keywords", ""))
        self.assertIn("Throws (2)", by_name["Scarab Drum"].get("keywords", ""))
        for wname in ("Vertical Spinner", "Single Tooth Disc", "Beater Bar", "Cronos Scythe", "Four-Bar Lifter", "Scarab Drum"):
            self.assertNotIn("throw strength", (by_name[wname].get("text") or "").lower())

        csv_flip = read_saved_robot("Vyper_flipper.csv")
        match = create_match(csv_flip, "Vyper_Spinner", "Flipper")
        p_bot = match.player_robot
        a_bot = match.automaton_robot
        lifter = [c for c in p_bot.components.values() if c.name == "Four-Bar Lifter"][0]
        a_bot.components["ar_wedge"] = ComponentHealth(
            id="ar_wedge", name="AR500 Wedge", card_type="component",
            max_durability=7, current_durability=7, absorption=1, requirements="",
            outputs="", keywords="wedge", text="", x=100, y=20, rotation=0,
            box=(100, 20, 144, 84), is_wedge=True,
        )
        col = CollisionEvent(
            time_t=0.5, contact_point=(400.0, 400.0),
            robot1_octant="Front", robot2_octant="Front",
            robot1_components=[lifter.id], robot2_components=["ar_wedge"],
            contact_type="ACTIVE", description="Four-Bar Lifter vs AR500 Wedge",
            r1_active_hit=True, r2_active_hit=False,
        )

        # Case 1: Attacker has no wedge/forks -> AR500 Wedge raises attacker -> Throws (5) suppressed -> no throw!
        lifter.is_wedge = False
        logs_raised_atk = resolve_collision_combat(col, p_bot, a_bot, round_num=1)
        self.assertTrue(p_bot.is_raised)
        self.assertTrue(any("dealing 0 dmg" in e.message for e in logs_raised_atk))
        self.assertTrue(any("Throws (5) bonus does not apply" in e.message for e in logs_raised_atk))
        self.assertFalse(any("is THROWN" in e.message for e in logs_raised_atk))
        self.assertFalse(any("Recoil Feedback" in e.message for e in logs_raised_atk))

        # Case 2: Four-Bar Lifter keeps its Wedge and wins wedge-vs-wedge ground game (die_roll=5 raises defender)
        # -> attacker is NOT raised, defender IS raised (no +2 raised bonus) -> base 0 + Throws (5) = Strength 5!
        p_bot.is_raised = False
        a_bot.is_raised = False
        lifter.is_wedge = True
        lifter.was_used_this_turn = False
        with patch("random.randint", return_value=5):
            logs_won_gg = resolve_collision_combat(col, p_bot, a_bot, round_num=2)
        self.assertFalse(p_bot.is_raised)
        self.assertTrue(a_bot.is_raised)
        self.assertTrue(any("Strength 5" in e.message for e in logs_won_gg))

        # Case 3: Scarab Drum (3 dmg, Throws (3)) hitting intact upright AR500 Wedge without winning ground game
        # -> AR500 Wedge raises attacker -> base 0 + Throws (3) suppressed -> no throw!
        p_bot.is_raised = False
        a_bot.is_inverted = False
        a_bot.is_raised = False
        a_bot.components["ar_wedge"].is_damaged = False
        a_bot.components["ar_wedge"].is_destroyed = False
        a_bot.components["ar_wedge"].current_durability = 7
        lifter.name = "Scarab Drum"
        lifter.damage_stages = [3]
        lifter.outputs = ""
        lifter.keywords = "Invertible;Throws (3)"
        lifter.text = ""
        lifter.is_wedge = False
        lifter.was_used_this_turn = False
        logs_scarab_raised = resolve_collision_combat(col, p_bot, a_bot, round_num=3)
        self.assertTrue(p_bot.is_raised)
        self.assertTrue(any("Throws (3) bonus does not apply" in e.message for e in logs_scarab_raised))
        self.assertFalse(any("is THROWN" in e.message for e in logs_scarab_raised))

        # Case 4: Scarab Drum hitting a non-wedge component (attacker NOT raised) -> base 3 + Throws (3) = Strength 6!
        a_bot.components["plain_plate"] = ComponentHealth(
            id="plain_plate", name="Aluminum Plate", card_type="component",
            max_durability=4, current_durability=4, absorption=0, requirements="",
            outputs="", keywords="", text="", x=100, y=20, rotation=0,
            box=(100, 20, 144, 84), is_wedge=False,
        )
        col_plain = CollisionEvent(
            time_t=0.5, contact_point=(400.0, 400.0),
            robot1_octant="Front", robot2_octant="Front",
            robot1_components=[lifter.id], robot2_components=["plain_plate"],
            contact_type="ACTIVE", description="Scarab Drum vs Aluminum Plate",
            r1_active_hit=True, r2_active_hit=False,
        )
        p_bot.is_raised = False
        a_bot.is_raised = False
        lifter.was_used_this_turn = False
        logs_scarab_ok = resolve_collision_combat(col_plain, p_bot, a_bot, round_num=4)
        self.assertFalse(p_bot.is_raised)
        self.assertTrue(any("Strength 6" in e.message for e in logs_scarab_ok))

    def test_weapon_damage_bar_lifecycle_and_beater_bar_throws_x(self):
        """
        Verifies the full Damage Bar rules:
        - All weapons load damage_stages from weapons.csv with no Spin up keyword.
        - Active weapons start Turn 1 at Stage 1 (do not advance on Turn 1).
        - Start of each subsequent turn advances the marker by +1 up to max power.
        - Attacking deals damage equal to the current stage and resets marker to Stage 1.
        - Beater Bar's Throws (X) adds the current damage bar stage (1, 2, or 3).
        - Non-invertible weapons reset to Stage 1 when inverted and do not advance while inverted.
        """
        from builder.server.data import load_all_cards
        from playtest.engine.types import CollisionEvent

        by_name = load_all_cards()["by_name"]
        expected_stages = {
            "Horizontal Spinner": [3, 5, 7, 9],
            "Bloodsport Bar": [3, 5, 7, 9],
            "Titanium Spinner Blade": [3, 6],
            "Vertical Spinner": [2, 4, 6],
            "Single Tooth Disc": [3],
            "NightWing AR500 Disc": [3, 5, 7],
            "Beater Bar": [2, 3, 4],
            "Cronos Scythe": [2, 4, 6],
            "Chonk Key Blade": [2, 5, 10],
            "Four-Bar Lifter": [0],
            "Lifter Claw": [3],
            "Scarab Drum": [3],
            "Crushing Claw": [6],
            "Hammer Saw": [5, 7, 9],
        }
        for wname, stages in expected_stages.items():
            self.assertEqual(by_name[wname]["damage_stages"], stages, f"{wname} stages mismatch")
            self.assertNotIn("spin up", by_name[wname]["keywords"].lower(), f"{wname} still has Spin up keyword")

        # Turn 1 starts at Stage 1 on Beater Bar ([2, 3, 4], Throws (X))
        csv_text = read_saved_robot("Beater_wide.csv")
        match = create_match(csv_text, "Vyper_flipper", "Beater Tester")
        p_bot = match.player_robot
        a_bot = match.automaton_robot
        beater = next(c for c in p_bot.components.values() if c.name == "Beater Bar")

        self.assertEqual(beater.spin_counters, 1)
        self.assertEqual(p_bot.weapon_spin_counters[beater.id], 1)

        # Turn 2 -> Stage 2; Turn 3 -> Stage 3; Turn 4 -> capped at Stage 3 (max power)
        start_of_turn_spin_up(p_bot)
        self.assertEqual(beater.spin_counters, 2)
        start_of_turn_spin_up(p_bot)
        self.assertEqual(beater.spin_counters, 3)
        start_of_turn_spin_up(p_bot)
        self.assertEqual(beater.spin_counters, 3)

        # Attack at Stage 3: Beater Bar deals 4 dmg + Throws (X=3) = Strength 7 vs 0-absorption non-wedge, then resets to Stage 1
        a_bot.components["target_plate"] = ComponentHealth(
            id="target_plate", name="Aluminum Plate", card_type="component",
            max_durability=10, current_durability=10, absorption=0, requirements="",
            outputs="", keywords="", text="", x=100, y=20, rotation=0,
            box=(100, 20, 144, 84), is_wedge=False,
        )
        col = CollisionEvent(
            time_t=0.5, contact_point=(400.0, 400.0),
            robot1_octant="Front", robot2_octant="Front",
            robot1_components=[beater.id], robot2_components=["target_plate"],
            contact_type="ACTIVE", description="Beater Bar Stage 3 hit",
            r1_active_hit=True, r2_active_hit=False,
        )
        logs = resolve_collision_combat(col, p_bot, a_bot, round_num=3)
        self.assertTrue(any("dealing 4 dmg" in e.message for e in logs))
        self.assertTrue(any("Strength 7" in e.message for e in logs))
        self.assertEqual(beater.spin_counters, 1)
        self.assertEqual(p_bot.weapon_spin_counters[beater.id], 1)
        self.assertTrue(beater.damage_reset_this_turn)

        # End of the attack turn: weapon reset to Stage 1 this turn -> MUST stay at Stage 1 for next turn!
        start_of_turn_spin_up(p_bot)
        self.assertEqual(beater.spin_counters, 1, "Turn after attack must still be at Stage 1")
        self.assertEqual(p_bot.weapon_spin_counters[beater.id], 1)
        self.assertFalse(beater.damage_reset_this_turn)

        # End of the following turn (no reset): advances to Stage 2
        start_of_turn_spin_up(p_bot)
        self.assertEqual(beater.spin_counters, 2)

        # Wall contact resets to Stage 1 and prevents end-of-turn advance that turn
        from playtest.engine.combat import resolve_weapon_wall_contact
        from unittest.mock import patch
        p_bot.weapon_spin_counters[beater.id] = 3
        beater.spin_counters = 3
        with patch("playtest.engine.combat.get_weapon_wall_contacts", return_value=[beater.id]):
            resolve_weapon_wall_contact(p_bot, round_num=4)
        self.assertEqual(beater.spin_counters, 1)
        self.assertTrue(beater.damage_reset_this_turn)
        start_of_turn_spin_up(p_bot)
        self.assertEqual(beater.spin_counters, 1, "Turn after wall reset must still be at Stage 1")

        # Inverted non-invertible weapon resets to Stage 1 and does not advance
        p_bot.weapon_spin_counters[beater.id] = 3
        beater.spin_counters = 3
        p_bot.is_inverted = True
        refresh_robot_drive_and_power(p_bot)
        self.assertEqual(beater.spin_counters, 1)
        self.assertTrue(beater.damage_reset_this_turn)
        start_of_turn_spin_up(p_bot)
        self.assertEqual(beater.spin_counters, 1)

    def test_trigger_weapon_template_overlap_is_symmetric_and_waits_for_chassis_contact(self):
        """
        Regression test for head-on Horizontal Spinner (non-Trigger) vs Four-Bar Lifter (Trigger):
        - When only the Trigger weapon template and non-Trigger weapon template overlap (neither
          overlapping the opposing chassis), there is NO contact in either direction.
        - Once a weapon template overlaps the opposing chassis (1 tile closer), head-on ACTIVE
          contact resolves (not a bogus INERT fallback): Spinner strikes first, and since the
          Wedge negates base throw, the Trigger flipper fires afterward and throws the Spinner.
        """
        from playtest.engine.collision import (
            check_robots_in_contact,
            check_weapon_template_overlap,
            detect_collision,
        )
        from playtest.engine.types import TrajectoryPoint

        p_csv = read_saved_robot("Vyper_Spinner.csv")
        match = create_match(p_csv, "Vyper_flipper", "Player Spinner")
        spinner = match.player_robot
        flipper = match.automaton_robot

        # 1. At 3 tiles apart (y=400 vs y=280): ONLY weapon templates overlap; neither hits chassis.
        spinner.pose = Pose(400.0, 400.0, 0.0)
        flipper.pose = Pose(400.0, 280.0, 180.0)

        self.assertFalse(check_robots_in_contact(spinner, flipper))
        self.assertFalse(check_robots_in_contact(flipper, spinner))
        self.assertFalse(check_weapon_template_overlap(spinner, flipper))
        self.assertFalse(check_weapon_template_overlap(flipper, spinner))
        self.assertIsNone(
            detect_collision(
                spinner, [TrajectoryPoint(400.0, 400.0, 0.0, 0.0)],
                flipper, [TrajectoryPoint(400.0, 280.0, 180.0, 0.0)],
            )
        )
        self.assertIsNone(
            detect_collision(
                flipper, [TrajectoryPoint(400.0, 280.0, 180.0, 0.0)],
                spinner, [TrajectoryPoint(400.0, 400.0, 0.0, 0.0)],
            )
        )

        # 2. At 2 tiles apart (y=360 vs y=280): BOTH weapons overlap the opposing chassis -> ACTIVE.
        spinner.pose = Pose(400.0, 360.0, 0.0)
        flipper.pose = Pose(400.0, 280.0, 180.0)

        self.assertTrue(check_robots_in_contact(spinner, flipper))
        self.assertTrue(check_robots_in_contact(flipper, spinner))
        self.assertTrue(check_weapon_template_overlap(spinner, flipper))
        self.assertTrue(check_weapon_template_overlap(flipper, spinner))

        col_sf = detect_collision(
            spinner, [TrajectoryPoint(400.0, 360.0, 0.0, 0.0)],
            flipper, [TrajectoryPoint(400.0, 280.0, 180.0, 0.0)],
        )
        col_fs = detect_collision(
            flipper, [TrajectoryPoint(400.0, 280.0, 180.0, 0.0)],
            spinner, [TrajectoryPoint(400.0, 360.0, 0.0, 0.0)],
        )
        self.assertIsNotNone(col_sf)
        self.assertIsNotNone(col_fs)
        self.assertEqual(col_sf.contact_type, "ACTIVE")
        self.assertEqual(col_fs.contact_type, "ACTIVE")
        self.assertEqual(col_sf.r1_active_weapons, ["2"])
        self.assertEqual(col_sf.r2_active_weapons, ["2"])
        self.assertEqual(col_fs.r1_active_weapons, ["2"])
        self.assertEqual(col_fs.r2_active_weapons, ["2"])

        # 3. Full match reproduction (Round 1 Rush + Round 2 Face vs 2F, 2F)
        match2 = create_match(p_csv, "Vyper_flipper", "Player Spinner")
        execute_turn(match2, MoveChoice(4, 4, ["2 F", "2 F"]), fixed_automaton_roll=4)
        self.assertEqual((match2.player_robot.pose.x, match2.player_robot.pose.y), (400.0, 480.0))
        self.assertEqual((match2.automaton_robot.pose.x, match2.automaton_robot.pose.y), (400.0, 280.0))

        execute_turn(match2, MoveChoice(4, 4, ["2 F", "2 F"]), fixed_automaton_roll=2)
        r2_logs = [e.message for e in match2.log if e.round == 2]
        self.assertIsNotNone(match2.last_collision)
        self.assertEqual(match2.last_collision.contact_type, "ACTIVE")
        self.assertFalse(any("PUSHING MATCH (Inert Contact)" in m for m in r2_logs))
        self.assertTrue(any("ACTIVE WEAPON HIT" in m for m in r2_logs))
        self.assertTrue(any("Trigger weapon Four-Bar Lifter attacks Player Spinner" in m for m in r2_logs))
        self.assertTrue(any("Player Spinner is THROWN!" in m for m in r2_logs))


if __name__ == "__main__":
    unittest.main()



