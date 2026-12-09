import * as T from 'three';

const TAU = Math.PI * 2;
const m4 = new T.Matrix4();
const q = new T.Quaternion();
const eul = new T.Euler();
const posV = new T.Vector3();
const sclV = new T.Vector3();

/** Merge positioned/rotated/scaled geometries into a single clean non-indexed BufferGeometry. */
export function mergeParts(parts) {
  const converted = parts.map(({ geo, pos = [0, 0, 0], rot = [0, 0, 0], scale = [1, 1, 1] }) => {
    const g = geo.index ? geo.toNonIndexed() : geo.clone();
    eul.set(rot[0], rot[1], rot[2]);
    q.setFromEuler(eul);
    posV.set(pos[0], pos[1], pos[2]);
    sclV.set(scale[0], scale[1], scale[2]);
    m4.compose(posV, q, sclV);
    g.applyMatrix4(m4);
    return g;
  });

  let totalVerts = 0;
  for (const g of converted) totalVerts += g.getAttribute('position').count;
  const positions = new Float32Array(totalVerts * 3);
  let offset = 0;
  for (const g of converted) {
    const attr = g.getAttribute('position');
    positions.set(attr.array, offset);
    offset += attr.count * 3;
    g.dispose();
  }
  const out = new T.BufferGeometry();
  out.setAttribute('position', new T.BufferAttribute(positions, 3));
  out.computeVertexNormals();
  return out;
}

/**
 * Wide diamond-oval swimming crab carapace (Portunus trituberculatus) with
 * sharp lateral spines, 9 serrated front marginal teeth, orbital eye notches, and dorsal ridges.
 */
export function createCarapaceGeo() {
  const cols = 36, rows = 14;
  const geo = new T.SphereGeometry(1, cols, rows);
  const pos = geo.getAttribute('position');
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);

    const ang = Math.atan2(z, x);
    const rHoriz = Math.hypot(x, z);

    const lateralSpine = Math.exp(-Math.pow((Math.abs(z) - 0.06) * 4.6, 2)) * 0.30;
    const frontMask = z > 0.06 ? Math.sin(Math.min(1, (z - 0.06) * 2.2) * Math.PI) : 0;
    const teeth = frontMask * (0.045 * Math.max(0, Math.cos(ang * 12.0)));
    const eyeNotch = z > 0.60 ? -0.048 * Math.exp(-Math.pow((Math.abs(x) - 0.20) * 10, 2)) : 0;
    const rearTaper = z < -0.15 ? 1 - 0.28 * Math.pow((-z - 0.15) / 0.85, 1.4) : 1;

    const radialScale = 1 + lateralSpine + teeth + eyeNotch;
    const nx = x * 0.56 * radialScale * rearTaper;
    const nz = z * 0.34 * (1 + teeth * 0.6) - 0.02 * lateralSpine;

    const ridge = Math.exp(-rHoriz * rHoriz * 3.5) * 0.048
      + 0.020 * Math.cos(x * 8.0) * Math.exp(-z * z * 4.0);
    const ny = y > 0 ? y * 0.145 + ridge * Math.sqrt(Math.max(0, y)) : y * 0.035;

    pos.setXYZ(i, nx, ny, nz);
  }
  geo.computeVertexNormals();
  return geo;
}

/**
 * Anatomical opened crab thoracic body with deep radiating septum ridges & recessed central cavity
 * (zero flat blank oval, zero symmetrical cartoon face).
 */
export function createOpenBodyGeo() {
  const geo = new T.SphereGeometry(1, 36, 16);
  const pos = geo.getAttribute('position');
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    const ax = Math.abs(x);
    const scallop = 1 + 0.08 * Math.cos(z * 18) * Math.max(0, ax - 0.30);
    const nx = x * 0.43 * scallop;
    const nz = z * 0.29 * (z < 0 ? 0.90 : 1.0);
    let ny = y > 0 ? y * 0.072 : y * 0.045;
    if (y > 0.10) {
      const r = Math.hypot(x, z);
      // Deep radial septum chambers along left & right flanks + central sternal depression
      const chamberGroove = -0.022 * Math.pow(Math.max(0, Math.sin(z * 16)), 2) * Math.min(1, ax * 2.5);
      const ridgeCrest = 0.014 * Math.abs(Math.cos(z * 16)) * Math.min(1, ax * 2.2);
      const centralCavity = -0.032 * Math.exp(-r * r * 5.5);
      ny += chamberGroove + ridgeCrest + centralCavity;
    }
    pos.setXYZ(i, nx, ny, nz);
  }
  geo.computeVertexNormals();
  return geo;
}

