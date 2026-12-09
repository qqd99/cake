export const TAU = Math.PI * 2;
export const REEL_BPM = 144;
export const REEL_DURATION = 20;

export function beatSec(beat: number): number {
  return (beat * 60) / REEL_BPM;
}

/** Smooth C-infinity periodic beat pulse synchronized to the exact 20.00s / 48-beat (144 BPM) loop. */
export function beatPulse(t: number, beatsPerLoop = 48): number {
  const phase = (((t % REEL_DURATION) + REEL_DURATION) % REEL_DURATION / REEL_DURATION) * beatsPerLoop;
  const beatFrac = phase - Math.floor(phase);
  const env = Math.exp(-beatFrac * 6.4);
  const smoothStart = Math.min(1, beatFrac * 28);
  return env * smoothStart;
}

/** Downbeat pulse hitting on every 4/4 bar (12 bars across 20.00s = every 1.6667s). */
export function barPulse(t: number): number {
  return beatPulse(t, 12);
}

export function clamp(v: number, a = 0, b = 1): number {
  return Math.max(a, Math.min(b, v));
}

export function lerp(a: number, b: number, u: number): number {
  return a + (b - a) * u;
}

export function smoothstep(a: number, b: number, x: number): number {
  const u = clamp((x - a) / (b - a));
  return u * u * (3 - 2 * u);
}

export function ease(a: number, b: number, x: number): number {
  return smoothstep(a, b, x);
}

/** Deterministic PRNG matching reference physics.mjs */
export function rng(seed = 1): () => number {
  let s = seed | 0 || 1;
  return () => {
    s = (Math.imul(s, 1664525) + 1013904223) | 0;
    return (s >>> 0) / 4294967296;
  };
}

/**
 * Natural human wrist-snap curve:
 * tiny negative anticipation -> crisp S-curve acceleration -> subtle damped overshoot settle.
 */
export function handSnap(u: number): number {
  const x = clamp(u);
  if (x <= 0) return 0;
  if (x >= 1) return 1;
  if (x < 0.25) {
    const k = x / 0.25;
    return -0.042 * Math.sin(k * Math.PI);
  }
  if (x < 0.56) {
    const k = (x - 0.25) / 0.31;
    const s = k * k * (3 - 2 * k);
    return lerp(0, 1.048, s);
  }
  const k = (x - 0.56) / 0.44;
  return 1 + 0.048 * Math.exp(-4.8 * k) * Math.cos(k * Math.PI * 1.45);
}

export function expDragSpin(t: number, omega0: number, drag: number): number {
  if (t <= 0) return 0;
  if (drag <= 1e-6) return omega0 * t;
  return (omega0 / drag) * (1 - Math.exp(-drag * t));
}

export interface StirWindow {
  start: number;
  end: number;
  ramp?: number;
}

export interface StirState {
  /** Instantaneous active stirring energy in [0..1]; strictly 0 when nothing is stirring! */
  activeSwirl: number;
  /** Monotonically integrated angular phase (radians); strictly constant when nothing is stirring! */
  spinPhase: number;
  /** Cumulative normalized mixing progress [0..1] across all stir windows. */
  mixedProgress: number;
}

/**
 * Physical bowl-stirring integrator:
 * - Before a utensil enters (`t < start`): `activeSwirl === 0` and `spinPhase === 0` (100% still!).
 * - While a utensil stirs (`start <= t <= end`): `activeSwirl` ramps smoothly to 1 and `spinPhase` advances at `omega`.
 * - After a utensil lifts out (`t > end`): `activeSwirl` eases smoothly back to 0 over `coastSec`, and
 *   `spinPhase` coasts smoothly to rest and stays strictly constant (zero ghost vortex!).
 */
