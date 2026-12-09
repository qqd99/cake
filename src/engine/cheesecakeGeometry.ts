import * as THREE from 'three';
import { TAU } from './gateauPhysics';

/**
 * Rounded-corner raised-lip rectangular white patisserie tray (exact match to 00:00, 00:13, 00:40, 00:52).
 * Bottom flush at y = 0, interior deck at y = 0.042, outer lip top at y = 0.11.
 */
export function createWhitePatisserieTrayGeometry(
  width = 1.84,
  depth = 1.38,
  deckY = 0.042,
  rimH = 0.11,
): { deckGeo: THREE.ExtrudeGeometry; rimGeo: THREE.ExtrudeGeometry } {
  const hw = width * 0.5;
  const hd = depth * 0.5;
  const r = 0.14;

  const makeRoundedRect = (w: number, d: number, rad: number) => {
    const s = new THREE.Shape();
    s.moveTo(-w + rad, -d);
    s.lineTo(w - rad, -d);
    s.quadraticCurveTo(w, -d, w, -d + rad);
    s.lineTo(w, d - rad);
    s.quadraticCurveTo(w, d, w - rad, d);
    s.lineTo(-w + rad, d);
    s.quadraticCurveTo(-w, d, -w, d - rad);
    s.lineTo(-w, -d + rad);
    s.quadraticCurveTo(-w, -d, -w + rad, -d);
    return s;
  };

  const deckShape = makeRoundedRect(hw, hd, r);
  const deckGeo = new THREE.ExtrudeGeometry(deckShape, {
    depth: deckY,
    bevelEnabled: false,
    curveSegments: 10,
  });
  deckGeo.rotateX(-Math.PI / 2);

  const rimOuter = makeRoundedRect(hw, hd, r);
  const rimHole = makeRoundedRect(hw - 0.075, hd - 0.075, Math.max(0.05, r - 0.05));
  rimOuter.holes.push(rimHole);
  const rimGeo = new THREE.ExtrudeGeometry(rimOuter, {
    depth: rimH - deckY,
    bevelEnabled: true,
    bevelThickness: 0.012,
    bevelSize: 0.012,
    bevelSegments: 2,
    curveSegments: 10,
  });
  rimGeo.rotateX(-Math.PI / 2);
  rimGeo.translate(0, deckY, 0);

  return { deckGeo, rimGeo };
}

/**
 * Concentric ribbed white ceramic dessert plate (exact match to 00:03-00:06 & 01:02-01:05).
 * Bottom flush at y = 0, flat center seat at y = 0.04, sculpted concentric ridges across outer flange.
 */
export function createRibbedCeramicPlateGeometry(radius = 0.72): THREE.LatheGeometry {
  const pts: THREE.Vector2[] = [
    new THREE.Vector2(0.002, 0),
    new THREE.Vector2(radius * 0.56, 0),
    new THREE.Vector2(radius * 0.62, 0.018),
    new THREE.Vector2(radius * 0.96, 0.048),
    new THREE.Vector2(radius, 0.064),
    new THREE.Vector2(radius - 0.018, 0.070),
  ];
  // 5 concentric tactile ribs sloping down into the flat center plate seat (y = 0.04)
  const ribCount = 5;
  for (let i = 0; i < ribCount; i++) {
    const u0 = i / ribCount;
    const u1 = (i + 0.5) / ribCount;
    const rPeak = radius * (0.92 - u0 * 0.40);
    const rValley = radius * (0.92 - u1 * 0.40);
    const yBase = 0.062 - u0 * 0.020;
    pts.push(new THREE.Vector2(rPeak, yBase + 0.006));
    pts.push(new THREE.Vector2(rValley, yBase - 0.003));
  }
  pts.push(new THREE.Vector2(radius * 0.44, 0.04));
  pts.push(new THREE.Vector2(0.002, 0.04));
  return new THREE.LatheGeometry(pts, 36);
}

/**
 * Double-walled fluted white paper baking cup (00:13-00:19, 00:40-00:44, 00:52-00:57).
 * Bottom flush at y = 0, inner floor at y = 0.018, top rim at y = 0.34 with 20 delicate vertical flutes.
 */
