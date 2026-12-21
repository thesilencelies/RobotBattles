/**
 * Arena SVG/Canvas Renderer & Discrete Grid Visualizer
 */

import { PlaytestApi } from "./api.js";

const CHASSIS_MINIATURE_SHAPES = {
  Triangle: [
    [0.0, -58.0],
    [56.0, -16.0],
    [56.0, 16.8],
    [-56.0, 16.8],
    [-56.0, -16.0],
  ],
  Square: [
    [-36.8, -36.8],
    [36.8, -36.8],
    [36.8, 36.8],
    [-36.8, 36.8],
  ],
  Wide: [
    [-76.8, -16.8],
    [76.8, -16.8],
    [76.8, 16.8],
    [-76.8, 16.8],
  ],
};

/**
 * Returns integer grid cell coordinates [gx, gy] occupied by the robot.
 * Aligns strictly with field.py get_chassis_grid_cells.
 */
export function getChassisGridCells(chassisTemplate, pose, gridUnit = 40.0) {
  const tname = (chassisTemplate || "Square").toLowerCase();
  const gx = pose.x / gridUnit;
  const gy = pose.y / gridUnit;
  const heading = ((Math.round((pose.theta % 360) / 45) * 45) % 360 + 360) % 360;

  if (tname.includes("square")) {
    const vx = Math.round(gx);
    const vy = Math.round(gy);
    return [
      [vx - 1, vy - 1], [vx, vy - 1],
      [vx - 1, vy], [vx, vy]
    ];
  } else if (tname.includes("wide")) {
    const cx = Math.floor(gx);
    const cy = Math.floor(gy);
    if (heading === 0 || heading === 180) {
      return [[cx - 2, cy], [cx - 1, cy], [cx, cy], [cx + 1, cy], [cx + 2, cy]];
    } else if (heading === 90 || heading === 270) {
      return [[cx, cy - 2], [cx, cy - 1], [cx, cy], [cx, cy + 1], [cx, cy + 2]];
    } else if (heading === 45 || heading === 225) {
      return [[cx - 2, cy - 2], [cx - 1, cy - 1], [cx, cy], [cx + 1, cy + 1], [cx + 2, cy + 2]];
    } else {
      return [[cx - 2, cy + 2], [cx - 1, cy + 1], [cx, cy], [cx + 1, cy - 1], [cx + 2, cy - 2]];
    }
  } else { // Triangle
    const cx = Math.floor(gx);
    const cy = Math.floor(gy);
    if (heading === 0) {
      return [[cx - 1, cy], [cx, cy], [cx + 1, cy], [cx, cy - 1]];
    } else if (heading === 180) {
      return [[cx - 1, cy], [cx, cy], [cx + 1, cy], [cx, cy + 1]];
    } else if (heading === 90) {
      return [[cx, cy - 1], [cx, cy], [cx, cy + 1], [cx + 1, cy]];
    } else if (heading === 270) {
      return [[cx, cy - 1], [cx, cy], [cx, cy + 1], [cx - 1, cy]];
    } else if (heading === 45) {
      return [[cx - 1, cy - 1], [cx, cy - 1], [cx + 1, cy - 1], [cx, cy], [cx + 1, cy], [cx + 1, cy + 1]];
    } else if (heading === 315) {
      return [[cx - 1, cy - 1], [cx, cy - 1], [cx + 1, cy - 1], [cx - 1, cy], [cx, cy], [cx - 1, cy + 1]];
    } else if (heading === 135) {
      return [[cx + 1, cy - 1], [cx, cy], [cx + 1, cy], [cx - 1, cy + 1], [cx, cy + 1], [cx + 1, cy + 1]];
    } else { // 225
      return [[cx - 1, cy - 1], [cx - 1, cy], [cx, cy], [cx - 1, cy + 1], [cx, cy + 1], [cx + 1, cy + 1]];
    }
  }
}

export class ArenaRenderer {
  constructor(svgElement) {
    this.svg = svgElement;
    this.layerGrid = this.svg.querySelector("#layer-grid");
    this.layerFootprints = this.svg.querySelector("#layer-footprints");
    this.layerTemplates = this.svg.querySelector("#layer-templates");
    this.layerGhosts = this.svg.querySelector("#layer-ghosts");
    this.layerRobots = this.svg.querySelector("#layer-robots");
    this.layerEffects = this.svg.querySelector("#layer-effects");

    this.animating = false;
    this.animFrame = null;
    this._previewSeq = 0;

    // Arena Zoom & Pan state
    this.zoom = 1.0;
    this.pan = { x: 0, y: 0 };
    this.baseW = 800;
    this.baseH = 800;
    this.minZoom = 0.6;
    this.maxZoom = 4.0;

    this._initZoomControls();
    this._renderGrid();
  }

  _initZoomControls() {
    this.btnZoomIn = document.getElementById("btn-arena-zoom-in");
    this.btnZoomOut = document.getElementById("btn-arena-zoom-out");
    this.btnZoomFit = document.getElementById("btn-arena-zoom-fit");

    if (this.btnZoomIn) this.btnZoomIn.addEventListener("click", () => this.zoomIn());
    if (this.btnZoomOut) this.btnZoomOut.addEventListener("click", () => this.zoomOut());
    if (this.btnZoomFit) this.btnZoomFit.addEventListener("click", () => this.zoomFit());

    // Wheel zoom on SVG (only intercepts wheel when Ctrl/Cmd is held or already zoomed in, otherwise allows page scroll)
    this.svg.addEventListener("wheel", (e) => {
      if (e.ctrlKey || e.metaKey || this.zoom > 1.05) {
        e.preventDefault();
        const zoomFactor = e.deltaY < 0 ? 1.15 : 0.87;
        this.setZoom(this.zoom * zoomFactor);
      }
    }, { passive: false });

    // Touch & pointer pan
    let isDragging = false;
    let startPoint = { x: 0, y: 0 };
    let initialPinchDist = null;
    let initialZoom = 1.0;

    this.svg.addEventListener("pointerdown", (e) => {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      // Allow natural touch scrolling on mobile when arena is not zoomed in
      if (e.pointerType === "touch" && this.zoom <= 1.05) return;
      isDragging = true;
      startPoint = { x: e.clientX, y: e.clientY };
      if (this.svg.setPointerCapture) {
        try { this.svg.setPointerCapture(e.pointerId); } catch (_) {}
      }
    });

    this.svg.addEventListener("pointermove", (e) => {
      if (!isDragging) return;
      const dx = (e.clientX - startPoint.x) / (this.zoom * 1.0);
      const dy = (e.clientY - startPoint.y) / (this.zoom * 1.0);
      startPoint = { x: e.clientX, y: e.clientY };
      this.pan.x -= dx;
      this.pan.y -= dy;
      this._clampPan();
      this._updateViewBox();
    });

    const endDrag = (e) => {
      isDragging = false;
      if (this.svg.releasePointerCapture) {
        try { this.svg.releasePointerCapture(e.pointerId); } catch (_) {}
      }
    };
    this.svg.addEventListener("pointerup", endDrag);
    this.svg.addEventListener("pointercancel", endDrag);

    // Touch pinch gesture
    this.svg.addEventListener("touchstart", (e) => {
      if (e.touches.length === 2) {
        initialPinchDist = Math.hypot(
          e.touches[0].clientX - e.touches[1].clientX,
          e.touches[0].clientY - e.touches[1].clientY
        );
        initialZoom = this.zoom;
      }
    }, { passive: true });

    this.svg.addEventListener("touchmove", (e) => {
      if (e.touches.length === 2 && initialPinchDist) {
        const dist = Math.hypot(
          e.touches[0].clientX - e.touches[1].clientX,
          e.touches[0].clientY - e.touches[1].clientY
        );
        const factor = dist / initialPinchDist;
        this.setZoom(initialZoom * factor);
      }
    }, { passive: true });

    this.svg.addEventListener("touchend", (e) => {
      if (e.touches.length < 2) {
        initialPinchDist = null;
      }
    }, { passive: true });
  }

  zoomIn() {
    this.setZoom(this.zoom * 1.25);
  }

  zoomOut() {
    this.setZoom(this.zoom / 1.25);
  }

  zoomFit() {
    this.zoom = 1.0;
    this.pan = { x: 0, y: 0 };
    this._updateViewBox();
  }

  setZoom(newZoom) {
    this.zoom = Math.max(this.minZoom, Math.min(this.maxZoom, newZoom));
    this._clampPan();
    this._updateViewBox();
  }

  _clampPan() {
    const w = this.baseW / this.zoom;
    const h = this.baseH / this.zoom;
    const maxPanX = Math.max(0, (this.baseW - w) / 2 + 250);
    const maxPanY = Math.max(0, (this.baseH - h) / 2 + 250);
    this.pan.x = Math.max(-maxPanX, Math.min(maxPanX, this.pan.x));
    this.pan.y = Math.max(-maxPanY, Math.min(maxPanY, this.pan.y));
  }