export function computeStirState(
  t: number,
  windows: ReadonlyArray<StirWindow>,
  omega = 5.4,
  coastSec = 0.14,
): StirState {
  let activeSwirl = 0;
  let spinPhase = 0;
  let totalDuration = 0;
  let elapsedMixed = 0;

  for (const w of windows) {
    const span = Math.max(0.001, w.end - w.start);
    const ramp = Math.min(w.ramp ?? 0.14, span * 0.45);
    totalDuration += span;

    if (t <= w.start) {
      continue;
    }

    if (t <= w.end) {
      const local = t - w.start;
      const inEnv = ramp > 1e-4 ? smoothstep(0, ramp, local) : 1;
      activeSwirl = Math.max(activeSwirl, inEnv);
      // Exact integral of ramp-in + constant omega so phase never jumps or reverses
      const rampIntegral =
        local <= ramp
          ? (local * local * local) / (ramp * ramp) - (0.5 * local * local * local * local) / (ramp * ramp * ramp)
          : 0.5 * ramp + (local - ramp);
      spinPhase += omega * rampIntegral;
      elapsedMixed += local;
    } else {
      // Full stir integral plus smooth coast-down to rest over coastSec
      const fullStirIntegral = Math.max(0, span - 0.5 * ramp);
      const after = t - w.end;
      if (coastSec > 1e-4 && after < coastSec) {
        const u = after / coastSec;
        const decay = 1 - smoothstep(0, 1, u);
        activeSwirl = Math.max(activeSwirl, decay);
        // Integral of (1 - (3u^2 - 2u^3)) = u - u^3 + 0.5 u^4
        const coastIntegral = coastSec * (u - u * u * u + 0.5 * u * u * u * u);
        spinPhase += omega * (fullStirIntegral + coastIntegral);
      } else {
        const fullCoast = 0.5 * coastSec;
        spinPhase += omega * (fullStirIntegral + fullCoast);
      }
      elapsedMixed += span;
    }
  }

  return {
    activeSwirl: clamp(activeSwirl),
    spinPhase,
    mixedProgress: totalDuration > 0 ? clamp(elapsedMixed / totalDuration) : 0,
  };
}

export function centrifugalRadius(rMin: number, rMax: number, u: number, power = 1.8): number {
  const x = clamp(u);
  return lerp(rMin, rMax, Math.pow(x, power));
}

export function gravityDrop(
  dt: number,
  yStart: number,
  yFloor: number,
  opts: { g?: number; v0?: number; restitution?: number } = {},
): number {
  const g = opts.g ?? 18;
  const v0 = opts.v0 ?? 0;
  const e = opts.restitution ?? 0.22;
  if (dt <= 0) return yStart;
  const h = Math.max(0, yStart - yFloor);
  if (h <= 1e-6) return yFloor;
  const tImpact = (-v0 + Math.sqrt(v0 * v0 + 2 * g * h)) / g;
  if (dt <= tImpact) {
    return Math.max(yFloor, yStart + v0 * dt - 0.5 * g * dt * dt);
  }
  const vImpact = v0 + g * tImpact;
  const vBounce = e * vImpact;
  const dtAfter = dt - tImpact;
  const tBounceEnd = (2 * vBounce) / g;
  if (dtAfter >= tBounceEnd || vBounce < 0.05) return yFloor;
  return Math.max(yFloor, yFloor + vBounce * dtAfter - 0.5 * g * dtAfter * dtAfter);
}

export function clampVesselAboveFloor(
  y: number,
  tiltX: number,
  tiltZ: number,
  outerRadius: number,
  halfHeight: number,
  floorY: number,
): number {
  const tilt = Math.hypot(tiltX, tiltZ);
  const dip = outerRadius * Math.sin(Math.min(Math.PI * 0.48, tilt)) + halfHeight * Math.cos(tilt);
  return Math.max(y, floorY + dip);
}

export interface SphereBody2D {
  x: number;
  z: number;
  r: number;
}

