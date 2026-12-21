/**
 * Central state store for Robot Builder
 */

export const CARD_WIDTH_MM = 44.0;
export const CARD_HEIGHT_MM = 64.0;
export const A3_WIDTH_MM = 420.0;
export const A3_HEIGHT_MM = 297.0;
export const HALF_A2_WIDTH_MM = 594.0;
export const HALF_A2_HEIGHT_MM = 210.0;

// Arena board-unit and isotropic miniature mapping constants (mirrors playtest/engine/field.py)
export const BOARD_UNIT_MM = 40.0;
export const MAT_BOARD_UNIT_MM = 140.0;
export const MAT_CENTER_X = 210.0;
export const MAT_CENTER_Y = 150.0;
export const MAT_TO_MINI_SCALE = BOARD_UNIT_MM / MAT_BOARD_UNIT_MM;
export const WIDE_MAT_TO_MINI_SCALE_X = MAT_TO_MINI_SCALE;
export const WIDE_MAT_TO_MINI_SCALE_Y = MAT_TO_MINI_SCALE;

export const MAT_SHEET_SPECS = {
  square: { sheetW: A3_WIDTH_MM, sheetH: A3_HEIGHT_MM, originX: 210.0, originY: 150.0 },
  triangle: { sheetW: A3_WIDTH_MM, sheetH: A3_HEIGHT_MM, originX: 210.0, originY: 225.0 },
  wide: { sheetW: HALF_A2_WIDTH_MM, sheetH: HALF_A2_HEIGHT_MM, originX: 297.0, originY: 130.0 },
};

export function getMatSheetSpec(chassisTemplate = "Square") {
  const t = String(chassisTemplate || "Square").toLowerCase();
  return MAT_SHEET_SPECS[t] || MAT_SHEET_SPECS.square;
}

export function getMatToMiniScales(chassisTemplate = "Square") {
  const spec = getMatSheetSpec(chassisTemplate);
  return { originX: spec.originX, originY: spec.originY, scaleX: MAT_TO_MINI_SCALE, scaleY: MAT_TO_MINI_SCALE };
}

export function getMatBoardGrid(chassisTemplate = "Square", sheetW = null, sheetH = null) {
  const t = String(chassisTemplate || "Square").toLowerCase();
  const spec = getMatSheetSpec(chassisTemplate);
  const w = sheetW !== null && sheetW !== undefined ? sheetW : spec.sheetW;
  const h = sheetH !== null && sheetH !== undefined ? sheetH : spec.sheetH;
  const { originX, originY, scaleX, scaleY } = getMatToMiniScales(chassisTemplate);
  const unitX = BOARD_UNIT_MM / scaleX;
  const unitY = BOARD_UNIT_MM / scaleY;
  // Tile-center alignment (phase = 0.5) on all three chassis mats
  const phaseX = 0.5;
  const phaseY = 0.5;

  const axisLines = (origin, unit, phase, limit) => {
    const majors = [];
    const minors = [];
    const kMin = Math.floor(-origin / unit - 2);
    const kMax = Math.ceil((limit - origin) / unit + 2);
    for (let k = kMin; k <= kMax; k++) {
      const mPos = origin + (k + phase) * unit;
      if (mPos > 0.5 && mPos < limit - 0.5) majors.push(Number(mPos.toFixed(3)));
      const sPos = origin + (k + phase + 0.5) * unit;
      if (sPos > 0.5 && sPos < limit - 0.5) minors.push(Number(sPos.toFixed(3)));
    }
    return { majors: majors.sort((a, b) => a - b), minors: minors.sort((a, b) => a - b) };
  };

  const { majors: majorX, minors: minorX } = axisLines(originX, unitX, phaseX, w);
  const { majors: majorY, minors: minorY } = axisLines(originY, unitY, phaseY, h);

  let tileSpecs;
  if (t === "triangle") {
    tileSpecs = [
      [-0.5, -1.5, 1.0, 1.0],
      [-1.5, -0.5, 1.0, 1.0],
      [-0.5, -0.5, 1.0, 1.0],
      [0.5, -0.5, 1.0, 1.0],
    ];
  } else if (t === "wide") {
    tileSpecs = [
      [-2.0, -0.5, 0.5, 1.0],
      [-1.5, -0.5, 1.0, 1.0],
      [-0.5, -0.5, 1.0, 1.0],
      [0.5, -0.5, 1.0, 1.0],
      [1.5, -0.5, 0.5, 1.0],
    ];
  } else {
    const spans = [[-1.0, 0.5], [-0.5, 1.0], [0.5, 0.5]];
    tileSpecs = [];
    for (const [v0, dv] of spans) {
      for (const [u0, du] of spans) {
        tileSpecs.push([u0, v0, du, dv]);
      }
    }
  }

  const occupiedTiles = [];
  for (const [u0, v0, du, dv] of tileSpecs) {
    const rx0 = originX + u0 * unitX;
    const ry0 = originY + v0 * unitY;
    const cx0 = Math.max(0.0, Math.min(w, rx0));
    const cy0 = Math.max(0.0, Math.min(h, ry0));
    const cx1 = Math.max(0.0, Math.min(w, rx0 + du * unitX));
    const cy1 = Math.max(0.0, Math.min(h, ry0 + dv * unitY));
    if (cx1 > cx0 + 0.1 && cy1 > cy0 + 0.1) {
      occupiedTiles.push({ x: cx0, y: cy0, w: cx1 - cx0, h: cy1 - cy0 });
    }
  }

  return { sheetW: w, sheetH: h, originX, originY, unitX, unitY, majorX, majorY, minorX, minorY, occupiedTiles };
}

