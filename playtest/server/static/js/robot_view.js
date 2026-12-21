/**
 * Robot State & Component Health Visualizer (for Player & Automaton tabs)
 * Features visual SVG Chassis Layout & Supply Tree with zoom/pan and inspection.
 */

const CHASSIS_TEMPLATES = {
  Square: [
    [81.2, 21.2],
    [338.8, 21.2],
    [338.8, 278.8],
    [81.2, 278.8],
  ],
  Triangle: [
    [210.0, 22.0],
    [406.0, 169.0],
    [406.0, 283.8],
    [14.0, 283.8],
    [14.0, 169.0],
  ],
  Wide: [
    [28.2, 71.2],
    [565.8, 71.2],
    [565.8, 188.8],
    [28.2, 188.8],
  ],
};

function getMatSheetSpec(templateName) {
  const t = String(templateName || "Square").toLowerCase();
  if (t === "wide") {
    return { sheetW: 594.0, sheetH: 210.0, originX: 297.0, originY: 130.0 };
  }
  if (t === "triangle") {
    return { sheetW: 420.0, sheetH: 297.0, originX: 210.0, originY: 225.0 };
  }
  return { sheetW: 420.0, sheetH: 297.0, originX: 210.0, originY: 150.0 };
}

export class RobotViewRenderer {
  // Cache of zoom/pan state per container (player vs automaton)
  static viewStates = new Map();

