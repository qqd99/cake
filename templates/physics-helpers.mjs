export const TAU = Math.PI * 2;
export const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
export const lerp = (a, b, x) => a + (b - a) * x;
export const within = (a, b, t) => t >= a && t < b;

export function ease(a, b, t) {
  const u = clamp((t - a) / (b - a));
  return u * u * (3 - 2 * u);
}

/** Deterministic seeded PRNG (Mulberry32) so frame order never changes output. */
export function rng(seed = 1) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Anticipation -> snap impulse -> damped settle curve for invisible-hand tool & prop motion. */
export function handSnap(u) {
  const x = clamp(u);
  if (x < 0.25) {
    const p = x / 0.25;
    return -0.06 * Math.sin(p * Math.PI);
  }
  if (x < 0.52) {
    const p = (x - 0.25) / 0.27;
    const s = p * p * (3 - 2 * p);
    return 1.06 * s;
  }
  const p = (x - 0.52) / 0.48;
  return 1.0 + 0.06 * Math.cos(p * Math.PI * 1.5) * (1 - p);
}

/** Exponential angular drag deceleration: omega(t) = omega0 * e^(-lambda * dt). */
export function expDragSpin(dt, omega0, lambda = 2.6) {
  const d = Math.max(0, dt);
  const decay = Math.exp(-lambda * d);
  return {
    angle: (omega0 / lambda) * (1 - decay),
    omega: omega0 * decay,
  };
}

/** Centrifugal outward radial push along curved vessel wall. */
export function centrifugalRadius(rBase, omega, k, rMin, rMax) {
  return Math.max(rMin, Math.min(rMax, rBase + k * omega * omega));
}

/** Analytical parabolic interior height y(r) = floorOffset + curvature * r^2 in vessel-local space. */
export function parabolicWallY(r, floorOffset = 0.07, curvature = 0.255) {
  return floorOffset + curvature * r * r;
}

/** Parabolic vessel wall slope angle (radians) at radius r. */
export function parabolicWallTilt(r, curvature = 0.255) {
  return Math.atan(2 * curvature * r);
}

/**
 * Deterministic pairwise sphere separation + curved vessel wall/radius containment solver.
 * Mutates items[i].pos ({ x, y, z }) cleanly in place across any sampling order.
 */
export function resolveCollisions(items, { wallY, maxR, floorY = 0.07, iterations = 4 } = {}) {
  const n = items.length;
  for (let iter = 0; iter < iterations; iter++) {
    for (let i = 0; i < n; i++) {
      const a = items[i];
      if (!a.active) continue;
      for (let j = i + 1; j < n; j++) {
        const b = items[j];
        if (!b.active) continue;
        const dx = b.pos.x - a.pos.x;
        const dy = b.pos.y - a.pos.y;
        const dz = b.pos.z - a.pos.z;
        const distSq = dx * dx + dy * dy + dz * dz;
        const minDist = a.radius + b.radius;
        if (distSq < minDist * minDist) {
          const dist = Math.sqrt(distSq) || 0.001;
          const overlap = (minDist - dist) * 0.52;
          const nx = distSq > 1e-6 ? dx / dist : Math.cos(i * 1.7);
          const ny = distSq > 1e-6 ? dy / dist : 0.2;
          const nz = distSq > 1e-6 ? dz / dist : Math.sin(i * 1.7);
          a.pos.x -= nx * overlap;
          a.pos.y -= ny * overlap * 0.65;
          a.pos.z -= nz * overlap;
          b.pos.x += nx * overlap;
          b.pos.y += ny * overlap * 0.65;
          b.pos.z += nz * overlap;
        }
      }
      const r = Math.hypot(a.pos.x, a.pos.z);
      const rLimit = Math.max(0.05, maxR - a.radius);
      if (r > rLimit) {
        const s = rLimit / r;
        a.pos.x *= s;
        a.pos.z *= s;
      }
      const clampedR = Math.min(r, rLimit);
      const minY = (wallY ? wallY(clampedR) : floorY) + a.radius * 0.45;
      if (a.pos.y < minY) a.pos.y = minY;
    }
  }
}