  _updateViewBox() {
    const w = this.baseW / this.zoom;
    const h = this.baseH / this.zoom;
    const x = (this.baseW / 2) - (w / 2) + this.pan.x;
    const y = (this.baseH / 2) - (h / 2) + this.pan.y;
    this.svg.setAttribute("viewBox", `${x} ${y} ${w} ${h}`);
  }

  _renderGrid() {
    if (!this.layerGrid) return;
    this.layerGrid.innerHTML = "";

    const gridOriginX = 100;
    const gridOriginY = 100;
    const unit = 40;
    const cols = 15;
    const rows = 15;

    // Draw Column numbers: 1 to 15
    for (let c = 0; c < cols; c++) {
      const colNum = c + 1;
      const x = gridOriginX + (c + 0.5) * unit;

      // Top label
      const tTop = document.createElementNS("http://www.w3.org/2000/svg", "text");
      tTop.setAttribute("x", x);
      tTop.setAttribute("y", 91);
      tTop.setAttribute("class", "arena-grid-label");
      tTop.setAttribute("text-anchor", "middle");
      tTop.textContent = String(colNum);
      this.layerGrid.appendChild(tTop);

      // Bottom label
      const tBot = document.createElementNS("http://www.w3.org/2000/svg", "text");
      tBot.setAttribute("x", x);
      tBot.setAttribute("y", 717);
      tBot.setAttribute("class", "arena-grid-label");
      tBot.setAttribute("text-anchor", "middle");
      tBot.textContent = String(colNum);
      this.layerGrid.appendChild(tBot);
    }

    // Draw Row letters: A to O
    for (let r = 0; r < rows; r++) {
      const rowLetter = String.fromCharCode(65 + r); // 65 = 'A'
      const y = gridOriginY + (r + 0.5) * unit + 3.5;

      // Left label
      const tLeft = document.createElementNS("http://www.w3.org/2000/svg", "text");
      tLeft.setAttribute("x", 89);
      tLeft.setAttribute("y", y);
      tLeft.setAttribute("class", "arena-grid-label");
      tLeft.setAttribute("text-anchor", "middle");
      tLeft.textContent = rowLetter;
      this.layerGrid.appendChild(tLeft);

      // Right label
      const tRight = document.createElementNS("http://www.w3.org/2000/svg", "text");
      tRight.setAttribute("x", 715);
      tRight.setAttribute("y", y);
      tRight.setAttribute("class", "arena-grid-label");
      tRight.setAttribute("text-anchor", "middle");
      tRight.textContent = rowLetter;
      this.layerGrid.appendChild(tRight);
    }

    // Subtle intersection dots inside arena play area
    const dotsG = document.createElementNS("http://www.w3.org/2000/svg", "g");
    dotsG.setAttribute("class", "arena-grid-dots");
    for (let i = 1; i < cols; i++) {
      for (let j = 1; j < rows; j++) {
        const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        dot.setAttribute("cx", gridOriginX + i * unit);
        dot.setAttribute("cy", gridOriginY + j * unit);
        dot.setAttribute("r", "1.2");
        dot.setAttribute("fill", "rgba(148, 163, 184, 0.35)");
        dotsG.appendChild(dot);
      }
    }
    this.layerGrid.appendChild(dotsG);
  }

  _renderFootprints(pBot, aBot) {
    if (!this.layerFootprints) return;
    this.layerFootprints.innerHTML = "";

    if (pBot && pBot.pose) {
      this._renderSingleBotFootprint(pBot, "player");
    }
    if (aBot && aBot.pose) {
      this._renderSingleBotFootprint(aBot, "automaton");
    }
  }

  _renderSingleBotFootprint(bot, role) {
    const cells = getChassisGridCells(bot.chassis_template, bot.pose);
    const isPlayer = role === "player";
    const primaryColor = isPlayer ? "#00e5ff" : "#f43f5e";
    const fillColor = isPlayer ? "rgba(0, 229, 255, 0.22)" : "rgba(244, 63, 94, 0.22)";

    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    g.setAttribute("class", `bot-footprint footprint-${role}`);

    for (const [gx, gy] of cells) {
      const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      rect.setAttribute("x", `${gx * 40.0 + 1.5}`);
      rect.setAttribute("y", `${gy * 40.0 + 1.5}`);
      rect.setAttribute("width", "37");
      rect.setAttribute("height", "37");
      rect.setAttribute("rx", "4");
      rect.setAttribute("fill", fillColor);
      rect.setAttribute("stroke", bot.is_inverted ? "#f59e0b" : primaryColor);
      rect.setAttribute("stroke-width", "1.8");
      g.appendChild(rect);
    }

    this.layerFootprints.appendChild(g);
  }

  render(matchState) {
    if (!matchState) return;

    const pBot = matchState.player_robot;
    const aBot = matchState.automaton_robot;

    if (this.layerTemplates) this.layerTemplates.innerHTML = "";

    // 0. Ensure Grid coordinates are rendered
    if (this.layerGrid && this.layerGrid.children.length === 0) {
      this._renderGrid();
    }

    // 1. Render Snapped Footprints under robots
    this._renderFootprints(pBot, aBot);

    // 2. Render Trajectories (Ghosts)
    this._renderTrajectories(matchState.player_trajectory, matchState.automaton_trajectory);

    // 3. Render Miniatures at current poses
    this.layerRobots.innerHTML = "";
    this._renderMiniature(pBot, "player");
    this._renderMiniature(aBot, "automaton");

    // 4. Render Collision Effect if applicable
    this.layerEffects.innerHTML = "";
    if (matchState.last_collision) {
      this._renderCollisionEffect(matchState.last_collision);
    }
  }

  _interpolatePose(traj, t) {
    if (!traj || traj.length === 0) return { x: 0, y: 0, theta: 0 };
    if (t <= (traj[0].t || 0.0)) return traj[0];
    if (t >= (traj[traj.length - 1].t || 1.0)) return traj[traj.length - 1];

    for (let i = 0; i < traj.length - 1; i++) {
      const p1 = traj[i];
      const p2 = traj[i + 1];
      const t1 = p1.t !== undefined ? p1.t : i / (traj.length - 1);
      const t2 = p2.t !== undefined ? p2.t : (i + 1) / (traj.length - 1);

      if (t >= t1 && t <= t2) {
        const span = t2 - t1;
        const alpha = span > 1e-6 ? (t - t1) / span : 1.0;
        const x = p1.x + (p2.x - p1.x) * alpha;
        const y = p1.y + (p2.y - p1.y) * alpha;
        let dTh = ((p2.theta - p1.theta + 180.0) % 360.0) - 180.0;
        const theta = (p1.theta + dTh * alpha + 360.0) % 360.0;
        return { x, y, theta };
      }
    }
    return traj[traj.length - 1];
  }

  animateTurn(matchState, onComplete) {
    const pTraj = matchState.player_trajectory || [];
    const aTraj = matchState.automaton_trajectory || [];

    if (pTraj.length === 0 || aTraj.length === 0) {
      this.render(matchState);
      if (onComplete) onComplete();
      return;
    }

    if (this.animating) {
      cancelAnimationFrame(this.animFrame);
    }

    this.animating = true;
    const totalFrames = Math.max(pTraj.length, aTraj.length);
    const pBot = JSON.parse(JSON.stringify(matchState.player_robot));
    const aBot = JSON.parse(JSON.stringify(matchState.automaton_robot));

    if (this.layerTemplates) this.layerTemplates.innerHTML = "";

    // Draw full trajectory ghost lines
    this._renderTrajectories(pTraj, aTraj);
    this.layerEffects.innerHTML = "";

    // In automated/headless tests or webdriver, use fast animation to avoid timeout
    const isTestEnv = Boolean(window.navigator && window.navigator.webdriver) || Boolean(window.__TEST_MODE__);
    const turnDuration = isTestEnv ? 250 : Math.max(3200, totalFrames * 65);
    const startTime = performance.now();
    let collisionEffectRendered = false;
    let fallbackTimeout = null;

    const step = (now) => {
      if (fallbackTimeout) {
        clearTimeout(fallbackTimeout);
        fallbackTimeout = null;
      }
      const elapsed = now - startTime;
      const frac = Math.min(1.0, elapsed / turnDuration);

      pBot.pose = this._interpolatePose(pTraj, frac);
      aBot.pose = this._interpolatePose(aTraj, frac);

      // Dynamically update discrete footprints as robots move across grid
      this._renderFootprints(pBot, aBot);

      this.layerRobots.innerHTML = "";
      this._renderMiniature(pBot, "player");
      this._renderMiniature(aBot, "automaton");

      // Trigger collision burst at collision timestamp
      if (matchState.last_collision && !collisionEffectRendered) {
        const colT = matchState.last_collision.time_t !== undefined ? matchState.last_collision.time_t : 0.5;
        if (frac >= colT) {
          collisionEffectRendered = true;
          this._renderCollisionEffect(matchState.last_collision);
        }
      }

      if (frac < 1.0) {
        this.animFrame = requestAnimationFrame(step);
        // Fallback for headless environments where requestAnimationFrame might throttle
        fallbackTimeout = setTimeout(() => step(performance.now()), 80);
      } else {
        this.animating = false;
        this.render(matchState);
        if (onComplete) onComplete();
      }
    };

    this.animFrame = requestAnimationFrame(step);
    fallbackTimeout = setTimeout(() => step(performance.now()), 80);
  }