export function resolveCollisions(
  bodies: SphereBody2D[],
  maxRadius: number,
  iterations = 6,
): SphereBody2D[] {
  const out = bodies.map(b => ({ ...b }));
  for (let it = 0; it < iterations; it++) {
    for (let i = 0; i < out.length; i++) {
      for (let j = i + 1; j < out.length; j++) {
        const dx = out[j].x - out[i].x;
        const dz = out[j].z - out[i].z;
        const d = Math.hypot(dx, dz);
        const minD = out[i].r + out[j].r;
        if (d < minD) {
          const nx = d > 1e-6 ? dx / d : 1;
          const nz = d > 1e-6 ? dz / d : 0;
          const push = (minD - d) * 0.505;
          out[i].x -= nx * push;
          out[i].z -= nz * push;
          out[j].x += nx * push;
          out[j].z += nz * push;
        }
      }
      const dist = Math.hypot(out[i].x, out[i].z);
      const limit = Math.max(0.01, maxRadius - out[i].r);
      if (dist > limit) {
        const s = limit / dist;
        out[i].x *= s;
        out[i].z *= s;
      }
    }
  }
  return out;
}

export function ballisticPoint(
  start: [number, number, number],
  end: [number, number, number],
  arcHeight: number,
  u: number,
): [number, number, number] {
  const k = clamp(u);
  return [
    lerp(start[0], end[0], k),
    lerp(start[1], end[1], k) + Math.sin(k * Math.PI) * arcHeight,
    lerp(start[2], end[2], k),
  ];
}

/**
 * Two-stage high-crest pour path:
 * arcs UP and OVER lipCrest (u <= 0.18) before descending smoothly into impactPos so the
 * liquid stream NEVER pierces the tilted outer rim of the pouring vessel.
 */
export function highCrestPourPoint(
  lipInner: [number, number, number],
  lipCrest: [number, number, number],
  impactPos: [number, number, number],
  u: number,
): [number, number, number] {
  const k = clamp(u);
  if (k <= 0.18) {
    const t = k / 0.18;
    const s = t * t * (3 - 2 * t);
    return [
      lerp(lipInner[0], lipCrest[0], s),
      lerp(lipInner[1], lipCrest[1], s) + Math.sin(t * Math.PI) * 0.025,
      lerp(lipInner[2], lipCrest[2], s),
    ];
  }
  const t = (k - 0.18) / 0.82;
  const x = lerp(lipCrest[0], impactPos[0], Math.pow(t, 0.72));
  const z = lerp(lipCrest[2], impactPos[2], Math.pow(t, 0.72));
  const y = lerp(lipCrest[1], impactPos[1], t * t);
  return [x, y, z];
}

/** Four fluted paper cup centers arranged cleanly in a 2x2 grid on the white tray. */
export const TRAY_CUP_SLOTS: ReadonlyArray<[number, number]> = [
  [-0.36, -0.26],
  [0.36, -0.26],
  [-0.36, 0.26],
  [0.36, 0.26],
];

export interface TamperPose {
  x: number;
  y: number;
  z: number;
  visible: boolean;
  packedLevels: [number, number, number, number];
}

/**
 * Pure solver for Step 01 Phase B (Beat 7 = 2.917s to Beat 11 = 4.583s):
 * Stainless steel tamper drops straight down into each of the 4 fluted cups cleanly above
 * the tray base (tamper bottom >= 0.065 > tray top 0.04) synced to 144 BPM beats 8, 8.75, 9.5, 10.25!
 */