  static renderRobotState(container, robot, isAutomaton = false, lastRoll = null, lastAction = null, opponentRobot = null, onSupplyToggle = null, chosenSupplyComponents = null) {
    if (!container || !robot) return;

    const comps = Object.values(robot.components || {});
    const containerId = container.id || (isAutomaton ? "auto-view" : "player-view");

    if (!this.viewStates.has(containerId)) {
      this.viewStates.set(containerId, {
        zoom: 1.0,
        pan: { x: 0, y: 0 },
        selectedCardId: comps.length > 0 ? comps[0].id : null,
      });
    }
    const state = this.viewStates.get(containerId);

    // If previously selected card no longer exists, select first
    if (!comps.some(c => c.id === state.selectedCardId) && comps.length > 0) {
      state.selectedCardId = comps[0].id;
    }

    const roleColor = isAutomaton ? "#f43f5e" : "#00e5ff";
    const statusBadges = [];
    if (robot.is_inverted) {
      statusBadges.push(`<span class="badge badge-warning">🔄 INVERTED</span>`);
    } else {
      statusBadges.push(`<span class="badge badge-success">⬆️ UPRIGHT</span>`);
    }
    if (robot.is_raised) {
      statusBadges.push(`<span class="badge badge-purple">🔱 RAISED</span>`);
    }
    if (robot.grabbed_by) {
      statusBadges.push(`<span class="badge badge-danger" style="background:#e11d48;color:#fff;">🗜️ GRABBED</span>`);
    }
    if (robot.is_knocked_out || robot.is_eliminated) {
      statusBadges.push(`<span class="badge badge-danger">☠️ KNOCKED OUT</span>`);
    }

    // Weapon Damage Bar summary
    const spinCounters = Object.entries(robot.weapon_spin_counters || {})
      .map(([cid, stage]) => {
        const comp = robot.components[cid];
        const name = comp ? comp.name : "Weapon";
        const stages = comp && Array.isArray(comp.damage_stages) && comp.damage_stages.length > 0 ? comp.damage_stages : null;
        if (stages) {
          const effStage = Math.max(1, Math.min(stage || 1, stages.length));
          const dmgVal = stages[effStage - 1];
          return `<span class="badge badge-cyan">💥 ${name}: Stage ${effStage}/${stages.length} (${dmgVal})</span>`;
        }
        return `<span class="badge badge-cyan">💥 ${name}: Stage ${stage}</span>`;
      })
      .join(" ");

    let actionTableHtml = "";
    if (isAutomaton) {
      actionTableHtml = this._renderAutomataTable(robot, lastRoll, lastAction, opponentRobot);
    }

    const driveStatus = (robot.left_drive_max > 0 || robot.right_drive_max > 0) ? "Operational" : "Disabled";

    const hasDamageReplay = robot.last_damage_steps && robot.last_damage_steps.length > 0;
    const replayBtnHtml = hasDamageReplay
      ? `<button class="btn btn-secondary btn-sm btn-replay-train" id="btn-replay-${containerId}" title="Replay damage & feedback train step-by-step">🔁 Replay Damage Train</button>`
      : "";

    const shortfallAlertHtml = (!isAutomaton && robot.has_supply_shortfall)
      ? `
        <div class="supply-shortfall-alert">
          <div class="shortfall-alert-icon">⚠️</div>
          <div class="shortfall-alert-content">
            <div class="shortfall-alert-title">SUPPLY SHORTFALL DETECTED</div>
            <div class="shortfall-alert-desc">Available power is insufficient to supply all connected components. Select which components receive power below or in the Arena Turn Planning dock.</div>
          </div>
        </div>
      `
      : "";

    container.innerHTML = `
      <div class="robot-state-card robot-view-card" data-container-id="${containerId}">
        ${shortfallAlertHtml}
        <!-- Header -->
        <div class="state-header-row">
          <div>
            <h2 class="robot-title" style="color: ${roleColor}">${robot.name}</h2>
            <div class="chassis-subtitle">
              Chassis: <strong>${robot.chassis_name}</strong> (${robot.chassis_template})
              • Flip Strength: <strong>${robot.flip_strength}</strong>
              • ⚖️ <strong>${robot.total_weight || 0} Wt</strong>
              • 💰 <strong>$${robot.total_cost || 0}</strong>
            </div>
          </div>
          <div class="status-badge-group">
            ${statusBadges.join(" ")}
            ${spinCounters}
            ${replayBtnHtml}
          </div>
        </div>

        <!-- High-level Metric Badges (Motive Drive with Distinct Logo - No fake 7/7 durability) -->
        <div class="state-metrics-grid">
          <!-- Motive Drive System Card -->
          <div class="state-metric-box motive-drive-card">
            <div class="motive-drive-header">
              <svg class="motive-drive-logo-icon" viewBox="0 0 36 36" width="32" height="32">
                <circle cx="18" cy="18" r="16" fill="#1e293b" stroke="#38bdf8" stroke-width="2.2"/>
                <circle cx="18" cy="18" r="10" fill="#0f172a" stroke="#00e5ff" stroke-width="1.6"/>
                <circle cx="18" cy="18" r="4" fill="#38bdf8"/>
                <line x1="18" y1="2" x2="18" y2="7" stroke="#38bdf8" stroke-width="2.2" stroke-linecap="round"/>
                <line x1="18" y1="29" x2="18" y2="34" stroke="#38bdf8" stroke-width="2.2" stroke-linecap="round"/>
                <line x1="2" y1="18" x2="7" y2="18" stroke="#38bdf8" stroke-width="2.2" stroke-linecap="round"/>
                <line x1="29" y1="18" x2="34" y2="18" stroke="#38bdf8" stroke-width="2.2" stroke-linecap="round"/>
                <line x1="6.7" y1="6.7" x2="10.2" y2="10.2" stroke="#38bdf8" stroke-width="2.2" stroke-linecap="round"/>
                <line x1="25.8" y1="25.8" x2="29.3" y2="29.3" stroke="#38bdf8" stroke-width="2.2" stroke-linecap="round"/>
                <line x1="6.7" y1="29.3" x2="10.2" y2="25.8" stroke="#38bdf8" stroke-width="2.2" stroke-linecap="round"/>
                <line x1="25.8" y1="10.2" x2="29.3" y2="6.7" stroke="#38bdf8" stroke-width="2.2" stroke-linecap="round"/>
              </svg>
              <div class="motive-drive-meta">
                <span class="motive-drive-title">MOTIVE DRIVE</span>
                <span class="motive-drive-sub">${driveStatus}</span>
              </div>
            </div>
            <div class="motive-channels-row">
              <div class="motive-channel ${robot.left_drive_max === 0 ? 'disabled' : 'active'}">
                <span class="chan-label">LEFT</span>
                <span class="chan-val">${robot.left_drive_max} M</span>
              </div>
              <div class="motive-channel ${robot.right_drive_max === 0 ? 'disabled' : 'active'}">
                <span class="chan-label">RIGHT</span>
                <span class="chan-val">${robot.right_drive_max} M</span>
              </div>
            </div>
          </div>

          <!-- Flip Strength -->
          <div class="state-metric-box flip-metric-box">
            <span class="metric-label">Flip Strength</span>
            <span class="metric-val text-amber">⚔️ ${robot.flip_strength}</span>
            <span class="metric-sub">Overcomes opponent flip strength</span>
          </div>

          <!-- Component Status Count -->
          <div class="state-metric-box counts-metric-box">
            <span class="metric-label">Component Integrity</span>
            <div class="integrity-counts-row">
              <span class="badge badge-success">${comps.filter(c => c.is_active && !c.is_damaged && !c.is_destroyed).length} OK</span>
              <span class="badge badge-warning">${comps.filter(c => c.is_damaged && !c.is_destroyed).length} Damaged</span>
              <span class="badge badge-danger">${comps.filter(c => c.is_destroyed).length} Destroyed</span>
              <span class="badge badge-gray">${comps.filter(c => !c.is_active && !c.is_destroyed).length} Inactive</span>
            </div>
          </div>
        </div>

        <!-- Robot Layout & Supply Tree View Section -->
        <div class="robot-layout-section">
          <div class="layout-controls-bar">
            <div class="layout-title-block">
              <h3 class="section-title">🗺️ Chassis Card Layout & Power Supply Tree</h3>
              <span class="layout-hint">Visualizing physical card positions on mat & supply connections</span>
            </div>
            <div class="layout-legend">
              <span class="legend-chip ok"><span class="legend-dot"></span> OK</span>
              <span class="legend-chip damaged"><span class="legend-dot"></span> Damaged</span>
              <span class="legend-chip destroyed"><span class="legend-dot"></span> Destroyed</span>
              <span class="legend-chip inactive"><span class="legend-dot"></span> Inactive</span>
            </div>
            <div class="layout-zoom-tools">
              <button class="btn-zoom-layout" data-zoom="in" title="Zoom In">＋</button>
              <button class="btn-zoom-layout" data-zoom="out" title="Zoom Out">－</button>
              <button class="btn-zoom-layout" data-zoom="fit" title="Reset View">⛶</button>
            </div>
          </div>

          <!-- Damage & Feedback Train Live HUD Slot -->
          <div class="damage-train-hud-slot" id="damage-train-hud-slot-${containerId}"></div>

          <!-- SVG Layout Stage -->
          <div class="robot-layout-viewport" id="viewport-${containerId}">
            ${(() => {
              const matSpec = getMatSheetSpec(robot.chassis_template);
              return `
            <svg class="robot-layout-svg" id="svg-${containerId}" viewBox="0 0 ${matSpec.sheetW} ${matSpec.sheetH}" preserveAspectRatio="xMidYMid meet">
              <defs>
                <pattern id="layout-grid-10-${containerId}" width="10" height="10" patternUnits="userSpaceOnUse">
                  <path d="M 10 0 L 0 0 0 10" fill="none" stroke="#1e293b" stroke-width="0.3"/>
                </pattern>
                <marker id="arrow-supply-active-${containerId}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                  <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#38bdf8"/>
                </marker>
                <marker id="arrow-supply-inactive-${containerId}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                  <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#64748b"/>
                </marker>
              </defs>

              <!-- Mat Background -->
              <rect x="0" y="0" width="${matSpec.sheetW}" height="${matSpec.sheetH}" fill="#070c14" />
              <rect x="0" y="0" width="${matSpec.sheetW}" height="${matSpec.sheetH}" fill="url(#layout-grid-10-${containerId})" />

              <!-- Arena Board-Unit Grid Layer -->
              <g class="layer-board-grid">
                ${this._renderBoardGrid(robot.chassis_template)}
              </g>

              <!-- Chassis Outline Polygon -->
              ${this._renderChassisOutline(robot.chassis_template)}

              <!-- Center Centerlines -->
              <line x1="${matSpec.originX}" y1="0" x2="${matSpec.originX}" y2="${matSpec.sheetH}" stroke="#334155" stroke-width="0.5" stroke-dasharray="4,4" opacity="0.3"/>
              <line x1="0" y1="${matSpec.originY}" x2="${matSpec.sheetW}" y2="${matSpec.originY}" stroke="#334155" stroke-width="0.5" stroke-dasharray="4,4" opacity="0.3"/>

              <!-- Supply Graph Arrows Layer -->
              <g class="layer-supply-lines">
                ${this._renderSupplyArrows(robot, containerId)}
              </g>

              <!-- Placed Cards Layer -->
              <g class="layer-placed-cards">
                ${comps.map(c => this._renderCardNode(c, robot, state.selectedCardId === c.id)).join("")}
              </g>

              <!-- Damage & Feedback Train Overlay Layer -->
              <g class="layer-damage-train" id="train-layer-${containerId}"></g>
            </svg>`;
            })()}
          </div>

          <!-- Card Inspector Panel for Selected Component -->
          <div class="inspected-card-panel" id="inspector-${containerId}">
            ${this._renderInspector(robot.components[state.selectedCardId] || comps[0], robot)}
          </div>
        </div>

        ${actionTableHtml}

        <!-- All Components Health List -->
        <h3 class="section-heading">📦 Components Breakdown (${comps.length})</h3>
        <div class="components-health-grid">
          ${comps.map(c => this._renderComponentCard(
            c,
            state.selectedCardId === c.id,
            !isAutomaton && robot.has_supply_shortfall,
            chosenSupplyComponents ? chosenSupplyComponents.has(String(c.id)) : (c.is_active || c.reset_supplied)
          )).join("")}
        </div>
      </div>
    `;

    // Attach interactivity
    this._attachInteractivity(container, robot, containerId, onSupplyToggle);
  }

