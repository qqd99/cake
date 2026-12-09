import * as THREE from 'three';

const m4 = new THREE.Matrix4();
const q = new THREE.Quaternion();
const eul = new THREE.Euler();
const posV = new THREE.Vector3();
const sclV = new THREE.Vector3();

export interface GeometryPart {
  geo: THREE.BufferGeometry;
  pos?: [number, number, number];
  rot?: [number, number, number];
  scale?: [number, number, number];
}

/**
 * Merge positioned/rotated/scaled geometries into a single clean non-indexed BufferGeometry.
 * Modeled after geometry.mjs reference pipeline so multi-part utensils and food props share clean normals.
 */
export function mergeParts(parts: GeometryPart[]): THREE.BufferGeometry {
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
    positions.set(attr.array as Float32Array, offset);
    offset += attr.count * 3;
    g.dispose();
  }
  const out = new THREE.BufferGeometry();
  out.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  out.computeVertexNormals();
  return out;
}

/**
 * Molded 3×5 Japanese milk-chocolate bar (板チョコ) with tapered beveled squares and recessed break seams.
 */
export function createSculptedChocolateBarGeo(): {
  baseGeo: THREE.BufferGeometry;
  tilesGeo: THREE.BufferGeometry;
} {
  const baseGeo = mergeParts([
    { geo: new THREE.BoxGeometry(0.46, 0.044, 0.72), pos: [0, 0, 0] },
    { geo: new THREE.BoxGeometry(0.44, 0.018, 0.70), pos: [0, -0.022, 0] },
  ]);

  const tileParts: GeometryPart[] = [];
  for (let r = 0; r < 5; r++) {
    for (let c = 0; c < 3; c++) {
      // Tapered 4-sided frustum cube for realistic molded chocolate pip bevel
      const pip = new THREE.CylinderGeometry(0.056, 0.072, 0.036, 4);
      pip.rotateY(Math.PI / 4);
      tileParts.push({
        geo: pip,
        pos: [(c - 1) * 0.142, 0.038, (r - 2) * 0.136],
        scale: [1.22, 1.0, 1.18],
      });
    }
  }
  return {
    baseGeo,
    tilesGeo: mergeParts(tileParts),
  };
}

/**
 * Double-walled cracked eggshell half with organic jagged zigzag rim (no flat artificial cut).
 */
export function createCrackedEggHalfGeo(
  radius = 0.15,
  thickness = 0.022,
  segments = 20,
): THREE.BufferGeometry {
  const pts: THREE.Vector2[] = [];
  const steps = 8;
  for (let i = 0; i <= steps; i++) {
    const a = (i / steps) * (Math.PI * 0.5);
    const r = Math.max(0.002, Math.sin(a) * radius);
    const y = -Math.cos(a) * radius * 1.16;
    pts.push(new THREE.Vector2(r, y));
  }
  pts.push(new THREE.Vector2(radius - thickness * 0.45, 0.006));
  const innerR = Math.max(0.02, radius - thickness);
  for (let i = steps; i >= 0; i--) {
    const a = (i / steps) * (Math.PI * 0.5);
    const r = Math.max(0.002, Math.sin(a) * innerR);
    const y = -Math.cos(a) * innerR * 1.12;
    pts.push(new THREE.Vector2(r, y));
  }

  const geo = new THREE.LatheGeometry(pts, segments);
  const pos = geo.getAttribute('position');
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);
    if (y > -0.025) {
      const ang = Math.atan2(z, x);
      const zig = 0.020 * Math.sin(ang * 5.0 + 0.4) + 0.011 * Math.cos(ang * 9.0);
      pos.setY(i, y + zig);
    }
  }
  geo.computeVertexNormals();
  return geo;
}

/**
 * Sculpted domed baked gateau cake with organic rise dome, slight bake-crackle relief, and flush bottom.
 */
export function createDomedGateauGeo(radius = 0.61, wallH = 0.34, domeH = 0.12): THREE.BufferGeometry {
  const pts: THREE.Vector2[] = [
    new THREE.Vector2(0.002, 0),
    new THREE.Vector2(radius * 0.94, 0),
    new THREE.Vector2(radius * 0.99, wallH * 0.14),
    new THREE.Vector2(radius, wallH * 0.88),
    new THREE.Vector2(radius * 0.96, wallH),
  ];
  const domeSteps = 8;
  for (let i = 1; i <= domeSteps; i++) {
    const a = (i / domeSteps) * (Math.PI * 0.5);
    const r = Math.max(0.002, Math.cos(a) * radius * 0.96);
    const y = wallH + Math.sin(a) * domeH;
    pts.push(new THREE.Vector2(r, y));
  }
  const geo = new THREE.LatheGeometry(pts, 30);
  const pos = geo.getAttribute('position');
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);
    if (y > wallH * 0.92) {
      const r = Math.hypot(x, z);
      const a = Math.atan2(z, x);
      const ripple = 0.008 * Math.sin(a * 6 + r * 9) * Math.min(1, r * 2.2);
      pos.setY(i, y + ripple);
    }
  }
  geo.computeVertexNormals();
  return geo;
}