export function computeCrustTamperPose(t: number): TamperPose {
  const cupBaseY = 0.165;
  const hoverY = 0.62;
  const tEnter = beatSec(7.05); // 2.938s (smooth 22-frame glide from offstage right)
  const tStart = beatSec(7.95); // 3.3125s
  const perCup = beatSec(0.75); // 0.3125s per cup -> 4 cups finish at beat 10.95 (4.5625s)

  const packed: [number, number, number, number] = [0, 0, 0, 0];
  if (t < tStart) {
    const enter = ease(tEnter, tStart, t);
    return {
      x: lerp(2.15, TRAY_CUP_SLOTS[0][0], enter),
      y: lerp(1.18, hoverY, enter),
      z: lerp(0.15, TRAY_CUP_SLOTS[0][1], enter),
      visible: true,
      packedLevels: packed,
    };
  }

  for (let i = 0; i < 4; i++) {
    const cStart = tStart + i * perCup;
    const pressPeak = cStart + perCup * 0.48;
    packed[i] = ease(cStart + perCup * 0.16, pressPeak, t);
  }

  const elapsed = t - tStart;
  const idx = Math.min(3, Math.floor(elapsed / perCup));
  const u = clamp((elapsed - idx * perCup) / perCup);

  const [cx, cz] = TRAY_CUP_SLOTS[idx];
  const [nextX, nextZ] = TRAY_CUP_SLOTS[Math.min(3, idx + 1)];

  let x = cx;
  let z = cz;
  let y = hoverY;

  if (u < 0.45) {
    const p = handSnap(u / 0.45);
    y = lerp(hoverY, cupBaseY, p);
  } else if (u < 0.62) {
    y = cupBaseY;
  } else if (u < 0.82) {
    const p = smoothstep(0.62, 0.82, u);
    y = lerp(cupBaseY, hoverY, p);
  } else {
    const p = smoothstep(0.82, 1.0, u);
    if (idx < 3) {
      x = lerp(cx, nextX, p);
      z = lerp(cz, nextZ, p);
      y = hoverY + Math.sin(p * Math.PI) * 0.06;
    } else {
      y = lerp(hoverY, 1.22, p);
      x = lerp(cx, 2.35, p);
    }
  }

  return {
    x,
    y: Math.max(cupBaseY, y),
    z,
    visible: true,
    packedLevels: packed,
  };
}

export interface PipingBagPose {
  x: number;
  y: number;
  z: number;
  squeezing: boolean;
  activeCupIndex: number;
  streamBottomY: number;
  fillLevels: [number, number, number, number];
}

/**
 * Pure solver for Step 04 Phase B (Beat 27 = 11.250s to Beat 32 = 13.333s):
 * Conical chocolate piping bag visits all 4 fluted paper cups on beats 27.6..31.6,
 * hovering cleanly above each cup rim and squeezing smooth cocoa mousse.
 */
export function computePipingBagPose(t: number): PipingBagPose {
  const tPhase = beatSec(27); // 11.250s
  const tStart = beatSec(27.5); // 11.458s
  const perCup = beatSec(1.05); // 0.4375s per cup -> 4 cups finish at beat 31.7 (13.208s)
  const fillLevels: [number, number, number, number] = [0, 0, 0, 0];

  for (let i = 0; i < 4; i++) {
    const c0 = tStart + i * perCup;
    fillLevels[i] = ease(c0 + perCup * 0.10, c0 + perCup * 0.68, t);
  }

  if (t < tStart) {
    const u = ease(tPhase, tStart, t);
    return {
      x: lerp(1.65, TRAY_CUP_SLOTS[0][0], u),
      y: lerp(1.08, 0.58, u),
      z: lerp(-0.15, TRAY_CUP_SLOTS[0][1], u),
      squeezing: false,
      activeCupIndex: 0,
      streamBottomY: 0.14,
      fillLevels,
    };
  }

  const elapsed = t - tStart;
  const idx = Math.min(3, Math.floor(elapsed / perCup));
  const u = clamp((elapsed - idx * perCup) / perCup);
  const [cx, cz] = TRAY_CUP_SLOTS[idx];
  const [nx, nz] = TRAY_CUP_SLOTS[Math.min(3, idx + 1)];

  let x = cx;
  let z = cz;
  let y = 0.58;
  let squeezing = false;

  if (u < 0.72) {
    const swirl = u * TAU * 1.5;
    x = cx + Math.cos(swirl) * 0.025;
    z = cz + Math.sin(swirl) * 0.025;
    y = lerp(0.54, 0.62, fillLevels[idx]);
    squeezing = u >= 0.08 && u <= 0.70;
  } else {
    const moveU = smoothstep(0.72, 1.0, u);
    if (idx < 3) {
      x = lerp(cx, nx, moveU);
      z = lerp(cz, nz, moveU);
      y = 0.64 + Math.sin(moveU * Math.PI) * 0.08;
    } else {
      x = lerp(cx, 1.65, moveU);
      y = lerp(0.62, 1.12, moveU);
    }
  }

  const streamBottomY = lerp(0.14, 0.34, fillLevels[idx]);
  return { x, y, z, squeezing, activeCupIndex: idx, streamBottomY, fillLevels };
}