export function createFlutedPaperCupGeometry(
  baseR = 0.25,
  topR = 0.30,
  height = 0.34,
  flutes = 20,
): THREE.BufferGeometry {
  const profile = [
    new THREE.Vector2(0.002, 0),
    new THREE.Vector2(baseR, 0),
    new THREE.Vector2(baseR + 0.012, 0.025),
    new THREE.Vector2(topR, height),
    new THREE.Vector2(topR - 0.016, height + 0.004),
    new THREE.Vector2(baseR - 0.014, 0.024),
    new THREE.Vector2(0.002, 0.020),
  ];
  const geo = new THREE.LatheGeometry(profile, flutes * 2);
  const pos = geo.getAttribute('position');
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);
    const r = Math.hypot(x, z);
    if (r > 0.14 && y > 0.015) {
      const a = Math.atan2(z, x);
      const wave = Math.cos(a * flutes) * 0.011 * Math.min(1, y / 0.12);
      const scale = (r + wave) / r;
      pos.setXYZ(i, x * scale, y, z * scale);
    }
  }
  pos.needsUpdate = true;
  geo.computeVertexNormals();
  return geo;
}

/**
 * Unmolded fluted cheesecake mousse cylinder with 20 crisp paper-cup vertical pleats.
 * Optionally omits a wedge sector [0 .. notchAngle] when the fork bite has been cut out!
 */
export function createFlutedCheesecakeLayerGeometry(
  rBottom: number,
  rTop: number,
  yBottom: number,
  yTop: number,
  options: { flutes?: number; fluteDepth?: number; startAngle?: number; endAngle?: number } = {},
): THREE.BufferGeometry {
  const flutes = options.flutes ?? 20;
  const fluteDepth = options.fluteDepth ?? 0.010;
  const startAngle = options.startAngle ?? 0;
  const endAngle = options.endAngle ?? TAU;
  const span = endAngle - startAngle;
  const fullCircle = Math.abs(span - TAU) < 1e-4;
  const segs = Math.max(12, Math.round((span / TAU) * flutes * 2));

  const shape = new THREE.Shape();
  if (!fullCircle) shape.moveTo(0, 0);
  for (let i = 0; i <= segs; i++) {
    const a = startAngle + (i / segs) * span;
    const wave = Math.cos(a * flutes) * fluteDepth;
    const rad = rBottom + wave;
    const px = Math.cos(a) * rad;
    const py = Math.sin(a) * rad;
    if (i === 0 && fullCircle) shape.moveTo(px, py);
    else shape.lineTo(px, py);
  }
  if (!fullCircle) shape.lineTo(0, 0);

  const height = yTop - yBottom;
  const geo = new THREE.ExtrudeGeometry(shape, {
    depth: height,
    bevelEnabled: false,
    curveSegments: 1,
  });
  geo.rotateX(-Math.PI / 2);
  // Apply subtle outward taper from bottom to top matching the flared paper baking cup
  const pos = geo.getAttribute('position');
  const taperRatio = rTop / Math.max(0.01, rBottom);
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);
    const u = Math.max(0, Math.min(1, y / Math.max(1e-4, height)));
    const s = 1 + (taperRatio - 1) * u;
    pos.setXYZ(i, x * s, y + yBottom, z * s);
  }
  pos.needsUpdate = true;
  geo.computeVertexNormals();
  return geo;
}

/** Clear thick-walled borosilicate glass mixing bowl (double-walled LatheGeometry). */
export function createClearGlassBowlGeometry(
  outerR = 0.68,
  baseR = 0.36,
  height = 0.48,
  wall = 0.026,
): THREE.LatheGeometry {
  const pts: THREE.Vector2[] = [
    new THREE.Vector2(0.002, 0),
    new THREE.Vector2(baseR, 0),
    new THREE.Vector2(baseR + 0.08, 0.04),
    new THREE.Vector2(outerR * 0.88, height * 0.45),
    new THREE.Vector2(outerR, height * 0.94),
    new THREE.Vector2(outerR + 0.018, height),
    new THREE.Vector2(outerR - wall, height),
    new THREE.Vector2(outerR * 0.87 - wall, height * 0.47),
    new THREE.Vector2(baseR - wall * 0.4, 0.045),
    new THREE.Vector2(0.002, 0.042),
  ];
  return new THREE.LatheGeometry(pts, 28);
}