  async renderActionPlanPreview(playerPose, cards, chassisTemplate) {
    if (!playerPose || !cards) return;
    const seq = ++this._previewSeq;

    const allWait = cards.every(c => !c || c === "Wait" || c === "Stop");
    if (allWait) {
      if (this.layerTemplates) this.layerTemplates.innerHTML = "";
      if (this.layerGhosts) this.layerGhosts.innerHTML = "";
      return;
    }

    try {
      const data = await PlaytestApi.getActionPlanPreview(cards, playerPose, chassisTemplate);
      if (seq !== this._previewSeq || this.animating) return;

      const traj = data.trajectory || [];
      const actions = data.actions || [];

      // 1. Draw Ghost Trajectory Path
      if (this.layerGhosts && traj.length > 1) {
        this.layerGhosts.innerHTML = "";
        const pD = traj.map((pt, i) => `${i === 0 ? "M" : "L"} ${pt.x} ${pt.y}`).join(" ");
        const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
        path.setAttribute("d", pD);
        path.setAttribute("fill", "none");
        path.setAttribute("stroke", "#00e5ff");
        path.setAttribute("stroke-width", "2.2");
        path.setAttribute("stroke-dasharray", "4,3");
        path.setAttribute("opacity", "0.65");
        this.layerGhosts.appendChild(path);
      }

      // 2. Draw Intermediate and Destination Footprints
      if (this.layerTemplates) {
        this.layerTemplates.innerHTML = "";
        actions.forEach((act, idx) => {
          if (!act.end_pose) return;
          const isFinal = idx === actions.length - 1;
          const fakeBot = {
            pose: act.end_pose,
            chassis_template: chassisTemplate,
            is_inverted: false,
          };
          const stepLabel = `${idx + 1}: ${act.card_code}`;
          this._renderGhostFootprint(fakeBot, "player", isFinal, stepLabel);
        });
      }
    } catch (err) {
      console.warn("Could not render action plan preview:", err);
    }
  }

  _renderGhostFootprint(bot, role, isFinal, label) {
    const cells = getChassisGridCells(bot.chassis_template, bot.pose);
    const color = role === "player" ? "#00e5ff" : "#f43f5e";
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    g.setAttribute("class", "action-preview-footprint");

    for (const [gx, gy] of cells) {
      const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      rect.setAttribute("x", `${gx * 40.0 + 2}`);
      rect.setAttribute("y", `${gy * 40.0 + 2}`);
      rect.setAttribute("width", "36");
      rect.setAttribute("height", "36");
      rect.setAttribute("rx", "4");
      rect.setAttribute("fill", isFinal ? "rgba(0, 229, 255, 0.18)" : "rgba(0, 229, 255, 0.08)");
      rect.setAttribute("stroke", color);
      rect.setAttribute("stroke-width", isFinal ? "2" : "1.2");
      rect.setAttribute("stroke-dasharray", isFinal ? "none" : "3,2");
      g.appendChild(rect);
    }

    if (label) {
      const bg = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      const textW = label.length * 6 + 12;
      bg.setAttribute("x", `${bot.pose.x - textW / 2}`);
      bg.setAttribute("y", `${bot.pose.y - 8}`);
      bg.setAttribute("width", `${textW}`);
      bg.setAttribute("height", "16");
      bg.setAttribute("rx", "3");
      bg.setAttribute("fill", "rgba(10, 14, 23, 0.85)");
      bg.setAttribute("stroke", color);
      bg.setAttribute("stroke-width", "1");
      g.appendChild(bg);

      const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
      text.setAttribute("x", `${bot.pose.x}`);
      text.setAttribute("y", `${bot.pose.y + 3.5}`);
      text.setAttribute("fill", "#ffffff");
      text.setAttribute("font-size", "7.5");
      text.setAttribute("font-weight", "bold");
      text.setAttribute("text-anchor", "middle");
      text.textContent = label;
      g.appendChild(text);
    }

    this.layerTemplates.appendChild(g);
  }

  renderPlanningPreview(playerPose, choice, templateInfo) {
    if (choice && choice.cards) {
      this.renderActionPlanPreview(playerPose, choice.cards, choice.chassis_template || "Square");
      return;
    }
    if (!this.layerTemplates) return;
    this.layerTemplates.innerHTML = "";
    this.layerTemplates.style.opacity = "1";
    if (!templateInfo || templateInfo.category === "stop") {
      return;
    }
    this._renderMovementTemplate(playerPose, choice, templateInfo, "player", true);
  }

  clearPlanningPreview() {
    this._previewSeq++;
    if (this.layerTemplates && !this.animating) {
      this.layerTemplates.innerHTML = "";
    }
    if (this.layerGhosts && !this.animating) {
      this.layerGhosts.innerHTML = "";
    }
  }

  _renderMovementTemplate(startPose, choice, templateInfo, role, isPlanning = false) {
    if (!startPose || !templateInfo || templateInfo.category === "stop") return;

    const { x, y, theta } = startPose;
    const isPlayer = role === "player";
    const primaryColor = isPlayer ? "#00e5ff" : "#f43f5e";
    const targetColor = isPlayer ? "#38bdf8" : "#fb7185";
    const acrylicFill = isPlanning
      ? (isPlayer ? "rgba(0, 229, 255, 0.22)" : "rgba(244, 63, 94, 0.22)")
      : (isPlayer ? "rgba(0, 229, 255, 0.16)" : "rgba(244, 63, 94, 0.16)");

    const outerG = document.createElementNS("http://www.w3.org/2000/svg", "g");
    const planClass = isPlanning ? " planning-preview" : "";
    outerG.setAttribute("class", `movement-template-overlay template-${role}${planClass}`);
    outerG.setAttribute("transform", `translate(${x}, ${y}) rotate(${theta})`);

    // Inner transform group handling flip & at_rear
    const innerG = document.createElementNS("http://www.w3.org/2000/svg", "g");
    let innerTransform = "";
    if (templateInfo.flipped) {
      innerTransform += "scale(-1, 1) ";
    }
    if (templateInfo.at_rear && templateInfo.category !== "straight") {
      innerTransform += "scale(1, -1) ";
    }
    if (innerTransform) {
      innerG.setAttribute("transform", innerTransform.trim());
    }

    const cat = templateInfo.category;
    const t_id = templateInfo.template_id || "";
    if (cat === "straight") {
      this._buildStraightTemplate(innerG, templateInfo, primaryColor, targetColor, acrylicFill);
    } else if (cat === "spin") {
      this._buildSpinTemplate(innerG, templateInfo, primaryColor, targetColor, acrylicFill);
    } else if (cat === "pivot") {
      this._buildPivotTemplate(innerG, templateInfo, primaryColor, targetColor, acrylicFill);
    } else if (cat === "curve_forward" || cat === "curve_tight" || cat.startsWith("curve_") || t_id.startsWith("curve_")) {
      this._buildCurveTemplate(innerG, templateInfo, primaryColor, targetColor, acrylicFill);
    } else if (cat === "asymmetric_counter") {
      this._buildAsymmetricCounterTemplate(innerG, templateInfo, primaryColor, targetColor, acrylicFill);
    }

    outerG.appendChild(innerG);

    // Template Title / Type Badge (not flipped so text stays readable)
    const badgeG = document.createElementNS("http://www.w3.org/2000/svg", "g");
    const badgeY = templateInfo.at_rear ? -50 : 50;
    badgeG.setAttribute("transform", `translate(0, ${badgeY})`);

    const badgeBg = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    badgeBg.setAttribute("x", "-90");
    badgeBg.setAttribute("y", "-10");
    badgeBg.setAttribute("width", "180");
    badgeBg.setAttribute("height", "20");
    badgeBg.setAttribute("rx", "4");
    badgeBg.setAttribute("fill", "rgba(15, 23, 42, 0.92)");
    badgeBg.setAttribute("stroke", primaryColor);
    badgeBg.setAttribute("stroke-width", isPlanning ? "1.6" : "1");
    badgeG.appendChild(badgeBg);

    const badgeText = document.createElementNS("http://www.w3.org/2000/svg", "text");
    badgeText.setAttribute("x", "0");
    badgeText.setAttribute("y", "4");
    badgeText.setAttribute("fill", "#ffffff");
    badgeText.setAttribute("font-size", "7.5");
    badgeText.setAttribute("font-weight", "bold");
    badgeText.setAttribute("text-anchor", "middle");
    const flipTag = templateInfo.flipped ? " [FLIP]" : "";
    const rearTag = templateInfo.at_rear ? " [REAR]" : "";
    const modeTag = isPlanning ? "PREVIEW: " : "";
    badgeText.textContent = `${modeTag}📐 ${templateInfo.name}${flipTag}${rearTag}`;
    badgeG.appendChild(badgeText);

    outerG.appendChild(badgeG);
    this.layerTemplates.appendChild(outerG);
  }