  static _renderBoardGrid(templateName) {
    const t = String(templateName || "Square").toLowerCase();
    const spec = getMatSheetSpec(templateName);
    const { sheetW, sheetH, originX, originY } = spec;
    const unitX = 140.0;
    const unitY = 140.0;
    const phaseX = 0.5;
    const phaseY = 0.5;

    const axisLines = (origin, unit, phase, limit) => {
      const majors = [];
      const minors = [];
      const kMin = Math.floor(-origin / unit - 2);
      const kMax = Math.ceil((limit - origin) / unit + 2);
      for (let k = kMin; k <= kMax; k++) {
        const mPos = origin + (k + phase) * unit;
        if (mPos > 0.5 && mPos < limit - 0.5) majors.push(mPos);
        const sPos = origin + (k + phase + 0.5) * unit;
        if (sPos > 0.5 && sPos < limit - 0.5) minors.push(sPos);
      }
      return { majors, minors };
    };

    const { majors: majorX, minors: minorX } = axisLines(originX, unitX, phaseX, sheetW);
    const { majors: majorY, minors: minorY } = axisLines(originY, unitY, phaseY, sheetH);

    let tileSpecs;
    if (t === "triangle") {
      tileSpecs = [[-0.5, -1.5, 1.0, 1.0], [-1.5, -0.5, 1.0, 1.0], [-0.5, -0.5, 1.0, 1.0], [0.5, -0.5, 1.0, 1.0]];
    } else if (t === "wide") {
      tileSpecs = [[-2.0, -0.5, 0.5, 1.0], [-1.5, -0.5, 1.0, 1.0], [-0.5, -0.5, 1.0, 1.0], [0.5, -0.5, 1.0, 1.0], [1.5, -0.5, 0.5, 1.0]];
    } else {
      const spans = [[-1.0, 0.5], [-0.5, 1.0], [0.5, 0.5]];
      tileSpecs = [];
      for (const [v0, dv] of spans) {
        for (const [u0, du] of spans) {
          tileSpecs.push([u0, v0, du, dv]);
        }
      }
    }

    const parts = [];
    for (const [u0, v0, du, dv] of tileSpecs) {
      const rx0 = originX + u0 * unitX;
      const ry0 = originY + v0 * unitY;
      const cx0 = Math.max(0.0, Math.min(sheetW, rx0));
      const cy0 = Math.max(0.0, Math.min(sheetH, ry0));
      const cx1 = Math.max(0.0, Math.min(sheetW, rx0 + du * unitX));
      const cy1 = Math.max(0.0, Math.min(sheetH, ry0 + dv * unitY));
      if (cx1 > cx0 + 0.1 && cy1 > cy0 + 0.1) {
        parts.push(
          `<rect x="${cx0.toFixed(2)}" y="${cy0.toFixed(2)}" width="${(cx1 - cx0).toFixed(2)}" height="${(cy1 - cy0).toFixed(2)}" fill="rgba(0, 229, 255, 0.055)" stroke="rgba(148, 163, 184, 0.45)" stroke-width="0.9" />`
        );
      }
    }
    for (const mx of minorX) {
      parts.push(`<line x1="${mx.toFixed(2)}" y1="0" x2="${mx.toFixed(2)}" y2="${sheetH}" stroke="rgba(148, 163, 184, 0.2)" stroke-width="0.45" stroke-dasharray="2.5,2.5" />`);
    }
    for (const my of minorY) {
      parts.push(`<line x1="0" y1="${my.toFixed(2)}" x2="${sheetW}" y2="${my.toFixed(2)}" stroke="rgba(148, 163, 184, 0.2)" stroke-width="0.45" stroke-dasharray="2.5,2.5" />`);
    }
    for (const mx of majorX) {
      parts.push(`<line x1="${mx.toFixed(2)}" y1="0" x2="${mx.toFixed(2)}" y2="${sheetH}" stroke="rgba(148, 163, 184, 0.55)" stroke-width="0.95" />`);
    }
    for (const my of majorY) {
      parts.push(`<line x1="0" y1="${my.toFixed(2)}" x2="${sheetW}" y2="${my.toFixed(2)}" stroke="rgba(148, 163, 184, 0.55)" stroke-width="0.95" />`);
    }
    for (const mx of majorX) {
      for (const my of majorY) {
        parts.push(`<circle cx="${mx.toFixed(2)}" cy="${my.toFixed(2)}" r="1.2" fill="rgba(148, 163, 184, 0.8)" />`);
      }
    }
    return parts.join("\n");
  }

  static _renderChassisOutline(templateName) {
    const pts = CHASSIS_TEMPLATES[templateName] || CHASSIS_TEMPLATES.Triangle;
    const spec = getMatSheetSpec(templateName);
    const ptsStr = pts.map(p => `${p[0]},${p[1]}`).join(" ");
    const labelY = String(templateName || "").toLowerCase() === "wide" ? 30 : 40;
    return `
      <polygon points="${ptsStr}" fill="rgba(30, 41, 59, 0.25)" stroke="#475569" stroke-width="1.8" stroke-dasharray="6,4" />
      <text x="${spec.originX}" y="${labelY}" fill="rgba(148, 163, 184, 0.4)" font-size="10" font-family="sans-serif" font-weight="bold" text-anchor="middle">
        CHASSIS TEMPLATE (${(templateName || "TRIANGLE").toUpperCase()})
      </text>
    `;
  }

  static _renderSupplyArrows(robot, containerId) {
    const lines = [];
    const comps = robot.components || {};

    for (const [consumerId, supplierIds] of Object.entries(robot.supply_graph || {})) {
      const consumer = comps[consumerId];
      if (!consumer) continue;

      const cW = (consumer.rotation === 90 || consumer.rotation === 270) ? 64.0 : 44.0;
      const cH = (consumer.rotation === 90 || consumer.rotation === 270) ? 44.0 : 64.0;
      const rawCx = Number(consumer.x);
      const rawCy = Number(consumer.y);
      const cx = (Number.isFinite(rawCx) ? rawCx : 100.0) + cW / 2;
      const cy = (Number.isFinite(rawCy) ? rawCy : 100.0) + cH / 2;

      for (const supplierId of supplierIds) {
        const supplier = comps[supplierId];
        if (!supplier) continue;

        const sW = (supplier.rotation === 90 || supplier.rotation === 270) ? 64.0 : 44.0;
        const sH = (supplier.rotation === 90 || supplier.rotation === 270) ? 44.0 : 64.0;
        const rawSx = Number(supplier.x);
        const rawSy = Number(supplier.y);
        const sx = (Number.isFinite(rawSx) ? rawSx : 100.0) + sW / 2;
        const sy = (Number.isFinite(rawSy) ? rawSy : 100.0) + sH / 2;

        const isActive = supplier.is_active && !supplier.is_destroyed;
        const strokeColor = isActive ? "#38bdf8" : "#64748b";
        const marker = isActive ? `url(#arrow-supply-active-${containerId})` : `url(#arrow-supply-inactive-${containerId})`;

        lines.push(`
          <line x1="${sx}" y1="${sy}" x2="${cx}" y2="${cy}"
                stroke="${strokeColor}" stroke-width="1.8" stroke-dasharray="${isActive ? '4,3' : '2,2'}"
                opacity="${isActive ? '0.85' : '0.45'}"
                marker-end="${marker}" />
        `);
      }
    }
    return lines.join("");
  }