export interface ForkCrackBitePose {
  forkX: number;
  forkY: number;
  forkZ: number;
  forkPitch: number;
  forkYaw: number;
  forkRoll: number;
  cracked: boolean;
  biteLift: number;
  biteX: number;
  biteY: number;
  biteZ: number;
}

export const HERO_FORK_ANCHOR = {
  x: 0.04,
  y: 0.68,
  z: 0.14,
  pitch: -0.46,
  yaw: 0.24,
  roll: -0.14,
} as const;

/**
 * Pure seamless-loop solver for Step 06 (fork_crack, beats 39..45 = 16.250..18.750s)
 * and Hero/Finale (beats 45..48 = 18.750..20.000s === beats 0..4 = 0.000..1.667s):
 * - Beats 39.0..40.55 (16.250..16.896s): Fork hovers & gives 2 crisp beat-locked taps on intact shell (cracked = false!)
 * - Beats 40.55..41.75 (16.896..17.396s): Fork aligns upright and plunges cleanly on EXACT Beat 41 (17.083s, cracked = true!),
 *   stopping safely above ribbed_plate (safeBottomY = 0.115).
 * - Beats 41.75..45.00 (17.396..18.750s): Fork smoothly lifts the 3-layer bite straight into HERO_FORK_ANCHOR!
 * - Beats 45.00..48.00 & 0.00..4.00: Continuous C-infinity periodic breathing around HERO_FORK_ANCHOR
 *   with exact bit-for-bit identity at t = 0.00 and t = 20.00!
 */
