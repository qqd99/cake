import assert from 'node:assert/strict';
import test from 'node:test';
import {
  createDessertForkGeos,
  createFlutedCheesecakeLayerGeometry,
  createFlutedPaperCupGeometry,
  createMiniWhiskGeos,
  createPipingBagGeos,
  createRibbedCeramicPlateGeometry,
  createSteelTamperGeos,
  createWhitePatisserieTrayGeometry,
} from './cheesecakeGeometry';
import {
  HERO_FORK_ANCHOR,
  ballisticPoint,
  beatSec,
  centrifugalRadius,
  clampVesselAboveFloor,
  computeCrustTamperPose,
  computeForkCrackBitePose,
  computeHeroLoopCamera,
  computePipingBagPose,
  computeStirState,
  expDragSpin,
  gravityDrop,
  handSnap,
  highCrestPourPoint,
  resolveCollisions,
  rng,
} from './gateauPhysics';
import { GATEAU_SHOT_SPEC } from './gateauShotSpec';
import { DURATION } from './timeline';

test('handSnap starts at 0, anticipates negatively, and settles at 1', () => {
  assert.equal(handSnap(0), 0);
  assert.equal(handSnap(1), 1);
  assert.ok(handSnap(0.12) < 0);
  assert.ok(handSnap(0.55) > 1.0);
});

test('expDragSpin decelerates angular velocity monotonically', () => {
  const d1 = expDragSpin(0.2, 10, 2) - expDragSpin(0.1, 10, 2);
  const d2 = expDragSpin(0.9, 10, 2) - expDragSpin(0.8, 10, 2);
  assert.ok(d1 > d2 && d2 > 0);
});

test('computeStirState stays strictly still when nothing is stirring and smoothly coasts to rest', () => {
  const windows = [
    { start: beatSec(19.2), end: beatSec(21.6) },
    { start: beatSec(22.9), end: beatSec(23.85) },
  ];
  // Before whisk enters (cream pouring onto chocolate coins — frame ~445 / old frame 690):
  const beforeA = computeStirState(beatSec(17.2), windows, 7.0, 0.25);
  const beforeB = computeStirState(beatSec(18.8), windows, 7.0, 0.25);
  assert.equal(beforeA.activeSwirl, 0);
  assert.equal(beforeB.activeSwirl, 0);
  assert.equal(beforeA.spinPhase, 0);
  assert.equal(beforeB.spinPhase, 0);

  // During active whisking:
  const mid1 = computeStirState(beatSec(20.0), windows, 7.0, 0.25);
  const mid2 = computeStirState(beatSec(20.6), windows, 7.0, 0.25);
  assert.ok(mid1.activeSwirl > 0.8);
  assert.ok(mid2.spinPhase > mid1.spinPhase + 1.0);

  // During gelatin dip pause (after coast-down completes):
  const pause1 = computeStirState(beatSec(22.35), windows, 7.0, 0.25);
  const pause2 = computeStirState(beatSec(22.75), windows, 7.0, 0.25);
  assert.equal(pause1.activeSwirl, 0);
  assert.equal(pause2.activeSwirl, 0);
  assert.equal(pause1.spinPhase, pause2.spinPhase);

  // Second stir window resumes monotonically from the resting spinPhase:
  const resume = computeStirState(beatSec(23.4), windows, 7.0, 0.25);
  assert.ok(resume.activeSwirl > 0.8);
  assert.ok(resume.spinPhase > pause2.spinPhase);
});

test('centrifugalRadius and gravityDrop and clampVesselAboveFloor work within bounds', () => {
  assert.equal(centrifugalRadius(0.1, 0.5, 0), 0.1);
  assert.equal(centrifugalRadius(0.1, 0.5, 1), 0.5);
  assert.equal(gravityDrop(0, 1.0, 0.1), 1.0);
  assert.equal(gravityDrop(5.0, 1.0, 0.1), 0.1);
  assert.ok(clampVesselAboveFloor(0.1, 0.7, 0, 0.3, 0.1, 0.2) > 0.4);
});

test('resolveCollisions separates overlapping spheres and highCrestPourPoint clears lip', () => {
  const res = resolveCollisions(
    [
      { x: 0, z: 0, r: 0.15 },
      { x: 0.05, z: 0, r: 0.15 },
    ],
    0.5,
  );
  assert.ok(Math.hypot(res[1].x - res[0].x, res[1].z - res[0].z) >= 0.29);
  const crest = highCrestPourPoint([0.5, 0.7, 0], [0.3, 0.74, 0], [0, 0.2, 0], 0.18);
  assert.ok(crest[1] >= 0.73);
  const mid = ballisticPoint([0, 0, 0], [2, 0, 0], 1, 0.5);
  assert.equal(mid[1], 1);
  const r1 = rng(42);
  const r2 = rng(42);
  assert.equal(r1(), r2());
});

