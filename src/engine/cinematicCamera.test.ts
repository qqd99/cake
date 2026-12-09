import assert from 'node:assert/strict';
import test from 'node:test';
import { computeCinematicCamera } from './cinematicCamera';
import { CHAPTERS, DURATION, FPS, FRAMES, stateAt } from './timeline';

test('cinematic camera loops seamlessly bit-for-bit across t=0 and t=DURATION', () => {
  const c0 = computeCinematicCamera('hero_bite', 0, 0, DURATION);
  const cEnd = computeCinematicCamera('hero_bite', DURATION, 1, DURATION);
  assert.ok(Math.abs(c0.azDeg - cEnd.azDeg) < 1e-6);
  assert.ok(Math.abs(c0.elDeg - cEnd.elDeg) < 1e-6);
  assert.ok(Math.abs(c0.dist - cEnd.dist) < 1e-6);
  assert.ok(Math.abs(c0.target[0] - cEnd.target[0]) < 1e-6);
  assert.ok(Math.abs(c0.target[1] - cEnd.target[1]) < 1e-6);
  assert.ok(Math.abs(c0.target[2] - cEnd.target[2]) < 1e-6);
});

test('cinematic camera stays finite, bounded, and visually dynamic in every chapter', () => {
  for (let f = 0; f < FRAMES; f += 5) {
    const st = stateAt(f);
    const cam = computeCinematicCamera(st.station, st.t, st.localProgress, DURATION);
    assert.ok(Number.isFinite(cam.azDeg) && Math.abs(cam.azDeg) <= 14);
    assert.ok(Number.isFinite(cam.elDeg) && cam.elDeg >= 24 && cam.elDeg <= 45);
    assert.ok(Number.isFinite(cam.dist) && cam.dist >= 3.45 && cam.dist <= 4.75);
    assert.ok(cam.moveName.length > 0);
  }

  // Every chapter executes real camera travel (orbit, crane/pedestal, or dolly push/pull)
  for (const ch of CHAPTERS) {
    let minAz = Infinity;
    let maxAz = -Infinity;
    let minEl = Infinity;
    let maxEl = -Infinity;
    let minDist = Infinity;
    let maxDist = -Infinity;
    const fStart = Math.round(ch.at * FPS);
    const fEnd = Math.round(ch.end * FPS);
    for (let f = fStart; f < fEnd; f += 2) {
      const st = stateAt(f);
      const cam = computeCinematicCamera(st.station, st.t, st.localProgress, DURATION);
      minAz = Math.min(minAz, cam.azDeg);
      maxAz = Math.max(maxAz, cam.azDeg);
      minEl = Math.min(minEl, cam.elDeg);
      maxEl = Math.max(maxEl, cam.elDeg);
      minDist = Math.min(minDist, cam.dist);
      maxDist = Math.max(maxDist, cam.dist);
    }
    const totalMotion = (maxAz - minAz) + (maxEl - minEl) + (maxDist - minDist) * 10;
    assert.ok(totalMotion >= 4.0, `chapter ${ch.id} lacked camera movement: ${totalMotion.toFixed(2)}`);
  }
});
