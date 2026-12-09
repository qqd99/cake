import * as T from 'three';
import { setOutlineGroup } from '../pixel.mjs';
import {
  C, group, lathe, rng, v,
  crabPaint, emulsionPaint, oilPaint, setCrabState,
  makeHobAndWok, makeWholeCrab, makeCrabQuarter, makeHeroFryClaw, makePasteDollops,
  makeRiceCake, makeScallion, makeSpatula, makeChopsticks, makeSpider, makeFlatRibbon,
} from './models.mjs';
import {
  gravityDrop, wokWallY, wokWallTilt,
  resolveCollisions, wokTossState, wavePieceOffset,
} from './physics.mjs';
import { TAU, clamp, lerp, ease } from './timeline.mjs';

export function makeCook(scene, branding) {
  const cookRoot = group(scene);
  const hob = makeHobAndWok(cookRoot, branding);
  const wok = hob.wok;

  // === STATION A: SPIN (1.60 - 4.33s) ===
  const spinGroup = group(wok);
  const spinRaw = group(spinGroup);
  // 4 non-overlapping swimming crabs (scale 0.72) spaced cleanly along outer arc
  const rawCrabAngles = [-2.42, -1.66, -0.90, -0.14];
  const rawCrabRadii = [.68, .66, .66, .69];
  const spinRawCrabs = rawCrabAngles.map((angle, i) => ({
    crab: makeWholeCrab(spinRaw, { tied: false, scale: .72 }),
    angle,
    baseR: rawCrabRadii[i],
  }));
  const rawCakeMat = crabPaint(C.cakeWhite, .35, .10);
  const spinRawCakes = Array.from({ length: 14 }, (_, i) => {
    const rc = makeRiceCake(spinRaw, rawCakeMat);
    rc.root.scale.setScalar(1.12);
    const angle = lerp(.72, 1.84, i / 13);
    const baseR = .42 + (i % 3) * .14;
    return {
      rc,
      angle,
      baseR,
      yOff: (i % 3) * .042,
    };
  });
  const spinRawScallions = Array.from({ length: 5 }, (_, i) => {
    const sc = makeScallion(spinRaw, true);
    sc.scale.setScalar(1.06);
    return {
      sc,
      angle: .85 + i * .22,
      baseR: .94 + (i % 2) * .06,
    };
  });

  const spinCooked = group(spinGroup);
  const spinSeed = rng(521);
  const spinPieces = [];
  for (let i = 0; i < 18; i++) {
    const q = makeCrabQuarter(spinCooked, { side: i % 2 ? 1 : -1, isClaw: i < 8 });
    q.setState({ cooked: 1, sauce: .94 });
    q.root.scale.setScalar(1.04 + (i % 3) * .06);
    const layer = Math.floor(i / 8);
    const a = (i * TAU) / 8 + layer * .45;
    const rad = .66 - layer * .24;
    spinPieces.push({
      mesh: q.root,
      base: [Math.cos(a) * rad, .14 + layer * .20, Math.sin(a) * rad * .90],
      rot: [.35 * (spinSeed() - .5), a + 1.0, .35 * (spinSeed() - .5)],
      pos: { x: 0, y: 0, z: 0 },
      radius: 0.24,
      active: true,
      jitter: spinSeed(),
    });
  }
  const cookedCakeMat = crabPaint(C.cakeWhite, .38, .65);
  setCrabState(cookedCakeMat, { sauce: .92 });
  for (let i = 0; i < 16; i++) {
    const rc = makeRiceCake(spinCooked, cookedCakeMat);
    const a = i * .72;
    const rad = .28 + (i % 4) * .16;
    spinPieces.push({
      mesh: rc.root,
      base: [Math.cos(a) * rad, .22 + (i % 3) * .12, Math.sin(a) * rad * .88],
      rot: [spinSeed(), a, spinSeed()],
      pos: { x: 0, y: 0, z: 0 },
      radius: 0.11,
      active: true,
      jitter: spinSeed(),
    });
  }
  for (let i = 0; i < 14; i++) {
    const sc = makeScallion(spinCooked, false);
    const a = i * .85;
    const rad = .24 + (i % 4) * .16;
    spinPieces.push({
      mesh: sc,
      base: [Math.cos(a) * rad, .28 + (i % 3) * .10, Math.sin(a) * rad * .88],
      rot: [0, a, 0],
      pos: { x: 0, y: 0, z: 0 },
      radius: 0.08,
      active: true,
      jitter: spinSeed(),
    });
  }

  // === STATION B: FRY (12.60 - 17.40s) ===
  const fryGroup = group(wok);
  const oilMat = oilPaint();
  lathe(fryGroup, [[0, .32], [1.22, .32], [1.24, .34], [0, .34]], oilMat, true, 44);

  // 12 crab pieces ALREADY sizzling in oil from 12.60s (no empty-wok wait)
  const fryQuarters = Array.from({ length: 12 }, (_, i) => {
    const q = makeCrabQuarter(fryGroup, { side: i % 2 ? 1 : -1, isClaw: i < 5 });
    q.root.scale.setScalar(.86 + (i % 3) * .06);
    const ringIdx = i < 8 ? 0 : 1;
    const a = (i * TAU) / (ringIdx === 0 ? 8 : 4) + ringIdx * .5;
    const rad = ringIdx === 0 ? .58 : .22;
    q.base = [Math.cos(a) * rad, .28 + ringIdx * .05, Math.sin(a) * rad * .90];
    return q;
  });

  // Dedicated upright 45-deg hero crab claw for 13.30-14.05s macro shot (Ref 0:13)
  const heroFryClaw = makeHeroFryClaw(fryGroup);
  heroFryClaw.root.scale.setScalar(1.32);

  // 96 localized crisp white foam spheres clustered strictly around crab pieces
  const bubbleGeo = new T.SphereGeometry(.038, 8, 6);
  const foamMat = new T.ShaderMaterial({
    vertexShader: 'void main(){gl_Position=projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.);}',
    fragmentShader: 'void main(){gl_FragColor=vec4(.99,.97,.90,1.);}',
  });
  const fryBubbles = new T.InstancedMesh(bubbleGeo, foamMat, 96);
  fryBubbles.frustumCulled = false;
  fryBubbles.layers.set(1);
  fryGroup.add(fryBubbles);
  const bRand = rng(881);
  const bubbleSeeds = Array.from({ length: 96 }, (_, i) => ({
    crabIdx: i % 12,
    ringAngle: (Math.floor(i / 12) / 8) * TAU + bRand() * .5,
    ringRadius: .15 + bRand() * .13,
    phase: bRand() * TAU,
    s: .55 + bRand() * .85,
  }));
  const dummy = new T.Object3D();

  const frySpatula = makeSpatula(cookRoot);
  const frySticks = makeChopsticks(cookRoot, C.steel);
  const frySpider = makeSpider(cookRoot);
  const dripMat = new T.ShaderMaterial({
    vertexShader: 'void main(){gl_Position=projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.);}',
    fragmentShader: 'void main(){gl_FragColor=vec4(.91,.68,.20,1.);}',
  });
  const oilDrips = new T.InstancedMesh(new T.SphereGeometry(.024, 6, 5), dripMat, 14);
  oilDrips.frustumCulled = false;
  oilDrips.layers.set(1);
  cookRoot.add(oilDrips);

  // === STATION C: SAUCE (17.40 - 20.90s) ===
  const sauceGroup = group(wok);
  const emulsionMat = emulsionPaint();
  const emulsionDisc = lathe(sauceGroup, [[0, .09], [.35, .095], [.70, .105], [1.02, .12], [0, .12]], emulsionMat, true, 44);
  const pasteDollops = makePasteDollops(sauceGroup);

  const sauceBowl = group(cookRoot, -1.65, 1.50, 0);
  lathe(sauceBowl, [[0, 0], [.36, 0], [.58, .18], [.64, .42], [.60, .44], [.52, .20], [.32, .05], [0, .05]], C.ivory, false, 28);
  setOutlineGroup(sauceBowl);
  // Inner paste strictly inside bowlInnerRadius (0.47 <= 0.52) with glossy amber tone matching flat ribbon
  const bowlPasteMat = crabPaint(C.yolkGold, 0.18, 0.92);
  setCrabState(bowlPasteMat, { cooked: 0.30, sauce: 0.48 });
  const bowlPaste = lathe(sauceBowl, [[0, .065], [.27, .065], [.44, .19], [.47, .26], [0, .26]], bowlPasteMat, true, 24);
  const sauceRibbon = makeFlatRibbon(cookRoot, bowlPasteMat, .28, .075);
  const sauceSpatula = makeSpatula(cookRoot);

  const goldBubbleMat = new T.ShaderMaterial({
    vertexShader: 'void main(){gl_Position=projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.);}',
    fragmentShader: 'void main(){gl_FragColor=vec4(.99,.86,.42,1.);}',
  });
  const sauceBubbles = new T.InstancedMesh(bubbleGeo, goldBubbleMat, 64);
  sauceBubbles.frustumCulled = false;
  sauceBubbles.layers.set(1);
  sauceGroup.add(sauceBubbles);
  const sbRand = rng(419);
  const sauceSeeds = Array.from({ length: 64 }, () => ({
    r: .22 + sbRand() * .74,
    a: sbRand() * TAU,
    phase: sbRand() * TAU,
    s: .55 + sbRand() * .85,
  }));

  // === STATION D: TOSS (20.90 - 24.90s) ===
  const tossGroup = group(wok);
  const tossEmulsionMat = emulsionPaint();
  tossEmulsionMat.uniforms.bloom.value = 1;
  const tossDisc = lathe(tossGroup, [[0, .09], [.40, .095], [.72, .105], [1.04, .12], [0, .12]], tossEmulsionMat, true, 44);
  const tossBubbles = new T.InstancedMesh(bubbleGeo, goldBubbleMat, 48);
  tossBubbles.frustumCulled = false;
  tossBubbles.layers.set(1);
  tossGroup.add(tossBubbles);
  const tbRand = rng(913);
  const tossSeeds = Array.from({ length: 48 }, () => ({
    r: .18 + tbRand() * .70,
    a: tbRand() * TAU,
    phase: tbRand() * TAU,
    s: .55 + tbRand() * .85,
  }));

  const tossSeed = rng(717);
  const tossItems = [];
  const tossQuarters = Array.from({ length: 12 }, (_, i) => {
    const q = makeCrabQuarter(tossGroup, { side: i % 2 ? 1 : -1, isClaw: i < 5 });
    q.root.scale.setScalar(.88 + (i % 3) * .05);
    const layer = i < 8 ? 0 : 1;
    const a = (i * TAU) / (layer === 0 ? 8 : 4) + layer * .45;
    const rad = layer === 0 ? .58 : .24;
    const item = {
      kind: 'crab',
      q,
      mesh: q.root,
      base: [Math.cos(a) * rad, .16 + layer * .18, Math.sin(a) * rad * .90],
      rot: [.22 * (i % 2 ? 1 : -1), a + .8, .18 * (i % 2 ? -1 : 1)],
      pos: { x: 0, y: 0, z: 0 },
      radius: 0.21,
      active: true,
      dropAt: 20.90 + i * .028,
      jitter: tossSeed(),
    };
    tossItems.push(item);
    return item;
  });

  const tossCakeMat = crabPaint(C.cakeWhite, .38, .65);
  const tossCakes = Array.from({ length: 16 }, (_, i) => {
    const rc = makeRiceCake(tossGroup, tossCakeMat);
    const a = (i * TAU) / 8 + (i >= 8 ? .35 : 0);
    const rad = i < 8 ? .64 : .34;
    const item = {
      kind: 'cake',
      mesh: rc.root,
      base: [Math.cos(a) * rad, .28 + (i % 3) * .09, Math.sin(a) * rad * .90],
      rot: [(i % 3) * .3, a + .4, (i % 2) * .25],
      pos: { x: 0, y: 0, z: 0 },
      radius: 0.11,
      active: true,
      dropAt: 21.35 + i * .022,
      jitter: tossSeed(),
    };
    tossItems.push(item);
    return item;
  });

  const tossScallions = Array.from({ length: 14 }, (_, i) => {
    const sc = makeScallion(tossGroup, false);
    const a = (i * TAU) / 14;
    const rad = .28 + (i % 3) * .20;
    const item = {
      kind: 'scallion',
      mesh: sc,
      base: [Math.cos(a) * rad, .36 + (i % 3) * .07, Math.sin(a) * rad * .90],
      rot: [0, a + .7, (i % 2 ? 1 : -1) * .25],
      pos: { x: 0, y: 0, z: 0 },
      radius: 0.08,
      active: true,
      dropAt: 21.82 + i * .014,
      jitter: tossSeed(),
    };
    tossItems.push(item);
    return item;
  });

  const cakeBowl = group(cookRoot, 1.75, 1.95, 0);
  lathe(cakeBowl, [[0, 0], [.38, 0], [.62, .20], [.70, .46], [.66, .48], [.56, .22], [.34, .05], [0, .05]], C.ivory, false, 28);
  setOutlineGroup(cakeBowl);
  const tossSpatula = makeSpatula(cookRoot);

  function hideAllSubsets() {
    spinGroup.visible = false;
    spinRaw.rotation.set(0, 0, 0);
    fryGroup.visible = false;
    heroFryClaw.root.visible = false;
    frySpatula.visible = false;
    frySticks.root.visible = false;
    frySpider.visible = false;
    oilDrips.visible = false;
    sauceGroup.visible = false;
    sauceBowl.visible = false;
    sauceRibbon.item.visible = false;
    sauceSpatula.visible = false;
    tossGroup.visible = false;
    cakeBowl.visible = false;
    tossSpatula.visible = false;
    wok.position.set(0, .54, 0);
    wok.rotation.set(0, 0, 0);
  }

  function poseSpin(t) {
    hideAllSubsets();
    hob.setFlame(0, t);
    spinGroup.visible = true;
    const isCooked = t >= 3.00; // Hard cut at apex of upward wok toss -> cooked mid-air drop
    spinRaw.visible = !isCooked;
    spinCooked.visible = isCooked;

    if (!isCooked) {
      if (t < 2.72) {
        // Accelerating clockwise orbital swirl paired with circular wok orbit & outward centrifugal push
        const u = clamp((t - 1.60) / 1.12);
        const swirlAngle = u * u * TAU * 1.15;
        spinRaw.rotation.y = -swirlAngle;
        wok.position.set(.06 * Math.cos(swirlAngle), .54 - .02 * u, .06 * Math.sin(swirlAngle));
        wok.rotation.set(.07 * Math.sin(swirlAngle), 0, -.07 * Math.cos(swirlAngle));
        const cent = .08 * u * u;
        for (const item of spinRawCrabs) {
          const r = item.baseR + cent;
          item.crab.root.position.set(Math.cos(item.angle) * r, wokWallY(r) + .04, Math.sin(item.angle) * r);
          item.crab.root.rotation.set(0, -item.angle + Math.PI / 2, -wokWallTilt(r));
        }
        for (const item of spinRawCakes) {
          const r = item.baseR + cent * .7;
          item.rc.root.position.set(Math.cos(item.angle) * r, wokWallY(r) + item.yOff + .02, Math.sin(item.angle) * r);
          item.rc.root.rotation.set(0, -item.angle + Math.PI / 2, 0);
        }
        for (const { sc, baseR, angle } of spinRawScallions) {
          const r = baseR + cent * .8;
          sc.position.set(Math.cos(angle) * r, wokWallY(r) + .05, Math.sin(angle) * r);
          sc.rotation.set(0, -angle + Math.PI / 2, 0);
        }
      } else {
        // 2.72 - 3.00s: Upward wok toss launch cleanly into 3.00s cooked cut
        const tu = clamp((t - 2.72) / .28);
        const dip = Math.sin(clamp(tu / .45) * Math.PI);
        const whip = ease(.30, .92, tu);
        const launch = ease(.32, 1.0, tu);
        spinRaw.rotation.y = -TAU * 1.15;
        wok.position.set(0, .54 - .06 * dip + .22 * whip, .08 * dip - .14 * whip);
        wok.rotation.set(.26 * dip - .24 * whip, 0, 0);
        for (const item of spinRawCrabs) {
          const r = item.baseR + .08;
          item.crab.root.position.set(Math.cos(item.angle) * r, wokWallY(r) + .04 + launch * .95, Math.sin(item.angle) * r);
          item.crab.root.rotation.set(.75 * launch, -item.angle + Math.PI / 2, -wokWallTilt(r) * (1 - launch));
        }
        for (const item of spinRawCakes) {
          const r = item.baseR + .056;
          item.rc.root.position.set(Math.cos(item.angle) * r, wokWallY(r) + item.yOff + .02 + launch * 1.02, Math.sin(item.angle) * r);
          item.rc.root.rotation.set(.85 * launch, -item.angle + Math.PI / 2, 0);
        }
        for (const { sc, baseR, angle } of spinRawScallions) {
          const r = baseR + .064;
          sc.position.set(Math.cos(angle) * r, wokWallY(r) + .05 + launch * .92, Math.sin(angle) * r);
          sc.rotation.set(0, -angle + Math.PI / 2, 0);
        }
      }
    } else {
      // Accelerating free-fall gravity drop from mid-air cut (3.00s) -> damped bounce (~3.42s) -> solid settle by 3.85s
      const dt = t - 3.00;
      const wokReturn = ease(0, .38, dt);
      wok.position.set(0, lerp(.70, .54, wokReturn), lerp(-.10, 0, wokReturn));
      wok.rotation.set(lerp(-.20, 0, wokReturn), 0, 0);

      for (let i = 0; i < spinPieces.length; i++) {
        const p = spinPieces[i];
        const yStart = p.base[1] + .92 + p.jitter * .24;
        const drop = gravityDrop(Math.max(0, dt - p.jitter * .04), yStart, p.base[1], {
          g: 18.0,
          v0: 0.45,
          restitution: 0.18,
        });
        p.pos.x = p.base[0];
        p.pos.y = drop.y;
        p.pos.z = p.base[2];
        p._settled = drop.settled;
        p._dropSpin = drop.settled ? 0 : Math.max(0, 1 - dt * 1.8);
      }
      resolveCollisions(spinPieces, { wallY: wokWallY, maxR: 1.38, iterations: 4 });
      for (let i = 0; i < spinPieces.length; i++) {
        const p = spinPieces[i];
        p.mesh.position.set(p.pos.x, p.pos.y, p.pos.z);
        p.mesh.rotation.set(p.rot[0] + p._dropSpin * 1.1, p.rot[1] + p._dropSpin * .7, p.rot[2]);
      }
    }
  }

  function poseFry(t) {
    hideAllSubsets();
    hob.setFlame(1.0, t);
    fryGroup.visible = true;
    oilMat.uniforms.t.value = t;
    oilMat.uniforms.agitation.value = 0.45 + 0.55 * ease(12.60, 13.30, t);

    const cooked = ease(12.60, 14.95, t);
    const isClawMacro = t >= 13.20 && t < 14.05;
    const spatSweep = clamp((t - 14.08) / .85);
    const pinchClose = ease(15.08, 15.22, t);
    const pinchLift = ease(15.22, 15.58, t) * (1 - ease(15.74, 15.92, t));
    const spiderIn = ease(15.92, 16.20, t);
    const spiderLift = ease(16.20, 16.68, t);
    const spiderExit = ease(17.12, 17.32, t);

    // Upright ~60-deg red-and-white hero claw macro jutting cleanly out of dense white foam (13.20-14.05s)
    heroFryClaw.root.visible = isClawMacro;
    if (isClawMacro) {
      const bob = Math.sin((t - 13.20) * 14) * .020;
      heroFryClaw.root.scale.setScalar(1.24);
      heroFryClaw.root.position.set(0, .50 + bob, .14);
      heroFryClaw.root.rotation.set(-.58, -.78, .66);
    }

    for (let i = 0; i < fryQuarters.length; i++) {
      const q = fryQuarters[i];
      q.root.visible = !(isClawMacro && i === 0);
      q.root.scale.setScalar(i === 0 && t >= 15.05 && t < 15.92 ? 1.12 : .86 + (i % 3) * .06);
      q.setState({ starch: 1 - cooked * .72, cooked: .32 + .68 * cooked, sauce: cooked * .28 });

      let px = q.base[0], py = q.base[1], pz = q.base[2];
      let rx = 0, ry = i * 1.1, rz = 0;

      if (spatSweep > 0 && spatSweep < 1) {
        py += Math.sin(spatSweep * Math.PI) * .20;
        rx += Math.sin(spatSweep * Math.PI) * .55;
      }

      // Centered chopstick lift: piece 0 clamped cleanly at center (x = 0.0)
      const tipX = lerp(1.20, 0.0, ease(15.05, 15.24, t));
      const tipY = lerp(.96, .42, ease(15.05, 15.24, t)) + pinchLift * .56;
      const tipZ = lerp(.24, .14, ease(15.05, 15.24, t));
      if (i === 0 && t >= 15.22 && t < 15.92 && pinchLift > 0.01) {
        px = tipX;
        py = tipY - .04;
        pz = tipZ;
        rx = -.25 * pinchLift;
        rz = -.14 * pinchLift;
      }

      if (t >= 16.20) {
        const ringA = (i * TAU) / 12;
        const rRad = i < 7 ? .34 : .14;
        px = lerp(px, Math.cos(ringA) * rRad, spiderLift) + spiderExit * 2.2;
        py = lerp(py, .96 + (i >= 7 ? .10 : 0), spiderLift) + spiderExit * .45;
        pz = lerp(pz, Math.sin(ringA) * rRad, spiderLift);
      }
      q.root.position.set(px, py, pz);
      q.root.rotation.set(rx, ry, rz);
    }

    // Localized crisp white foam rings around submerged pieces (and dense ring around upright hero claw!)
    let bCount = 0;
    const bubbleIntensity = t < 16.20 ? 0.90 : 0.40;
    for (const b of bubbleSeeds) {
      if (isClawMacro) {
        const pop = Math.sin(t * 14 + b.phase);
        if (pop > -.2) {
          const r = .16 + (b.crabIdx % 3) * .09;
          dummy.position.set(Math.cos(b.ringAngle) * r, .33 + .035 * Math.max(0, pop), Math.sin(b.ringAngle) * r);
          dummy.scale.setScalar(b.s * 1.15);
          dummy.updateMatrix();
          fryBubbles.setMatrixAt(bCount++, dummy.matrix);
        }
        continue;
      }
      const targetCrab = fryQuarters[b.crabIdx];
      if (!targetCrab.root.visible || targetCrab.root.position.y > 0.45) continue;
      const pop = Math.sin(t * 11 + b.phase);
      if (pop > -.15) {
        dummy.position.set(
          targetCrab.root.position.x + Math.cos(b.ringAngle) * b.ringRadius,
          .33 + .028 * Math.max(0, pop),
          targetCrab.root.position.z + Math.sin(b.ringAngle) * b.ringRadius,
        );
        dummy.scale.setScalar(b.s * bubbleIntensity * (.55 + .55 * Math.max(0, pop)));
        dummy.updateMatrix();
        fryBubbles.setMatrixAt(bCount++, dummy.matrix);
      }
    }
    fryBubbles.count = bCount;
    fryBubbles.instanceMatrix.needsUpdate = true;

    frySpatula.visible = t >= 14.08 && t <= 15.05;
    if (frySpatula.visible) {
      const u = clamp((t - 14.08) / .95);
      const lift = Math.sin(u * Math.PI);
      frySpatula.position.set(lerp(-.95, .45, u), 1.50 - .62 * lift, .10);
      frySpatula.rotation.set(0, -.4 + .8 * u, .22);
    }

    // Centered chopstick clamp on opposite faces of crab piece 0
    frySticks.root.visible = t >= 15.05 && t <= 15.92;
    if (frySticks.root.visible) {
      const approach = ease(15.05, 15.24, t);
      const tx = lerp(1.20, 0.0, approach);
      const ty = lerp(1.55, 1.00, approach) + pinchLift * .54;
      const tz = lerp(.24, .14, approach);
      frySticks.root.position.set(tx, ty, tz);
      frySticks.root.rotation.set(0, -.18, -.26);
      frySticks.setPinch(lerp(.16, .045, pinchClose * (1 - ease(15.80, 15.92, t))));
    }

    // Hold fine-mesh wire spider centered & draining cleanly through 17.12s (Ref sync), exit by 17.32s
    frySpider.visible = t >= 15.92 && t < 17.32;
    if (frySpider.visible) {
      frySpider.position.set(lerp(1.65, 0, spiderIn) + spiderExit * 2.2, lerp(1.68, .82, spiderIn) + spiderLift * .68 + spiderExit * .45, 0);
      frySpider.rotation.z = lerp(-.25, 0, spiderIn);
    }

    oilDrips.visible = (spiderLift > .25 && spiderExit < .8) || pinchLift > .45;
    if (oilDrips.visible) {
      for (let i = 0; i < 14; i++) {
        const u = ((t * 2.4 + i * .16) % 1);
        const cx = pinchLift > .45 ? .02 + ((i % 3) - 1) * .05 : ((i % 5) - 2) * .14 + spiderExit * 2.2;
        const cz = pinchLift > .45 ? .14 : ((Math.floor(i / 5)) - 1) * .16;
        dummy.position.set(cx, lerp(1.36, .86, u * u), cz);
        dummy.scale.set(1, 1.4, 1);
        dummy.updateMatrix();
        oilDrips.setMatrixAt(i, dummy.matrix);
      }
      oilDrips.instanceMatrix.needsUpdate = true;
    }
  }

  function poseSauce(t) {
    hideAllSubsets();
    hob.setFlame(.50, t);
    sauceGroup.visible = true;

    // Begin pour right at 17.33s (Ref sync), melt & bloom 18.42 - 20.85s
    const pourStart = ease(17.40, 18.30, t);
    const melt = ease(18.42, 19.25, t);
    const bloom = ease(18.45, 20.55, t);
    emulsionMat.uniforms.t.value = t;
    emulsionMat.uniforms.bloom.value = bloom;
    emulsionMat.uniforms.swirl.value = ease(18.45, 20.75, t);

    const discScale = lerp(.02, .42, melt) + lerp(0, .64, bloom);
    emulsionDisc.visible = melt > .04;
    emulsionDisc.scale.set(discScale, 1, discScale);

    pasteDollops.pose(t, melt);

    const bowlIn = ease(17.30, 17.46, t);
    const bowlOut = ease(18.36, 18.78, t);
    sauceBowl.visible = t >= 17.30 && t < 18.80;
    if (sauceBowl.visible) {
      sauceBowl.position.set(lerp(-.92, -.52, bowlIn) - bowlOut * 1.15, lerp(1.34, 1.24, bowlIn) + bowlOut * .45, .06);
      const tilt = (0.45 + 0.55 * ease(17.33, 17.60, t)) * (1 - bowlOut);
      sauceBowl.rotation.set(.14 * tilt, 0, -.92 * tilt);
      sauceBowl.updateMatrix();
      const bowlRemain = Math.max(0.05, 1 - pourStart);
      bowlPaste.visible = bowlRemain > .08;
      bowlPaste.scale.y = bowlRemain;
      bowlPaste.position.x = .10 * pourStart;
    }

    // Continuous thick glossy amber ribbon from inside lip over rim fold down onto rising coil
    sauceRibbon.item.visible = t >= 17.33 && t <= 18.40;
    if (sauceRibbon.item.visible) {
      const spiralA = (t - 17.33) * 14.0;
      const spiralR = .07 * (1 - pourStart * .5);
      const topCut = ease(18.24, 18.40, t);
      const insideStart = v(.32, .26, .02).applyMatrix4(sauceBowl.matrix);
      const lipEdge = v(.58, .44, .03).applyMatrix4(sauceBowl.matrix);
      const foldMid = v(lipEdge.x + .10, lipEdge.y - .18, lipEdge.z * .5 + .03);
      const lowCoil = v(Math.cos(spiralA) * spiralR, .66 + pourStart * .10, Math.sin(spiralA) * spiralR);
      sauceRibbon.poseCurve([insideStart, lipEdge, foldMid, lowCoil], .35, topCut, 1.0);
    }

    // Spatula rests right behind rim lip pushing paste over the edge cleanly
    sauceSpatula.visible = t >= 17.33;
    if (sauceSpatula.visible) {
      if (t < 18.36) {
        const scrape = clamp((t - 17.35) / .88);
        const sp = v(lerp(.22, .48, scrape), lerp(.26, .46, scrape), .02).applyMatrix4(sauceBowl.matrix);
        sauceSpatula.position.set(sp.x, sp.y + .06, sp.z + .04);
        sauceSpatula.rotation.set(0, Math.PI - .2, -.62);
      } else {
        const spatIn = ease(18.36, 18.65, t);
        const spatOut = ease(20.55, 20.88, t);
        const angle = (t - 18.36) * 4.8;
        const rad = .44 * spatIn * (1 - spatOut);
        sauceSpatula.position.set(Math.cos(angle) * rad, lerp(1.55, .74, spatIn) + spatOut * 1.05, Math.sin(angle) * rad);
        sauceSpatula.rotation.set(0, Math.PI - .35, -.28);
      }
    }

    let bCount = 0;
    if (bloom > .08) {
      for (const b of sauceSeeds) {
        const pop = Math.sin(t * 8 + b.phase);
        if (pop > -.2) {
          const r = b.r * discScale;
          dummy.position.set(Math.cos(b.a) * r, .125 + .025 * Math.max(0, pop), Math.sin(b.a) * r);
          dummy.scale.setScalar(b.s * bloom * .88);
          dummy.updateMatrix();
          sauceBubbles.setMatrixAt(bCount++, dummy.matrix);
        }
      }
    }
    sauceBubbles.count = bCount;
    sauceBubbles.instanceMatrix.needsUpdate = true;
  }

  function poseToss(t) {
    hideAllSubsets();
    hob.setFlame(.85, t);
    tossGroup.visible = true;
    tossEmulsionMat.uniforms.t.value = t;
    tossEmulsionMat.uniforms.swirl.value = 1;

    const sauceCoat = ease(22.25, 24.55, t);
    const puddleScale = lerp(1.0, .38, sauceCoat);
    tossDisc.visible = true;
    tossDisc.scale.set(puddleScale, 1, puddleScale);
    tossDisc.position.y = lerp(0, -.025, sauceCoat);

    let tbCount = 0;
    const bubbleScale = 1 - sauceCoat * .78;
    for (const b of tossSeeds) {
      const pop = Math.sin(t * 9 + b.phase);
      if (pop > -.2) {
        const r = b.r * puddleScale;
        dummy.position.set(Math.cos(b.a) * r, .125 + .022 * Math.max(0, pop), Math.sin(b.a) * r);
        dummy.scale.setScalar(b.s * bubbleScale * .92);
        dummy.updateMatrix();
        tossBubbles.setMatrixAt(tbCount++, dummy.matrix);
      }
    }
    tossBubbles.count = tbCount;
    tossBubbles.instanceMatrix.needsUpdate = true;

    // 4 high-arc forward-flick wok tosses launched at 2x vertical impulse
    const toss = wokTossState(t, [22.25, 22.90, 23.55, 24.20], 0.62);
    wok.position.set(0, .54 + toss.wokY, toss.wokZ);
    wok.rotation.x = toss.wokPitch;

    const cbIn = ease(21.18, 21.40, t);
    const cbOut = ease(21.82, 22.08, t);
    cakeBowl.visible = t >= 21.18 && t <= 22.10;
    if (cakeBowl.visible) {
      cakeBowl.position.set(lerp(2.2, 1.18, cbIn) + cbOut * 1.1, lerp(2.0, 1.75, cbIn) + cbOut * .4, .10);
      cakeBowl.rotation.z = .68 * ease(21.35, 21.68, t) * (1 - cbOut);
    }

    setCrabState(tossCakeMat, { sauce: .12 + sauceCoat * .84 });
    for (const item of tossItems) {
      const vis = t >= item.dropAt;
      item.mesh.visible = vis;
      item.active = vis;
      if (!vis) continue;
      if (item.kind === 'crab') item.q.setState({ cooked: 1, sauce: .20 + .78 * sauceCoat });

      const dropU = clamp((t - item.dropAt) / .34);
      const startX = item.kind === 'crab' ? -.65 : item.kind === 'cake' ? .68 : item.base[0];
      const startZ = item.kind === 'cake' ? .08 : item.base[2];
      const wave = toss.active ? wavePieceOffset(item.base[2], toss.u, item.jitter) : { dy: 0, dz: 0, spread: 0, tumble: 0 };

      item.pos.x = lerp(startX, item.base[0], dropU) * (1 + (wave.spread ?? 0));
      item.pos.y = lerp(1.42, item.base[1], dropU) + wave.dy;
      item.pos.z = lerp(startZ, item.base[2], dropU) * (1 + (wave.spread ?? 0) * .7) + wave.dz;
      item._tumble = wave.tumble;
    }

    resolveCollisions(tossItems, { wallY: wokWallY, maxR: 1.44, iterations: 4 });

    for (const item of tossItems) {
      if (!item.active) continue;
      item.mesh.position.set(item.pos.x, item.pos.y, item.pos.z);
      item.mesh.rotation.set(
        item.rot[0] + (item._tumble ?? 0),
        item.rot[1] + (item._tumble ?? 0) * .35,
        item.rot[2],
      );
    }

    // Wooden spatula sweeps strictly along wokWallY(r) UNDERNEATH the food mass
    tossSpatula.visible = t >= 22.80;
    if (tossSpatula.visible) {
      const su = clamp((t - 22.80) / 2.05);
      const sweep = Math.sin(su * Math.PI * 3);
      const rx = .25 * sweep;
      const rz = .30;
      const wy = wokWallY(Math.hypot(rx, rz)) + .02;
      tossSpatula.position.set(rx + .45, wy + .08, rz);
      tossSpatula.rotation.set(0, -.25 + .45 * sweep, .28);
    }
  }

  return {
    spin: { root: cookRoot, pose: poseSpin },
    fry: { root: cookRoot, pose: poseFry },
    sauce: { root: cookRoot, pose: poseSauce },
    toss: { root: cookRoot, pose: poseToss },
  };
}