/**
 * Sculpted triangular chocolate gateau wedge with subtle domed top profile (never a flat triangular box).
 */
export function createGateauWedgeGeo(
  radius: number,
  halfAngle: number,
  height: number,
  innerRadius = 0,
  domeBoost = 0.045,
): THREE.BufferGeometry {
  const shape = new THREE.Shape();
  const segs = 14;
  if (innerRadius <= 0.001) {
    shape.moveTo(0, 0);
  } else {
    shape.moveTo(Math.cos(-halfAngle) * innerRadius, Math.sin(-halfAngle) * innerRadius);
  }
  for (let i = 0; i <= segs; i++) {
    const a = -halfAngle + (i / segs) * (halfAngle * 2);
    shape.lineTo(Math.cos(a) * radius, Math.sin(a) * radius);
  }
  if (innerRadius > 0.001) {
    for (let i = segs; i >= 0; i--) {
      const a = -halfAngle + (i / segs) * (halfAngle * 2);
      shape.lineTo(Math.cos(a) * innerRadius, Math.sin(a) * innerRadius);
    }
  } else {
    shape.lineTo(0, 0);
  }
  const geo = new THREE.ExtrudeGeometry(shape, {
    depth: height,
    bevelEnabled: false,
    curveSegments: segs,
  });
  geo.rotateX(-Math.PI / 2);

  // Sculpt gentle top-surface rise toward center of cake so wedge reads like real baked gateau
  const pos = geo.getAttribute('position');
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);
    if (y > height * 0.5) {
      const rNorm = Math.min(1, Math.hypot(x, z) / Math.max(0.05, radius));
      const dome = domeBoost * (1 - rNorm * rNorm * 0.85);
      pos.setY(i, y + dome);
    }
  }
  geo.computeVertexNormals();
  return geo;
}

/**
 * Sculpted brass patisserie dessert fork with tapered handle, curved neck, flared shoulder, and 3 pointed tines.
 */
export function createSculptedBrassForkGeo(): THREE.BufferGeometry {
  const parts: GeometryPart[] = [
    // Gently tapered handle
    { geo: new THREE.CylinderGeometry(0.022, 0.032, 0.68, 8), pos: [0, 0.012, 0.44], rot: [Math.PI / 2 - 0.04, 0, 0], scale: [1.15, 1, 0.42] },
    // Rounded tail pommel
    { geo: new THREE.SphereGeometry(0.030, 8, 6), pos: [0, 0.024, 0.78], scale: [1.1, 0.45, 1.3] },
    // Narrow neck
    { geo: new THREE.BoxGeometry(0.044, 0.018, 0.14), pos: [0, 0.002, 0.09], rot: [0.06, 0, 0] },
    // Flared fork shoulder
    { geo: new THREE.BoxGeometry(0.132, 0.020, 0.072), pos: [0, -0.002, 0.01] },
  ];
  for (const dx of [-0.048, 0, 0.048]) {
    parts.push(
      { geo: new THREE.BoxGeometry(0.020, 0.016, 0.16), pos: [dx, -0.004, -0.09] },
      { geo: new THREE.ConeGeometry(0.012, 0.075, 5), pos: [dx, -0.004, -0.205], rot: [-Math.PI / 2, 0, 0], scale: [0.95, 1, 0.65] },
    );
  }
  return mergeParts(parts);
}

/**
 * Sculpted flexible matte-black silicone spatula with angled beveled blade and ergonomic handle.
 */
export function createSculptedSpatulaGeos(): {
  tipGeo: THREE.BufferGeometry;
  handleGeo: THREE.BufferGeometry;
} {
  const tipGeo = mergeParts([
    { geo: new THREE.BoxGeometry(0.155, 0.145, 0.030), pos: [0, 0.088, 0] },
    { geo: new THREE.BoxGeometry(0.142, 0.036, 0.016), pos: [0, 0.012, 0.005], rot: [0.16, 0, 0] },
  ]);
  const handleGeo = mergeParts([
    { geo: new THREE.CylinderGeometry(0.026, 0.034, 0.56, 10), pos: [0, 0.44, 0] },
    { geo: new THREE.SphereGeometry(0.032, 8, 6), pos: [0, 0.72, 0], scale: [1, 1.25, 0.85] },
    { geo: new THREE.CylinderGeometry(0.038, 0.036, 0.05, 10), pos: [0, 0.175, 0] },
  ]);
  return { tipGeo, handleGeo };
}

