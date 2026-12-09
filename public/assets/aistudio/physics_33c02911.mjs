import { TAU, clamp } from './timeline.mjs';

/**
 * Anticipation -> snap impulse -> damped settle curve for invisible-hand tool & peel motions.
 * u in [0, 1]
 */
export function handSnap(u) {
  const x = clamp(u);
  if (x < 0.25) {
    // Slow tension pull with slight negative windup
    const p = x / 0.25;
    return -0.06 * Math.sin(p * Math.PI);
  }
  if (x < 0.52) {
    // Fast acceleration snap release
    const p = (x - 0.25) / 0.27;
    const s = p * p * (3 - 2 * p);
    return 1.06 * s;
  }
  // Damped settle to 1.0
  const p = (x - 0.52) / 0.48;
  return 1.0 + 0.06 * Math.cos(p * Math.PI * 1.5) * (1 - p);
}

/**
 * Exponential angular drag deceleration: omega(t) = omega0 * e^(-lambda * dt).
 * Integral angle(dt) = (omega0 / lambda) * (1 - e^(-lambda * dt)).
 */
export function expDragSpin(dt, omega0, lambda = 2.6) {
  const d = Math.max(0, dt);
  const decay = Math.exp(-lambda * d);
  return {
    angle: (omega0 / lambda) * (1 - decay),
    omega: omega0 * decay,
  };
}

/** Centrifugal outward radial push along curved wok wall. */
export function centrifugalRadius(rBase, omega, k, rMin, rMax) {
  return Math.max(rMin, Math.min(rMax, rBase + k * omega * omega));
}

/** Analytical parabolic wok interior floor height y(r) in wok-local coordinates. */
export function wokWallY(r) {
  return 0.07 + 0.255 * r * r;
}

/** Wok bowl slope tilt angle (radians) at radius r. */
export function wokWallTilt(r) {
  return Math.atan(0.51 * r);
}

/** Analytical parabolic ceramic bowl interior height y(r) in bowl-local coordinates. */
export function bowlWallY(r) {
  return 0.075 + 0.42 * r * r;
}

/**
 * Deterministic pairwise sphere separation + curved vessel wall/radius containment solver.
 * Mutates items[i].pos ({ x, y, z }) cleanly in place; deterministic across any frame order.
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
      // Curved vessel boundary & floor clamp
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

/**
 * Accelerating free-fall gravity kinematics with one heavy damped bounce on floor impact.
 */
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

/**
 * Hard floor/tabletop clearance invariant: guarantees a tilted vessel never clips below floorY.
 */
export function clampVesselAboveFloor(y, tiltX, tiltZ, outerRadius, halfHeight = 0, floorY = 0.02) {
  const maxTilt = Math.hypot(tiltX, tiltZ);
  const minY = y - Math.sin(maxTilt) * outerRadius - halfHeight;
  return y + Math.max(0, floorY - minY);
}

/**
 * Synchronized forward-flick wok wave toss:
 * Returns wok transform { y, z, pitch } and per-piece wave displacement { dx, dy, dz, tumbleX }.
 */
export function wokTossState(t, starts, dur = 0.62) {
  let activeStart = -1;
  let u = 0;
  for (const s of starts) {
    if (t >= s && t < s + dur) {
      activeStart = s;
      u = (t - s) / dur;
      break;
    }
  }
  if (activeStart < 0) return { active: false, wokY: 0, wokZ: 0, wokPitch: 0, u: 0 };

  // Dip forward+down (0..0.24) -> sharp whip back+up (0.24..0.52) -> settle (0.52..1.0)
  let wokY = 0, wokZ = 0, wokPitch = 0;
  if (u < 0.24) {
    const p = u / 0.24;
    const s = p * p * (3 - 2 * p);
    wokY = -0.10 * s;
    wokZ = 0.20 * s;
    wokPitch = 0.42 * s; // +24 deg forward dip
  } else if (u < 0.52) {
    const p = (u - 0.24) / 0.28;
    const s = p * p * (3 - 2 * p);
    wokY = -0.10 + 0.30 * s; // +0.20 at whip apex
    wokZ = 0.20 - 0.44 * s;  // -0.24 snapped back
    wokPitch = 0.42 - 0.68 * s; // -0.26 (-15 deg) whip back
  } else {
    const p = (u - 0.52) / 0.48;
    const s = p * p * (3 - 2 * p);
    wokY = 0.20 * (1 - s);
    wokZ = -0.24 * (1 - s);
    wokPitch = -0.26 * (1 - s);
  }
  return { active: true, wokY, wokZ, wokPitch, u };
}

/** Curling wave displacement for an individual piece inside a synchronized high-arc wok toss. */
export function wavePieceOffset(baseZ, u, jitter = 0) {
  if (u <= 0.16 || u >= 1) return { dy: 0, dz: 0, spread: 0, tumble: 0 };
  // Front pieces (positive Z) launch slightly earlier and curl back (-Z) over rear pieces
  const phaseLag = clamp((0.6 - baseZ) * 0.08, -0.06, 0.08);
  const wu = clamp((u - 0.18 - phaseLag) / 0.78);
  if (wu <= 0 || wu >= 1) return { dy: 0, dz: 0, spread: 0, tumble: 0 };
  // Gravity parabola: 2x high-arc impulse launching into upper third of frame cleanly below HUD
  const arc = 4 * wu * (1 - wu);
  const height = 1.18 + 0.24 * jitter;
  const curlZ = -0.32 * Math.sin(wu * Math.PI) * (0.6 + 0.4 * Math.max(0, baseZ));
  const spread = 0.16 * Math.sin(wu * Math.PI);
  const tumble = wu * TAU * (0.80 + 0.45 * jitter);
  return { dy: height * arc, dz: curlZ, spread, tumble };
}

/** Parabolic ballistic point along a gravity stream p0 + v0*u - (0, 0.5*g*u^2, 0). */
export function ballisticPoint(p0, p1, u, gravity = 1.6) {
  const x = p0.x + (p1.x - p0.x) * u;
  const z = p0.z + (p1.z - p0.z) * u;
  const y = p0.y + (p1.y - p0.y) * u - 0.5 * gravity * u * (u - 1);
  return { x, y, z };
}