/** Prominent feathery 7-lobe gill strip (蟹腮). */
export function createGillClusterGeo() {
  const lobes = [];
  for (let i = 0; i < 7; i++) {
    const u = i / 6 - 0.5;
    lobes.push({
      geo: new T.SphereGeometry(1, 8, 6),
      pos: [Math.sin(u * 1.4) * 0.035, 0.008 * Math.cos(u * 2.0), u * 0.30],
      rot: [0, u * 0.42, 0],
      scale: [0.068 * (1 - Math.abs(u) * 0.35), 0.030, 0.028],
    });
  }
  return mergeParts(lobes);
}

/**
 * Prominent 1.65x reach swimming crab cheliped (spiny merus + ridged palm + hooked pincer fingers).
 */
export function createClawArmGeo(side = 1) {
  const parts = [];
  const seg = () => new T.SphereGeometry(1, 10, 8);
  // Long merus arm extending clearly forward & outward into carpus elbow
  parts.push({ geo: seg(), pos: [side * 0.14, 0.012, 0.12], rot: [0, side * 0.52, 0], scale: [0.072, 0.046, 0.180] });
  // Spiny carpus elbow
  parts.push({ geo: seg(), pos: [side * 0.22, 0.018, 0.27], rot: [0, side * 0.20, 0], scale: [0.068, 0.050, 0.072] });
  parts.push({ geo: new T.ConeGeometry(0.026, 0.065, 6), pos: [side * 0.28, 0.022, 0.27], rot: [0, 0, -side * 1.4], scale: [1, 1, 1] });
  // Swollen ridged manus (palm) bridging smoothly from elbow to pincers
  parts.push({ geo: seg(), pos: [side * 0.13, 0.022, 0.37], rot: [0, -side * 0.72, 0], scale: [0.084, 0.064, 0.160] });
  // Lower fixed pincer finger
  parts.push({ geo: new T.ConeGeometry(0.038, 0.22, 7), pos: [-side * 0.04, 0.014, 0.42], rot: [0, 0, side * 1.48], scale: [0.9, 1, 0.72] });
  // Upper curved movable dactyl finger
  parts.push({ geo: new T.ConeGeometry(0.032, 0.21, 7), pos: [-side * 0.03, 0.042, 0.45], rot: [0.18, 0, side * 1.24], scale: [0.9, 1, 0.72] });
  return mergeParts(parts);
}

/** Long 1.6x 3-segment jointed walking leg so crab silhouette reads unmistakably. */
export function createWalkingLegGeo(side = 1, angleOffset = 0) {
  const seg = () => new T.CylinderGeometry(0.022, 0.028, 0.23, 7);
  const tip = new T.ConeGeometry(0.022, 0.21, 7);
  return mergeParts([
    { geo: seg(), pos: [side * 0.12, 0.015, 0], rot: [0, side * angleOffset, -side * 1.38], scale: [1, 1, 0.85] },
    { geo: seg(), pos: [side * 0.30, 0.005, -0.05 - angleOffset * 0.06], rot: [0.22, side * angleOffset, -side * 1.72], scale: [0.88, 1.0, 0.78] },
    { geo: tip, pos: [side * 0.45, -0.032, -0.11 - angleOffset * 0.09], rot: [0.30, side * angleOffset, -side * 2.08], scale: [0.85, 1, 0.85] },
  ]);
}

/** Long rear swimming leg welded firmly to thorax ending in an oval paddle. */
export function createSwimPaddleGeo(side = 1) {
  return mergeParts([
    { geo: new T.CylinderGeometry(0.044, 0.048, 0.16, 7), pos: [side * 0.04, 0.014, -0.02], rot: [0.35, -side * 0.55, -side * 1.35] },
    { geo: new T.SphereGeometry(1, 10, 6), pos: [side * 0.10, 0.012, -0.05], rot: [0.1, -side * 0.55, 0], scale: [0.120, 0.024, 0.068] },
  ]);
}