export function normalizeWeaponTemplateName(templateName = "Line") {
  const t = String(templateName || "Line").trim();
  if (t.includes("Large Circle")) return "Large Circle";
  if (t.includes("Circle")) return "Circle";
  if (t.includes("Bar")) return "Bar";
  if (t.includes("Prongs")) return "Prongs";
  return "Line";
}

export function rotateLocalPoint(pt, center, angleDeg) {
  const norm = ((angleDeg % 360) + 360) % 360;
  if (norm === 0) return pt;
  const rad = (norm * Math.PI) / 180.0;
  const cosT = Math.cos(rad);
  const sinT = Math.sin(rad);
  const dx = pt[0] - center[0];
  const dy = pt[1] - center[1];
  return [center[0] + dx * cosT - dy * sinT, center[1] + dx * sinT + dy * cosT];
}

export function getWeaponTemplateGeometryMini(templateName, offset) {
  const [ox, oy] = offset;
  const canon = normalizeWeaponTemplateName(templateName);
  if (canon === "Large Circle") {
    return { type: "circle", template: canon, center: [ox, oy], radius: 2.0 * BOARD_UNIT_MM, polygons: [] };
  }
  if (canon === "Circle") {
    return { type: "circle", template: canon, center: [ox, oy], radius: 1.0 * BOARD_UNIT_MM, polygons: [] };
  }
  if (canon === "Bar") {
    const hw = (2.0 * BOARD_UNIT_MM) / 2.0; // 40mm
    const hh = (0.2 * BOARD_UNIT_MM) / 2.0; // 4mm
    const poly = [
      [ox - hw, oy - hh],
      [ox + hw, oy - hh],
      [ox + hw, oy + hh],
      [ox - hw, oy + hh],
    ];
    return { type: "polygon", template: canon, center: [ox, oy], radius: 0, polygons: [poly] };
  }
  if (canon === "Prongs") {
    const hw = (0.2 * BOARD_UNIT_MM) / 2.0; // 4mm
    const hl = (1.0 * BOARD_UNIT_MM) / 2.0; // 20mm
    const hs = (1.0 * BOARD_UNIT_MM) / 2.0; // 20mm
    const left = [
      [ox - hs - hw, oy - hl],
      [ox - hs + hw, oy - hl],
      [ox - hs + hw, oy + hl],
      [ox - hs - hw, oy + hl],
    ];
    const right = [
      [ox + hs - hw, oy - hl],
      [ox + hs + hw, oy - hl],
      [ox + hs + hw, oy + hl],
      [ox + hs - hw, oy + hl],
    ];
    return { type: "multi_polygon", template: canon, center: [ox, oy], radius: 0, polygons: [left, right] };
  }
  // Line: length 1.0u (40mm), width 0.2u (8mm)
  const hw = (0.2 * BOARD_UNIT_MM) / 2.0;
  const hl = (1.0 * BOARD_UNIT_MM) / 2.0;
  const poly = [
    [ox - hw, oy - hl],
    [ox + hw, oy - hl],
    [ox + hw, oy + hl],
    [ox - hw, oy + hl],
  ];
  return { type: "polygon", template: canon, center: [ox, oy], radius: 0, polygons: [poly] };
}