/** Accelerating free-fall gravity kinematics with one heavy damped bounce on impact. */
export function gravityDrop(dt, yStart, yFloor, { g = 18.0, v0 = 0.4, restitution = 0.18 } = {}) {
  const t = Math.max(0, dt);
  const fallDist = Math.max(0, yStart - yFloor);
  const tHit = (-v0 + Math.sqrt(v0 * v0 + 2 * g * fallDist)) / g;
  if (t < tHit) {
    return { y: yStart - v0 * t - 0.5 * g * t * t, settled: false, bounced: false, tHit };
  }
  const v1 = (v0 + g * tHit) * restitution;
  const tBounce = (2 * v1) / g;
  const db = t - tHit;
  if (db < tBounce) {
    return { y: yFloor + v1 * db - 0.5 * g * db * db, settled: false, bounced: true, tHit };
  }
  return { y: yFloor, settled: true, bounced: true, tHit };
}

/** Hard floor clearance invariant: guarantees a tilted vessel never clips below floorY. */
export function clampVesselAboveFloor(y, tiltX, tiltZ, outerRadius, halfHeight = 0, floorY = 0.02) {
  const maxTilt = Math.hypot(tiltX, tiltZ);
  const minY = y - Math.sin(maxTilt) * outerRadius - halfHeight;
  return y + Math.max(0, floorY - minY);
}

/** Synchronized forward-flick vessel toss curve ({ active, y, z, pitch, u }). */
export function waveTossState(t, starts, dur = 0.62) {
  let activeStart = -1;
  let u = 0;
  for (const s of starts) {
    if (t >= s && t < s + dur) {
      activeStart = s;
      u = (t - s) / dur;
      break;
    }
  }
  if (activeStart < 0) return { active: false, y: 0, z: 0, pitch: 0, u: 0 };

  let y = 0;
  let z = 0;
  let pitch = 0;
  if (u < 0.24) {
    const p = u / 0.24;
    const s = p * p * (3 - 2 * p);
    y = -0.10 * s;
    z = 0.20 * s;
    pitch = 0.42 * s;
  } else if (u < 0.52) {
    const p = (u - 0.24) / 0.28;
    const s = p * p * (3 - 2 * p);
    y = -0.10 + 0.30 * s;
    z = 0.20 - 0.44 * s;
    pitch = 0.42 - 0.68 * s;
  } else {
    const p = (u - 0.52) / 0.48;
    const s = p * p * (3 - 2 * p);
    y = 0.20 * (1 - s);
    z = -0.24 * (1 - s);
    pitch = -0.26 * (1 - s);
  }
  return { active: true, y, z, pitch, u };
}

/** Curling wave displacement for an individual piece inside a synchronized vessel toss. */
export function wavePieceOffset(baseZ, u, jitter = 0) {
  if (u <= 0.16 || u >= 1) return { dy: 0, dz: 0, spread: 0, tumble: 0 };
  const phaseLag = clamp((0.6 - baseZ) * 0.08, -0.06, 0.08);
  const wu = clamp((u - 0.18 - phaseLag) / 0.78);
  if (wu <= 0 || wu >= 1) return { dy: 0, dz: 0, spread: 0, tumble: 0 };
  const arc = 4 * wu * (1 - wu);
  const height = 1.18 + 0.24 * jitter;
  const curlZ = -0.32 * Math.sin(wu * Math.PI) * (0.6 + 0.4 * Math.max(0, baseZ));
  const spread = 0.16 * Math.sin(wu * Math.PI);
  const tumble = wu * TAU * (0.80 + 0.45 * jitter);
  return { dy: height * arc, dz: curlZ, spread, tumble };
}

/** Parabolic ballistic point along a gravity stream p0 + v0*u - (0, 0.5*g*u*(u-1), 0). */
export function ballisticPoint(p0, p1, u, gravity = 1.6) {
  return {
    x: p0.x + (p1.x - p0.x) * u,
    y: p0.y + (p1.y - p0.y) * u - 0.5 * gravity * u * (u - 1),
    z: p0.z + (p1.z - p0.z) * u,
  };
}

