/**
 * Robot Battles Playtest App Master Controller
 */

import { PlaytestApi } from "./api.js";
import { ArenaRenderer } from "./arena.js";
import { BuilderController } from "./builder.js";
import { CombatLogRenderer } from "./log.js";
import { RobotViewRenderer } from "./robot_view.js";

class PlaytestApp {
  constructor() {
    this.currentMatch = null;
    this.arenaRenderer = null;
    this.builderController = null;
    this.activeTab = "arena";

    // 2 Action Cards planning state
    this.selectedCards = ["Wait", "Wait"];
    this.activeSlotIndex = 0;
    this.actionCardsList = [];
    this.actionCardsMap = new Map();
    this.activeFilter = "all";
    this.chosenSupplyComponents = new Set();
    this.allAutomata = [];
    this.selectedWeightLimit = 45;
  }

  async init() {
    this._cacheElements();
    this._bindTabs();
    await this._loadAutomataList();
    await this._loadActionCards();
    this._renderActionCardsDrawer();
    this._bindActionPlanningControls();

    // 1. Initialize Arena Renderer
    this.arenaRenderer = new ArenaRenderer(this.arenaSvg);

    // 2. Initialize Builder Controller
    this.builderController = new BuilderController({
      onDeploy: async (csvText, robotName) => {
        await this._deployFromBuilder(csvText, robotName);
      },
    });
    await this.builderController.init();

    // 3. Load or Start Match
    await this._loadBattleState();

    this.isReady = true;
  }

  _cacheElements() {
    // Navigation Tabs (scope to top bar to avoid colliding with builder's bottom nav)
    this.tabs = document.querySelectorAll("#main-nav .nav-tab");
    this.tabViews = document.querySelectorAll(".tab-view");

    // Match Header HUD
    this.hudRound = document.getElementById("hud-round");
    this.hudStatus = document.getElementById("hud-status");
    this.hudAutoBanner = document.getElementById("hud-auto-banner");
    this.btnNewMatch = document.getElementById("btn-new-match");
    this.btnResetMatch = document.getElementById("btn-reset-match");
    this.btnExportLog = document.getElementById("btn-export-log");
    this.btnExportLogTab = document.getElementById("btn-export-log-tab");
    this.btnToggleTopBar = document.getElementById("btn-toggle-top-bar");
    this.weightLimitSelect = document.getElementById("weight-limit-select");
    this.autoSelect = document.getElementById("auto-select");
    this.playcountSelect = document.getElementById("playcount-select");
    this.viewArena = document.getElementById("view-arena");

    // Arena Stage
    this.arenaSvg = document.getElementById("arena-svg");

    // Combatants Specs Bar
    this.hudPname = document.getElementById("hud-pname");
    this.hudPspecs = document.getElementById("hud-pspecs");
    this.hudPinverted = document.getElementById("hud-pinverted");
    this.hudAname = document.getElementById("hud-aname");
    this.hudAspecs = document.getElementById("hud-aspecs");
    this.hudAinverted = document.getElementById("hud-ainverted");

    // Turn Planning: 3 Action Cards Dock Elements
    this.budgetLeftSpent = document.getElementById("budget-left-spent");
    this.budgetLeftMax = document.getElementById("budget-left-max");
    this.budgetRightSpent = document.getElementById("budget-right-spent");
    this.budgetRightMax = document.getElementById("budget-right-max");
    this.budgetBarLeft = document.getElementById("budget-bar-left");
    this.budgetBarRight = document.getElementById("budget-bar-right");
    this.slotCards = document.querySelectorAll(".action-slot-card");
    this.actionCardsGrid = document.getElementById("action-cards-grid");
    this.categoryFilterButtons = document.querySelectorAll(".btn-filter-cat");
    this.presetButtons = document.querySelectorAll(".btn-preset");
    this.btnExecuteTurn = document.getElementById("btn-execute-turn");
    this.supplyShortfallDock = document.getElementById("supply-shortfall-dock");
    this.shortfallComponentsList = document.getElementById("shortfall-components-list");

    // Views
    this.playerRobotContainer = document.getElementById("player-robot-container");
    this.automatonRobotContainer = document.getElementById("automaton-robot-container");
    this.logContainer = document.getElementById("combat-log-container");
  }