function pointInPolygon(px, py, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const xi = poly[i][0], yi = poly[i][1];
    const xj = poly[j][0], yj = poly[j][1];
    const intersect = ((yi > py) !== (yj > py)) && (px < ((xj - xi) * (py - yi)) / (yj - yi) + xi);
    if (intersect) inside = !inside;
  }
  return inside;
}

function pointSegDist(px, py, x1, y1, x2, y2) {
  const vx = x2 - x1, vy = y2 - y1;
  const lenSq = vx * vx + vy * vy;
  if (lenSq < 1e-12) return Math.hypot(px - x1, py - y1);
  const t = Math.max(0, Math.min(1, ((px - x1) * vx + (py - y1) * vy) / lenSq));
  return Math.hypot(px - (x1 + t * vx), py - (y1 + t * vy));
}

function pointInOrOnPoly(px, py, poly, eps = 1e-4) {
  if (pointInPolygon(px, py, poly)) return true;
  for (let i = 0; i < poly.length; i++) {
    const [x1, y1] = poly[i];
    const [x2, y2] = poly[(i + 1) % poly.length];
    if (pointSegDist(px, py, x1, y1, x2, y2) <= eps) return true;
  }
  return false;
}

function convexPolysOverlap(poly1, poly2, eps = 1e-4) {
  for (const poly of [poly1, poly2]) {
    for (let i = 0; i < poly.length; i++) {
      const p1 = poly[i];
      const p2 = poly[(i + 1) % poly.length];
      const edgeX = p2[0] - p1[0];
      const edgeY = p2[1] - p1[1];
      const mag = Math.hypot(-edgeY, edgeX);
      if (mag < 1e-9) continue;
      const ax = -edgeY / mag;
      const ay = edgeX / mag;
      let min1 = Infinity, max1 = -Infinity;
      for (const p of poly1) {
        const v = p[0] * ax + p[1] * ay;
        if (v < min1) min1 = v;
        if (v > max1) max1 = v;
      }
      let min2 = Infinity, max2 = -Infinity;
      for (const p of poly2) {
        const v = p[0] * ax + p[1] * ay;
        if (v < min2) min2 = v;
        if (v > max2) max2 = v;
      }
      if (max1 <= min2 + eps || max2 <= min1 + eps) return false;
    }
  }
  return true;
}

function circlePolyOverlap(cx, cy, r, poly, eps = 1e-4) {
  if (pointInPolygon(cx, cy, poly)) return true;
  for (let i = 0; i < poly.length; i++) {
    const [x1, y1] = poly[i];
    const [x2, y2] = poly[(i + 1) % poly.length];
    if (pointSegDist(cx, cy, x1, y1, x2, y2) < r - eps) return true;
  }
  return false;
}

function weaponTemplatesOverlap(g1, r1, g2, r2, eps = 1e-4) {
  const isC1 = g1.type === "circle";
  const isC2 = g2.type === "circle";
  if (isC1 && isC2) {
    return Math.hypot(g1.center[0] - g2.center[0], g1.center[1] - g2.center[1]) < g1.radius + g2.radius - eps;
  }
  const p1s = g1.polygons.map(poly => poly.map(p => rotateLocalPoint(p, g1.center, r1)));
  const p2s = g2.polygons.map(poly => poly.map(p => rotateLocalPoint(p, g2.center, r2)));
  if (isC1) {
    return p2s.some(p2 => circlePolyOverlap(g1.center[0], g1.center[1], g1.radius, p2, eps));
  }
  if (isC2) {
    return p1s.some(p1 => circlePolyOverlap(g2.center[0], g2.center[1], g2.radius, p1, eps));
  }
  for (const p1 of p1s) {
    for (const p2 of p2s) {
      if (convexPolysOverlap(p1, p2, eps)) return true;
    }
  }
  return false;
}