/**
 * Distinct sculpted crab quarter chunk with ribbed cut-meat chambers + prominent 1.6x claw or jointed legs.
 */
export function createCrabQuarterGeos(side = 1, isClaw = true) {
  const shellParts = [
    { geo: new T.SphereGeometry(1, 12, 8), pos: [side * 0.065, 0.074, 0], rot: [0, 0, -side * 0.14], scale: [0.19, 0.072, 0.16] },
    { geo: new T.ConeGeometry(0.054, 0.14, 6), pos: [side * 0.24, 0.068, 0.02], rot: [0, 0, -side * 1.55], scale: [0.85, 1, 0.75] },
  ];
  if (isClaw) {
    shellParts.push({
      geo: createClawArmGeo(side),
      pos: [side * 0.10, 0.048, 0.05],
      rot: [0, side * 0.22, 0],
      scale: [0.88, 0.88, 0.88],
    });
    shellParts.push({
      geo: createWalkingLegGeo(side, 0.25),
      pos: [side * 0.11, 0.045, -0.06],
      rot: [0, -side * 0.2, 0],
      scale: [0.85, 0.85, 0.85],
    });
  } else {
    shellParts.push({
      geo: createWalkingLegGeo(side, 0.08),
      pos: [side * 0.12, 0.048, 0.06],
      rot: [0, -side * 0.15, 0],
      scale: [0.90, 0.90, 0.90],
    });
    shellParts.push({
      geo: createWalkingLegGeo(side, 0.35),
      pos: [side * 0.10, 0.046, -0.02],
      rot: [0, -side * 0.45, 0],
      scale: [0.86, 0.86, 0.86],
    });
    shellParts.push({
      geo: createSwimPaddleGeo(side),
      pos: [side * 0.08, 0.045, -0.08],
      rot: [0, -side * 0.25, 0],
      scale: [0.90, 0.90, 0.90],
    });
  }

  const meatParts = [
    { geo: new T.BoxGeometry(0.12, 0.105, 0.22), pos: [-side * 0.045, 0.062, 0], scale: [1, 1, 1] },
  ];
  for (let k = 0; k < 3; k++) {
    meatParts.push({
      geo: new T.SphereGeometry(1, 8, 6),
      pos: [-side * 0.082, 0.066, (k - 1) * 0.070],
      scale: [0.060, 0.052, 0.036],
    });
  }

  return {
    shellGeo: mergeParts(shellParts),
    meatGeo: mergeParts(meatParts),
  };
}

/**
 * Asymmetric, slender, curved tapering pincer crab claw (~2.6:1 aspect ratio)
 * fractured along a 35-degree oblique break exposing fibrous snow-white crab meat.
 */