  _bindTabs() {
    this.tabs.forEach(tab => {
      tab.addEventListener("click", () => {
        const targetView = tab.dataset.tab;
        if (targetView) {
          this.switchTab(targetView);
        }
      });
    });
  }

  switchTab(tabName) {
    this.activeTab = tabName;
    this.tabs.forEach(t => t.classList.toggle("active", t.dataset.tab === tabName));
    this.tabViews.forEach(v => v.classList.toggle("active", v.id === `view-${tabName}`));

    if (tabName === "arena" && this.currentMatch) {
      this.arenaRenderer.render(this.currentMatch);
      if (this.currentMatch.phase !== "game_over") {
        this._updatePlanningPreview();
      }
    } else if (tabName === "builder" && this.builderController) {
      setTimeout(() => this.builderController.zoomFit(), 100);
    }
  }

  async _loadAutomataList() {
    try {
      const list = await PlaytestApi.getAutomata();
      this.allAutomata = Array.isArray(list) ? list : [];
      if (this.weightLimitSelect) {
        const parsed = parseInt(this.weightLimitSelect.value, 10);
        this.selectedWeightLimit = isNaN(parsed) ? 45 : parsed;
      }
      this._renderAutomataDropdown();
    } catch (err) {
      console.error("Could not load automata list:", err);
    }
  }

  _renderAutomataDropdown(preferredName = null) {
    if (!this.autoSelect) return;
    const limit = this.selectedWeightLimit;
    const prevValue = preferredName || this.autoSelect.value;
    const matching = this.allAutomata.filter(a => Number(a.weight_class) === Number(limit));

    this.autoSelect.innerHTML = "";
    if (matching.length === 0) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = `No ${limit}kg automata available`;
      this.autoSelect.appendChild(opt);
      return;
    }

    for (const bot of matching) {
      const opt = document.createElement("option");
      opt.value = bot.name;
      const originTag = bot.is_baseline ? "★ " : "";
      const wtLabel = bot.weight ? `${bot.weight}kg` : `${limit}kg`;
      opt.textContent = `${originTag}${bot.display_name || bot.name} (${wtLabel} • ${bot.archetype || "Standard"})`;
      this.autoSelect.appendChild(opt);
    }