function pointInWeaponTemplate(pt, geom, rot, eps = 1e-4) {
  if (geom.type === "circle") {
    return Math.hypot(pt[0] - geom.center[0], pt[1] - geom.center[1]) <= geom.radius + eps;
  }
  for (const poly of geom.polygons) {
    const rotPoly = poly.map(p => rotateLocalPoint(p, geom.center, rot));
    if (pointInOrOnPoly(pt[0], pt[1], rotPoly, eps)) return true;
  }
  return false;
}

class RobotState {
  constructor() {
    this.robotName = "Combat_Bot";
    this.chassis = null;
    this.placedCards = [];  // Array of { id, cardData, x, y, rotation }
    this.spareCards = [];   // Array of { id, cardData }
    this.selectedCardId = null;

    this.snapEnabled = true;
    this.snapStepMm = 10.0;

    this.cardCatalog = [];
    this.chassisList = [];

    this._idCounter = 1;
    this._listeners = new Set();
  }

  subscribe(listener) {
    this._listeners.add(listener);
    return () => this._listeners.delete(listener);
  }

  notify() {
    for (const fn of this._listeners) {
      try {
        fn(this);
      } catch (err) {
        console.error("State listener error:", err);
      }
    }
  }

  generateId() {
    return `c_${Date.now()}_${this._idCounter++}`;
  }

  setChassis(chassis) {
    this.chassis = chassis;
    this.notify();
  }

  setRobotName(name) {
    this.robotName = (name || "Combat_Bot").trim();
    this.notify();
  }

  setSnapEnabled(val) {
    this.snapEnabled = Boolean(val);
    this.notify();
  }

  snapCoord(val) {
    if (!this.snapEnabled) return val;
    return Math.round(val / this.snapStepMm) * this.snapStepMm;
  }

  addCardToChassis(cardData, x = 180.0, y = 110.0, rotation = 0) {
    // If adding a chassis card from catalogue, set it as the active chassis instead
    if (cardData.type === "chassis") {
      this.setChassis(cardData);
      return null;
    }

    const card = {
      id: this.generateId(),
      cardData,
      x: this.snapCoord(x),
      y: this.snapCoord(y),
      rotation: rotation % 360,
    };
    this.placedCards.push(card);
    this.selectedCardId = card.id;
    this.notify();
    return card;
  }

  addCardToSpares(cardData) {
    if (cardData.type === "chassis") return null;
    const spare = {
      id: this.generateId(),
      cardData,
    };
    this.spareCards.push(spare);
    this.notify();
    return spare;
  }

  moveCardToSpares(cardId) {
    const idx = this.placedCards.findIndex(c => c.id === cardId);
    if (idx === -1) return;
    const [removed] = this.placedCards.splice(idx, 1);
    this.spareCards.push({
      id: removed.id,
      cardData: removed.cardData,
    });
    if (this.selectedCardId === cardId) {
      this.selectedCardId = null;
    }
    this.notify();
  }

  moveSpareToChassis(spareId, x = 160.0, y = 100.0) {
    const idx = this.spareCards.findIndex(s => s.id === spareId);
    if (idx === -1) return;
    const [spare] = this.spareCards.splice(idx, 1);
    const card = {
      id: spare.id,
      cardData: spare.cardData,
      x: this.snapCoord(x),
      y: this.snapCoord(y),
      rotation: 0,
    };
    this.placedCards.push(card);
    this.selectedCardId = card.id;
    this.notify();
  }

  setPlacedCardPosition(cardId, x, y, snap = null) {
    const card = this.placedCards.find(c => c.id === cardId);
    if (!card) return;
    const doSnap = snap !== null ? snap : this.snapEnabled;
    card.x = doSnap ? this.snapCoord(x) : x;
    card.y = doSnap ? this.snapCoord(y) : y;
    this.notify();
  }

  rotatePlacedCard(cardId, deltaAngle = 90) {
    const card = this.placedCards.find(c => c.id === cardId);
    if (!card) return;
    card.rotation = (card.rotation + deltaAngle + 360) % 360;
    this.notify();
  }

  duplicatePlacedCard(cardId) {
    const card = this.placedCards.find(c => c.id === cardId);
    if (!card) return;
    const clone = {
      id: this.generateId(),
      cardData: card.cardData,
      x: this.snapCoord(card.x + 10),
      y: this.snapCoord(card.y + 10),
      rotation: card.rotation,
    };
    this.placedCards.push(clone);
    this.selectedCardId = clone.id;
    this.notify();
  }