export function createCrackedClawHalfGeos(side = -1) {
  const shellParts = [];
  const meatParts = [];

  if (side < 0) {
    // Distal pincer half pointing upper-left: slender palm + long curved upper dactyl + shorter thumb
    shellParts.push(
      { geo: new T.SphereGeometry(1, 12, 8), pos: [-0.13, 0.035, 0], rot: [0, 0, -0.25], scale: [0.16, 0.082, 0.072] },
      { geo: new T.ConeGeometry(0.046, 0.26, 7), pos: [-0.33, 0.12, 0.01], rot: [0, 0, 1.32], scale: [0.88, 1, 0.72] },
      { geo: new T.ConeGeometry(0.036, 0.19, 7), pos: [-0.29, -0.01, -0.01], rot: [0, 0, 1.78], scale: [0.85, 1, 0.70] },
      // Spiny ridge bumps on outer golden crust
      { geo: new T.ConeGeometry(0.024, 0.065, 6), pos: [-0.14, 0.115, 0.03], rot: [0.2, 0, 0.4], scale: [1, 1, 0.8] },
      { geo: new T.ConeGeometry(0.022, 0.055, 6), pos: [-0.06, 0.095, -0.03], rot: [-0.2, 0, 0.2], scale: [1, 1, 0.8] },
    );
    // Jagged layered crab meat flakes protruding organically from the fractured orange shell rim
    const flakeSpecsL = [
      [[0.010, 0.020, 0.00], [0.06, 0.2, -0.45], [0.085, 0.032, 0.048]],
      [[0.025, 0.045, 0.026], [0.35, -0.3, -0.25], [0.072, 0.026, 0.040]],
      [[0.018, -0.010, -0.028], [-0.4, 0.25, -0.60], [0.078, 0.028, 0.042]],
      [[-0.010, 0.040, -0.016], [0.2, 0.5, -0.30], [0.065, 0.024, 0.038]],
      [[0.035, 0.012, 0.010], [-0.2, -0.4, -0.75], [0.058, 0.022, 0.032]],
      [[-0.005, -0.022, 0.022], [0.5, 0.1, -0.40], [0.060, 0.022, 0.036]],
    ];
    for (const [pos, rot, scale] of flakeSpecsL) {
      meatParts.push({ geo: new T.BoxGeometry(1, 1, 1), pos, rot, scale });
    }
  } else {
    // Proximal arm/knuckle half angled lower-right: segmented crab arm + spine
    shellParts.push(
      { geo: new T.CylinderGeometry(0.078, 0.064, 0.28, 8), pos: [0.15, -0.045, 0], rot: [0, 0, 1.24], scale: [1, 1, 0.86] },
      { geo: new T.SphereGeometry(1, 9, 7), pos: [0.28, -0.10, 0], rot: [0, 0, -0.35], scale: [0.075, 0.058, 0.058] },
      { geo: new T.ConeGeometry(0.026, 0.070, 6), pos: [0.14, 0.035, 0.02], rot: [0.2, 0, -0.45], scale: [1, 1, 0.8] },
      { geo: new T.ConeGeometry(0.022, 0.060, 6), pos: [0.22, -0.01, -0.03], rot: [-0.2, 0, -0.55], scale: [1, 1, 0.8] },
    );
    const flakeSpecsR = [
      [[-0.012, 0.012, 0.00], [-0.1, 0.3, -0.50], [0.085, 0.032, 0.048]],
      [[-0.028, 0.036, -0.022], [0.4, -0.2, -0.35], [0.070, 0.026, 0.040]],
      [[-0.020, -0.018, 0.024], [-0.35, 0.4, -0.65], [0.076, 0.028, 0.042]],
      [[0.008, 0.028, 0.018], [0.25, -0.5, -0.45], [0.064, 0.024, 0.038]],
      [[-0.034, 0.004, -0.008], [-0.25, 0.15, -0.80], [0.056, 0.020, 0.030]],
      [[0.006, -0.024, -0.018], [0.45, -0.25, -0.40], [0.058, 0.022, 0.034]],
    ];
    for (const [pos, rot, scale] of flakeSpecsR) {
      meatParts.push({ geo: new T.BoxGeometry(1, 1, 1), pos, rot, scale });
    }
  }

  return {
    shellGeo: mergeParts(shellParts),
    meatGeo: mergeParts(meatParts),
  };
}

/** Fine snapping crab muscle fiber geometry used to bridge claw fracture subtly. */
export function createMeatStrandGeo() {
  const geo = new T.CylinderGeometry(0.006, 0.009, 1.0, 5);
  geo.rotateZ(Math.PI / 2);
  return geo;
}

/**
 * Distinct left/right half of the cleaned crab body (for genuine 1 -> 2 -> 4 two-stage cutting).
 */