  _buildStraightTemplate(parentG, templateInfo, primaryColor, targetColor, acrylicFill) {
    const w = 65.0;
    const u = 40.0;
    const r_mini = 35.0;
    const pairs = templateInfo.pairs || [[1, 1], [2, 2], [3, 3], [4, 4], [5, 5]];
    const max_l = Math.max(...pairs.map(p => p[0]));
    const totalH = max_l * u;
    const atRear = templateInfo.at_rear;

    const startY = atRear ? r_mini : -r_mini;
    const endY = atRear ? (r_mini + totalH) : (-r_mini - totalH);
    const rectY = atRear ? r_mini : (-r_mini - totalH);

    // Acrylic Contour
    const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    rect.setAttribute("x", `${-w / 2}`);
    rect.setAttribute("y", `${rectY}`);
    rect.setAttribute("width", `${w}`);
    rect.setAttribute("height", `${totalH}`);
    rect.setAttribute("rx", "3");
    rect.setAttribute("fill", acrylicFill);
    rect.setAttribute("stroke", primaryColor);
    rect.setAttribute("stroke-width", "2");
    parentG.appendChild(rect);

    // Centerline
    const cLine = document.createElementNS("http://www.w3.org/2000/svg", "line");
    cLine.setAttribute("x1", "0");
    cLine.setAttribute("y1", `${startY}`);
    cLine.setAttribute("x2", "0");
    cLine.setAttribute("y2", `${endY}`);
    cLine.setAttribute("stroke", "rgba(148, 163, 184, 0.45)");
    cLine.setAttribute("stroke-width", "1.2");
    cLine.setAttribute("stroke-dasharray", "4,3");
    parentG.appendChild(cLine);

    // START line
    const sLine = document.createElementNS("http://www.w3.org/2000/svg", "line");
    sLine.setAttribute("x1", `${-w / 2}`);
    sLine.setAttribute("y1", `${startY}`);
    sLine.setAttribute("x2", `${w / 2}`);
    sLine.setAttribute("y2", `${startY}`);
    sLine.setAttribute("stroke", "#0f172a");
    sLine.setAttribute("stroke-width", "3.8");
    parentG.appendChild(sLine);

    // Stop lines
    for (const [l, r] of pairs) {
      const lineY = atRear ? (r_mini + l * u) : (-r_mini - l * u);
      const isTarget = (l === templateInfo.canonical_left);

      const mark = document.createElementNS("http://www.w3.org/2000/svg", "line");
      mark.setAttribute("x1", `${-w / 2}`);
      mark.setAttribute("y1", `${lineY}`);
      mark.setAttribute("x2", `${w / 2}`);
      mark.setAttribute("y2", `${lineY}`);

      if (isTarget) {
        mark.setAttribute("stroke", targetColor);
        mark.setAttribute("stroke-width", "3.2");
        parentG.appendChild(mark);

        const lbl = document.createElementNS("http://www.w3.org/2000/svg", "text");
        lbl.setAttribute("x", "0");
        lbl.setAttribute("y", `${lineY + (atRear ? 10 : -4)}`);
        lbl.setAttribute("fill", targetColor);
        lbl.setAttribute("font-size", "8.5");
        lbl.setAttribute("font-weight", "900");
        lbl.setAttribute("text-anchor", "middle");
        lbl.textContent = `★ ${templateInfo.target_line_label}`;
        parentG.appendChild(lbl);
      } else {
        mark.setAttribute("stroke", "rgba(148, 163, 184, 0.45)");
        mark.setAttribute("stroke-width", "1.5");
        mark.setAttribute("stroke-dasharray", "4,3");
        parentG.appendChild(mark);

        const lbl = document.createElementNS("http://www.w3.org/2000/svg", "text");
        lbl.setAttribute("x", `${w / 2 - 4}`);
        lbl.setAttribute("y", `${lineY + (atRear ? 8 : -3)}`);
        lbl.setAttribute("fill", "rgba(148, 163, 184, 0.6)");
        lbl.setAttribute("font-size", "6");
        lbl.setAttribute("text-anchor", "end");
        lbl.textContent = `L${l}`;
        parentG.appendChild(lbl);
      }
    }
  }

  _buildSpinTemplate(parentG, templateInfo, primaryColor, targetColor, acrylicFill) {
    const radius = 35.0;
    const pairs = templateInfo.pairs || [[1, -1], [2, -2], [3, -3], [4, -4]];

    // Acrylic Disc
    const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    circle.setAttribute("cx", "0");
    circle.setAttribute("cy", "0");
    circle.setAttribute("r", `${radius}`);
    circle.setAttribute("fill", acrylicFill);
    circle.setAttribute("stroke", primaryColor);
    circle.setAttribute("stroke-width", "2");
    parentG.appendChild(circle);

    const pin = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    pin.setAttribute("cx", "0");
    pin.setAttribute("cy", "0");
    pin.setAttribute("r", "3.5");
    pin.setAttribute("fill", "#ffffff");
    parentG.appendChild(pin);

    // Baseline (0°)
    const base = document.createElementNS("http://www.w3.org/2000/svg", "line");
    base.setAttribute("x1", "0");
    base.setAttribute("y1", "0");
    base.setAttribute("x2", "0");
    base.setAttribute("y2", `${-radius}`);
    base.setAttribute("stroke", "#0f172a");
    base.setAttribute("stroke-width", "3.5");
    parentG.appendChild(base);

    const flipX = templateInfo.flipped ? -1 : 1;
    const flipY = (templateInfo.at_rear && templateInfo.category !== "straight") ? -1 : 1;

    for (const [l, r] of pairs) {
      const d_th = l * (Math.PI / 2.0);
      const px = radius * Math.sin(d_th);
      const py = -radius * Math.cos(d_th);
      const isTarget = (l === templateInfo.canonical_left);

      const radLine = document.createElementNS("http://www.w3.org/2000/svg", "line");
      radLine.setAttribute("x1", "0");
      radLine.setAttribute("y1", "0");
      radLine.setAttribute("x2", `${px}`);
      radLine.setAttribute("y2", `${py}`);

      if (isTarget) {
        radLine.setAttribute("stroke", targetColor);
        radLine.setAttribute("stroke-width", "3.2");
        parentG.appendChild(radLine);

        const lblG = document.createElementNS("http://www.w3.org/2000/svg", "g");
        lblG.setAttribute("transform", `translate(${px * 1.25}, ${py * 1.25 + 3}) scale(${flipX}, ${flipY})`);

        const lbl = document.createElementNS("http://www.w3.org/2000/svg", "text");
        lbl.setAttribute("x", "0");
        lbl.setAttribute("y", "0");
        lbl.setAttribute("fill", targetColor);
        lbl.setAttribute("font-size", "8");
        lbl.setAttribute("font-weight", "900");
        lbl.setAttribute("text-anchor", px > 2 ? "start" : px < -2 ? "end" : "middle");
        lbl.textContent = `★ ${templateInfo.target_line_label} (${l * 90}°)`;
        lblG.appendChild(lbl);
        parentG.appendChild(lblG);
      } else {
        radLine.setAttribute("stroke", "rgba(148, 163, 184, 0.45)");
        radLine.setAttribute("stroke-width", "1.5");
        radLine.setAttribute("stroke-dasharray", "3,3");
        parentG.appendChild(radLine);
      }
    }
  }