    if (prevValue && matching.some(a => a.name === prevValue)) {
      this.autoSelect.value = prevValue;
    } else {
      this.autoSelect.value = matching[0].name;
    }
  }

  async _loadActionCards() {
    try {
      const data = await PlaytestApi.getActionCards();
      this.actionCardsList = data.cards || [];
      this.actionCardsMap = new Map();
      for (const card of this.actionCardsList) {
        this.actionCardsMap.set(card.code, card);
      }
    } catch (err) {
      console.error("Could not load action cards:", err);
    }
  }

  _renderActionCardsDrawer() {
    if (!this.actionCardsGrid) return;
    this.actionCardsGrid.innerHTML = "";

    const filteredCards = this.actionCardsList.filter(card => {
      if (this.activeFilter === "all") return true;
      return card.category === this.activeFilter;
    });

    for (const card of filteredCards) {
      const item = document.createElement("div");
      item.className = "action-card-item";
      item.dataset.code = card.code;
      item.title = `${card.name}: ${card.motion} (L: ${card.left}, R: ${card.right})`;

      const thumb = document.createElement("img");
      thumb.className = "action-card-thumb";
      thumb.src = `/CardImages/${card.image}`;
      thumb.alt = card.code;
      thumb.onerror = () => { thumb.style.display = "none"; };
      item.appendChild(thumb);

      const title = document.createElement("div");
      title.className = "action-card-title";
      title.textContent = card.code;
      item.appendChild(title);

      const cost = document.createElement("div");
      cost.className = "action-card-cost-tag";
      cost.textContent = `L:${card.left} R:${card.right}`;
      item.appendChild(cost);

      item.addEventListener("click", () => {
        if (item.classList.contains("disabled")) return;
        this._selectDrawerCard(card.code);
      });

      this.actionCardsGrid.appendChild(item);
    }
  }

  _selectDrawerCard(cardCode) {
    this.selectedCards[this.activeSlotIndex] = cardCode;
    // Advance to next slot in sequence
    this.activeSlotIndex = (this.activeSlotIndex + 1) % 2;
    this._updateTurnPlanningControls();
  }

  _bindActionPlanningControls() {
    // 2 Slot card selections & clear buttons
    this.slotCards.forEach((slotEl) => {
      const slotIdx = parseInt(slotEl.dataset.slot, 10);
      slotEl.addEventListener("click", (e) => {
        if (e.target.closest(".btn-clear-slot")) {
          e.stopPropagation();
          this.selectedCards[slotIdx] = "Wait";
          this._updateTurnPlanningControls();
          return;
        }
        this.activeSlotIndex = slotIdx;
        this._updateTurnPlanningControls();
      });
    });

    // Category filter buttons
    this.categoryFilterButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        this.activeFilter = btn.dataset.cat || "all";
        this.categoryFilterButtons.forEach(b => b.classList.toggle("active", b === btn));
        this._renderActionCardsDrawer();
        this._updateTurnPlanningControls();
      });
    });

    // Tactical Preset buttons
    this.presetButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const preset = btn.dataset.preset;
        const pBot = this.currentMatch?.player_robot;
        const maxL = pBot?.left_drive_max ?? 3;
        const maxR = pBot?.right_drive_max ?? 3;
        const maxFwd = Math.min(3, Math.min(maxL, maxR));

        switch (preset) {
          case "rush":
            if (maxFwd >= 3) {
              this.selectedCards = ["3 F", "Wait"];
            } else if (maxFwd >= 2) {
              this.selectedCards = ["2 F", "Wait"];
            } else if (maxFwd >= 1) {
              this.selectedCards = ["1F", "Wait"];
            } else {
              this.selectedCards = ["Wait", "Wait"];
            }
            break;
          case "advance-pivot":
            this.selectedCards = ["1F", "90 PR"];
            break;
          case "turn-right":
            this.selectedCards = ["90 R", "Wait"];
            break;
          case "turn-left":
            this.selectedCards = ["90 L", "Wait"];
            break;
          case "spin-180":
            this.selectedCards = ["180 P", "Wait"];
            break;
          case "wait":
          case "clear":
            this.selectedCards = ["Wait", "Wait"];
            break;
        }
        this.activeSlotIndex = 0;
        this._updateTurnPlanningControls();
      });
    });

    // Execute Turn button
    if (this.btnExecuteTurn) {
      this.btnExecuteTurn.addEventListener("click", () => this._onExecuteTurn());
    }

    // Weight Limit Select Change — filter automata dropdown to matching weight class
    if (this.weightLimitSelect) {
      this.weightLimitSelect.addEventListener("change", (e) => {
        const val = parseInt(e.target.value, 10);
        if (!isNaN(val)) {
          this.selectedWeightLimit = val;
          this._renderAutomataDropdown();
          this._updateWeightLimitDisplay();
        }
      });
    }

    // Playcount (Max Rounds) Select Change
    if (this.playcountSelect) {
      this.playcountSelect.addEventListener("change", (e) => {
        if (e.target.value === "custom") {
          const val = prompt("Enter max rounds / playcount (1 - 100):", "20");
          const num = parseInt(val, 10);
          if (!isNaN(num) && num > 0) {
            let opt = [...this.playcountSelect.options].find(o => o.value === String(num));
            if (!opt) {
              opt = document.createElement("option");
              opt.value = String(num);
              opt.textContent = `${num} Rds`;
              this.playcountSelect.insertBefore(opt, this.playcountSelect.lastElementChild);
            }
            this.playcountSelect.value = String(num);
          } else {
            this.playcountSelect.value = "20";
          }
        }
      });
    }

    // New Match & Reset Buttons
    this.btnNewMatch.addEventListener("click", async () => {
      const autoName = this.autoSelect.value;
      const csv = this.builderController ? this.builderController.getRobotCSV() : "";
      const maxRounds = this.playcountSelect ? (parseInt(this.playcountSelect.value, 10) || 20) : 20;
      try {
        this.chosenSupplyComponents.clear();
        const data = await PlaytestApi.startNewMatch({
          player_csv: csv,
          automaton: autoName,
          player_name: "Player Bot",
          max_rounds: maxRounds,
        });
        this.currentMatch = data.match;
        this._updateMatchUi();
      } catch (err) {
        alert("Failed to start new match: " + err.message);
      }
    });

    this.btnResetMatch.addEventListener("click", async () => {
      if (confirm("Reset current match?")) {
        this.chosenSupplyComponents.clear();
        await PlaytestApi.resetMatch();
        await this._loadBattleState();
      }
    });

    const handleExport = () => this._exportMatchLog();
    if (this.btnExportLog) {
      this.btnExportLog.addEventListener("click", handleExport);
    }
    if (this.btnExportLogTab) {
      this.btnExportLogTab.addEventListener("click", handleExport);
    }

    if (this.btnToggleTopBar && this.viewArena) {
      this.btnToggleTopBar.addEventListener("click", () => {
        const isCollapsed = this.viewArena.classList.toggle("top-bar-collapsed");
        this.btnToggleTopBar.textContent = isCollapsed ? "▼ Show Controls" : "▲ Hide Controls";
      });
    }
  }

  _updateWeightLimitDisplay() {
    if (!this.currentMatch || !this.hudPspecs) return;
    const pBot = this.currentMatch.player_robot;
    const pWt = pBot.total_weight || 0;
    const limit = this.selectedWeightLimit || 45;
    const over = pWt > limit;
    this.hudPspecs.textContent = `⚖️ ${pWt}/${limit} Wt${over ? " (OVER!)" : ""} • 💰 $${pBot.total_cost || 0}`;
    this.hudPspecs.style.color = over ? "#fb7185" : "";
  }

  async _exportMatchLog() {
    try {
      const data = await PlaytestApi.exportMatchLog();
      const jsonStr = JSON.stringify(data, null, 2);
      const blob = new Blob([jsonStr], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      const mId = data.match_id || "match";
      const rd = data.round !== undefined ? data.round : 1;
      a.href = url;
      a.download = `match_${mId}_round_${rd}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err) {
      alert("Failed to export match log: " + err.message);
    }
  }

  async _deployFromBuilder(csvText, robotName) {
    try {
      this.chosenSupplyComponents.clear();
      const autoName = this.autoSelect ? this.autoSelect.value : "Vyper_flipper";
      const maxRounds = this.playcountSelect ? (parseInt(this.playcountSelect.value, 10) || 20) : 20;
      const data = await PlaytestApi.startNewMatch({
        player_csv: csvText,
        automaton: autoName,
        player_name: robotName || "Player Bot",
        max_rounds: maxRounds,
      });
      this.currentMatch = data.match;
      this._updateMatchUi();
      this.switchTab("arena");
    } catch (err) {
      alert("Failed to deploy robot: " + err.message);
    }
  }

  async _loadBattleState() {
    try {
      const data = await PlaytestApi.getBattleState();
      this.currentMatch = data.match;
      if (this.currentMatch) {
        const allDamageSteps = this.currentMatch.damage_steps || [];
        if (this.currentMatch.player_robot) {
          this.currentMatch.player_robot.last_damage_steps = allDamageSteps.filter(s => s.robot_id === "player");
        }
        if (this.currentMatch.automaton_robot) {
          this.currentMatch.automaton_robot.last_damage_steps = allDamageSteps.filter(s => s.robot_id === "automaton");
        }
        const activeAutoName = this.currentMatch.automaton_type;
        if (activeAutoName && this.allAutomata.length > 0) {
          const matchEntry = this.allAutomata.find(a => a.name === activeAutoName);
          if (matchEntry && matchEntry.weight_class) {
            this.selectedWeightLimit = Number(matchEntry.weight_class);
            if (this.weightLimitSelect) {
              this.weightLimitSelect.value = String(this.selectedWeightLimit);
            }
            this._renderAutomataDropdown(activeAutoName);
          }
        }
      }
      this._updateMatchUi();
    } catch (err) {
      console.warn("Could not load initial battle state:", err);
    }
  }

  async _onExecuteTurn() {
    if (!this.currentMatch) return;

    if (this.currentMatch.phase === "game_over") {
      // Tap button to start a fresh match
      this.btnNewMatch.click();
      return;
    }

    this.btnExecuteTurn.disabled = true;
    this.btnExecuteTurn.textContent = "⚙️ Executing 2 Action Cards...";
    this.arenaRenderer.clearPlanningPreview();

    let totalL = 0;
    let totalR = 0;
    for (const code of this.selectedCards) {
      const c = this.actionCardsMap.get(code) || { left: 0, right: 0 };
      totalL += (c.left || 0);
      totalR += (c.right || 0);
    }

    try {
      const turnPayload = {
        cards: this.selectedCards,
        left: totalL,
        right: totalR,
      };
      if (this.chosenSupplyComponents && this.chosenSupplyComponents.size > 0) {
        turnPayload.chosen_components = Array.from(this.chosenSupplyComponents);
      }
      const data = await PlaytestApi.submitTurn(turnPayload);
      this.currentMatch = data.match;

      const allDamageSteps = this.currentMatch.damage_steps || [];
      const pSteps = allDamageSteps.filter(s => s.robot_id === "player");
      const aSteps = allDamageSteps.filter(s => s.robot_id === "automaton");

      if (this.currentMatch.player_robot) {
        this.currentMatch.player_robot.last_damage_steps = pSteps;
      }
      if (this.currentMatch.automaton_robot) {
        this.currentMatch.automaton_robot.last_damage_steps = aSteps;
      }

      // Animate trajectory movement on arena
      this.arenaRenderer.animateTurn(this.currentMatch, () => {
        this._runDamageTrainSequence(pSteps, aSteps, allDamageSteps);
      });

    } catch (err) {
      alert("Turn failed: " + err.message);
      this.btnExecuteTurn.disabled = false;
      this.btnExecuteTurn.textContent = "🚀 Lock in 2 Cards & Execute Turn";
    }
  }

  _runDamageTrainSequence(pSteps, aSteps, allDamageSteps) {
    if (!allDamageSteps || allDamageSteps.length === 0) {
      this._updateMatchUi();
      return;
    }

    // Determine sequence of tabs based on chronological combat events
    const firstBot = allDamageSteps[0].robot_id;
    const sequence = [];

    if (firstBot === "player") {
      if (pSteps.length > 0) sequence.push({ tab: "player-robot", container: this.playerRobotContainer, steps: pSteps, robot: this.currentMatch.player_robot, isAuto: false });
      if (aSteps.length > 0) sequence.push({ tab: "automaton-robot", container: this.automatonRobotContainer, steps: aSteps, robot: this.currentMatch.automaton_robot, isAuto: true });
    } else {
      if (aSteps.length > 0) sequence.push({ tab: "automaton-robot", container: this.automatonRobotContainer, steps: aSteps, robot: this.currentMatch.automaton_robot, isAuto: true });
      if (pSteps.length > 0) sequence.push({ tab: "player-robot", container: this.playerRobotContainer, steps: pSteps, robot: this.currentMatch.player_robot, isAuto: false });
    }

    let seqIndex = 0;
    const playNext = () => {
      if (seqIndex >= sequence.length) {
        this.switchTab("arena");
        this._updateMatchUi();
        return;
      }

      const item = sequence[seqIndex];
      seqIndex++;

      this.switchTab(item.tab);
      RobotViewRenderer.renderRobotState(item.container, item.robot, item.isAuto, null, null, this.currentMatch ? this.currentMatch.player_robot : null);

      setTimeout(() => {
        RobotViewRenderer.animateDamageTrain(item.container, item.steps, () => {
          setTimeout(playNext, 450);
        });
      }, 250);
    };

    // Pause briefly on arena after movement ends before stepping to robot view
    setTimeout(playNext, 500);
  }

  _updateMatchUi() {
    if (!this.currentMatch) return;

    const m = this.currentMatch;
    const pBot = m.player_robot;
    const aBot = m.automaton_robot;

    // HUD Header
    const maxRounds = m.max_rounds || 20;
    this.hudRound.textContent = `Round ${m.round} / ${maxRounds}`;

    if (this.playcountSelect && this.playcountSelect.value !== String(maxRounds)) {
      let opt = [...this.playcountSelect.options].find(o => o.value === String(maxRounds));
      if (!opt) {
        opt = document.createElement("option");
        opt.value = String(maxRounds);
        opt.textContent = `${maxRounds} Rds`;
        this.playcountSelect.insertBefore(opt, this.playcountSelect.lastElementChild);
      }
      this.playcountSelect.value = String(maxRounds);
    }

    if (m.phase === "game_over") {
      this.hudStatus.innerHTML = `<span class="badge badge-danger">🏆 WINNER: ${m.winner.toUpperCase()} (${m.win_reason})</span>`;
      this.btnExecuteTurn.disabled = false;
      this.btnExecuteTurn.textContent = "🔄 Match Complete — Tap for New Match";
    } else {
      this.hudStatus.innerHTML = `<span class="badge badge-success">PLANNING PHASE</span>`;
      this.btnExecuteTurn.disabled = false;
      this.btnExecuteTurn.textContent = "🚀 Lock in Drive & Execute Turn";
    }

    // Combatants Bar: Weight, Cost & Inversion Status
    if (this.hudPname) this.hudPname.textContent = pBot.name;
    this._updateWeightLimitDisplay();
    if (this.hudPinverted) this.hudPinverted.style.display = pBot.is_inverted ? "inline-block" : "none";

    if (this.hudAname) this.hudAname.textContent = aBot.name;
    if (this.hudAspecs) this.hudAspecs.textContent = `⚖️ ${aBot.total_weight || 0} Wt • 💰 $${aBot.total_cost || 0}`;
    if (this.hudAinverted) this.hudAinverted.style.display = aBot.is_inverted ? "inline-block" : "none";

    // Weapon damage bar summary in banner
    const formatBotStageBadge = (bot) => {
      const comps = Object.values(bot.components || {}).filter(
        (c) => c.card_type === "weapon" && !c.is_destroyed && c.is_active && Array.isArray(c.damage_stages) && c.damage_stages.length > 1
      );
      if (comps.length > 0) {
        const parts = comps.map((c) => {
          const st = Math.max(1, Math.min((bot.weapon_spin_counters && bot.weapon_spin_counters[c.id]) || 1, c.damage_stages.length));
          return `Stg ${st}/${c.damage_stages.length}`;
        });
        return ` <span class="badge badge-cyan">💥 ${parts.join(", ")}</span>`;
      }
      return "";
    };
    const aSpinBadge = formatBotStageBadge(aBot);

    // Opponent header banner (rolling is executed after player choices and kept strictly to the combat log)
    this.hudAutoBanner.innerHTML = `<span>Opponent: <strong>${aBot.name}</strong>${aSpinBadge}</span>`;

    // Render Views
    this.arenaRenderer.render(m);
    RobotViewRenderer.renderRobotState(
      this.playerRobotContainer,
      pBot,
      false,
      null,
      null,
      null,
      (cid) => this._toggleSupplyComponent(cid),
      this.chosenSupplyComponents
    );
    RobotViewRenderer.renderRobotState(this.automatonRobotContainer, aBot, true, m.automaton_roll, m.automaton_action, pBot);
    CombatLogRenderer.renderLog(this.logContainer, m.log);

    // Render Supply Shortfall Dock if player bot has supply shortfall
    this._renderShortfallDock(pBot);

    // Update Turn Planning Dock (drive meters, slots, card drawer, preview)
    this._updateTurnPlanningControls();
  }

  _renderShortfallDock(pBot) {
    if (!this.supplyShortfallDock || !this.shortfallComponentsList) return;

    if (!pBot || !pBot.has_supply_shortfall) {
      this.supplyShortfallDock.style.display = "none";
      return;
    }

    this.supplyShortfallDock.style.display = "flex";

    // Prune destroyed components from chosenSupplyComponents
    for (const cid of Array.from(this.chosenSupplyComponents)) {
      if (!pBot.components[cid] || pBot.components[cid].is_destroyed) {
        this.chosenSupplyComponents.delete(cid);
      }
    }

    // If empty, initialize from pBot.chosen_components or currently active consumers
    if (this.chosenSupplyComponents.size === 0) {
      if (pBot.chosen_components && pBot.chosen_components.length > 0) {
        for (const cid of pBot.chosen_components) {
          if (pBot.components[cid] && !pBot.components[cid].is_destroyed) {
            this.chosenSupplyComponents.add(String(cid));
          }
        }
      } else {
        for (const [cid, c] of Object.entries(pBot.components || {})) {
          if (!c.is_destroyed && c.requirements && c.requirements.trim() && (c.is_active || c.reset_supplied)) {
            this.chosenSupplyComponents.add(String(cid));
          }
        }
      }
    }

    // Eligible candidates with requirements
    const candidates = Object.values(pBot.components || {}).filter(
      c => !c.is_destroyed && c.requirements && c.requirements.trim()
    );

    this.shortfallComponentsList.innerHTML = candidates.map(c => {
      const isChosen = this.chosenSupplyComponents.has(String(c.id));
      const isActive = c.is_active || c.reset_supplied;
      const statusBadge = isActive
        ? `<span class="pill-status-badge ok">⚡ Supplied</span>`
        : `<span class="pill-status-badge off">⚪ Unsupplied</span>`;

      return `
        <div class="shortfall-pill ${isChosen ? 'selected' : ''} ${isActive ? 'active-power' : 'inactive-power'}" data-cid="${c.id}">
          <span class="pill-box">${isChosen ? '✓' : ''}</span>
          <span class="pill-name">${c.name}</span>
          <span class="pill-req">${c.requirements}</span>
          ${statusBadge}
        </div>
      `;
    }).join("");

    this.shortfallComponentsList.querySelectorAll(".shortfall-pill").forEach(pill => {
      pill.addEventListener("click", async () => {
        const cid = pill.dataset.cid;
        await this._toggleSupplyComponent(cid);
      });
    });
  }

  async _toggleSupplyComponent(cid) {
    cid = String(cid);
    if (this.chosenSupplyComponents.has(cid)) {
      this.chosenSupplyComponents.delete(cid);
    } else {
      this.chosenSupplyComponents.add(cid);
    }

    const chosenList = Array.from(this.chosenSupplyComponents);
    try {
      const data = await PlaytestApi.updateSupply(chosenList);
      this.currentMatch = data.match;
      this._updateMatchUi();
    } catch (err) {
      console.error("Failed to update supply allocation:", err);
    }
  }

  _updateTurnPlanningControls() {
    const pBot = this.currentMatch?.player_robot;
    const maxL = Math.max(0, pBot?.left_drive_max ?? 0);
    const maxR = Math.max(0, pBot?.right_drive_max ?? 0);

    // Calculate spent drive budget
    let totalL = 0;
    let totalR = 0;
    for (const code of this.selectedCards) {
      const c = this.actionCardsMap.get(code) || { left: 0, right: 0 };
      totalL += (c.left || 0);
      totalR += (c.right || 0);
    }

    if (this.budgetLeftSpent) this.budgetLeftSpent.textContent = String(totalL);
    if (this.budgetLeftMax) this.budgetLeftMax.textContent = String(maxL);
    if (this.budgetRightSpent) this.budgetRightSpent.textContent = String(totalR);
    if (this.budgetRightMax) this.budgetRightMax.textContent = String(maxR);

    const pctL = maxL > 0 ? Math.min(100, Math.round((totalL / maxL) * 100)) : (totalL > 0 ? 100 : 0);
    const pctR = maxR > 0 ? Math.min(100, Math.round((totalR / maxR) * 100)) : (totalR > 0 ? 100 : 0);

    if (this.budgetBarLeft) {
      this.budgetBarLeft.style.width = `${pctL}%`;
      this.budgetBarLeft.classList.toggle("budget-over", totalL > maxL);
    }
    if (this.budgetBarRight) {
      this.budgetBarRight.style.width = `${pctR}%`;
      this.budgetBarRight.classList.toggle("budget-over", totalR > maxR);
    }

    // Update 2 Slot Displays
    this.slotCards.forEach((slotEl, idx) => {
      const code = this.selectedCards[idx] || "Wait";
      const card = this.actionCardsMap.get(code) || {
        code, name: code, left: 0, right: 0, image: "Action_Wait.png"
      };

      slotEl.classList.toggle("active", idx === this.activeSlotIndex);

      const img = slotEl.querySelector(".slot-card-img");
      if (img) {
        img.src = `/CardImages/${card.image}`;
        img.style.display = "block";
        img.onerror = () => { img.style.display = "none"; };
      }

      const codeEl = slotEl.querySelector(".slot-card-code");
      if (codeEl) codeEl.textContent = card.code;

      const nameEl = slotEl.querySelector(".slot-card-name");
      if (nameEl) nameEl.textContent = card.name;

      const costEl = slotEl.querySelector(".slot-card-cost");
      if (costEl) costEl.textContent = `L: ${card.left} • R: ${card.right}`;
    });

    // Update disabled state for cards in drawer
    const currentSlotCode = this.selectedCards[this.activeSlotIndex] || "Wait";
    const currentCard = this.actionCardsMap.get(currentSlotCode) || { left: 0, right: 0 };
    const baseL = totalL - (currentCard.left || 0);
    const baseR = totalR - (currentCard.right || 0);

    if (this.actionCardsGrid) {
      const items = this.actionCardsGrid.querySelectorAll(".action-card-item");
      items.forEach(item => {
        const cCode = item.dataset.code;
        const cData = this.actionCardsMap.get(cCode);
        if (cData) {
          const canAfford = (baseL + cData.left <= maxL) && (baseR + cData.right <= maxR);
          item.classList.toggle("disabled", !canAfford);
        }
      });
    }

    // Update Execute Button
    if (this.btnExecuteTurn) {
      const isOverBudget = totalL > maxL || totalR > maxR;
      if (this.currentMatch && this.currentMatch.phase === "game_over") {
        this.btnExecuteTurn.disabled = false;
        this.btnExecuteTurn.textContent = "🔄 Match Complete — Tap for New Match";
      } else {
        this.btnExecuteTurn.disabled = isOverBudget;
        if (isOverBudget) {
          this.btnExecuteTurn.textContent = `⚠️ Over Drive Budget (L: ${totalL}/${maxL}, R: ${totalR}/${maxR})`;
        } else {
          this.btnExecuteTurn.textContent = "🚀 Lock in 2 Cards & Execute Turn";
        }
      }
    }

    // Update Planning Preview on Arena
    this._updatePlanningPreview();
  }

  async _updatePlanningPreview() {
    if (this.currentMatch && this.currentMatch.player_robot && this.currentMatch.player_robot.pose) {
      if (this.currentMatch.phase !== "game_over" && !this.arenaRenderer.animating) {
        await this.arenaRenderer.renderActionPlanPreview(
          this.currentMatch.player_robot.pose,
          this.selectedCards,
          this.currentMatch.player_robot.chassis_template || "Square"
        );
      }
    } else {
      this.arenaRenderer.clearPlanningPreview();
    }
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const app = new PlaytestApp();
  window.app = app;
  window.RobotViewRenderer = RobotViewRenderer;
  app.init();
});