  static _renderCardNode(comp, robot, isSelected) {
    const isDestroyed = comp.is_destroyed;
    const isDamaged = comp.is_damaged && !isDestroyed;
    const isInactive = !comp.is_active && !isDestroyed;

    let statusColor = "#10b981"; // OK
    let fillColor = "rgba(16, 185, 129, 0.16)";
    let statusText = "OK";

    if (isDestroyed) {
      statusColor = "#ef4444";
      fillColor = "rgba(239, 68, 68, 0.22)";
      statusText = "DESTROYED";
    } else if (isDamaged) {
      statusColor = "#f59e0b";
      fillColor = "rgba(245, 158, 11, 0.20)";
      statusText = "DAMAGED";
    } else if (comp.is_resetting) {
      statusColor = "#d97706";
      fillColor = "rgba(217, 119, 6, 0.22)";
      statusText = "RESET";
    } else if (isInactive) {
      statusColor = "#64748b";
      fillColor = "rgba(100, 116, 139, 0.14)";
      statusText = "INACTIVE";
    }

    const rot = comp.rotation || 0;
    const w = (rot === 90 || rot === 270) ? 64.0 : 44.0;
    const h = (rot === 90 || rot === 270) ? 44.0 : 64.0;
    const rawX = Number(comp.x);
    const rawY = Number(comp.y);
    const x = Number.isFinite(rawX) ? rawX : 100.0;
    const y = Number.isFinite(rawY) ? rawY : 100.0;

    const isDrive = comp.outputs && (comp.outputs.includes("D") || comp.outputs.includes("M"));
    const isWeapon = comp.card_type === "weapon" || (comp.outputs && comp.outputs.includes("W"));
    const isPower = !comp.requirements && comp.outputs && (comp.outputs.includes("E") || comp.outputs.includes("S"));

    const icon = isDrive ? "🛞" : isWeapon ? "⚔️" : isPower ? "🔋" : comp.card_type === "chassis" ? "🛡️" : "⚙️";

    const selectionHighlight = isSelected
      ? `<rect x="-2" y="-2" width="${w + 4}" height="${h + 4}" rx="5" fill="none" stroke="#00e5ff" stroke-width="2.5" filter="drop-shadow(0 0 5px #00e5ff)"/>`
      : "";

    // Strike-through line if destroyed
    const strikeLine = isDestroyed
      ? `<line x1="2" y1="2" x2="${w - 2}" y2="${h - 2}" stroke="#ef4444" stroke-width="2.2" opacity="0.8"/>
         <line x1="${w - 2}" y1="2" x2="2" y2="${h - 2}" stroke="#ef4444" stroke-width="2.2" opacity="0.8"/>`
      : "";

    // Damage bar stage badge in card
    let spinBadgeSvg = "";
    const stages = Array.isArray(comp.damage_stages) && comp.damage_stages.length > 0 ? comp.damage_stages : null;
    if (isWeapon && (stages || comp.spin_counters > 0)) {
      const stageIdx = stages ? Math.max(1, Math.min(comp.spin_counters || 1, stages.length)) : (comp.spin_counters || 0);
      const badgeLabel = stages
        ? `💥 Stg ${stageIdx}/${stages.length} (${stages[stageIdx - 1]})`
        : `💥 Stg ${stageIdx}`;
      spinBadgeSvg = `
        <rect x="2" y="${h - 13}" width="${w - 4}" height="10" rx="2" fill="#b91c1c" />
        <text x="${w / 2}" y="${h - 5.5}" fill="#ffffff" font-size="6.0" font-weight="bold" text-anchor="middle">
          ${badgeLabel}
        </text>
      `;
    }

    const shortName = comp.name.length > 13 ? comp.name.substring(0, 12) + "…" : comp.name;

    return `
      <g class="layout-card-node ${isSelected ? 'selected' : ''}" data-cid="${comp.id}" transform="translate(${x}, ${y})" style="cursor: pointer;">
        ${selectionHighlight}
        <!-- Card Rect -->
        <rect class="card-body-rect" width="${w}" height="${h}" rx="3.5"
              fill="${fillColor}"
              stroke="${statusColor}"
              stroke-width="${isSelected ? '2.5' : '1.8'}"
              stroke-dasharray="${isInactive ? '3,2' : 'none'}" />
        ${strikeLine}

        <!-- Card Top Icon & Status Pill -->
        <text x="5" y="11" font-size="9">${icon}</text>
        <rect class="status-pill-rect" x="${w - 26}" y="3" width="23" height="8" rx="2" fill="${statusColor}" opacity="0.9"/>
        <text class="status-pill-text" x="${w - 14.5}" y="9" fill="#000000" font-size="5" font-weight="900" text-anchor="middle">
          ${statusText === "DESTROYED" ? "DEAD" : statusText === "INACTIVE" ? "NO PWR" : statusText === "RESET" ? "RESET" : statusText}
        </text>

        <!-- Card Name -->
        <text x="4" y="24" fill="#f8fafc" font-size="6.5" font-weight="bold" font-family="sans-serif">
          ${shortName}
        </text>

        <!-- Specs Text -->
        <text x="4" y="34" fill="#94a3b8" font-size="5.5" font-family="monospace">
          ${comp.requirements ? `In: ${comp.requirements}` : "Root Power"}
        </text>
        <text x="4" y="42" fill="#38bdf8" font-size="5.5" font-family="monospace">
          ${stages ? `Dmg: ${stages.join("/")}` : (comp.outputs ? `Out: ${comp.outputs}` : "")}
        </text>

        ${spinBadgeSvg}
      </g>
    `;
  }

