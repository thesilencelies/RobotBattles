"""End-to-end headless browser test for Robot Battles playtest UI elements."""

import base64
import json
import os
import socket
import struct
import subprocess
import time
import unittest
import urllib.request
from pathlib import Path


def make_ws_request(host, port, path):
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    return (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        f"Upgrade: websocket\r\n"
        f"Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        f"Sec-WebSocket-Version: 13\r\n\r\n"
    ).encode("utf-8")


def encode_ws_frame(msg):
    payload = msg.encode("utf-8")
    mask = os.urandom(4)
    frame = bytearray()
    frame.append(0x81)
    length = len(payload)
    if length <= 125:
        frame.append(0x80 | length)
    elif length <= 65535:
        frame.append(0x80 | 126)
        frame.extend(struct.pack("!H", length))
    else:
        frame.append(0x80 | 127)
        frame.extend(struct.pack("!Q", length))
    frame.extend(mask)
    for i, b in enumerate(payload):
        frame.append(b ^ mask[i % 4])
    return bytes(frame)


def recv_exact(sock, n):
    data = bytearray()
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise EOFError("Socket closed")
        data.extend(chunk)
    return bytes(data)


def decode_ws_frame(sock):
    while True:
        b0 = recv_exact(sock, 1)[0]
        opcode = b0 & 0x0F
        b1 = recv_exact(sock, 1)[0]
        length = b1 & 0x7F
        if length == 126:
            length = struct.unpack("!H", recv_exact(sock, 2))[0]
        elif length == 127:
            length = struct.unpack("!Q", recv_exact(sock, 8))[0]
        payload = recv_exact(sock, length)
        if opcode == 0x01:  # Text frame
            return payload.decode("utf-8", errors="replace")
        elif opcode == 0x09:  # Ping
            pong = bytearray([0x8A, 0x80])
            mask = os.urandom(4)
            pong.extend(mask)
            sock.sendall(bytes(pong))


class TestBrowserUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server_port = 8018
        cls.chrome_port = 9240
        cls.repo_dir = Path(__file__).resolve().parent.parent.parent

        cls.server_proc = subprocess.Popen(
            ["python3", "-m", "playtest.server", "--port", str(cls.server_port)],
            cwd=str(cls.repo_dir),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        cls.chrome_proc = subprocess.Popen(
            [
                "google-chrome",
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                f"--remote-debugging-port={cls.chrome_port}",
                f"--user-data-dir=/tmp/chrome_test_ui_{os.getpid()}",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # Wait for Chrome DevTools
        for _ in range(50):
            time.sleep(0.2)
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{cls.chrome_port}/json/version", timeout=1):
                    break
            except Exception:
                pass

        # Open page
        page_url = f"http://127.0.0.1:{cls.server_port}/"
        req = urllib.request.Request(f"http://127.0.0.1:{cls.chrome_port}/json/new?{page_url}", method="PUT")
        with urllib.request.urlopen(req) as r:
            target = json.loads(r.read().decode("utf-8"))
            ws_url = target["webSocketDebuggerUrl"]

        ws_part = ws_url[len("ws://"):]
        host_port, path = ws_part.split("/", 1)
        host, port = host_port.split(":")
        cls.sock = socket.socket()
        cls.sock.settimeout(10.0)
        cls.sock.connect((host, int(port)))
        cls.sock.sendall(make_ws_request(host, int(port), "/" + path))

        resp = b""
        while b"\r\n\r\n" not in resp:
            resp += cls.sock.recv(1024)

        cls.msg_id = 0

        # Wait for app to be completely initialized
        for _ in range(50):
            time.sleep(0.1)
            try:
                ready = cls._eval_static("Boolean(window.app && window.app.isReady)")
                if ready:
                    break
            except Exception:
                pass

        # Disable blocking modals
        cls._eval_static("window.alert = (m) => { console.log('ALERT:', m); window.lastAlert = m; }; window.confirm = () => true;")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.sock.close()
        except Exception:
            pass
        cls.chrome_proc.terminate()
        cls.server_proc.terminate()

    @classmethod
    def _eval_static(cls, expr):
        cls.msg_id += 1
        msg = json.dumps({
            "id": cls.msg_id,
            "method": "Runtime.evaluate",
            "params": {"expression": expr, "returnByValue": True, "awaitPromise": True},
        })
        cls.sock.sendall(encode_ws_frame(msg))
        while True:
            frame = decode_ws_frame(cls.sock)
            data = json.loads(frame)
            if data.get("id") == cls.msg_id:
                if "exceptionDetails" in data.get("result", {}):
                    raise RuntimeError(f"JS Exception in {expr}: {data['result']['exceptionDetails']}")
                return data.get("result", {}).get("result", {}).get("value")

    def js_eval(self, expr):
        return self._eval_static(expr)

    def test_01_page_title_and_tabs(self):
        title = self.js_eval("document.title")
        self.assertIn("Robot Battles - Playtest", title)
        tabs = self.js_eval("[...document.querySelectorAll('#main-nav .nav-tab')].map(t => t.dataset.tab)")
        self.assertEqual(tabs, ["arena", "player-robot", "automaton-robot", "builder", "log"])

        # Check that only arena is visible on load and builder is hidden
        arena_disp = self.js_eval("window.getComputedStyle(document.getElementById('view-arena')).display")
        builder_disp = self.js_eval("window.getComputedStyle(document.getElementById('view-builder')).display")
        self.assertEqual(arena_disp, "flex")
        self.assertEqual(builder_disp, "none")

    def test_02_builder_catalogue_and_card_selection(self):
        # 1. Switch to Builder tab
        self.js_eval("document.querySelector(\"#main-nav .nav-tab[data-tab='builder']\").click()")
        self.assertTrue(self.js_eval("document.getElementById('view-builder').classList.contains('active')"))
        self.assertEqual(self.js_eval("window.getComputedStyle(document.getElementById('view-builder')).display"), "flex")
        self.assertEqual(self.js_eval("window.getComputedStyle(document.getElementById('view-arena')).display"), "none")

        # Verify horizontal scroll on top-row-main
        top_row_overflow = self.js_eval("window.getComputedStyle(document.querySelector('#view-builder .top-row-main')).overflowX")
        self.assertEqual(top_row_overflow, "auto")
        top_row_wrap = self.js_eval("window.getComputedStyle(document.querySelector('#view-builder .top-row-main')).flexWrap")
        self.assertEqual(top_row_wrap, "nowrap")

        # 2. Check chassis selector options & rendered board-unit grid on builder mat
        chassis_opts = self.js_eval("[...document.getElementById('chassis-select').options].map(o => o.value)")
        self.assertTrue(len(chassis_opts) >= 3)
        self.assertTrue(any("Viper" in c for c in chassis_opts))
        board_grid_tiles = self.js_eval("document.querySelectorAll('#layer-board-grid rect').length")
        self.assertGreaterEqual(board_grid_tiles, 4)
        board_grid_lines = self.js_eval("document.querySelectorAll('#layer-board-grid line').length")
        self.assertGreaterEqual(board_grid_lines, 4)

        # 3. Open Card Catalogue via bottom nav button
        self.js_eval("document.getElementById('tab-btn-catalogue').click()")
        self.assertTrue(self.js_eval("document.getElementById('drawer-catalogue').classList.contains('open')"))

        # 4. Verify all cards are rendered
        card_count = self.js_eval("document.querySelectorAll('#catalogue-list .catalog-card-item').length")
        self.assertGreaterEqual(card_count, 40)

        # 5. Filter by category 'weapon'
        self.js_eval("document.querySelector(\".pill-btn[data-category='weapon']\").click()")
        weapon_count = self.js_eval("document.querySelectorAll('#catalogue-list .catalog-card-item').length")
        self.assertGreaterEqual(weapon_count, 10)
        self.assertLess(weapon_count, card_count)

        # 6. Filter by search query
        self.js_eval("document.getElementById('card-search-input').value = 'Vertical'; document.getElementById('card-search-input').dispatchEvent(new Event('input'))")
        search_count = self.js_eval("document.querySelectorAll('#catalogue-list .catalog-card-item').length")
        self.assertGreaterEqual(search_count, 1)
        name = self.js_eval("document.querySelector('#catalogue-list .catalog-card-title').textContent")
        self.assertIn("Vertical Spinner", name)

        # 7. Add card to chassis (+ Chassis)
        initial_placed = self.js_eval("document.querySelectorAll('#layer-cards .card-node').length")
        self.js_eval("document.querySelector('#catalogue-list .catalog-card-item .btn-primary').click()")
        new_placed = self.js_eval("document.querySelectorAll('#layer-cards .card-node').length")
        self.assertEqual(new_placed, initial_placed + 1)

        # 8. Drawer should close and inspector should appear
        self.assertFalse(self.js_eval("document.getElementById('drawer-catalogue').classList.contains('open')"))
        self.assertFalse(self.js_eval("document.getElementById('card-inspector').classList.contains('hidden')"))

        # 9. Test inspector actions: Rotate
        initial_stat = self.js_eval("document.getElementById('inspector-card-stats').textContent")
        self.js_eval("document.getElementById('btn-rotate-card').click()")
        rotated_stat = self.js_eval("document.getElementById('inspector-card-stats').textContent")
        self.assertNotEqual(initial_stat, rotated_stat)

        # 10. Test Top Header 'Add Cards' button also opens catalogue
        self.js_eval("document.getElementById('btn-top-catalogue').click()")
        self.assertTrue(self.js_eval("document.getElementById('drawer-catalogue').classList.contains('open')"))
        self.js_eval("document.getElementById('btn-close-catalogue').click()")
        self.assertFalse(self.js_eval("document.getElementById('drawer-catalogue').classList.contains('open')"))

    def test_03_deploy_and_arena_battle(self):
        # 0. Adding Vertical Spinner on top of Horizontal Spinner in test_02 creates a weapon overlap:
        # verify the live clearance warning badge is shown and Deploy to Arena is blocked!
        self.assertFalse(
            self.js_eval("document.getElementById('clearance-warning-badge').classList.contains('hidden')"),
            "Clearance warning badge should be visible for overlapping weapon templates",
        )
        self.js_eval("window.lastAlert = null; document.getElementById('btn-deploy-to-arena').click()")
        blocked_alert = self.js_eval("window.lastAlert")
        self.assertIn("clearance", (blocked_alert or "").lower())
        self.assertFalse(self.js_eval("document.getElementById('view-arena').classList.contains('active')"))

        # Delete the overlapping newly added Vertical Spinner so the robot is legal again
        self.js_eval("document.getElementById('btn-del-card').click()")
        self.assertTrue(
            self.js_eval("document.getElementById('clearance-warning-badge').classList.contains('hidden')"),
            "Clearance warning badge should hide after removing conflicting weapon",
        )

        # 1. Click Deploy to Arena with legal robot
        self.js_eval("window.lastAlert = null; document.getElementById('btn-deploy-to-arena').click()")
        for _ in range(30):
            time.sleep(0.1)
            if self.js_eval("document.getElementById('view-arena').classList.contains('active')"):
                break
        alert_msg = self.js_eval("window.lastAlert")
        self.assertTrue(
            self.js_eval("document.getElementById('view-arena').classList.contains('active')"),
            f"View arena was not active. Last alert: {alert_msg}",
        )

        # 2. Check Match HUD & Arena Zoom
        round_txt = self.js_eval("document.getElementById('hud-round').textContent")
        self.assertIn("Round 1", round_txt)
        self.assertIn("/ 20", round_txt)

        # Verify playcount select exists with default 20
        playcount_val = self.js_eval("document.getElementById('playcount-select').value")
        self.assertEqual(playcount_val, "20")

        # Verify weight-limit dropdown filters automata options by 5kg class
        wl_options = self.js_eval("[...document.getElementById('weight-limit-select').options].map(o => o.value)")
        self.assertEqual(wl_options, ["45", "50", "55", "60"])
        self.js_eval("""(() => {
            const wl = document.getElementById('weight-limit-select');
            wl.value = '60';
            wl.dispatchEvent(new Event('change'));
        })()""")
        opts_60 = self.js_eval("[...document.getElementById('auto-select').options].map(o => o.value)")
        self.assertGreater(len(opts_60), 0)
        self.assertTrue(all(v.endswith("_60") for v in opts_60), f"Expected only 60kg bots, got: {opts_60}")
        self.js_eval("""(() => {
            const wl = document.getElementById('weight-limit-select');
            wl.value = '45';
            wl.dispatchEvent(new Event('change'));
        })()""")

        # Verify combatants specs bar exists and displays weight and cost
        pspecs = self.js_eval("document.getElementById('hud-pspecs').textContent")
        self.assertIn("Wt", pspecs)
        self.assertIn("$", pspecs)
        aspecs = self.js_eval("document.getElementById('hud-aspecs').textContent")
        self.assertIn("Wt", aspecs)
        self.assertIn("$", aspecs)

        # Arena Zoom controls test
        vb_initial = self.js_eval("document.getElementById('arena-svg').getAttribute('viewBox')")
        self.assertEqual(vb_initial, "0 0 800 800")
        self.js_eval("document.getElementById('btn-arena-zoom-in').click()")
        vb_zoomed = self.js_eval("document.getElementById('arena-svg').getAttribute('viewBox')")
        self.assertNotEqual(vb_initial, vb_zoomed)
        self.js_eval("document.getElementById('btn-arena-zoom-fit').click()")
        vb_reset = self.js_eval("document.getElementById('arena-svg').getAttribute('viewBox')")
        self.assertEqual(vb_reset, "0 0 800 800")

        # Verify arena view has scrollable capability
        arena_overflow_y = self.js_eval("window.getComputedStyle(document.getElementById('view-arena')).overflowY")
        self.assertEqual(arena_overflow_y, "auto")

        # 3. Test Action Cards Planning Dock and Presets
        self.js_eval("document.querySelector(\".btn-preset[data-preset='rush']\").click()")
        slot0_code = self.js_eval("document.querySelector(\".action-slot-card[data-slot='0'] .slot-card-code\").textContent")
        self.assertIn("F", slot0_code)

        # Verify Drive Budget meters
        left_spent = int(self.js_eval("document.getElementById('budget-left-spent').textContent"))
        right_spent = int(self.js_eval("document.getElementById('budget-right-spent').textContent"))
        self.assertGreater(left_spent, 0)
        self.assertEqual(left_spent, right_spent)

        # 4. Test 18-Card Action Drawer and Card Selection
        drawer_cards_count = self.js_eval("document.querySelectorAll('#action-cards-grid .action-card-item').length")
        self.assertEqual(drawer_cards_count, 18)

        # Select slot 1 and assign a Wait card
        self.js_eval("document.querySelector(\".action-slot-card[data-slot='1']\").click()")
        self.js_eval("document.querySelector(\"#action-cards-grid .action-card-item[data-code='Wait']\").click()")
        slot1_code = self.js_eval("document.querySelector(\".action-slot-card[data-slot='1'] .slot-card-code\").textContent")
        self.assertEqual(slot1_code, "Wait")

        # 5. Execute Turn with 2 Action Cards
        self.js_eval("document.getElementById('btn-execute-turn').click()")
        round_after = ""
        for _ in range(50):
            time.sleep(0.1)
            round_after = self.js_eval("document.getElementById('hud-round').textContent")
            if "Round 2" in round_after:
                break
        self.assertIn("Round 2", round_after)

        # 6. Check Combat Log updated
        log_count = self.js_eval("document.querySelectorAll('#combat-log-container .log-entry').length")
        self.assertGreater(log_count, 0)

    def test_04_robot_views_and_log(self):
        # 1. Player Robot tab
        self.js_eval("document.querySelector(\"#main-nav .nav-tab[data-tab='player-robot']\").click()")
        self.assertTrue(self.js_eval("document.getElementById('view-player-robot').classList.contains('active')"))
        self.assertEqual(self.js_eval("window.getComputedStyle(document.getElementById('view-builder')).display"), "none")
        self.assertEqual(self.js_eval("window.getComputedStyle(document.getElementById('view-player-robot')).display"), "flex")
        player_cards = self.js_eval("document.querySelectorAll('#player-robot-container .robot-view-card').length")
        self.assertGreater(player_cards, 0)

        # Verify Motive Drive System card and logo exist
        has_drive_logo = self.js_eval("Boolean(document.querySelector('#player-robot-container .motive-drive-logo-icon'))")
        self.assertTrue(has_drive_logo, "Motive Drive distinct logo should exist")

        # Verify aggregate 7/7 durability is REMOVED
        container_text = self.js_eval("document.getElementById('player-robot-container').textContent")
        self.assertNotIn("Total Durability", container_text)
        self.assertNotIn("7 / 7", container_text)

        # Verify SVG Chassis Tree Layout exists with placed cards
        has_layout_svg = self.js_eval("Boolean(document.querySelector('#player-robot-container .robot-layout-svg'))")
        self.assertTrue(has_layout_svg, "Robot layout SVG should exist")
        card_nodes_count = self.js_eval("document.querySelectorAll('#player-robot-container .layout-card-node').length")
        self.assertGreater(card_nodes_count, 0, "Cards should be placed in SVG layout")

        # Verify card inspector updates on click
        initial_insp_title = self.js_eval("document.querySelector('#player-robot-container .inspector-name').textContent")
        self.js_eval("document.querySelectorAll('#player-robot-container .layout-card-node')[1].dispatchEvent(new Event('click'))")
        new_insp_title = self.js_eval("document.querySelector('#player-robot-container .inspector-name').textContent")
        # Layout zoom buttons work
        self.js_eval("document.querySelector('#player-robot-container .btn-zoom-layout[data-zoom=\"in\"]').click()")

        # 2. Automaton tab
        self.js_eval("document.querySelector(\"#main-nav .nav-tab[data-tab='automaton-robot']\").click()")
        self.assertTrue(self.js_eval("document.getElementById('view-automaton-robot').classList.contains('active')"))
        self.assertEqual(self.js_eval("window.getComputedStyle(document.getElementById('view-builder')).display"), "none")
        self.assertEqual(self.js_eval("window.getComputedStyle(document.getElementById('view-automaton-robot')).display"), "flex")
        auto_cards = self.js_eval("document.querySelectorAll('#automaton-robot-container .robot-view-card').length")
        self.assertGreater(auto_cards, 0)

        # Verify Automaton also has Motive Drive and SVG Layout
        has_auto_layout = self.js_eval("Boolean(document.querySelector('#automaton-robot-container .robot-layout-svg'))")
        self.assertTrue(has_auto_layout)

        # 3. Combat Log tab
        self.js_eval("document.querySelector(\"#main-nav .nav-tab[data-tab='log']\").click()")
        self.assertTrue(self.js_eval("document.getElementById('view-log').classList.contains('active')"))
        self.assertEqual(self.js_eval("window.getComputedStyle(document.getElementById('view-builder')).display"), "none")
        self.assertEqual(self.js_eval("window.getComputedStyle(document.getElementById('view-log')).display"), "flex")
        self.assertTrue(self.js_eval("document.querySelectorAll('#combat-log-container .log-entry').length > 0"))

    def test_05_loaded_robot_weapon_position_at_front(self):
        # Switch to builder tab
        self.js_eval("document.querySelector(\"#main-nav .nav-tab[data-tab='builder']\").click()")

        # Load robot CSV with weapon placed at front (y = 0.0)
        csv_script = """
        (async () => {
          const csvText = `id,card,location,connections
1,"Viper Wedge Chassis","chassis:0,0,0",
2,"Horizontal Spinner","chassis:190.0,0.0,0",
3,"Brushless Motor","chassis:190.0,70.0,0",
`;
          const { parseCsvToRobot } = await import("/js/csv.js");
          const { state } = await import("/js/state.js");
          const parsed = parseCsvToRobot(csvText);
          state.loadRobot(parsed);
          const wep = state.placedCards.find(c => c.cardData && c.cardData.name === "Horizontal Spinner");
          return {
            wepY: wep ? wep.y : null,
            wepX: wep ? wep.x : null,
          };
        })()
        """
        res = self.js_eval(csv_script)
        self.assertIsNotNone(res)
        self.assertEqual(res["wepY"], 0.0, "Weapon loaded from CSV at y=0.0 must have y=0.0, not default to 100/110")
        self.assertEqual(res["wepX"], 190.0)

        # Check SVG canvas rendering of the weapon
        wep_transform = self.js_eval("""
        (async () => {
          const { state } = await import("/js/state.js");
          const wep = state.placedCards.find(c => c.cardData && c.cardData.name === "Horizontal Spinner");
          const el = document.querySelector(`#layer-cards g[data-card-id="${wep.id}"]`);
          return el ? el.getAttribute("transform") : "";
        })()
        """)
        self.assertIn("translate(190, 0)", wep_transform)

        # Check chassis is properly set in builder state
        chassis_res = self.js_eval("""
        (async () => {
          const { state } = await import("/js/state.js");
          return state.chassis ? state.chassis.name : null;
        })()
        """)
        self.assertEqual(chassis_res, "Viper Wedge Chassis")

    def test_06_movement_templates_and_damage_train(self):
        # 1. Switch to arena and test movement template rendering
        self.js_eval("window.app.switchTab('arena')")
        tmpl_res = self.js_eval("""
        (() => {
          const m = window.app.currentMatch;
          const pose = m.player_robot.pose;
          const tmpl = {
            category: "straight",
            name: "Straight Template",
            pairs: [[1, 1], [2, 2], [3, 3], [4, 4], [5, 5]],
            canonical_left: 3,
            canonical_right: 3,
            target_line_label: "L3 R3",
            flipped: false,
            at_rear: false
          };
          window.app.arenaRenderer._renderMovementTemplate(pose, {left: 3, right: 3}, tmpl, "player");
          return Boolean(window.app.arenaRenderer.layerTemplates.querySelector(".movement-template-overlay"));
        })()
        """)
        self.assertTrue(tmpl_res, "Movement template overlay should be rendered in layer-templates")

        # 2. Test RobotViewRenderer.animateDamageTrain
        self.js_eval("window.app.switchTab('player-robot')")
        train_res = self.js_eval("""
        (() => {
          const pBot = window.app.currentMatch.player_robot;
          const cids = Object.keys(pBot.components);
          const outerCid = cids[0];
          const innerCid = cids[1] || cids[0];
          const steps = [
            {
              phase: "damage",
              robot_id: "player",
              target_cid: outerCid,
              from_cid: null,
              amount: 4,
              absorbed: 1,
              excess: 3,
              new_status: "DAMAGED",
              message: "Armor struck for 4 damage"
            },
            {
              phase: "inward_damage",
              robot_id: "player",
              target_cid: innerCid,
              from_cid: outerCid,
              amount: 3,
              absorbed: 0,
              excess: 3,
              new_status: "DAMAGED",
              message: "Excess damage penetrates inward"
            }
          ];
          pBot.last_damage_steps = steps;
          const Renderer = window.RobotViewRenderer;
          Renderer.renderRobotState(window.app.playerRobotContainer, pBot, false);
          Renderer.animateDamageTrain(window.app.playerRobotContainer, steps);
          return {
            hasHud: Boolean(document.querySelector('.damage-train-hud')),
            hasReplay: Boolean(document.querySelector('.btn-replay-train'))
          };
        })()
        """)
        self.assertTrue(train_res["hasHud"], "Damage train HUD should be visible during animation")
        self.assertTrue(train_res["hasReplay"], "Replay damage train button should be present on robot view")

    def test_07_interactive_planning_template_and_preview(self):
        self.js_eval("window.app.switchTab('arena')")
        # 1. Test Grid labels and Footprints rendered on Arena
        grid_labels_count = self.js_eval("document.querySelectorAll('#layer-grid .arena-grid-label').length")
        self.assertGreaterEqual(grid_labels_count, 30, "Grid ruler labels 1-15 and A-O should be rendered")

        footprints_count = self.js_eval("document.querySelectorAll('#layer-footprints .bot-footprint').length")
        self.assertEqual(footprints_count, 2, "Both robots should have discrete snapped footprints")

        # 2. Test 2-card Action Plan Preview (e.g. 1F, 90 R)
        preview_res = {}
        for _ in range(30):
            preview_res = self.js_eval("""
            (async () => {
              window.app.selectedCards = ["1F", "90 R"];
              await window.app._updatePlanningPreview();
              const ghostFootprints = document.querySelectorAll("#layer-templates .action-preview-footprint");
              const ghostPath = document.querySelector("#layer-ghosts path");
              return {
                ghostCount: ghostFootprints.length,
                hasPath: Boolean(ghostPath)
              };
            })()
            """)
            if preview_res.get("ghostCount", 0) >= 1:
                break
            time.sleep(0.1)
        self.assertGreaterEqual(preview_res.get("ghostCount", 0), 1, "Action plan preview should render ghost footprints for movement steps")
        self.assertTrue(preview_res.get("hasPath"), "Action plan preview should render connecting trajectory path")

    def test_08_multi_weapon_rendering_on_chassis(self):
        self.js_eval("window.app.switchTab('arena')")
        res = self.js_eval("""
        (async () => {
          const resp = await fetch("/api/battle/new", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              automaton: "Nightwing_wide"
            })
          });
          const data = await resp.json();
          const matchData = data.match;
          window.app.currentMatch = matchData;
          window.app.arenaRenderer.render(matchData);

          const autoEl = document.querySelector("#layer-robots .miniature.automaton");
          if (!autoEl) return { count: 0, cids: [] };
          const weaponEls = autoEl.querySelectorAll(".miniature-weapon");
          const cids = Array.from(weaponEls).map(el => el.getAttribute("data-cid"));
          return {
            count: weaponEls.length,
            cids: cids
          };
        })()
        """)
        self.assertGreaterEqual(res["count"], 2, "Robot with multiple weapons must render all weapons on the chassis")
        self.assertIn("5", res["cids"], "NightWing AR500 Disc should be rendered")
        self.assertIn("6", res["cids"], "Single Tooth Disc should be rendered")


if __name__ == "__main__":
    unittest.main()