/** Dynamic gravity-curved cylindrical pour ribbon supporting leading-edge drop (botCut) and mouth pinch-off (topCut). */
export function makeRibbon(THREE, parent, material, radius = 0.055) {
  const geometry = new THREE.BufferGeometry();
  const length = 24;
  const rings = 8;
  const pos = new Float32Array((length + 1) * rings * 3);
  const idx = [];
  for (let j = 0; j < length; j++) {
    for (let i = 0; i < rings; i++) {
      const a = j * rings + i;
      const b = j * rings + ((i + 1) % rings);
      idx.push(a, b, a + rings, b, b + rings, a + rings);
    }
  }
  geometry.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geometry.setIndex(idx);
  const item = new THREE.Mesh(geometry, material);
  item.frustumCulled = false;
  parent.add(item);

  function writeTube(pointFn, dirFn, tap, topCut, botCut) {
    for (let j = 0; j <= length; j++) {
      const u = lerp(topCut, botCut, j / length);
      const taper = 1 - tap * u;
      const pinch = j === 0 && topCut > 0.05 ? 0.15 : 1.0;
      const r = radius * taper * pinch;
      const p = pointFn(u);
      const dir = dirFn(u).normalize();
      const up = Math.abs(dir.y) > 0.92 ? new THREE.Vector3(1, 0, 0) : new THREE.Vector3(0, 1, 0);
      const w = up.clone().cross(dir).normalize();
      const h = dir.clone().cross(w).normalize();
      for (let i = 0; i < rings; i++) {
        const th = (TAU * i) / rings;
        p.clone().addScaledVector(w, r * Math.cos(th)).addScaledVector(h, r * Math.sin(th)).toArray(pos, (j * rings + i) * 3);
      }
    }
    geometry.attributes.position.needsUpdate = true;
    geometry.computeVertexNormals();
  }

  return {
    item,
    pose(a, b, sag = 0.08, tap = 0.45, topCut = 0, botCut = 1) {
      const dir = b.clone().sub(a);
      if (dir.lengthSq() < 1e-6) return;
      writeTube(
        u => {
          const p = a.clone().lerp(b, u);
          p.y -= sag * Math.sin(Math.PI * u);
          return p;
        },
        () => dir,
        tap,
        topCut,
        botCut,
      );
    },
    poseCurve(points, tap = 0.35, topCut = 0, botCut = 1) {
      const curve = new THREE.CatmullRomCurve3(points);
      writeTube(u => curve.getPoint(u), u => curve.getTangent(u), tap, topCut, botCut);
    },
  };
}

/** Wide flat glossy ribbon for viscous paste pouring smoothly over a curved vessel lip. */
export function makeFlatRibbon(THREE, parent, material, width = 0.28, thickness = 0.075) {
  const geometry = new THREE.BufferGeometry();
  const length = 24;
  const rings = 8;
  const pos = new Float32Array((length + 1) * rings * 3);
  const idx = [];
  for (let j = 0; j < length; j++) {
    for (let i = 0; i < rings; i++) {
      const a = j * rings + i;
      const b = j * rings + ((i + 1) % rings);
      idx.push(a, b, a + rings, b, b + rings, a + rings);
    }
  }
  geometry.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geometry.setIndex(idx);
  const item = new THREE.Mesh(geometry, material);
  item.frustumCulled = false;
  parent.add(item);

  return {
    item,
    poseCurve(points, tap = 0.35, topCut = 0, botCut = 1) {
      const curve = new THREE.CatmullRomCurve3(points);
      for (let j = 0; j <= length; j++) {
        const u = lerp(topCut, botCut, j / length);
        const taper = 1 - tap * u;
        const flare = 1 + 0.24 * Math.pow(u, 3);
        const pinch = j === 0 && topCut > 0.04 ? 0.18 : 1.0;
        const p = curve.getPoint(u);
        const dir = curve.getTangent(u).normalize();
        const ref = Math.abs(dir.z) > 0.9 ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(0, 0, 1);
        const side = ref.clone().cross(dir).normalize();
        const depth = dir.clone().cross(side).normalize();
        const hw = width * 0.5 * taper * flare * pinch;
        const ht = thickness * 0.5 * (1 - tap * 0.3 * u) * flare * pinch;
        for (let i = 0; i < rings; i++) {
          const th = (TAU * i) / rings;
          p.clone().addScaledVector(side, hw * Math.cos(th)).addScaledVector(depth, ht * Math.sin(th)).toArray(pos, (j * rings + i) * 3);
        }
      }
      geometry.attributes.position.needsUpdate = true;
      geometry.computeVertexNormals();
    },
  };
}

/**
 * Deterministic greedy-nearest + 2-opt swap assignment from starts [[x,z], ...] to targets [[x,z], ...].
 * Prevents spreading pieces (slices, coins, chunks) from crossing paths.
 */