  static _renderInspector(comp, robot) {
    if (!comp) {
      return `<div class="inspector-empty">Tap any card in the layout above to view its details.</div>`;
    }

    const isDestroyed = comp.is_destroyed;
    const isDamaged = comp.is_damaged && !isDestroyed;
    const isInactive = !comp.is_active && !isDestroyed;

    let statusBadge = `<span class="badge badge-success">🟢 OK (Operational)</span>`;
    if (isDestroyed) {
      statusBadge = `<span class="badge badge-danger">🔴 DESTROYED</span>`;
    } else if (isDamaged) {
      statusBadge = `<span class="badge badge-warning">🟡 DAMAGED</span>`;
    } else if (comp.is_resetting) {
      statusBadge = `<span class="badge badge-warning" style="background:#d97706;color:#fff;">⏳ RESETTING (${comp.reset_supplied ? 'Supplied' : 'Needs Supply'})</span>`;
    } else if (isInactive) {
      statusBadge = `<span class="badge badge-gray">⚪ INACTIVE (No Power)</span>`;
    }

    const isDrive = comp.outputs && (comp.outputs.includes("D") || comp.outputs.includes("M"));
    const stages = Array.isArray(comp.damage_stages) && comp.damage_stages.length > 0 ? comp.damage_stages : null;
    const isWeapon = comp.card_type === "weapon" || Boolean(stages) || (comp.outputs && comp.outputs.includes("W"));

    let spinTag = "";
    if (isWeapon) {
      if (stages) {
        const curStage = Math.max(1, Math.min(comp.spin_counters || 1, stages.length));
        spinTag = `<span class="badge badge-cyan">💥 Stage ${curStage}/${stages.length} (${stages[curStage - 1]} dmg)</span>`;
      } else {
        spinTag = `<span class="badge badge-cyan">💥 Stage: ${comp.spin_counters || 1}</span>`;
      }
    }

    const driveTag = isDrive ? `<span class="badge badge-blue">🛞 Motive Drive Component</span>` : "";

    const isOverhead = comp.is_overhead || (comp.keywords && comp.keywords.toLowerCase().includes("overhead"));
    const isTrigger = comp.is_trigger || (comp.keywords && comp.keywords.toLowerCase().includes("trigger"));
    const isSide = comp.is_side || (comp.keywords && comp.keywords.toLowerCase().split(";").map(s => s.trim()).includes("side"));
    const overheadTag = isOverhead ? `<span class="badge badge-purple" style="background:#8b5cf6;color:#fff;">🎯 OVERHEAD</span>` : "";
    const triggerTag = isTrigger ? `<span class="badge badge-amber" style="background:#f59e0b;color:#000;font-weight:bold;">⚡ TRIGGER</span>` : "";
    const sideTag = isSide ? `<span class="badge badge-green" style="background:#1a974a;color:#fff;font-weight:bold;">🛡️ SIDE</span>` : "";

    // Upstream Suppliers
    const suppliers = (robot.supply_graph[comp.id] || [])
      .map(sid => {
        const s = robot.components[sid];
        return s ? `${s.name} (${s.is_active ? 'Active' : 'Offline'})` : sid;
      })
      .join(", ") || "None (Self-Powered / Root)";

    // Downstream Consumers
    const consumers = Object.entries(robot.supply_graph || {})
      .filter(([_, sids]) => sids.includes(comp.id))
      .map(([cid, _]) => {
        const c = robot.components[cid];
        return c ? `${c.name}` : cid;
      })
      .join(", ") || "None (Terminal Component)";

    return `
      <div class="inspector-content">
        <div class="inspector-header">
          <div class="inspector-title-group">
            <span class="inspector-type">${comp.card_type.toUpperCase()}</span>
            <h4 class="inspector-name">${comp.name}</h4>
          </div>
          <div class="inspector-badges">
            ${statusBadge}
            ${driveTag}
            ${spinTag}
            ${overheadTag}
            ${triggerTag}
            ${sideTag}
          </div>
        </div>

        <div class="inspector-stats-strip">
          <div class="stat-cell">
            <span class="cell-label">Durability</span>
            <span class="cell-val">${comp.max_durability}</span>
          </div>
          <div class="stat-cell">
            <span class="cell-label">Absorption</span>
            <span class="cell-val">${comp.absorption}</span>
          </div>
          <div class="stat-cell">
            <span class="cell-label">Requirements</span>
            <span class="cell-val text-cyan">${comp.requirements || "None"}</span>
          </div>
          <div class="stat-cell">
            <span class="cell-label">${stages ? "Damage Bar" : "Outputs"}</span>
            <span class="cell-val text-green">${stages ? stages.join(" | ") : (comp.outputs || "None")}</span>
          </div>
        </div>

        <div class="inspector-supply-flow">
          <div><strong>Supplied By:</strong> <span>${suppliers}</span></div>
          <div><strong>Supplies To:</strong> <span>${consumers}</span></div>
        </div>

        ${comp.keywords ? `<div class="inspector-keywords"><strong>Keywords:</strong> ${comp.keywords}</div>` : ""}
        ${comp.text ? `<div class="inspector-text">${comp.text}</div>` : ""}
      </div>
    `;
  }

  static _renderComponentCard(comp, isSelected, hasShortfall = false, isChosen = false) {
    const isDestroyed = comp.is_destroyed;
    const isDamaged = comp.is_damaged && !isDestroyed;
    const isInactive = !comp.is_active && !isDestroyed;

    let cardCls = "comp-health-card";
    if (isDestroyed) cardCls += " destroyed";
    else if (isDamaged) cardCls += " damaged";
    else if (isInactive) cardCls += " inactive";
    if (isSelected) cardCls += " active-selected";

    let statusTag = `<span class="badge badge-success">OK</span>`;
    if (isDestroyed) {
      statusTag = `<span class="badge badge-danger">DESTROYED</span>`;
    } else if (isDamaged) {
      statusTag = `<span class="badge badge-warning">DAMAGED</span>`;
    } else if (comp.is_resetting) {
      statusTag = `<span class="badge badge-warning" style="background:#d97706;color:#fff;">⏳ RESETTING</span>`;
    } else if (isInactive) {
      statusTag = `<span class="badge badge-gray">NO POWER</span>`;
    }

    const stages = Array.isArray(comp.damage_stages) && comp.damage_stages.length > 0 ? comp.damage_stages : null;
    let spinTag = "";
    if (comp.card_type === "weapon" && (stages || comp.spin_counters !== undefined)) {
      if (stages) {
        const curStage = Math.max(1, Math.min(comp.spin_counters || 1, stages.length));
        spinTag = `<span class="badge badge-cyan" style="background:#b91c1c;color:#fff;font-weight:bold;">💥 Stage ${curStage}/${stages.length} (${stages[curStage - 1]})</span>`;
      } else {
        spinTag = `<span class="badge badge-cyan" style="background:#b91c1c;color:#fff;font-weight:bold;">💥 Stage ${comp.spin_counters || 1}</span>`;
      }
    }

    const isDrive = comp.outputs && (comp.outputs.includes("D") || comp.outputs.includes("M"));
    const typeIcon = isDrive ? "🛞" : comp.card_type === "weapon" ? "⚔️" : comp.card_type === "chassis" ? "🛡️" : "📦";

    let toggleBtnHtml = "";
    if (hasShortfall && !isDestroyed && comp.requirements && comp.requirements.trim()) {
      toggleBtnHtml = `
        <button class="btn-supply-toggle ${isChosen ? 'chosen' : ''}" data-cid="${comp.id}" type="button">
          ${isChosen ? '⚡ Chosen for Supply' : '⚪ Unsupplied (Click to Choose)'}
        </button>
      `;
    }

    return `
      <div class="${cardCls}" data-cid="${comp.id}" style="cursor: pointer;">
        <div class="comp-head">
          <span class="comp-name">${typeIcon} ${comp.name}</span>
          <div style="display:flex;gap:4px;align-items:center;">
            ${spinTag}
            ${statusTag}
          </div>
        </div>
        <div class="comp-stats-row">
          <span>Durability: <strong>${comp.max_durability}</strong></span>
          <span>Absorption: <strong>${comp.absorption}</strong></span>
          <span>State: <strong>${isDestroyed ? 'Destroyed' : isDamaged ? 'Damaged' : comp.is_resetting ? 'Resetting' : isInactive ? 'Inactive' : 'Undamaged'}</strong></span>
        </div>
        <div class="comp-specs">
          ${comp.requirements ? `<span class="spec-tag req">Req: ${comp.requirements}</span>` : ""}
          ${stages ? `<span class="spec-tag out">Dmg Bar: ${stages.join(" | ")}</span>` : (comp.outputs ? `<span class="spec-tag out">Out: ${comp.outputs}</span>` : "")}
          ${comp.keywords ? `<span class="spec-tag kw">${comp.keywords}</span>` : ""}
        </div>
        ${comp.text ? `<div class="comp-text">${comp.text}</div>` : ""}
        ${toggleBtnHtml}
      </div>
    `;
  }