  removePlacedCard(cardId) {
    const idx = this.placedCards.findIndex(c => c.id === cardId);
    if (idx === -1) return;
    this.placedCards.splice(idx, 1);
    if (this.selectedCardId === cardId) {
      this.selectedCardId = null;
    }
    this.notify();
  }

  removeSpareCard(spareId) {
    const idx = this.spareCards.findIndex(s => s.id === spareId);
    if (idx === -1) return;
    this.spareCards.splice(idx, 1);
    this.notify();
  }

  selectCard(cardId) {
    this.selectedCardId = cardId;
    this.notify();
  }

  getCardBox(card) {
    const rot = card.rotation % 360;
    const isRot = rot === 90 || rot === 270;
    const w = isRot ? CARD_HEIGHT_MM : CARD_WIDTH_MM;
    const h = isRot ? CARD_WIDTH_MM : CARD_HEIGHT_MM;
    return {
      xMin: card.x,
      yMin: card.y,
      xMax: card.x + w,
      yMax: card.y + h,
      width: w,
      height: h,
    };
  }

  getConnections() {
    // Calculates adjacency between cards (touching within 3mm)
    const tolerance = 3.0;
    const boxes = new Map();
    for (const card of this.placedCards) {
      boxes.set(card.id, this.getCardBox(card));
    }

    const conns = new Map();
    for (const card of this.placedCards) {
      conns.set(card.id, []);
    }

    const ids = Array.from(boxes.keys());
    for (let i = 0; i < ids.length; i++) {
      const idA = ids[i];
      const boxA = boxes.get(idA);
      for (let j = i + 1; j < ids.length; j++) {
        const idB = ids[j];
        const boxB = boxes.get(idB);

        const touching = !(
          boxA.xMax < boxB.xMin - tolerance ||
          boxA.xMin > boxB.xMax + tolerance ||
          boxA.yMax < boxB.yMin - tolerance ||
          boxA.yMin > boxB.yMax + tolerance
        );

        if (touching) {
          conns.get(idA).push(idB);
          conns.get(idB).push(idA);
        }
      }
    }
    return conns;
  }

  getCardMiniCenter(card) {
    const box = this.getCardBox(card);
    const cx = box.xMin + box.width / 2.0;
    const cy = box.yMin + box.height / 2.0;
    const chassisTpl = (this.chassis && this.chassis.template) || "Square";
    const { originX, originY, scaleX, scaleY } = getMatToMiniScales(chassisTpl);
    return [(cx - originX) * scaleX, (cy - originY) * scaleY];
  }

  getWeaponTemplateClearanceViolations() {
    const entries = this.placedCards.map(card => {
      const cd = card.cardData || {};
      const type = String(cd.type || "").toLowerCase();
      const offset = this.getCardMiniCenter(card);
      return {
        card,
        id: card.id,
        name: cd.name || "Card",
        type,
        keywords: String(cd.keywords || ""),
        outputs: String(cd.outputs || ""),
        template: type === "weapon" ? normalizeWeaponTemplateName(cd.template || "Line") : "",
        offset,
        rotation: ((Number(card.rotation) || 0) % 360 + 360) % 360,
      };
    });

    const weapons = entries
      .filter(e => e.type === "weapon")
      .map(w => ({ w, geom: getWeaponTemplateGeometryMini(w.template, w.offset) }));

    const violations = [];

    // 1. Weapon template overlap
    for (let i = 0; i < weapons.length; i++) {
      const { w: w1, geom: g1 } = weapons[i];
      for (let j = i + 1; j < weapons.length; j++) {
        const { w: w2, geom: g2 } = weapons[j];
        if (weaponTemplatesOverlap(g1, w1.rotation, g2, w2.rotation)) {
          violations.push({
            kind: "weapon_overlap",
            weaponId: w1.id,
            weaponName: w1.name,
            weaponTemplate: w1.template,
            otherId: w2.id,
            otherName: w2.name,
            message: `Weapon overlap: ${w1.name} (${w1.template}) overlaps ${w2.name} (${w2.template})`,
          });
        }
      }
    }

    // 2. Invertible drive or other self-right card centers inside a weapon template
    for (const { w, geom } of weapons) {
      for (const other of entries) {
        if (other.id === w.id) continue;
        const kwLow = other.keywords.toLowerCase();
        const outUp = other.outputs.toUpperCase();
        const isInvDrive = kwLow.includes("invertible") && (outUp.includes("D") || outUp.includes("M"));
        const isSelfRight = kwLow.includes("self-right");
        if (!isInvDrive && !isSelfRight) continue;

        if (pointInWeaponTemplate(other.offset, geom, w.rotation)) {
          const reasons = [];
          if (isInvDrive) reasons.push("invertible drive");
          if (isSelfRight) reasons.push("self-right");
          const distUnits = Math.hypot(
            other.offset[0] - w.offset[0],
            other.offset[1] - w.offset[1]
          ) / BOARD_UNIT_MM;
          violations.push({
            kind: "clearance",
            reasons,
            weaponId: w.id,
            weaponName: w.name,
            weaponTemplate: w.template,
            otherId: other.id,
            otherName: other.name,
            distanceUnits: Number(distUnits.toFixed(2)),
            message: `${w.name} (${w.template}) covers ${other.name} (${reasons.join(" / ")}) center (${distUnits.toFixed(2)}u)`,
          });
        }
      }
    }

    return violations;
  }