  _buildPivotTemplate(parentG, templateInfo, primaryColor, targetColor, acrylicFill) {
    const radius = 65.0; // WHEELBASE_MM
    const pv_x = 32.5;
    const pv_y = 0;
    const pairs = templateInfo.pairs || [[1, 0], [2, 0], [3, 0], [4, 0]];

    // Semicircle contour around pivot wheel (32.5, 0)
    // Starts at left wheel (-32.5, 0) and sweeps 180° clockwise
    const pathD = `M ${pv_x} ${pv_y} L -32.5 0 A ${radius} ${radius} 0 0 1 ${pv_x + radius} 0 Z`;
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", pathD);
    path.setAttribute("fill", acrylicFill);
    path.setAttribute("stroke", primaryColor);
    path.setAttribute("stroke-width", "2");
    parentG.appendChild(path);

    // Pivot Wheel Center Marker
    const pin = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    pin.setAttribute("cx", `${pv_x}`);
    pin.setAttribute("cy", `${pv_y}`);
    pin.setAttribute("r", "3.5");
    pin.setAttribute("fill", "#ef4444");
    parentG.appendChild(pin);

    // Start Line: (-32.5, 0) to (32.5, 0)
    const startLine = document.createElementNS("http://www.w3.org/2000/svg", "line");
    startLine.setAttribute("x1", "-32.5");
    startLine.setAttribute("y1", "0");
    startLine.setAttribute("x2", `${pv_x}`);
    startLine.setAttribute("y2", "0");
    startLine.setAttribute("stroke", "#0f172a");
    startLine.setAttribute("stroke-width", "3.5");
    parentG.appendChild(startLine);

    const flipX = templateInfo.flipped ? -1 : 1;
    const flipY = (templateInfo.at_rear && templateInfo.category !== "straight") ? -1 : 1;

    for (const [l, r] of pairs) {
      const d_th = l * (Math.PI / 4.0);
      const px = pv_x - radius * Math.cos(d_th);
      const py = pv_y - radius * Math.sin(d_th);
      const isTarget = (l === templateInfo.canonical_left);

      const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      line.setAttribute("x1", `${pv_x}`);
      line.setAttribute("y1", `${pv_y}`);
      line.setAttribute("x2", `${px}`);
      line.setAttribute("y2", `${py}`);

      if (isTarget) {
        line.setAttribute("stroke", targetColor);
        line.setAttribute("stroke-width", "3.2");
        parentG.appendChild(line);

        const lx = pv_x - (radius * 0.65) * Math.cos(d_th);
        const ly = pv_y - (radius * 0.65) * Math.sin(d_th) - 4;
        const lblG = document.createElementNS("http://www.w3.org/2000/svg", "g");
        lblG.setAttribute("transform", `translate(${lx}, ${ly}) scale(${flipX}, ${flipY})`);

        const lbl = document.createElementNS("http://www.w3.org/2000/svg", "text");
        lbl.setAttribute("x", "0");
        lbl.setAttribute("y", "0");
        lbl.setAttribute("fill", targetColor);
        lbl.setAttribute("font-size", "8");
        lbl.setAttribute("font-weight", "900");
        lbl.setAttribute("text-anchor", "middle");
        lbl.textContent = `★ ${templateInfo.target_line_label} (${l * 45}°)`;
        lblG.appendChild(lbl);
        parentG.appendChild(lblG);
      } else {
        line.setAttribute("stroke", "rgba(148, 163, 184, 0.45)");
        line.setAttribute("stroke-width", "1.5");
        line.setAttribute("stroke-dasharray", "3,3");
        parentG.appendChild(line);
      }
    }
  }

  _buildCurveTemplate(parentG, templateInfo, primaryColor, targetColor, acrylicFill) {
    const w = 65.0; // WHEELBASE_MM
    const r_mini = 35.0; // MINIATURE_RADIUS
    const t_id = templateInfo.template_id || "curve_medium";

    let r_c = templateInfo.nominal_rc;
    if (!r_c) {
      if (t_id === "curve_gentle") r_c = 220.0;
      else if (t_id === "curve_sharp") r_c = 55.0;
      else r_c = 97.5;
    }

    let pairs = templateInfo.pairs;
    if (!pairs || pairs.length === 0) {
      if (t_id === "curve_gentle") pairs = [[3, 2], [4, 3], [5, 4]];
      else if (t_id === "curve_sharp") pairs = [[3, 1], [4, 1], [5, 2], [5, 1]];
      else pairs = [[2, 1], [4, 2], [5, 3]];
    }

    let pairAngles = templateInfo.pair_angles;
    if (!pairAngles || Object.keys(pairAngles).length === 0) {
      if (t_id === "curve_gentle") {
        pairAngles = { "3,2": 26.0, "4,3": 36.5, "5,4": 47.0 };
      } else if (t_id === "curve_sharp") {
        pairAngles = { "3,1": 70.0, "4,1": 105.0, "5,2": 145.0, "5,1": 180.0 };
      } else {
        pairAngles = { "2,1": 35.0, "4,2": 70.0, "5,3": 94.0 };
      }
    }

    const r_in = r_c - w / 2.0;
    const r_out = r_c + w / 2.0;
    const cx = r_c;
    const cy = -r_mini;

    const angleVals = pairs.map(p => {
      const k = `${p[0]},${p[1]}`;
      return pairAngles[k] !== undefined ? pairAngles[k] : ((p[0] - p[1]) * 35.0);
    });
    const maxAngleDeg = Math.max(...angleVals);
    const phi_max = (maxAngleDeg * Math.PI) / 180.0;
    const largeArc = phi_max > Math.PI ? 1 : 0;

    const p_out_start = [-w / 2.0, cy];
    const p_in_start = [w / 2.0, cy];
    const p_out_end = [cx - r_out * Math.cos(phi_max), cy - r_out * Math.sin(phi_max)];
    const p_in_end = [cx - r_in * Math.cos(phi_max), cy - r_in * Math.sin(phi_max)];

    // Annular channel contour
    const pathD = `M ${p_out_start[0]} ${p_out_start[1]} ` +
      `A ${r_out} ${r_out} 0 ${largeArc} 1 ${p_out_end[0]} ${p_out_end[1]} ` +
      `L ${p_in_end[0]} ${p_in_end[1]} ` +
      `A ${r_in} ${r_in} 0 ${largeArc} 0 ${p_in_start[0]} ${p_in_start[1]} Z`;

    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", pathD);
    path.setAttribute("fill", acrylicFill);
    path.setAttribute("stroke", primaryColor);
    path.setAttribute("stroke-width", "2");
    parentG.appendChild(path);

    // Centerline
    const midEnd = [cx - r_c * Math.cos(phi_max), cy - r_c * Math.sin(phi_max)];
    const midD = `M 0 ${cy} A ${r_c} ${r_c} 0 ${largeArc} 1 ${midEnd[0]} ${midEnd[1]}`;
    const midLine = document.createElementNS("http://www.w3.org/2000/svg", "path");
    midLine.setAttribute("d", midD);
    midLine.setAttribute("fill", "none");
    midLine.setAttribute("stroke", "rgba(148, 163, 184, 0.45)");
    midLine.setAttribute("stroke-width", "1.2");
    midLine.setAttribute("stroke-dasharray", "4,3");
    parentG.appendChild(midLine);

    // Start Baseline
    const startLine = document.createElementNS("http://www.w3.org/2000/svg", "line");
    startLine.setAttribute("x1", `${p_out_start[0]}`);
    startLine.setAttribute("y1", `${p_out_start[1]}`);
    startLine.setAttribute("x2", `${p_in_start[0]}`);
    startLine.setAttribute("y2", `${p_in_start[1]}`);
    startLine.setAttribute("stroke", "#0f172a");
    startLine.setAttribute("stroke-width", "3.5");
    parentG.appendChild(startLine);

    const flipX = templateInfo.flipped ? -1 : 1;
    const flipY = (templateInfo.at_rear && templateInfo.category !== "straight") ? -1 : 1;

    for (const [l, r] of pairs) {
      const k = `${l},${r}`;
      const deg = pairAngles[k] !== undefined ? pairAngles[k] : ((l - r) * 35.0);
      const phi = (deg * Math.PI) / 180.0;
      const po = [cx - r_out * Math.cos(phi), cy - r_out * Math.sin(phi)];
      const pi = [cx - r_in * Math.cos(phi), cy - r_in * Math.sin(phi)];
      const isTarget = (l === templateInfo.canonical_left && r === templateInfo.canonical_right);

      const mark = document.createElementNS("http://www.w3.org/2000/svg", "line");
      mark.setAttribute("x1", `${po[0]}`);
      mark.setAttribute("y1", `${po[1]}`);
      mark.setAttribute("x2", `${pi[0]}`);
      mark.setAttribute("y2", `${pi[1]}`);

      const pm = [(po[0] + pi[0]) / 2.0, (po[1] + pi[1]) / 2.0];
      const lblG = document.createElementNS("http://www.w3.org/2000/svg", "g");
      lblG.setAttribute("transform", `translate(${pm[0]}, ${pm[1]}) scale(${flipX}, ${flipY})`);

      if (isTarget) {
        mark.setAttribute("stroke", targetColor);
        mark.setAttribute("stroke-width", "3.2");
        parentG.appendChild(mark);

        const lbl = document.createElementNS("http://www.w3.org/2000/svg", "text");
        lbl.setAttribute("x", "0");
        lbl.setAttribute("y", "-4");
        lbl.setAttribute("fill", targetColor);
        lbl.setAttribute("font-size", "8");
        lbl.setAttribute("font-weight", "900");
        lbl.setAttribute("text-anchor", "middle");
        lbl.textContent = `★ ${templateInfo.target_line_label} (${deg}°)`;
        lblG.appendChild(lbl);
        parentG.appendChild(lblG);
      } else {
        mark.setAttribute("stroke", "rgba(148, 163, 184, 0.45)");
        mark.setAttribute("stroke-width", "1.5");
        mark.setAttribute("stroke-dasharray", "3,3");
        parentG.appendChild(mark);

        const lbl = document.createElementNS("http://www.w3.org/2000/svg", "text");
        lbl.setAttribute("x", "0");
        lbl.setAttribute("y", "-3");
        lbl.setAttribute("fill", "rgba(148, 163, 184, 0.7)");
        lbl.setAttribute("font-size", "6");
        lbl.setAttribute("text-anchor", "middle");
        lbl.textContent = `L${l} R${r}`;
        lblG.appendChild(lbl);
        parentG.appendChild(lblG);
      }
    }
  }

