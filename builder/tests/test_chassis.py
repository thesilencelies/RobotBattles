"""Tests for chassis sheet generation."""

import unittest

from builder.server.chassis_sheets import (
    generate_chassis_svg,
    generate_printable_html,
    get_chassis_definitions,
)


class TestChassisSheets(unittest.TestCase):
    def test_chassis_definitions(self):
        defs = get_chassis_definitions()
        self.assertGreater(len(defs), 0)
        for ch in defs:
            self.assertIn("geometry", ch)
            self.assertIn("points", ch["geometry"])
            self.assertEqual(ch["sheet_width_mm"], 420.0)
            self.assertEqual(ch["sheet_height_mm"], 297.0)

    def test_generate_chassis_svg(self):
        defs = get_chassis_definitions()
        viper = next(c for c in defs if c["name"] == "Viper Wedge Chassis")
        svg = generate_chassis_svg(viper)
        self.assertIn('<svg xmlns="http://www.w3.org/2000/svg"', svg)
        self.assertIn('viewBox="0 0 420.0 297.0"', svg)
        self.assertIn("Viper Wedge Chassis", svg)
        self.assertIn("chassis-boundary-shape", svg)
        self.assertIn("FRONT / HEADING", svg)
        self.assertIn("WEIGHT", svg)
        self.assertIn("COST", svg)
        self.assertIn("FLIP STR", svg)
        self.assertIn("<image", svg)

    def test_generate_printable_html(self):
        defs = get_chassis_definitions()
        viper = next(c for c in defs if c["name"] == "Viper Wedge Chassis")
        html = generate_printable_html(viper)
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("size: A3 landscape;", html)
        self.assertIn("<svg", html)

    def test_board_unit_grid_on_all_chassis_mats(self):
        from builder.server.chassis_sheets import generate_chassis_tikz
        from playtest.engine.field import get_mat_board_grid

        # Verify expected tile counts & alignment for Square (2x2), Triangle (3+1), Wide (5x1)
        g_sq = get_mat_board_grid("Square")
        self.assertEqual(len(g_sq["occupied_tiles"]), 4)
        self.assertIn(210.0, g_sq["major_x"])
        self.assertIn(150.0, g_sq["major_y"])

        g_tri = get_mat_board_grid("Triangle")
        self.assertEqual(len(g_tri["occupied_tiles"]), 4)
        self.assertIn(210.0, g_tri["minor_x"])

        g_wide = get_mat_board_grid("Wide")
        self.assertEqual(len(g_wide["occupied_tiles"]), 5)
        self.assertAlmostEqual(g_wide["unit_x"], 82.5, places=1)

        # Verify both SVG and TikZ mats embed the board-unit grid
        for ch in get_chassis_definitions():
            svg = generate_chassis_svg(ch)
            self.assertIn('class="board-unit-grid"', svg)
            tikz = generate_chassis_tikz(ch)
            self.assertIn("% Arena Board-Unit Grid", tikz)


if __name__ == "__main__":
    unittest.main()