  static _attachInteractivity(container, robot, containerId, onSupplyToggle = null) {
    const state = this.viewStates.get(containerId);
    const svg = container.querySelector(`#svg-${containerId}`);
    const inspector = container.querySelector(`#inspector-${containerId}`);

    if (!svg || !state) return;

    // 1. Select card on SVG click or list click
    const selectCard = (cid) => {
      state.selectedCardId = cid;
      // Re-render inspector
      const comp = robot.components[cid];
      if (inspector && comp) {
        inspector.innerHTML = this._renderInspector(comp, robot);
      }
      // Update highlights in SVG
      svg.querySelectorAll(".layout-card-node").forEach(node => {
        node.classList.toggle("selected", node.dataset.cid === cid);
      });
      // Update highlights in grid
      container.querySelectorAll(".comp-health-card").forEach(card => {
        card.classList.toggle("active-selected", card.dataset.cid === cid);
      });
    };

    svg.querySelectorAll(".layout-card-node").forEach(node => {
      node.addEventListener("click", (e) => {
        e.stopPropagation();
        selectCard(node.dataset.cid);
      });
    });

    container.querySelectorAll(".comp-health-card").forEach(card => {
      card.addEventListener("click", () => {
        selectCard(card.dataset.cid);
      });
    });

    // 1b. Supply Shortfall Toggle button click
    container.querySelectorAll(".btn-supply-toggle").forEach(btn => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const cid = btn.dataset.cid;
        if (onSupplyToggle) {
          onSupplyToggle(cid);
        }
      });
    });

    // 2. Zoom & Pan for SVG layout
    const matSpec = getMatSheetSpec(robot.chassis_template);
    const updateViewBox = () => {
      const baseW = matSpec.sheetW;
      const baseH = matSpec.sheetH;
      const w = baseW / state.zoom;
      const h = baseH / state.zoom;
      const x = (baseW / 2) - (w / 2) + state.pan.x;
      const y = (baseH / 2) - (h / 2) + state.pan.y;
      svg.setAttribute("viewBox", `${x} ${y} ${w} ${h}`);
    };

    updateViewBox();

    container.querySelectorAll(".btn-zoom-layout").forEach(btn => {
      btn.addEventListener("click", () => {
        const action = btn.dataset.zoom;
        if (action === "in") {
          state.zoom = Math.min(3.5, state.zoom * 1.25);
        } else if (action === "out") {
          state.zoom = Math.max(0.6, state.zoom / 1.25);
        } else if (action === "fit") {
          state.zoom = 1.0;
          state.pan = { x: 0, y: 0 };
        }
        updateViewBox();
      });
    });

    // Mouse wheel zoom
    svg.addEventListener("wheel", (e) => {
      e.preventDefault();
      const zoomFactor = e.deltaY < 0 ? 1.15 : 0.87;
      state.zoom = Math.max(0.6, Math.min(3.5, state.zoom * zoomFactor));
      updateViewBox();
    }, { passive: false });

    // Drag to pan
    let isDragging = false;
    let startPt = { x: 0, y: 0 };

    svg.addEventListener("pointerdown", (e) => {
      if (e.target.closest(".layout-card-node")) return;
      isDragging = true;
      startPt = { x: e.clientX, y: e.clientY };
      if (svg.setPointerCapture) {
        try { svg.setPointerCapture(e.pointerId); } catch (_) {}
      }
    });

    svg.addEventListener("pointermove", (e) => {
      if (!isDragging) return;
      const dx = (e.clientX - startPt.x) / (state.zoom * 1.2);
      const dy = (e.clientY - startPt.y) / (state.zoom * 1.2);
      startPt = { x: e.clientX, y: e.clientY };
      state.pan.x -= dx;
      state.pan.y -= dy;
      updateViewBox();
    });

    const endDrag = (e) => {
      isDragging = false;
      if (svg.releasePointerCapture) {
        try { svg.releasePointerCapture(e.pointerId); } catch (_) {}
      }
    };
    svg.addEventListener("pointerup", endDrag);
    svg.addEventListener("pointercancel", endDrag);

    // Replay Damage Train button
    const replayBtn = container.querySelector(`#btn-replay-${containerId}`);
    if (replayBtn && robot.last_damage_steps && robot.last_damage_steps.length > 0) {
      replayBtn.addEventListener("click", () => {
        RobotViewRenderer.animateDamageTrain(container, robot.last_damage_steps);
      });
    }
  }

  /**
   * Animated step-by-step Damage & Feedback Train runner
   * @param {HTMLElement} container The robot view container element
   * @param {Array} steps Array of DamageTrainStep objects
   * @param {Function} onComplete Callback invoked when animation finishes or skips
   */
  static animateDamageTrain(container, steps, onComplete) {
    if (!container || !steps || steps.length === 0) {
      if (onComplete) onComplete();
      return;
    }

    const cardEl = container.querySelector(".robot-view-card");
    const containerId = cardEl ? cardEl.dataset.containerId : (container.id || "view");
    const hudSlot = container.querySelector(`#damage-train-hud-slot-${containerId}`);
    const trainLayer = container.querySelector(`#train-layer-${containerId}`);
    const svg = container.querySelector(`#svg-${containerId}`);

    if (!trainLayer || !svg) {
      if (onComplete) onComplete();
      return;
    }

    let currentIndex = 0;
    let isPaused = false;
    let timerId = null;
    let isFinished = false;

    const cleanup = () => {
      isFinished = true;
      if (timerId) {
        clearTimeout(timerId);
        timerId = null;
      }
      svg.querySelectorAll(".pulse-damage-node, .pulse-feedback-node").forEach(node => {
        node.classList.remove("pulse-damage-node", "pulse-feedback-node");
      });
      trainLayer.innerHTML = "";
      if (hudSlot) hudSlot.innerHTML = "";
    };

    const finish = () => {
      cleanup();
      if (onComplete) onComplete();
    };

    const renderHud = (step, idx) => {
      if (!hudSlot) return;

      let phaseClass = "";
      let badgeClass = "phase-damage";
      let phaseTitle = "Inward Damage";

      if (step.phase === "recoil_feedback" || step.phase === "push_stall" || step.phase === "feedback") {
        phaseClass = "feedback-phase";
        badgeClass = "phase-feedback";
        phaseTitle = step.phase === "push_stall" ? "Drive Stall" : "Recoil Feedback";
      } else if (step.phase === "throw_shock" || step.phase === "shock_feedback") {
        phaseClass = "shock-phase";
        badgeClass = "phase-shock";
        phaseTitle = "Throw Shock";
      }

      hudSlot.innerHTML = `
        <div class="damage-train-hud ${phaseClass}">
          <div class="train-hud-title">
            <span class="train-phase-badge ${badgeClass}">${phaseTitle}</span>
            <span class="train-step-counter">Step ${idx + 1} of ${steps.length}</span>
          </div>
          <div class="train-step-msg">${step.message || "Applying damage train step..."}</div>
          <div class="train-hud-controls">
            <button class="btn btn-sm btn-ghost btn-train-pause" title="Pause / Resume">${isPaused ? "▶ Resume" : "⏸ Pause"}</button>
            <button class="btn btn-sm btn-ghost btn-train-next" title="Next Step">Next ❯</button>
            <button class="btn btn-sm btn-ghost btn-train-skip" title="Skip All">Skip ⏭</button>
          </div>
        </div>
      `;

      // Bind HUD controls
      const pauseBtn = hudSlot.querySelector(".btn-train-pause");
      if (pauseBtn) {
        pauseBtn.addEventListener("click", () => {
          isPaused = !isPaused;
          pauseBtn.textContent = isPaused ? "▶ Resume" : "⏸ Pause";
          if (!isPaused) {
            scheduleNext(600);
          } else if (timerId) {
            clearTimeout(timerId);
            timerId = null;
          }
        });
      }

      const nextBtn = hudSlot.querySelector(".btn-train-next");
      if (nextBtn) {
        nextBtn.addEventListener("click", () => {
          if (timerId) clearTimeout(timerId);
          advanceStep();
        });
      }

      const skipBtn = hudSlot.querySelector(".btn-train-skip");
      if (skipBtn) {
        skipBtn.addEventListener("click", () => {
          finish();
        });
      }
    };

    const getCardCenter = (cardNode) => {
      if (!cardNode) return null;
      const rect = cardNode.querySelector("rect.card-body-rect") || cardNode.querySelector("rect");
      const w = rect ? parseFloat(rect.getAttribute("width")) : 44.0;
      const h = rect ? parseFloat(rect.getAttribute("height")) : 64.0;
      const m = cardNode.getAttribute("transform")?.match(/translate\(([\d.-]+),\s*([\d.-]+)\)/);
      const x = m ? parseFloat(m[1]) : 0;
      const y = m ? parseFloat(m[2]) : 0;
      return { cx: x + w / 2, cy: y + h / 2, x, y, w, h };
    };

    const playStep = (idx) => {
      if (isFinished || idx >= steps.length) {
        timerId = setTimeout(() => {
          finish();
        }, 900);
        return;
      }

      const step = steps[idx];
      renderHud(step, idx);

      // Clear previous overlay lines/pulses
      trainLayer.innerHTML = "";
      svg.querySelectorAll(".pulse-damage-node, .pulse-feedback-node").forEach(node => {
        node.classList.remove("pulse-damage-node", "pulse-feedback-node");
      });

      const targetNode = svg.querySelector(`.layout-card-node[data-cid="${step.target_cid}"]`);
      const fromNode = step.from_cid ? svg.querySelector(`.layout-card-node[data-cid="${step.from_cid}"]`) : null;

      const isFeedback = step.phase === "recoil_feedback" || step.phase === "push_stall" || step.phase === "feedback";
      const isShock = step.phase === "throw_shock" || step.phase === "shock_feedback";
      const pulseClass = isFeedback ? "pulse-feedback-node" : "pulse-damage-node";
      const beamColor = isFeedback ? "#38bdf8" : isShock ? "#f59e0b" : "#ef4444";

      // Select target card in inspector panel and health grid
      if (targetNode) {
        targetNode.classList.add(pulseClass);
        const cid = step.target_cid;
        container.querySelectorAll(".comp-health-card").forEach(c => {
          c.classList.toggle("active-selected", c.dataset.cid === cid);
        });
      }

      const targetGeom = getCardCenter(targetNode);
      const fromGeom = getCardCenter(fromNode);

      let overlaySvg = "";

      // Connecting flow beam from previous node if fromNode exists
      if (fromGeom && targetGeom) {
        if (fromNode) fromNode.classList.add(pulseClass);
        overlaySvg += `
          <line x1="${fromGeom.cx}" y1="${fromGeom.cy}" x2="${targetGeom.cx}" y2="${targetGeom.cy}"
                stroke="${beamColor}" stroke-width="3" stroke-linecap="round" class="train-flow-beam" />
          <circle cx="${fromGeom.cx}" cy="${fromGeom.cy}" r="4" fill="${beamColor}" />
        `;
      }

      // Floating Badge at target node
      if (targetGeom) {
        let badgeLabel = "";
        if (step.amount > 0) {
          badgeLabel = isFeedback ? `⚡ ${step.amount} RECOIL` : isShock ? `⚠️ ${step.amount} SHOCK` : `💥 -${step.amount} DMG`;
        } else if (step.absorbed > 0) {
          badgeLabel = `🛡️ Absorbed ${step.absorbed}`;
        } else {
          badgeLabel = `🎯 ${step.new_status}`;
        }

        if (step.new_status === "DESTROYED") {
          badgeLabel += " (DEAD)";
        } else if (step.new_status === "DAMAGED") {
          badgeLabel += " (DAMAGED)";
        }

        const badgeY = Math.max(16, targetGeom.y - 12);
        const badgeX = targetGeom.cx;

        overlaySvg += `
          <g class="floating-train-badge" transform="translate(${badgeX}, ${badgeY})">
            <rect x="-48" y="-11" width="96" height="22" rx="4" fill="rgba(15, 23, 42, 0.95)" stroke="${beamColor}" stroke-width="1.6" filter="drop-shadow(0 2px 6px rgba(0,0,0,0.7))" />
            <text x="0" y="3.5" fill="#ffffff" font-size="7" font-weight="bold" font-family="sans-serif" text-anchor="middle">
              ${badgeLabel}
            </text>
          </g>
        `;

        // Live update card node appearance if status changed
        if (step.new_status === "DAMAGED" || step.new_status === "DESTROYED") {
          const bodyRect = targetNode.querySelector("rect.card-body-rect") || targetNode.querySelector("rect");
          if (bodyRect) {
            bodyRect.setAttribute("stroke", step.new_status === "DESTROYED" ? "#ef4444" : "#f59e0b");
            bodyRect.setAttribute("fill", step.new_status === "DESTROYED" ? "rgba(239, 68, 68, 0.22)" : "rgba(245, 158, 11, 0.20)");
          }
          const pillRect = targetNode.querySelector("rect.status-pill-rect");
          if (pillRect) {
            pillRect.setAttribute("fill", step.new_status === "DESTROYED" ? "#ef4444" : "#f59e0b");
          }
          const pillText = targetNode.querySelector("text.status-pill-text");
          if (pillText) {
            pillText.textContent = step.new_status === "DESTROYED" ? "DEAD" : "DAMAGED";
          }
        }
      }

      trainLayer.innerHTML = overlaySvg;

      if (!isPaused) {
        scheduleNext(1600);
      }
    };

    const advanceStep = () => {
      currentIndex++;
      playStep(currentIndex);
    };

    const scheduleNext = (delayMs) => {
      if (timerId) clearTimeout(timerId);
      timerId = setTimeout(() => {
        if (!isPaused && !isFinished) {
          advanceStep();
        }
      }, delayMs);
    };

    // Begin sequence
    playStep(0);
  }

  static _renderAutomataTable(robot, lastRoll, lastAction, opponentRobot = null) {
    const rawName = (robot.name || "").toLowerCase().replace(/\s+/g, "_");
    const spinCount = Object.values(robot.weapon_spin_counters || {}).reduce((a, b) => a + b, 0);

    // Identify archetype based on allocation in Action_tables.md
    let archetype = "Full Rush";
    if (rawName.includes("beater") || rawName.includes("nightwing")) {
      archetype = "Balanced";
    } else if (rawName.includes("spinner") || rawName.includes("chonk")) {
      archetype = "Spin Up";
    } else if (rawName.includes("hammersaw") || rawName.includes("billet") || rawName.includes("sparrow") || rawName.includes("crusher") || rawName.includes("flank")) {
      archetype = "Flank";
    } else if (rawName.includes("flipper")) {
      archetype = "Full Rush";
    }

    let rows = [];
    let tableNote = "";

    if (archetype === "Flank") {
      let isFacing = true;
      if (opponentRobot && opponentRobot.pose && robot.pose) {
        const dx = robot.pose.x - opponentRobot.pose.x;
        const dy = robot.pose.y - opponentRobot.pose.y;
        const targetHeading = Math.atan2(dx, -dy) * (180 / Math.PI);
        let diff = (targetHeading - opponentRobot.pose.theta) % 360;
        if (diff >= 180) diff -= 360;
        if (diff < -180) diff += 360;
        isFacing = Math.abs(diff) <= 45.0;
      }
      if (!isFacing) {
        tableNote = "Flank (Opponent Not Facing: Opening to Rush!)";
        rows = [
          { roll: "1", action: "Retreat", desc: "Face opponent and move back 1 step" },
          { roll: "2–3", action: "Evade", desc: "Move forwards perpendicular to opponent" },
          { roll: "4–6", action: "Rush", desc: "Drive at opponent at full speed" },
        ];
      } else {
        tableNote = "Flank (Opponent Facing: Evasive Maneuver)";
        rows = [
          { roll: "1", action: "Retreat", desc: "Face opponent and move back 1 step" },
          { roll: "2–4", action: "Evade", desc: "Move forwards perpendicular to opponent" },
          { roll: "5", action: "Face", desc: "Rotate on spot to face opponent" },
          { roll: "6", action: "Rush", desc: "Drive at opponent at full speed" },
        ];
      }
    } else if (archetype === "Spin Up") {
      let hasMultiStage = false;
      let anyStage2Plus = false;
      let maxCurrentStage = 0;
      if (robot.components) {
        for (const [cid, comp] of Object.entries(robot.components)) {
          if (comp.card_type === "weapon" && !comp.is_destroyed && comp.is_active) {
            if (robot.is_inverted && !comp.is_invertible) continue;
            const st = Array.isArray(comp.damage_stages) ? comp.damage_stages.length : 0;
            if (st > 1) {
              hasMultiStage = true;
              const curStage = (robot.weapon_spin_counters && robot.weapon_spin_counters[cid]) || 1;
              maxCurrentStage = Math.max(maxCurrentStage, curStage);
              if (curStage >= 2) anyStage2Plus = true;
            }
          }
        }
      }
      const isCharged = (!hasMultiStage) || anyStage2Plus;
      if (isCharged) {
        tableNote = hasMultiStage
          ? `Spin Up (Charged: Stage >= 2, Currently Stage ${maxCurrentStage})`
          : `Spin Up (Charged: No multi-stage weapon charging)`;
        rows = [
          { roll: "1", action: "Face", desc: "Rotate on spot to face opponent" },
          { roll: "2", action: "Evade", desc: "Move forwards perpendicular to opponent" },
          { roll: "3–6", action: "Rush", desc: "Drive at opponent at full speed" },
        ];
      } else {
        tableNote = `Spin Up (Charging: Stage < 2, Currently Stage ${maxCurrentStage || 1})`;
        rows = [
          { roll: "1–2", action: "Retreat", desc: "Face opponent and move back 1 step" },
          { roll: "3", action: "Face", desc: "Rotate on spot to face opponent" },
          { roll: "4–5", action: "Evade", desc: "Move forwards perpendicular to opponent" },
          { roll: "6", action: "Rush", desc: "Drive at opponent at full speed" },
        ];
      }
    } else if (archetype === "Balanced") {
      let isFull = true;
      let totalMaxStage = 0;
      let totalCurStage = 0;
      let hasMultiStage = false;
      if (robot.components) {
        for (const [cid, comp] of Object.entries(robot.components)) {
          if (comp.card_type === "weapon" && !comp.is_destroyed && comp.is_active) {
            if (robot.is_inverted && !comp.is_invertible) continue;
            const weaponMax = Array.isArray(comp.damage_stages) ? comp.damage_stages.length : 0;
            if (weaponMax > 1) {
              hasMultiStage = true;
              totalMaxStage += weaponMax;
              const curStage = (robot.weapon_spin_counters && robot.weapon_spin_counters[cid]) || 1;
              totalCurStage += curStage;
              if (curStage < weaponMax) {
                isFull = false;
              }
            }
          }
        }
      }
      if (!hasMultiStage) isFull = true;
      const displayMax = totalMaxStage > 0 ? totalMaxStage : 3;
      const displayCur = hasMultiStage ? totalCurStage : spinCount;
      if (isFull) {
        tableNote = `Balanced (Max Power: Stage ${displayCur}/${displayMax})`;
        rows = [
          { roll: "1", action: "Retreat", desc: "Face opponent and move back 1 step" },
          { roll: "2", action: "Face", desc: "Rotate on spot to face opponent" },
          { roll: "3", action: "Evade", desc: "Move forwards perpendicular to opponent" },
          { roll: "4–6", action: "Rush", desc: "Drive at opponent at full speed" },
        ];
      } else {
        tableNote = `Balanced (Charging: Stage ${displayCur}/${displayMax})`;
        rows = [
          { roll: "1", action: "Retreat", desc: "Face opponent and move back 1 step" },
          { roll: "2–3", action: "Evade", desc: "Move forwards perpendicular to opponent" },
          { roll: "4", action: "Face", desc: "Rotate on spot to face opponent" },
          { roll: "5–6", action: "Rush", desc: "Drive at opponent at full speed" },
        ];
      }
    } else {
      tableNote = "Full Rush (Always active)";
      rows = [
        { roll: "1", action: "Retreat", desc: "Face opponent and move back 1 step" },
        { roll: "2", action: "Face", desc: "Rotate on spot to face opponent" },
        { roll: "3", action: "Evade", desc: "Move forwards perpendicular to opponent" },
        { roll: "4–6", action: "Rush", desc: "Drive at opponent at full speed" },
      ];
    }

    return `
      <div class="automata-table-box">
        <div class="table-header-row">
          <h4>🤖 Automaton Action Table (${tableNote})</h4>
          ${lastRoll !== null ? `<span class="last-roll-badge">Last Roll: 🎲 ${lastRoll} (${lastAction})</span>` : ""}
        </div>
        <table class="action-table">
          <thead>
            <tr>
              <th>D6 Roll</th>
              <th>Action</th>
              <th>Behavior</th>
            </tr>
          </thead>
          <tbody>
            ${rows.map(r => {
              const isMatch = lastAction && r.action.toLowerCase() === lastAction.toLowerCase();
              return `
                <tr class="${isMatch ? 'row-active-roll' : ''}">
                  <td><span class="roll-pill">🎲 ${r.roll}</span></td>
                  <td><strong>${r.action}</strong></td>
                  <td>${r.desc}</td>
                </tr>
              `;
            }).join("")}
          </tbody>
        </table>
      </div>
    `;
  }
}