export function createCrabHalfGeos(side = 1) {
  const shellParts = [
    { geo: new T.SphereGeometry(1, 14, 9), pos: [side * 0.14, 0.065, 0], scale: [0.22, 0.062, 0.25] },
    {
      geo: createClawArmGeo(side),
      pos: [side * 0.16, 0.052, 0.10],
      rot: [0, side * 0.08, 0],
      scale: [0.95, 0.95, 0.95],
    },
    { geo: createWalkingLegGeo(side, 0.05), pos: [side * 0.28, 0.048, 0.04], scale: [0.92, 0.92, 0.92] },
    { geo: createWalkingLegGeo(side, 0.28), pos: [side * 0.25, 0.048, -0.05], scale: [0.92, 0.92, 0.92] },
    { geo: createWalkingLegGeo(side, 0.52), pos: [side * 0.21, 0.048, -0.14], scale: [0.90, 0.90, 0.90] },
    { geo: createSwimPaddleGeo(side), pos: [side * 0.18, 0.046, -0.19], scale: [0.92, 0.92, 0.92] },
  ];
  // Vertical ribbed cut-meat cross-section along the bisected centerline
  const meatParts = [
    { geo: new T.BoxGeometry(0.08, 0.095, 0.42), pos: [side * 0.035, 0.064, 0], scale: [1, 1, 1] },
  ];
  for (let k = -2; k <= 2; k++) {
    meatParts.push({
      geo: new T.SphereGeometry(1, 8, 6),
      pos: [-side * 0.006, 0.066, k * 0.085],
      scale: [0.036, 0.044, 0.034],
    });
  }
  return {
    shellGeo: mergeParts(shellParts),
    meatGeo: mergeParts(meatParts),
  };
}

/**
 * Macro red-and-white swimming crab claw for the 13.30-14.05s upright sizzling fry shot.
 */
export function createHeroFryClawGeo() {
  const shellParts = [
    { geo: new T.SphereGeometry(1, 12, 8), pos: [0, 0.06, 0], scale: [0.16, 0.11, 0.24] },
    { geo: new T.ConeGeometry(0.055, 0.34, 8), pos: [-0.04, 0.10, 0.30], rot: [1.35, 0, 0.10], scale: [0.9, 1, 0.8] },
    { geo: new T.ConeGeometry(0.048, 0.30, 8), pos: [0.05, 0.04, 0.28], rot: [1.58, 0, -0.12], scale: [0.9, 1, 0.78] },
    { geo: new T.ConeGeometry(0.035, 0.09, 6), pos: [-0.14, 0.12, 0.04], rot: [0, 0, 1.2], scale: [1, 1, 0.8] },
    { geo: new T.ConeGeometry(0.035, 0.09, 6), pos: [0.14, 0.10, -0.05], rot: [0, 0, -1.2], scale: [1, 1, 0.8] },
  ];
  const meatParts = [
    { geo: new T.SphereGeometry(1, 10, 8), pos: [0, -0.02, -0.18], scale: [0.13, 0.10, 0.15] },
    { geo: new T.CylinderGeometry(0.11, 0.09, 0.24, 9), pos: [0, -0.04, -0.28], rot: [1.55, 0, 0], scale: [1, 1, 0.88] },
  ];
  return {
    shellGeo: mergeParts(shellParts),
    meatGeo: mergeParts(meatParts),
  };
}

/** Tapered beveled stainless-steel kitchen shear blade. */
export function createShearsBladeGeo() {
  const geo = new T.BoxGeometry(0.56, 0.024, 0.064, 4, 1, 2);
  const pos = geo.getAttribute('position');
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i); // [-0.28 .. +0.28]
    const y = pos.getY(i);
    const z = pos.getZ(i);
    const u = Math.min(1, Math.max(0, (x + 0.28) / 0.56)); // 0 at pivot, 1 at tip
    const taper = 1.0 - 0.72 * Math.pow(u, 1.25);
    const bevel = z > 0 ? 0.45 : 1.0; // sharp beveled lower edge
    pos.setXYZ(i, x + 0.24, y * bevel, z * taper);
  }
  geo.computeVertexNormals();
  return geo;
}

/** Large beveled chunky ice block (~25% of glass diameter) packing edge-to-edge in the rocks glass. */
export function createFacetedIceGeo() {
  const geo = new T.BoxGeometry(0.20, 0.17, 0.19, 2, 2, 2);
  const pos = geo.getAttribute('position');
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    const bevel = 1.0 - 0.14 * (Math.abs(x) * Math.abs(y) + Math.abs(y) * Math.abs(z)) * 40.0;
    const tilt = 1.0 + 0.06 * Math.sin(x * 23.0 + y * 19.0 - z * 17.0);
    pos.setXYZ(i, x * bevel * tilt, y * bevel, z * bevel);
  }
  geo.computeVertexNormals();
  return geo;
}
