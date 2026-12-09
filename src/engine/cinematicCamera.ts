import {
  REEL_DURATION,
  barPulse,
  beatPulse,
  beatSec,
  clamp,
  computeHeroLoopCamera,
  computePipingBagPose,
  lerp,
  smoothstep,
} from './gateauPhysics';
import type { StationId } from './timeline';

export interface CinematicCameraPose {
  target: [number, number, number];
  azDeg: number;
  elDeg: number;
  dist: number;
  fov: number;
  moveName: string;
}

/**
 * Shot-Director Cinematic Camera Rig (built from `.skills/cinematic-skills/skills/shot-director`):
 * - Every shot executes ONE motivated, sealed camera move (start -> end, speed, holds)
 *   locked to the 144 BPM (25 frames/beat) Obsidian Tears beat grid.
 * - Vertical 9:16 composition favors cranes, pedestals, slow pushes, pulls, counter-orbits,
 *   and gentle lateral trucks while keeping the stacked `@deconstructia` wall watermark
 *   100% unobstructed and cleanly below the top 14% HUD band across all 1200 frames.
 * - Seamless C-infinity periodic loop across `t = 20.00s === t = 0.00s`.
 */
export function computeCinematicCamera(
  station: StationId,
  t: number,
  localProgress: number,
  duration = REEL_DURATION,
): CinematicCameraPose {
  const p = clamp(localProgress);
  const pulse = beatPulse(t);
  const downbeat = barPulse(t);
  // Crisp beat-locked micro-dolly breathing (never strobe or jitter, physically grounded)
  const beatDolly = pulse * 0.036 + downbeat * 0.020;

  if (station === 'hero_bite') {
    const heroCam = computeHeroLoopCamera(t, duration);
    const introEnd = beatSec(4);
    const finaleStart = duration - beatSec(3);
    const heroSpan = introEnd + (duration - finaleStart);
    const u = t >= finaleStart ? (t - finaleStart) / heroSpan : (t + (duration - finaleStart)) / heroSpan;
    const parallaxX = Math.sin(u * Math.PI * 2) * 0.07;
    return {
      target: [-0.02 + parallaxX, 0.24, -0.02],
      azDeg: heroCam.azDeg,
      elDeg: heroCam.elDeg,
      dist: heroCam.dist - beatDolly,
      fov: 35,
      moveName: 'Hero Orbit + Pull-Out',
    };
  }

  if (station === 'crust_press') {
    const cutT = beatSec(7); // 2.917s
    if (t < cutT) {
      // Phase A (beats 4..7): Slow Dolly Push-In + Crane Tilt Down as butter pours & spoon stirs
      const u = smoothstep(beatSec(4), cutT, t);
      return {
        target: [lerp(-0.05, 0.02, u), lerp(0.24, 0.21, u), 0.0],
        azDeg: lerp(-10.5, -1.5, u),
        elDeg: lerp(28.0, 35.5, u),
        dist: lerp(4.56, 3.96, u) - beatDolly,
        fov: 35,
        moveName: 'Dolly Push-In + Crane Down',
      };
    }
    // Phase B (beats 7..11): Lateral Truck Left-to-Right + Counter-Sweep tracking 4x tamper hits
    const u = smoothstep(cutT, beatSec(11), t);
    return {
      target: [lerp(-0.14, 0.14, u), lerp(0.22, 0.25, u), 0.0],
      azDeg: lerp(-9.5, 10.0, u),
      elDeg: lerp(26.5, 31.6, u),
      dist: lerp(4.54, 4.24, u) - beatDolly,
      fov: 35,
      moveName: 'Lateral Truck + Tamper Sweep',
    };
  }

  if (station === 'cream_cheese') {
    // Beats 11..16: Quarter-Arc Counter-Orbit + Gentle Push-In (calm during sugar, tight on whip)
    const u = smoothstep(0, 1, p);
    const whipPush = smoothstep(beatSec(12.8), beatSec(15.6), t);
    return {
      target: [lerp(0.06, -0.04, u), lerp(0.24, 0.22, whipPush), 0.0],
      azDeg: lerp(11.0, -10.0, u),
      elDeg: lerp(27.5, 33.6, u),
      dist: lerp(4.52, 4.02, whipPush) - beatDolly,
      fov: 35,
      moveName: 'Counter-Orbit + Slow Push',
    };
  }

  if (station === 'ganache_bath') {
    // Beats 16..24: Pedestal Down -> Intimate Push -> Nolan Held Beat during Gelatin Dip (b21.8..23.2)
    const pourU = smoothstep(beatSec(16), beatSec(19.2), t);
    const whiskU = smoothstep(beatSec(19.2), beatSec(21.8), t);
    const settleU = smoothstep(beatSec(23.1), beatSec(24), t);
    const orbitU = clamp(pourU * 0.45 + whiskU * 0.42 + settleU * 0.13);
    return {
      target: [lerp(-0.04, 0.04, orbitU), lerp(0.25, 0.23, orbitU), 0.0],
      azDeg: lerp(-10.5, 9.5, orbitU),
      elDeg: lerp(27.0, 33.8, pourU * 0.55 + whiskU * 0.45),
      dist: lerp(4.58, 4.02, pourU * 0.48 + whiskU * 0.52) - beatDolly,
      fov: 35,
      moveName: 'Pedestal Down + Held Push',
    };
  }

  if (station === 'pipe_mousse') {
    const cutT = beatSec(27); // 11.250s
    if (t < cutT) {
      // Phase A (beats 24..27): Dynamic Orbit + Dolly Push tracking ganache pour -> whip
      const u = smoothstep(beatSec(24), cutT, t);
      return {
        target: [lerp(0.05, -0.03, u), lerp(0.24, 0.22, u), 0.0],
        azDeg: lerp(10.5, -7.5, u),
        elDeg: lerp(27.5, 33.6, u),
        dist: lerp(4.50, 4.02, u) - beatDolly,
        fov: 35,
        moveName: 'Orbit + Dolly Push',
      };
    }
    // Phase B (beats 27..32): Follow-Crane softly tracking the piping bag across all 4 cups
    const u = smoothstep(cutT, beatSec(32), t);
    const pb = computePipingBagPose(t);
    const trackX = clamp(pb.x * 0.22, -0.13, 0.13);
    const trackZ = clamp(pb.z * 0.20, -0.09, 0.09);
    return {
      target: [trackX, lerp(0.22, 0.25, u), trackZ],
      azDeg: lerp(-10.0, 10.0, u),
      elDeg: lerp(27.0, 33.0, u),
      dist: lerp(4.54, 4.18, u) - beatDolly,
      fov: 35,
      moveName: 'Follow-Crane Tracking Sweep',
    };
  }

  if (station === 'crunch_glaze') {
    const cutT = beatSec(35); // 14.583s
    if (t < cutT) {
      // Phase A (beats 32..35): Tightening Spiral Push-In as hazelnuts drop & fold
      const u = smoothstep(beatSec(32), cutT, t);
      return {
        target: [lerp(-0.04, 0.03, u), lerp(0.24, 0.22, u), 0.0],
        azDeg: lerp(-9.5, 7.0, u),
        elDeg: lerp(27.5, 33.6, u),
        dist: lerp(4.48, 4.00, u) - beatDolly,
        fov: 35,
        moveName: 'Spiral Push-In',
      };
    }
    // Phase B (beats 35..39): High-Reveal Crane + Counter-Sweep unveiling glossy nut caps
    const u = smoothstep(cutT, beatSec(39), t);
    return {
      target: [lerp(0.10, -0.10, u), lerp(0.22, 0.25, u), 0.0],
      azDeg: lerp(10.0, -9.5, u),
      elDeg: lerp(27.5, 33.2, u),
      dist: lerp(4.54, 4.18, u) - beatDolly,
      fov: 35,
      moveName: 'High-Reveal Crane Sweep',
    };
  }

  // Station 6 — fork_crack (beats 39..45):
  // Nolan-style Slow Push-In on intact shell -> Crisp Beat-41 Impact Punch -> Hero Pedestal Lift!
  const heroEnd = computeHeroLoopCamera(beatSec(45), duration);
  const tCrack = beatSec(41.0); // 17.083s
  const approachU = smoothstep(beatSec(39), tCrack, t);
  const blendToHero = smoothstep(beatSec(41.75), beatSec(45), t);
  // Crisp short impact punch right on Beat 41 when the shell cracks!
  const crackImpact = Math.exp(-Math.pow((t - tCrack) / 0.14, 2)) * 0.18;

  const azPre = lerp(-8.5, -1.5, approachU);
  const elPre = lerp(33.5, 27.5, approachU);
  const distPre = lerp(4.38, 3.82, approachU) - crackImpact;

  return {
    target: [lerp(-0.05, -0.02, blendToHero), lerp(0.21, 0.24, blendToHero), -0.02],
    azDeg: lerp(azPre, heroEnd.azDeg, blendToHero),
    elDeg: lerp(elPre, heroEnd.elDeg, blendToHero),
    dist: lerp(distPre, heroEnd.dist, blendToHero) - beatDolly,
    fov: 35,
    moveName: 'Push -> Beat Punch -> Hero Lift',
  };
}