  _buildAsymmetricCounterTemplate(parentG, templateInfo, primaryColor, targetColor, acrylicFill) {
    const k = templateInfo.spin_k || Math.min(templateInfo.canonical_left, Math.abs(templateInfo.canonical_right)) || 1;
    const spinDeg = templateInfo.spin_deg || (k * 90.0);
    const rem = templateInfo.pivot_rem || (templateInfo.canonical_left - k) || 1;
    const pivotDeg = templateInfo.pivot_deg || (rem * 45.0);

    const flipX = templateInfo.flipped ? -1 : 1;
    const flipY = (templateInfo.at_rear && templateInfo.category !== "straight") ? -1 : 1;

    // Phase 1: Spin Disc (centered at robot pose)
    const spinG = document.createElementNS("http://www.w3.org/2000/svg", "g");
    spinG.setAttribute("class", "template-phase-spin");

    const radius = 35.0; // MINIATURE_RADIUS
    const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    circle.setAttribute("cx", "0");
    circle.setAttribute("cy", "0");
    circle.setAttribute("r", `${radius}`);
    circle.setAttribute("fill", acrylicFill);
    circle.setAttribute("stroke", primaryColor);
    circle.setAttribute("stroke-width", "2");
    circle.setAttribute("stroke-dasharray", "4,2");
    spinG.appendChild(circle);

    const pin = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    pin.setAttribute("cx", "0");
    pin.setAttribute("cy", "0");
    pin.setAttribute("r", "3.5");
    pin.setAttribute("fill", "#ffffff");
    spinG.appendChild(pin);

    // Baseline (0°) towards front bumper
    const base = document.createElementNS("http://www.w3.org/2000/svg", "line");
    base.setAttribute("x1", "0");
    base.setAttribute("y1", "0");
    base.setAttribute("x2", "0");
    base.setAttribute("y2", `${-radius}`);
    base.setAttribute("stroke", "#0f172a");
    base.setAttribute("stroke-width", "3.5");
    spinG.appendChild(base);

    // Spin stop line at spinDeg
    const spinRad = (spinDeg * Math.PI) / 180.0;
    const spX = radius * Math.sin(spinRad);
    const spY = -radius * Math.cos(spinRad);

    const spinLine = document.createElementNS("http://www.w3.org/2000/svg", "line");
    spinLine.setAttribute("x1", "0");
    spinLine.setAttribute("y1", "0");
    spinLine.setAttribute("x2", `${spX}`);
    spinLine.setAttribute("y2", `${spY}`);
    spinLine.setAttribute("stroke", targetColor);
    spinLine.setAttribute("stroke-width", "3.2");
    spinG.appendChild(spinLine);

    // Spin Label
    const spinLblG = document.createElementNS("http://www.w3.org/2000/svg", "g");
    const slX = spX * 0.65;
    const slY = spY * 0.65;
    spinLblG.setAttribute("transform", `translate(${slX}, ${slY}) scale(${flipX}, ${flipY})`);
    const spinLbl = document.createElementNS("http://www.w3.org/2000/svg", "text");
    spinLbl.setAttribute("x", "0");
    spinLbl.setAttribute("y", "-3");
    spinLbl.setAttribute("fill", targetColor);
    spinLbl.setAttribute("font-size", "7.5");
    spinLbl.setAttribute("font-weight", "bold");
    spinLbl.setAttribute("text-anchor", "middle");
    spinLbl.textContent = `① Spin ${spinDeg}° (L${k} R-${k})`;
    spinLblG.appendChild(spinLbl);
    spinG.appendChild(spinLblG);

    parentG.appendChild(spinG);

    // Phase 2: Pivot Fan (placed at post-spin heading)
    const pivotG = document.createElementNS("http://www.w3.org/2000/svg", "g");
    pivotG.setAttribute("class", "template-phase-pivot");
    pivotG.setAttribute("transform", `rotate(${spinDeg})`);

    const w = 65.0; // WHEELBASE_MM
    const pv_x = 32.5;
    const pv_y = 0;

    const pathD = `M ${pv_x} ${pv_y} L -32.5 0 A ${w} ${w} 0 0 1 ${pv_x + w} 0 Z`;
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", pathD);
    path.setAttribute("fill", acrylicFill);
    path.setAttribute("stroke", primaryColor);
    path.setAttribute("stroke-width", "2");
    pivotG.appendChild(path);

    const pPin = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    pPin.setAttribute("cx", `${pv_x}`);
    pPin.setAttribute("cy", `${pv_y}`);
    pPin.setAttribute("r", "3.5");
    pPin.setAttribute("fill", "#ef4444");
    pivotG.appendChild(pPin);

    const pStartLine = document.createElementNS("http://www.w3.org/2000/svg", "line");
    pStartLine.setAttribute("x1", "-32.5");
    pStartLine.setAttribute("y1", "0");
    pStartLine.setAttribute("x2", `${pv_x}`);
    pStartLine.setAttribute("y2", "0");
    pStartLine.setAttribute("stroke", "#0f172a");
    pStartLine.setAttribute("stroke-width", "3.5");
    pivotG.appendChild(pStartLine);

    const pivRad = (pivotDeg * Math.PI) / 180.0;
    const px = pv_x - w * Math.cos(pivRad);
    const py = pv_y - w * Math.sin(pivRad);

    const pLine = document.createElementNS("http://www.w3.org/2000/svg", "line");
    pLine.setAttribute("x1", `${pv_x}`);
    pLine.setAttribute("y1", `${pv_y}`);
    pLine.setAttribute("x2", `${px}`);
    pLine.setAttribute("y2", `${py}`);
    pLine.setAttribute("stroke", targetColor);
    pLine.setAttribute("stroke-width", "3.2");
    pivotG.appendChild(pLine);

    const pivLblG = document.createElementNS("http://www.w3.org/2000/svg", "g");
    const plX = pv_x - (w * 0.65) * Math.cos(pivRad);
    const plY = pv_y - (w * 0.65) * Math.sin(pivRad);
    pivLblG.setAttribute("transform", `translate(${plX}, ${plY}) scale(${flipX}, ${flipY})`);
    const pivLbl = document.createElementNS("http://www.w3.org/2000/svg", "text");
    pivLbl.setAttribute("x", "0");
    pivLbl.setAttribute("y", "-4");
    pivLbl.setAttribute("fill", targetColor);
    pivLbl.setAttribute("font-size", "7.5");
    pivLbl.setAttribute("font-weight", "bold");
    pivLbl.setAttribute("text-anchor", "middle");
    pivLbl.textContent = `② Pivot ${pivotDeg}° (L${rem} R0)`;
    pivLblG.appendChild(pivLbl);
    pivotG.appendChild(pivLblG);

    parentG.appendChild(pivotG);
  }


  _renderTrajectories(pTraj, aTraj) {
    this.layerGhosts.innerHTML = "";

    if (pTraj && pTraj.length > 1) {
      const pD = pTraj.map((pt, i) => `${i === 0 ? "M" : "L"} ${pt.x} ${pt.y}`).join(" ");
      const pPath = document.createElementNS("http://www.w3.org/2000/svg", "path");
      pPath.setAttribute("d", pD);
      pPath.setAttribute("fill", "none");
      pPath.setAttribute("stroke", "#00e5ff");
      pPath.setAttribute("stroke-width", "2");
      pPath.setAttribute("stroke-dasharray", "4,3");
      pPath.setAttribute("opacity", "0.55");
      this.layerGhosts.appendChild(pPath);
    }

    if (aTraj && aTraj.length > 1) {
      const aD = aTraj.map((pt, i) => `${i === 0 ? "M" : "L"} ${pt.x} ${pt.y}`).join(" ");
      const aPath = document.createElementNS("http://www.w3.org/2000/svg", "path");
      aPath.setAttribute("d", aD);
      aPath.setAttribute("fill", "none");
      aPath.setAttribute("stroke", "#f43f5e");
      aPath.setAttribute("stroke-width", "2");
      aPath.setAttribute("stroke-dasharray", "4,3");
      aPath.setAttribute("opacity", "0.55");
      this.layerGhosts.appendChild(aPath);
    }
  }