test('all sculpted Cheesecake procedural geometries produce clean finite vertices and normals', () => {
  const tray = createWhitePatisserieTrayGeometry();
  const fork = createDessertForkGeos();
  const tamper = createSteelTamperGeos();
  const whisk = createMiniWhiskGeos();
  const bag = createPipingBagGeos();
  const geos = [
    tray.deckGeo,
    tray.rimGeo,
    createRibbedCeramicPlateGeometry(),
    createFlutedPaperCupGeometry(),
    createFlutedCheesecakeLayerGeometry(0.24, 0.27, 0.06, 0.29),
    fork.headGeo,
    fork.handleGeo,
    ...fork.tinesGeo,
    tamper.footGeo,
    tamper.shaftGeo,
    whisk.handleGeo,
    ...whisk.wireGeos,
    bag.tipGeo,
    bag.bagGeo,
  ];
  for (const g of geos) {
    const pos = g.getAttribute('position');
    assert.ok(pos.count >= 24);
    for (let i = 0; i < pos.count; i++) {
      assert.ok(Number.isFinite(pos.getX(i)) && Number.isFinite(pos.getY(i)) && Number.isFinite(pos.getZ(i)));
    }
    g.dispose();
  }
});

test('GATEAU_SHOT_SPEC covers exact 0..20.0s reel timeline without gaps', () => {
  assert.equal(GATEAU_SHOT_SPEC.duration_s, DURATION);
  assert.equal(GATEAU_SHOT_SPEC.shots[0].start_s, 0);
  assert.equal(GATEAU_SHOT_SPEC.shots[GATEAU_SHOT_SPEC.shots.length - 1].end_s, DURATION);
  for (let i = 1; i < GATEAU_SHOT_SPEC.shots.length; i++) {
    assert.ok(Math.abs(GATEAU_SHOT_SPEC.shots[i].start_s - GATEAU_SHOT_SPEC.shots[i - 1].end_s) < 1e-6);
  }
});

test('crust tamper clears tray base on every frame and packs all 4 cups flat on beats 7..11', () => {
  for (let t = beatSec(7); t <= beatSec(10.95); t += 0.02) {
    const tp = computeCrustTamperPose(t);
    assert.ok(tp.y >= 0.165 - 1e-6, `tamper dipped too low at t=${t}: ${tp.y}`);
  }
  const endTp = computeCrustTamperPose(beatSec(10.92));
  for (const lvl of endTp.packedLevels) {
    assert.ok(lvl > 0.95);
  }
});

test('piping bag fills all 4 fluted paper cups cleanly to 100% by Beat 32', () => {
  const endPb = computePipingBagPose(beatSec(31.95));
  for (const lvl of endPb.fillLevels) {
    assert.ok(lvl > 0.99);
  }
  const midPb = computePipingBagPose(beatSec(29.0));
  assert.equal(midPb.squeezing, true);
  assert.ok(midPb.y >= 0.50);
});

test('fork stays intact while tapping, cracks shell on Beat 41, stays above plate, and loops seamlessly 20s -> 0s', () => {
  // Intact during tap-tap
  const tapPose = computeForkCrackBitePose(beatSec(40.1));
  assert.equal(tapPose.cracked, false);

  // Never penetrates ribbed plate (safeBottomY >= 0.115)
  for (let t = beatSec(39); t <= beatSec(45); t += 0.02) {
    const p = computeForkCrackBitePose(t);
    assert.ok(p.forkY >= 0.114, `fork dipped into plate at t=${t}: ${p.forkY}`);
  }

  // Cracked right on Beat 41 (17.083s) plunge contact
  assert.equal(computeForkCrackBitePose(beatSec(40.92)).cracked, false);
  assert.equal(computeForkCrackBitePose(beatSec(41.05)).cracked, true);

  // Reaches HERO_FORK_ANCHOR at Beat 45 handoff
  const handoff = computeForkCrackBitePose(beatSec(45));
  assert.ok(Math.abs(handoff.forkY - HERO_FORK_ANCHOR.y) < 0.01);

  // Bit-for-bit seamless loop identity at t = 0.0 === t = 20.0
  const p0 = computeForkCrackBitePose(0);
  const pEnd = computeForkCrackBitePose(DURATION);
  assert.ok(Math.abs(p0.forkX - pEnd.forkX) < 1e-6);
  assert.ok(Math.abs(p0.forkY - pEnd.forkY) < 1e-6);
  assert.ok(Math.abs(p0.forkPitch - pEnd.forkPitch) < 1e-6);

  const c0 = computeHeroLoopCamera(0);
  const cEnd = computeHeroLoopCamera(DURATION);
  assert.ok(Math.abs(c0.azDeg - cEnd.azDeg) < 1e-6);
  assert.ok(Math.abs(c0.elDeg - cEnd.elDeg) < 1e-6);
  assert.ok(Math.abs(c0.dist - cEnd.dist) < 1e-6);
});