/**
 * Sculpted stainless patisserie slicing knife (tapered bevel blade + bolster + riveted walnut handle).
 */
export function createSculptedKnifeGeos(): {
  bladeGeo: THREE.BufferGeometry;
  handleGeo: THREE.BufferGeometry;
} {
  const bladeShape = new THREE.Shape();
  bladeShape.moveTo(0, -0.068);
  bladeShape.lineTo(0.68, -0.068);
  bladeShape.quadraticCurveTo(0.81, -0.052, 0.84, 0.052);
  bladeShape.lineTo(0.82, 0.068);
  bladeShape.lineTo(0, 0.068);
  bladeShape.closePath();

  const bladeGeo = new THREE.ExtrudeGeometry(bladeShape, {
    depth: 0.022,
    bevelEnabled: false,
    curveSegments: 8,
  });
  bladeGeo.translate(-0.41, 0, -0.011);
  bladeGeo.rotateY(Math.PI / 2);

  const handleGeo = mergeParts([
    { geo: new THREE.BoxGeometry(0.044, 0.11, 0.075), pos: [0, 0.012, 0.43] },
    { geo: new THREE.CylinderGeometry(0.036, 0.044, 0.36, 10), pos: [0, 0.02, 0.63], rot: [Math.PI / 2, 0, 0], scale: [0.88, 1, 1.15] },
    { geo: new THREE.SphereGeometry(0.040, 8, 6), pos: [0, 0.02, 0.81], scale: [0.85, 1.1, 0.85] },
  ]);
  return { bladeGeo, handleGeo };
}

/**
 * Faceted sculpted ice cube (chunky crystalline cube for sunlit iced café latte glass).
 * Modeled directly after createFacetedIceGeo() in geometry.mjs.
 */
export function createFacetedIceGeo(): THREE.BufferGeometry {
  const geo = new THREE.BoxGeometry(0.165, 0.155, 0.165, 2, 2, 2);
  const pos = geo.getAttribute('position');
  for (let i = 0; i < pos.count; i++) {
    let x = pos.getX(i);
    let y = pos.getY(i);
    let z = pos.getZ(i);
    const corner = Math.abs(x) * Math.abs(y) * Math.abs(z);
    if (corner > 0.00018) {
      x *= 0.90;
      y *= 0.90;
      z *= 0.90;
    }
    const dimple = Math.sin(x * 28 + z * 22) * 0.005;
    pos.setXYZ(i, x + dimple, y - dimple * 0.6, z + dimple);
  }
  geo.computeVertexNormals();
  return geo;
}

/**
 * Sculpted whipped cream rosette dollop (for patisserie garnish on hero cake plate).
 */
export function createCreamRosetteGeo(): THREE.BufferGeometry {
  const pts: THREE.Vector2[] = [];
  const steps = 12;
  for (let i = 0; i <= steps; i++) {
    const u = i / steps;
    const r = Math.max(0.002, (1 - u) * 0.105 * (1 + 0.18 * Math.sin(u * Math.PI * 3)));
    const y = u * 0.135;
    pts.push(new THREE.Vector2(r, y));
  }
  const geo = new THREE.LatheGeometry(pts, 18);
  const pos = geo.getAttribute('position');
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);
    const r = Math.hypot(x, z);
    const ang = Math.atan2(z, x);
    const flute = 1 + 0.14 * Math.sin(ang * 6 + y * 28);
    if (r > 0.005) {
      pos.setX(i, x * flute);
      pos.setZ(i, z * flute);
    }
  }
  geo.computeVertexNormals();
  return geo;
}

/**
 * Sculpted fresh berry (plump organic strawberry sitting beside the whipped cream dollop).
 */
export function createStrawberryGeo(): THREE.BufferGeometry {
  const pts: THREE.Vector2[] = [
    new THREE.Vector2(0.002, 0),
    new THREE.Vector2(0.052, 0.015),
    new THREE.Vector2(0.072, 0.052),
    new THREE.Vector2(0.064, 0.095),
    new THREE.Vector2(0.036, 0.135),
    new THREE.Vector2(0.002, 0.155),
  ];
  const geo = new THREE.LatheGeometry(pts, 14);
  geo.computeVertexNormals();
  return geo;
}