  getComputedStats() {
    const chassisWt = this.chassis ? Number(this.chassis.weight || 0) : 0;
    const chassisCost = this.chassis ? Number(this.chassis.cost || 0) : 0;
    const flipStr = this.chassis ? Number(this.chassis.flip_strength || 0) : 0;

    let cardsWt = 0;
    let cardsCost = 0;
    for (const card of this.placedCards) {
      cardsWt += Number(card.cardData.weight || 0);
      cardsCost += Number(card.cardData.cost || 0);
    }

    let sparesCost = 0;
    for (const spare of this.spareCards) {
      sparesCost += Number(spare.cardData.cost || 0);
    }

    return {
      activeWeight: chassisWt + cardsWt,
      activeCost: chassisCost + cardsCost,
      chassisWeight: chassisWt,
      chassisCost: chassisCost,
      cardsWeight: cardsWt,
      cardsCost: cardsCost,
      flipStrength: flipStr,
      sparesCount: this.spareCards.length,
      sparesCost: sparesCost,
      totalPoolCost: chassisCost + cardsCost + sparesCost,
    };
  }

  loadRobot(parsedData) {
    if (parsedData.chassis) {
      const cName = parsedData.chassis.name;
      const matched = (this.chassisList || []).find(
        c => c.name.toLowerCase() === cName.toLowerCase() ||
             (cName.length > 3 && c.name.toLowerCase().includes(cName.toLowerCase()))
      );
      this.chassis = matched || parsedData.chassis;
    } else {
      // Fallback: check if any placed card was actually the chassis
      const placed = parsedData.placed_cards || [];
      const chassisCardIdx = placed.findIndex(c => {
        const name = (c.card || (c.cardData && c.cardData.name) || "").toLowerCase();
        return (this.chassisList || []).some(ch => ch.name.toLowerCase() === name);
      });
      if (chassisCardIdx !== -1) {
        const chCard = placed[chassisCardIdx];
        const name = (chCard.card || (chCard.cardData && chCard.cardData.name) || "").toLowerCase();
        const matched = (this.chassisList || []).find(ch => ch.name.toLowerCase() === name);
        if (matched) this.chassis = matched;
        placed.splice(chassisCardIdx, 1);
      }
    }
    this.placedCards = (parsedData.placed_cards || []).map(c => {
      const parsedX = Number(c.x);
      const parsedY = Number(c.y);
      const parsedRot = Number(c.rotation);
      return {
        id: c.id || this.generateId(),
        cardData: c.card_data || c.cardData || { name: c.card, weight: 0, cost: 0 },
        x: Number.isFinite(parsedX) ? parsedX : 100.0,
        y: Number.isFinite(parsedY) ? parsedY : 100.0,
        rotation: Number.isFinite(parsedRot) ? parsedRot : 0,
      };
    });
    this.spareCards = (parsedData.spare_cards || []).map(s => ({
      id: s.id || this.generateId(),
      cardData: s.card_data || s.cardData || { name: s.card, weight: 0, cost: 0 },
    }));
    this.selectedCardId = null;
    this.notify();
  }
}

export const state = new RobotState();
