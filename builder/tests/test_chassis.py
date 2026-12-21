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
            if ch["template"] == "Wide":
                self.assertEqual(ch["sheet_width_mm"], 594.0)
                self.assertEqual(ch["sheet_height_mm"], 210.0)
            else:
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

        nautiloid = next(c for c in defs if c["name"] == "Nautiloid Drum Chassis")
        svg_wide = generate_chassis_svg(nautiloid)
        self.assertIn('viewBox="0 0 594.0 210.0"', svg_wide)

    def test_generate_printable_html(self):
        defs = get_chassis_definitions()
        viper = next(c for c in defs if c["name"] == "Viper Wedge Chassis")
        html = generate_printable_html(viper)
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("size: A3 landscape;", html)
        self.assertIn("<svg", html)

        nautiloid = next(c for c in defs if c["name"] == "Nautiloid Drum Chassis")
        html_wide = generate_printable_html(nautiloid)
        self.assertIn("size: 594mm 210mm;", html_wide)

    def test_board_unit_grid_on_all_chassis_mats(self):
        from builder.server.chassis_sheets import generate_chassis_tikz
        from playtest.engine.field import get_mat_board_grid

        # Verify isotropic 140mm/u scale & tile-center alignment across Square (2x2), Triangle (3+1), Wide (4x1)
        g_sq = get_mat_board_grid("Square")
        self.assertEqual(len(g_sq["occupied_tiles"]), 9)
        self.assertAlmostEqual(g_sq["unit_x"], 140.0, places=1)
        self.assertAlmostEqual(g_sq["unit_y"], 140.0, places=1)
        self.assertIn(210.0, g_sq["minor_x"])
        self.assertIn(150.0, g_sq["minor_y"])
        self.assertIn(140.0, g_sq["major_x"])
        self.assertIn(280.0, g_sq["major_x"])

        g_tri = get_mat_board_grid("Triangle")
        self.assertEqual(len(g_tri["occupied_tiles"]), 4)
        self.assertAlmostEqual(g_tri["unit_x"], 140.0, places=1)
        self.assertAlmostEqual(g_tri["unit_y"], 140.0, places=1)
        self.assertIn(210.0, g_tri["minor_x"])

        g_wide = get_mat_board_grid("Wide")
        self.assertEqual(len(g_wide["occupied_tiles"]), 5)  # 3 full middle tiles + 2 outer half-tiles
        self.assertAlmostEqual(g_wide["unit_x"], 140.0, places=1)
        self.assertAlmostEqual(g_wide["unit_y"], 140.0, places=1)
        self.assertEqual(g_wide["sheet_w"], 594.0)
        self.assertEqual(g_wide["sheet_h"], 210.0)
        self.assertIn(297.0, g_wide["minor_x"])
        self.assertIn(130.0, g_wide["minor_y"])

        # Verify both SVG and TikZ mats embed the board-unit grid
        for ch in get_chassis_definitions():
            svg = generate_chassis_svg(ch)
            self.assertIn('class="board-unit-grid"', svg)
            tikz = generate_chassis_tikz(ch)
            self.assertIn("% Arena Board-Unit Grid", tikz)


if __name__ == "__main__":
    unittest.main()