  _renderMiniature(robot, role) {
    if (!robot || !robot.pose) return;

    const { x, y, theta } = robot.pose;
    const isPlayer = role === "player";
    const primaryColor = isPlayer ? "#00e5ff" : "#f43f5e";
    const secondaryColor = isPlayer ? "rgba(0, 229, 255, 0.25)" : "rgba(244, 63, 94, 0.25)";

    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    g.setAttribute("transform", `translate(${x}, ${y}) rotate(${theta})`);
    g.setAttribute("class", `miniature ${role} ${robot.is_inverted ? "inverted" : ""}`);

    // 1. Inverted Outer Warning Aura
    if (robot.is_inverted) {
      const halo = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      halo.setAttribute("cx", "0");
      halo.setAttribute("cy", "0");
      halo.setAttribute("r", "34");
      halo.setAttribute("fill", "rgba(245, 158, 11, 0.16)");
      halo.setAttribute("stroke", "#f59e0b");
      halo.setAttribute("stroke-width", "2.2");
      halo.setAttribute("stroke-dasharray", "6,4");
      g.appendChild(halo);
    }

    // 1b. Chassis Template Polygon
    const templateName = robot.chassis_template || "Triangle";
    const shape = CHASSIS_MINIATURE_SHAPES[templateName] || CHASSIS_MINIATURE_SHAPES.Triangle;
    const pointsStr = shape.map(pt => `${pt[0]},${pt[1]}`).join(" ");

    const chassisPoly = document.createElementNS("http://www.w3.org/2000/svg", "polygon");
    chassisPoly.setAttribute("points", pointsStr);
    if (robot.is_inverted) {
      chassisPoly.setAttribute("fill", "rgba(245, 158, 11, 0.35)");
      chassisPoly.setAttribute("stroke", "#f59e0b");
      chassisPoly.setAttribute("stroke-width", "3.2");
      chassisPoly.setAttribute("stroke-dasharray", "5,3");
    } else {
      chassisPoly.setAttribute("fill", secondaryColor);
      chassisPoly.setAttribute("stroke", primaryColor);
      chassisPoly.setAttribute("stroke-width", "2.8");
    }
    chassisPoly.setAttribute("stroke-linejoin", "round");
    g.appendChild(chassisPoly);

    // 2. Weapon Overlays (Miniature Weapon Templates on top of chassis)
    const weaponComps = Object.values(robot.components).filter(c => c.card_type === "weapon" && !c.is_destroyed);
    for (const weaponComp of weaponComps) {
      this._appendWeaponOverlay(g, weaponComp, robot.chassis_template);
    }

    // 3. Heading Direction Marker (Front arrow)
    const arrow = document.createElementNS("http://www.w3.org/2000/svg", "line");
    arrow.setAttribute("x1", "0");
    arrow.setAttribute("y1", "-10");
    arrow.setAttribute("x2", "0");
    arrow.setAttribute("y2", "-32");
    if (robot.is_inverted) {
      arrow.setAttribute("stroke", "#f59e0b");
      arrow.setAttribute("stroke-width", "2.2");
      arrow.setAttribute("stroke-dasharray", "4,3");
    } else {
      arrow.setAttribute("stroke", primaryColor);
      arrow.setAttribute("stroke-width", "2.5");
      arrow.setAttribute("marker-end", `url(#arrow-${role})`);
    }
    g.appendChild(arrow);

    // 4. Center Core Dot
    const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    dot.setAttribute("cx", "0");
    dot.setAttribute("cy", "0");
    dot.setAttribute("r", "4");
    dot.setAttribute("fill", robot.is_inverted ? "#f59e0b" : primaryColor);
    g.appendChild(dot);

    // 5. Inverted or Status Indicator
    if (robot.is_inverted) {
      const invText = document.createElementNS("http://www.w3.org/2000/svg", "text");
      invText.setAttribute("x", "0");
      invText.setAttribute("y", "4");
      invText.setAttribute("fill", "#ffffff");
      invText.setAttribute("font-size", "14");
      invText.setAttribute("font-weight", "bold");
      invText.setAttribute("text-anchor", "middle");
      invText.textContent = "🔄";
      g.appendChild(invText);

      // Upright prominent pill badge above miniature
      const invBadgeG = document.createElementNS("http://www.w3.org/2000/svg", "g");
      invBadgeG.setAttribute("transform", `rotate(${-theta}) translate(0, -42)`);

      const invPill = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      invPill.setAttribute("x", "-38");
      invPill.setAttribute("y", "-8");
      invPill.setAttribute("width", "76");
      invPill.setAttribute("height", "16");
      invPill.setAttribute("rx", "8");
      invPill.setAttribute("fill", "#f59e0b");
      invPill.setAttribute("stroke", "#ffffff");
      invPill.setAttribute("stroke-width", "1");
      invBadgeG.appendChild(invPill);

      const invPillText = document.createElementNS("http://www.w3.org/2000/svg", "text");
      invPillText.setAttribute("x", "0");
      invPillText.setAttribute("y", "3.5");
      invPillText.setAttribute("fill", "#000000");
      invPillText.setAttribute("font-size", "7.5");
      invPillText.setAttribute("font-weight", "900");
      invPillText.setAttribute("letter-spacing", "0.5");
      invPillText.setAttribute("text-anchor", "middle");
      invPillText.textContent = "⚠️ INVERTED";
      invBadgeG.appendChild(invPillText);

      g.appendChild(invBadgeG);
    }

    if (robot.is_raised) {
      const raisedText = document.createElementNS("http://www.w3.org/2000/svg", "text");
      raisedText.setAttribute("x", "0");
      raisedText.setAttribute("y", "-14");
      raisedText.setAttribute("fill", "#a855f7");
      raisedText.setAttribute("font-size", "14");
      raisedText.setAttribute("font-weight", "bold");
      raisedText.setAttribute("text-anchor", "middle");
      raisedText.textContent = "🔱";
      g.appendChild(raisedText);
    }

    // 6. Name Label tag (counter-rotated so text stays upright)
    const labelG = document.createElementNS("http://www.w3.org/2000/svg", "g");
    labelG.setAttribute("transform", `rotate(${-theta}) translate(0, 48)`);

    const labelBg = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    labelBg.setAttribute("x", "-40");
    labelBg.setAttribute("y", "-9");
    labelBg.setAttribute("width", "80");
    labelBg.setAttribute("height", "18");
    labelBg.setAttribute("rx", "4");
    labelBg.setAttribute("fill", "rgba(15, 23, 42, 0.85)");
    labelBg.setAttribute("stroke", robot.is_inverted ? "#f59e0b" : primaryColor);
    labelBg.setAttribute("stroke-width", "1");
    labelG.appendChild(labelBg);

    const nameText = document.createElementNS("http://www.w3.org/2000/svg", "text");
    nameText.setAttribute("x", "0");
    nameText.setAttribute("y", "3.5");
    nameText.setAttribute("fill", "#ffffff");
    nameText.setAttribute("font-size", "8.5");
    nameText.setAttribute("font-weight", "bold");
    nameText.setAttribute("text-anchor", "middle");
    nameText.textContent = robot.name.length > 12 ? robot.name.substring(0, 11) + "…" : robot.name;
    labelG.appendChild(nameText);

    g.appendChild(labelG);
    this.layerRobots.appendChild(g);
  }