/** Double-boiler ceramic water-bath saucepan with pouring ear handle. */
export function createWaterBathPanGeometry(
  outerR = 0.72,
  height = 0.34,
): THREE.LatheGeometry {
  const pts: THREE.Vector2[] = [
    new THREE.Vector2(0.002, 0),
    new THREE.Vector2(outerR * 0.84, 0),
    new THREE.Vector2(outerR, 0.04),
    new THREE.Vector2(outerR + 0.02, height),
    new THREE.Vector2(outerR - 0.035, height),
    new THREE.Vector2(outerR - 0.045, 0.05),
    new THREE.Vector2(0.002, 0.045),
  ];
  return new THREE.LatheGeometry(pts, 28);
}

/** Small pouring pitcher / ceramic cup for melted butter, heavy cream, sugar, or nuts. */
export function createCeramicPourCupGeometry(
  baseR = 0.20,
  topR = 0.25,
  height = 0.32,
): THREE.LatheGeometry {
  const pts: THREE.Vector2[] = [
    new THREE.Vector2(0.002, 0),
    new THREE.Vector2(baseR, 0),
    new THREE.Vector2(baseR + 0.02, 0.04),
    new THREE.Vector2(topR, height),
    new THREE.Vector2(topR - 0.022, height),
    new THREE.Vector2(baseR - 0.015, 0.036),
    new THREE.Vector2(0.002, 0.034),
  ];
  return new THREE.LatheGeometry(pts, 22);
}

/** Stainless steel crust tamper with black tapered rubber foot (exact match to 00:16-00:18). */
export function createSteelTamperGeos(): {
  footGeo: THREE.LatheGeometry;
  shaftGeo: THREE.CylinderGeometry;
} {
  const footPts = [
    new THREE.Vector2(0.002, 0),
    new THREE.Vector2(0.16, 0),
    new THREE.Vector2(0.155, 0.035),
    new THREE.Vector2(0.105, 0.16),
    new THREE.Vector2(0.002, 0.16),
  ];
  const footGeo = new THREE.LatheGeometry(footPts, 20);
  const shaftGeo = new THREE.CylinderGeometry(0.095, 0.098, 0.72, 18);
  shaftGeo.translate(0, 0.16 + 0.36, 0);
  return { footGeo, shaftGeo };
}

/** Sculpted stainless mini balloon wire whisk (00:26-00:51). Pivot at bottom tip (y = 0). */
export function createMiniWhiskGeos(): {
  handleGeo: THREE.CylinderGeometry;
  wireGeos: THREE.TubeGeometry[];
} {
  const handleGeo = new THREE.CylinderGeometry(0.024, 0.028, 0.62, 12);
  handleGeo.translate(0, 0.28 + 0.31, 0);

  const wireGeos: THREE.TubeGeometry[] = [];
  const loopCount = 5;
  for (let i = 0; i < loopCount; i++) {
    const a = (i / loopCount) * Math.PI;
    const ca = Math.cos(a);
    const sa = Math.sin(a);
    const r = 0.088;
    const curve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(ca * 0.015, 0.28, sa * 0.015),
      new THREE.Vector3(ca * r, 0.14, sa * r),
      new THREE.Vector3(ca * r * 0.65, 0.02, sa * r * 0.65),
      new THREE.Vector3(0, 0, 0),
      new THREE.Vector3(-ca * r * 0.65, 0.02, -sa * r * 0.65),
      new THREE.Vector3(-ca * r, 0.14, -sa * r),
      new THREE.Vector3(-ca * 0.015, 0.28, -sa * 0.015),
    ]);
    wireGeos.push(new THREE.TubeGeometry(curve, 18, 0.0085, 6, false));
  }
  return { handleGeo, wireGeos };
}