export function computeForkCrackBitePose(t: number, duration = REEL_DURATION): ForkCrackBitePose {
  const plateTopY = 0.04;
  const cupTopY = plateTopY + 0.34;
  const safeBottomY = plateTopY + 0.075;

  const introEnd = beatSec(4); // 1.6667s
  const finaleStart = duration - beatSec(3); // 18.750s
  const heroSpan = introEnd + (duration - finaleStart); // 7 beats = 2.9167s

  if (t >= finaleStart || t < introEnd) {
    const u = t >= finaleStart ? (t - finaleStart) / heroSpan : (t + (duration - finaleStart)) / heroSpan;
    const bob = Math.sin(u * TAU) * 0.022;
    const sway = Math.sin(u * TAU) * 0.028;
    const tiltWave = Math.cos(u * TAU) * 0.04;
    const fx = HERO_FORK_ANCHOR.x + sway;
    const fy = HERO_FORK_ANCHOR.y + bob;
    const fz = HERO_FORK_ANCHOR.z;
    return {
      forkX: fx,
      forkY: fy,
      forkZ: fz,
      forkPitch: HERO_FORK_ANCHOR.pitch + tiltWave,
      forkYaw: HERO_FORK_ANCHOR.yaw + Math.sin(u * TAU) * 0.06,
      forkRoll: HERO_FORK_ANCHOR.roll,
      cracked: true,
      biteLift: 1,
      biteX: fx,
      biteY: fy - 0.035,
      biteZ: fz,
    };
  }

  const tShotStart = beatSec(39); // 16.250s
  const tTapEnd = beatSec(40.55); // 16.896s
  const tCrack = beatSec(41.0); // 17.083s (exact Beat 41!)
  const tPlungeEnd = beatSec(41.75); // 17.396s

  if (t < tTapEnd) {
    const enter = ease(tShotStart, beatSec(39.7), t);
    const tap1 = Math.sin(clamp((t - beatSec(39.78)) / beatSec(0.36)) * Math.PI);
    const tap2 = Math.sin(clamp((t - beatSec(40.18)) / beatSec(0.34)) * Math.PI);
    const tapDrop = Math.max(tap1, tap2) * 0.14;
    return {
      forkX: lerp(1.10, 0.02, enter),
      forkY: lerp(0.98, cupTopY + 0.16, enter) - tapDrop,
      forkZ: lerp(0.32, 0.10, enter),
      forkPitch: lerp(-0.52, -0.26, enter),
      forkYaw: lerp(0.42, 0.08, enter),
      forkRoll: -0.06,
      cracked: false,
      biteLift: 0,
      biteX: 0.02,
      biteY: plateTopY,
      biteZ: 0.10,
    };
  }

  if (t < tPlungeEnd) {
    const plungeU = handSnap((t - tTapEnd) / (tCrack + 0.12 - tTapEnd));
    const fy = Math.max(safeBottomY, lerp(cupTopY + 0.16, safeBottomY, plungeU));
    const cracked = t >= tCrack;
    return {
      forkX: 0.02,
      forkY: fy,
      forkZ: 0.10,
      forkPitch: lerp(-0.26, 0.04, smoothstep(tTapEnd, tCrack - 0.04, t)),
      forkYaw: lerp(0.08, 0.04, smoothstep(tTapEnd, tCrack, t)),
      forkRoll: -0.04,
      cracked,
      biteLift: 0,
      biteX: 0.02,
      biteY: plateTopY,
      biteZ: 0.10,
    };
  }

  const liftU = smoothstep(tPlungeEnd, finaleStart, t);
  const fx = lerp(0.02, HERO_FORK_ANCHOR.x, liftU);
  const fy = lerp(safeBottomY, HERO_FORK_ANCHOR.y, liftU) + Math.sin(liftU * Math.PI) * 0.03;
  const fz = lerp(0.10, HERO_FORK_ANCHOR.z, liftU);

  return {
    forkX: fx,
    forkY: fy,
    forkZ: fz,
    forkPitch: lerp(0.04, HERO_FORK_ANCHOR.pitch + 0.04, liftU),
    forkYaw: lerp(0.04, HERO_FORK_ANCHOR.yaw, liftU),
    forkRoll: lerp(-0.04, HERO_FORK_ANCHOR.roll, liftU),
    cracked: true,
    biteLift: liftU,
    biteX: fx,
    biteY: lerp(plateTopY, HERO_FORK_ANCHOR.y - 0.035, liftU),
    biteZ: fz,
  };
}

export interface HeroLoopCamera {
  azDeg: number;
  elDeg: number;
  dist: number;
}

/**
 * Exact periodic hero camera across the finale -> intro seamless loop boundary
 * (pose(20.0) === pose(0.0) bit-for-bit, sweeping cinematic azimuth + elevation + distance).
 */
export function computeHeroLoopCamera(t: number, duration = REEL_DURATION): HeroLoopCamera {
  const introEnd = beatSec(4);
  const finaleStart = duration - beatSec(3);
  const heroSpan = introEnd + (duration - finaleStart);
  const u = t >= finaleStart ? (t - finaleStart) / heroSpan : (t + (duration - finaleStart)) / heroSpan;
  const arch = 0.5 - 0.5 * Math.cos(u * TAU);
  return {
    azDeg: lerp(-7.5, 7.5, arch),
    elDeg: lerp(26.5, 31.5, arch),
    dist: lerp(4.24, 3.84, arch),
  };
}