export function pairNonCrossing(starts, targets) {
  const remaining = targets.map((_, idx) => idx);
  const paired = starts.map(([sx, sz]) => {
    let bestPos = 0;
    let bestD = Infinity;
    for (let j = 0; j < remaining.length; j++) {
      const [tx, tz] = targets[remaining[j]];
      const d = (sx - tx) ** 2 + (sz - tz) ** 2;
      if (d < bestD) {
        bestD = d;
        bestPos = j;
      }
    }
    return [...targets[remaining.splice(bestPos, 1)[0]]];
  });

  for (let pass = 0; pass < 4; pass++) {
    let swapped = false;
    for (let i = 0; i < paired.length; i++) {
      for (let j = i + 1; j < paired.length; j++) {
        const [sx1, sz1] = starts[i];
        const [sx2, sz2] = starts[j];
        const [tx1, tz1] = paired[i];
        const [tx2, tz2] = paired[j];
        const cur = (sx1 - tx1) ** 2 + (sz1 - tz1) ** 2 + (sx2 - tx2) ** 2 + (sz2 - tz2) ** 2;
        const swp = (sx1 - tx2) ** 2 + (sz1 - tz2) ** 2 + (sx2 - tx1) ** 2 + (sz2 - tz1) ** 2;
        if (swp + 1e-6 < cur) {
          const tmp = paired[i];
          paired[i] = paired[j];
          paired[j] = tmp;
          swapped = true;
        }
      }
    }
    if (!swapped) break;
  }
  return paired;
}

/**
 * Deterministic pairwise 2D circle repulsion solver bounded within maxR.
 * Mutates points[i] ({ x, z }) in place so flat pieces never overlap during motion.
 */
export function separateCircles2D(points, { minDist = 0.28, maxR = 0.85, iterations = 12 } = {}) {
  const minDistSq = minDist * minDist;
  for (let iter = 0; iter < iterations; iter++) {
    for (let i = 0; i < points.length; i++) {
      for (let j = i + 1; j < points.length; j++) {
        const dx = points[j].x - points[i].x;
        const dz = points[j].z - points[i].z;
        const d2 = dx * dx + dz * dz;
        if (d2 < minDistSq) {
          const d = Math.sqrt(d2) || 1e-4;
          const push = (minDist - d) * 0.5;
          const nx = dx / d;
          const nz = dz / d;
          points[i].x -= nx * push;
          points[i].z -= nz * push;
          points[j].x += nx * push;
          points[j].z += nz * push;
        }
      }
    }
    for (let i = 0; i < points.length; i++) {
      const r = Math.hypot(points[i].x, points[i].z);
      if (r > maxR) {
        const s = maxR / r;
        points[i].x *= s;
        points[i].z *= s;
      }
    }
  }
}

/**
 * Two-stage lip-clearing pour evaluator (u in [0, 1]) returning { x, y, z, rMul }.
 * Arcs cleanly UP and OVER lipCrest (u <= 0.16) before ballistic descent so streams never clip vessel walls.
 */
export function makeHighCrestPourPath(lipInner, lipCrest, impactPos, dirSign = 1, t = 0) {
  const lipCtrl = {
    x: lerp(lipInner.x, lipCrest.x, 0.5),
    y: lerp(lipInner.y, lipCrest.y, 0.5) + 0.026,
    z: lerp(lipInner.z, lipCrest.z, 0.5),
  };
  return u => {
    if (u <= 0.16) {
      const s = clamp(u / 0.16);
      const omt = 1 - s;
      return {
        x: omt * omt * lipInner.x + 2 * omt * s * lipCtrl.x + s * s * lipCrest.x,
        y: omt * omt * lipInner.y + 2 * omt * s * lipCtrl.y + s * s * lipCrest.y,
        z: omt * omt * lipInner.z + 2 * omt * s * lipCtrl.z + s * s * lipCrest.z,
        rMul: 0.78 + 0.22 * s,
      };
    }
    const s = clamp((u - 0.16) / 0.84);
    return {
      x: lerp(lipCrest.x, impactPos.x, s) + dirSign * 0.065 * s * (1 - s),
      y: lipCrest.y + (impactPos.y - lipCrest.y) * (0.06 * s + 0.94 * s * s),
      z: lerp(lipCrest.z, impactPos.z, s) + Math.sin(s * 9 - t * 7) * 0.012 * Math.sin(s * Math.PI),
      rMul: 1.0,
    };
  };
}