  _appendWeaponOverlay(parentG, weaponComp, chassisTemplate = "Square") {
    const wName = weaponComp.name || "";
    const wTemplate = weaponComp.template || (wName.includes("Spinner") ? "Circle" : "Bar");

    const BOARD_UNIT_MM = 40.0;
    const MAT_TO_MINI_SCALE = BOARD_UNIT_MM / 140.0;
    const tname = (chassisTemplate || (parentG && parentG.dataset.template) || "Square").toLowerCase();
    const originX = (tname === "wide") ? 297.0 : 210.0;
    const originY = (tname === "triangle") ? 225.0 : ((tname === "wide") ? 130.0 : 150.0);
    const scaleX = MAT_TO_MINI_SCALE;
    const scaleY = MAT_TO_MINI_SCALE;

    const rot = Number(weaponComp.rotation) || 0;
    const cardW = (rot === 90 || rot === 270) ? 64.0 : 44.0;
    const cardH = (rot === 90 || rot === 270) ? 44.0 : 64.0;
    const rawX = Number(weaponComp.x);
    const rawY = Number(weaponComp.y);
    const cardCx = (Number.isFinite(rawX) ? rawX : 100.0) + cardW / 2.0;
    const cardCy = (Number.isFinite(rawY) ? rawY : 100.0) + cardH / 2.0;
    const lx = (cardCx - originX) * scaleX;
    const ly = (cardCy - originY) * scaleY;

    const wg = document.createElementNS("http://www.w3.org/2000/svg", "g");
    wg.setAttribute("class", "miniature-weapon");
    wg.setAttribute("data-cid", weaponComp.id || "");
    if (rot !== 0) {
      wg.setAttribute("transform", `rotate(${rot}, ${lx}, ${ly})`);
    }

    const spinCount = weaponComp.spin_counters || 0;

    if (wTemplate.includes("Circle") || (!weaponComp.template && (wName.includes("Spinner") || wName.includes("Blade") || wName.includes("Disc")))) {
      // Circle (radius 1 unit = 40mm) / Large Circle (radius 2 units = 80mm) centered on card center
      const isLargeCircle = wTemplate.toLowerCase().includes("large") || wName.includes("Bloodsport");
      const radius = isLargeCircle ? (2.0 * BOARD_UNIT_MM) : (1.0 * BOARD_UNIT_MM);
      const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      circle.setAttribute("cx", lx);
      circle.setAttribute("cy", ly);
      circle.setAttribute("r", radius);
      circle.setAttribute("fill", isLargeCircle ? "rgba(239, 68, 68, 0.16)" : "rgba(239, 68, 68, 0.18)");
      circle.setAttribute("stroke", "#ef4444");
      circle.setAttribute("stroke-width", "2.2");
      circle.setAttribute("stroke-dasharray", "6,3");
      wg.appendChild(circle);

      if (isLargeCircle) {
        const innerRing = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        innerRing.setAttribute("cx", lx);
        innerRing.setAttribute("cy", ly);
        innerRing.setAttribute("r", `${BOARD_UNIT_MM}`);
        innerRing.setAttribute("fill", "none");
        innerRing.setAttribute("stroke", "rgba(239, 68, 68, 0.45)");
        innerRing.setAttribute("stroke-width", "1.2");
        innerRing.setAttribute("stroke-dasharray", "3,3");
        wg.appendChild(innerRing);
      }

      // Red active perimeter tooth / tip
      const tooth1 = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      tooth1.setAttribute("cx", lx);
      tooth1.setAttribute("cy", `${ly - radius}`);
      tooth1.setAttribute("r", "3.5");
      tooth1.setAttribute("fill", "#ef4444");
      wg.appendChild(tooth1);

      // Spin Counter visual badge if spun up
      if (spinCount > 0) {
        const sBadge = document.createElementNS("http://www.w3.org/2000/svg", "g");
        sBadge.setAttribute("transform", `translate(${lx}, ${ly}) rotate(${-rot})`);

        const sCircle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        sCircle.setAttribute("r", "7.5");
        sCircle.setAttribute("fill", "#0284c7");
        sCircle.setAttribute("stroke", "#ffffff");
        sCircle.setAttribute("stroke-width", "1");
        sBadge.appendChild(sCircle);

        const sText = document.createElementNS("http://www.w3.org/2000/svg", "text");
        sText.setAttribute("x", "0");
        sText.setAttribute("y", "3");
        sText.setAttribute("fill", "#ffffff");
        sText.setAttribute("font-size", "7.5");
        sText.setAttribute("font-weight", "bold");
        sText.setAttribute("text-anchor", "middle");
        sText.textContent = `${spinCount}`;
        sBadge.appendChild(sText);

        wg.appendChild(sBadge);
      }

    } else if (wTemplate.includes("Prongs") || (!weaponComp.template && (wName.includes("Scythe") || wName.includes("Claw")))) {
      // Prongs: two Lines (length 1.0u = 40mm, width 0.2u = 8mm) spaced 1.0u (40mm) apart, centered on (lx, ly)
      const halfL = (1.0 * BOARD_UNIT_MM) / 2.0; // 20mm
      const halfW = (0.2 * BOARD_UNIT_MM) / 2.0; // 4mm
      const halfSpan = (1.0 * BOARD_UNIT_MM) / 2.0; // 20mm
      for (const sx of [lx - halfSpan, lx + halfSpan]) {
        const prong = document.createElementNS("http://www.w3.org/2000/svg", "rect");
        prong.setAttribute("x", `${sx - halfW}`);
        prong.setAttribute("y", `${ly - halfL}`);
        prong.setAttribute("width", `${halfW * 2}`);
        prong.setAttribute("height", `${halfL * 2}`);
        prong.setAttribute("rx", "2");
        prong.setAttribute("fill", "rgba(239, 68, 68, 0.45)");
        prong.setAttribute("stroke", "#ef4444");
        prong.setAttribute("stroke-width", "1.6");
        wg.appendChild(prong);
      }

    } else if (wTemplate.includes("Line") || (!weaponComp.template && wName.includes("Vertical"))) {
      // Line: length 1.0u (40mm), nominal width 0.2u (8mm), centered at (lx, ly)
      const halfL = (1.0 * BOARD_UNIT_MM) / 2.0; // 20mm
      const halfW = (0.2 * BOARD_UNIT_MM) / 2.0; // 4mm
      const lineRect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      lineRect.setAttribute("x", `${lx - halfW}`);
      lineRect.setAttribute("y", `${ly - halfL}`);
      lineRect.setAttribute("width", `${halfW * 2}`);
      lineRect.setAttribute("height", `${halfL * 2}`);
      lineRect.setAttribute("rx", "2");
      lineRect.setAttribute("fill", "rgba(239, 68, 68, 0.45)");
      lineRect.setAttribute("stroke", "#ef4444");
      lineRect.setAttribute("stroke-width", "1.8");
      wg.appendChild(lineRect);

      if (spinCount > 0) {
        const sBadge = document.createElementNS("http://www.w3.org/2000/svg", "g");
        sBadge.setAttribute("transform", `translate(${lx + 9}, ${ly - 8}) rotate(${-rot})`);
        const sCircle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        sCircle.setAttribute("r", "6.5");
        sCircle.setAttribute("fill", "#0284c7");
        sBadge.appendChild(sCircle);
        const sText = document.createElementNS("http://www.w3.org/2000/svg", "text");
        sText.setAttribute("x", "0");
        sText.setAttribute("y", "2.5");
        sText.setAttribute("fill", "#ffffff");
        sText.setAttribute("font-size", "7");
        sText.setAttribute("font-weight", "bold");
        sText.setAttribute("text-anchor", "middle");
        sText.textContent = `${spinCount}`;
        sBadge.appendChild(sText);
        wg.appendChild(sBadge);
      }

    } else {
      // Bar: width 2.0u (80mm), nominal depth 0.2u (8mm), centered at (lx, ly)
      const halfW = (2.0 * BOARD_UNIT_MM) / 2.0; // 40mm
      const halfH = (0.2 * BOARD_UNIT_MM) / 2.0; // 4mm
      const bar = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      bar.setAttribute("x", `${lx - halfW}`);
      bar.setAttribute("y", `${ly - halfH}`);
      bar.setAttribute("width", `${halfW * 2}`);
      bar.setAttribute("height", `${halfH * 2}`);
      bar.setAttribute("rx", "2");
      bar.setAttribute("fill", "rgba(239, 68, 68, 0.4)");
      bar.setAttribute("stroke", "#ef4444");
      bar.setAttribute("stroke-width", "1.8");
      wg.appendChild(bar);

      if (spinCount > 0) {
        const sBadge = document.createElementNS("http://www.w3.org/2000/svg", "g");
        sBadge.setAttribute("transform", `translate(${lx}, ${ly - 14}) rotate(${-rot})`);
        const sCircle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        sCircle.setAttribute("r", "6.5");
        sCircle.setAttribute("fill", "#0284c7");
        sBadge.appendChild(sCircle);
        const sText = document.createElementNS("http://www.w3.org/2000/svg", "text");
        sText.setAttribute("x", "0");
        sText.setAttribute("y", "2.5");
        sText.setAttribute("fill", "#ffffff");
        sText.setAttribute("font-size", "7");
        sText.setAttribute("font-weight", "bold");
        sText.setAttribute("text-anchor", "middle");
        sText.textContent = `${spinCount}`;
        sBadge.appendChild(sText);
        wg.appendChild(sBadge);
      }
    }

    parentG.appendChild(wg);
  }

  _renderCollisionEffect(collision) {
    const [cx, cy] = collision.contact_point;
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    g.setAttribute("transform", `translate(${cx}, ${cy})`);

    const isHit = collision.contact_type === "ACTIVE";
    const burstColor = isHit ? "#f59e0b" : "#3b82f6";

    // Shockwave ring
    const ring = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    ring.setAttribute("r", "20");
    ring.setAttribute("fill", "none");
    ring.setAttribute("stroke", burstColor);
    ring.setAttribute("stroke-width", "3");
    ring.setAttribute("opacity", "0.85");
    g.appendChild(ring);

    // Impact burst icon
    const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
    text.setAttribute("x", "0");
    text.setAttribute("y", "7");
    text.setAttribute("font-size", "22");
    text.setAttribute("text-anchor", "middle");
    text.textContent = isHit ? "💥" : "🛡️";
    g.appendChild(text);

    this.layerEffects.appendChild(g);
  }
}