/** Sculpted conical chocolate-filled piping bag with ribbed nozzle (00:40-00:42). Pivot at nozzle tip (y = 0). */
export function createPipingBagGeos(): {
  tipGeo: THREE.CylinderGeometry;
  bagGeo: THREE.LatheGeometry;
  cuffGeo: THREE.TorusGeometry;
} {
  const tipGeo = new THREE.CylinderGeometry(0.032, 0.016, 0.08, 12);
  tipGeo.translate(0, 0.04, 0);

  const bagPts = [
    new THREE.Vector2(0.028, 0.07),
    new THREE.Vector2(0.11, 0.26),
    new THREE.Vector2(0.19, 0.56),
    new THREE.Vector2(0.21, 0.78),
    new THREE.Vector2(0.06, 0.92),
    new THREE.Vector2(0.002, 0.94),
  ];
  const bagGeo = new THREE.LatheGeometry(bagPts, 18);

  const cuffGeo = new THREE.TorusGeometry(0.065, 0.016, 8, 16);
  cuffGeo.rotateX(Math.PI / 2);
  cuffGeo.translate(0, 0.88, 0);

  return { tipGeo, bagGeo, cuffGeo };
}

/** Sculpted stainless 3-tine dessert fork (00:03-00:06 & 01:02-01:04). Pivot at tine tip (0,0,0), handle extends along +Y. */
export function createDessertForkGeos(): {
  headGeo: THREE.BoxGeometry;
  tinesGeo: THREE.BoxGeometry[];
  handleGeo: THREE.LatheGeometry;
} {
  const headGeo = new THREE.BoxGeometry(0.135, 0.085, 0.022);
  headGeo.translate(0, 0.18, 0);

  const tinesGeo: THREE.BoxGeometry[] = [];
  for (const dx of [-0.052, 0, 0.052]) {
    const tine = new THREE.BoxGeometry(0.020, 0.175, 0.016);
    tine.translate(dx, 0.088, 0);
    tinesGeo.push(tine);
  }

  const handlePts = [
    new THREE.Vector2(0.014, 0.22),
    new THREE.Vector2(0.022, 0.42),
    new THREE.Vector2(0.036, 0.86),
    new THREE.Vector2(0.042, 1.06),
    new THREE.Vector2(0.018, 1.12),
    new THREE.Vector2(0.002, 1.13),
  ];
  const handleGeo = new THREE.LatheGeometry(handlePts, 12);
  handleGeo.scale(1.15, 1, 0.36);

  return { headGeo, tinesGeo, handleGeo };
}

/** Sculpted wooden/terracotta patisserie stirring spoon (00:11-00:15). Pivot at spoon bowl bottom (y = 0). */
export function createWoodenSpoonGeos(): {
  bowlGeo: THREE.SphereGeometry;
  handleGeo: THREE.CylinderGeometry;
} {
  const bowlGeo = new THREE.SphereGeometry(0.115, 14, 10, 0, TAU, Math.PI * 0.45, Math.PI * 0.55);
  bowlGeo.scale(0.85, 0.55, 1.15);
  bowlGeo.translate(0, 0.06, 0);

  const handleGeo = new THREE.CylinderGeometry(0.018, 0.024, 0.78, 10);
  handleGeo.translate(0, 0.42, -0.06);
  handleGeo.rotateX(-0.22);

  return { bowlGeo, handleGeo };
}

/** Sculpted dark-cocoa silicone spatula (00:21-00:23). Pivot at spatula blade tip (y = 0). */
export function createSiliconeSpatulaGeos(): {
  bladeGeo: THREE.BoxGeometry;
  handleGeo: THREE.CylinderGeometry;
} {
  const bladeGeo = new THREE.BoxGeometry(0.16, 0.24, 0.024);
  bladeGeo.translate(0, 0.12, 0);
  const handleGeo = new THREE.CylinderGeometry(0.020, 0.026, 0.68, 10);
  handleGeo.translate(0, 0.24 + 0.34, 0);
  return { bladeGeo, handleGeo };
}

/** Faceted irregular roasted hazelnut / peanut crunch nugget. */
export function createNutChunkGeometry(): THREE.DodecahedronGeometry {
  const geo = new THREE.DodecahedronGeometry(0.030, 0);
  geo.scale(1.15, 0.72, 0.92);
  return geo;
}
