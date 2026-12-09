import * as T from 'three';
import { setOutlineGroup } from '../pixel.mjs';
import {
  C, group, box, lathe, rng, v,
  crabPaint, setCrabState,
  makeCrabQuarter, makeWholeCrab, makeRiceCake, makeScallion,
  makeSplitCrabPair, makeChopsticks, makeMatchaGlass, makeBottleSpout,
  makeCurvedPlateBrand, makeRibbon,
} from './models.mjs';
import { handSnap } from './physics.mjs';
import { DURATION, TAU, clamp, lerp, ease } from './timeline.mjs';

export function makeFinish(scene, branding, envControl = null) {
  const root = group(scene);

  const plateGroup = group(root, -.34, .02, .22);
  const plateProfile = [
    [0, 0], [.92, 0], [1.04, .03], [1.34, .055], [1.66, .20], [1.76, .30],
    [1.72, .33], [1.66, .325], [1.34, .195], [1.10, .148], [0, .145],
  ];
  lathe(plateGroup, plateProfile, C.dark, false, 48);
  lathe(plateGroup, [[1.66, .325], [1.72, .33], [1.76, .30], [1.72, .27]], C.slate, true, 48);
  setOutlineGroup(plateGroup);
  if (branding) {
    makeCurvedPlateBrand(plateGroup, branding);
  }

  // Tall 3-layer conical heaped platter
  const mound = group(plateGroup, 0, .15, -.05);
  const mRand = rng(612);
  const moundMats = [];
  for (let i = 0; i < 20; i++) {
    const q = makeCrabQuarter(mound, { side: i % 2 ? 1 : -1, isClaw: i < 9 });
    q.setState({ cooked: 1, sauce: .95 });
    moundMats.push(q.shellMat, q.meatMat);
    q.root.scale.setScalar(.88 + (i % 3) * .06);
    const layer = i < 10 ? 0 : i < 16 ? 1 : 2;
    const countInLayer = layer === 0 ? 10 : layer === 1 ? 6 : 4;
    const idx = layer === 0 ? i : layer === 1 ? i - 10 : i - 16;
    const a = (idx * TAU) / countInLayer + layer * .42;
    const r = layer === 0 ? .72 : layer === 1 ? .46 : .22;
    q.root.position.set(Math.cos(a) * r, .06 + layer * .22, Math.sin(a) * r * .88);
    q.root.rotation.set(.24 * (mRand() - .5), a + 1.0, .25 * (mRand() - .5));
  }
  const cakeMat = crabPaint(C.cakeWhite, .38, .65);
  setCrabState(cakeMat, { sauce: .94 });
  moundMats.push(cakeMat);
  for (let i = 0; i < 18; i++) {
    const rc = makeRiceCake(mound, cakeMat);
    rc.root.scale.setScalar(.94);
    const a = (i * TAU) / 9 + (i >= 9 ? .45 : 0);
    const r = i < 9 ? .66 : .38;
    rc.root.position.set(Math.cos(a) * r, .22 + (i % 3) * .15, Math.sin(a) * r * .82);
    rc.root.rotation.set(.28 * (mRand() - .5), a + .4, .24 * (mRand() - .5));
  }
  for (let i = 0; i < 20; i++) {
    const sc = makeScallion(mound, false);
    const a = (i * TAU) / 20;
    const r = .20 + (i % 4) * .17;
    sc.position.set(Math.cos(a) * r, .38 + (i % 3) * .14, Math.sin(a) * r * .85);
    sc.rotation.set(0, a + .8, .28 * (i % 2 ? 1 : -1));
  }
  const heroShell = makeWholeCrab(mound, { cooked: true, tied: false, scale: .88 });
  moundMats.push(heroShell.shellMat, heroShell.oliveMat, heroShell.bodyMat);
  heroShell.root.position.set(-.04, .64, -.10);
  heroShell.root.rotation.set(.32, .20, -.08);

  function setMoundDim(d = 0) {
    for (const m of moundMats) setCrabState(m, { dim: d });
  }

  // Delicate small pixel steam wisps (never oversized solid circles)
  const steamGeo = new T.SphereGeometry(.032, 7, 5);
  const steamMat = new T.ShaderMaterial({
    vertexShader: 'void main(){gl_Position=projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.);}',
    fragmentShader: 'void main(){gl_FragColor=vec4(.98,.96,.90,1.);}',
  });
  const steam = new T.InstancedMesh(steamGeo, steamMat, 12);
  steam.frustumCulled = false;
  steam.layers.set(1);
  plateGroup.add(steam);
  const dummy = new T.Object3D();

  const rest = group(root, 1.28, .02, 1.02);
  box(rest, C.woodMid, 0, .035, 0, .40, .06, .12);
  setOutlineGroup(rest);
  const restSticks = makeChopsticks(rest, C.woodDark);
  restSticks.root.scale.setScalar(.72);
  restSticks.root.position.set(-.34, .085, .28);
  restSticks.root.rotation.y = .68;

  const glass = makeMatchaGlass(root, branding);
  glass.root.position.set(1.48, .02, -.52);

  // Tilted glass bottle spout for iced matcha pour (27.50-29.42s)
  const bottleSpout = makeBottleSpout(root);
  bottleSpout.visible = false;

  // Hero cracked curved pincer claw + dynamic white meat strands (used in BOTH intro 0:00 and payoff 26:00)
  const splitPair = makeSplitCrabPair(root);
  const splitBase = v(-.32, 1.28, .50);

  const matchaStream = makeRibbon(root, C.matchaBright, .052);
  const splashMat = new T.ShaderMaterial({
    vertexShader: 'void main(){gl_Position=projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.);}',
    fragmentShader: 'void main(){gl_FragColor=vec4(.72,.85,.54,1.);}',
  });
  const splashes = new T.InstancedMesh(new T.SphereGeometry(.022, 6, 5), splashMat, 18);
  splashes.frustumCulled = false;
  splashes.layers.set(1);
  root.add(splashes);

  function poseSteam(t) {
    const cycle = (t / DURATION) * 8;
    for (let i = 0; i < 12; i++) {
      const u = (cycle + i / 12) % 1;
      const a = (i * TAU) / 12;
      const rad = .22 + .18 * u;
      dummy.position.set(
        Math.cos(a + u * 1.4) * rad,
        .92 + u * .86,
        Math.sin(a + u * 1.4) * rad * .8,
      );
      const s = Math.sin(u * Math.PI) * (.50 + .32 * (i % 2));
      dummy.scale.setScalar(s);
      dummy.updateMatrix();
      steam.setMatrixAt(i, dummy.matrix);
    }
    steam.instanceMatrix.needsUpdate = true;
  }

  function setStrandsVisible(vis) {
    for (const s of splitPair.strands) s.visible = vis;
  }

  function poseClawCrack(centerPos, crackU, scale = 1.0, { baseTilt = 0.42, yaw = 0, pitch = 0 } = {}) {
    const sepX = (.008 + crackU * .135) * scale;
    const sepY = crackU * .072 * scale;
    const tilt = crackU * .26;
    splitPair.left.scale.setScalar(scale);
    splitPair.right.scale.setScalar(scale);
    splitPair.left.position.set(centerPos.x - sepX, centerPos.y + sepY, centerPos.z);
    splitPair.left.rotation.set(.10 + pitch, yaw + .14 * crackU, baseTilt + tilt);
    splitPair.right.position.set(centerPos.x + sepX, centerPos.y - sepY, centerPos.z);
    splitPair.right.rotation.set(.10 + pitch, yaw - .14 * crackU, baseTilt - tilt);

    const strandActive = crackU > 0.04 && crackU < 0.92;
    setStrandsVisible(strandActive);
    if (strandActive) {
      const span = Math.max(.03, sepX * 1.85);
      for (let i = 0; i < splitPair.strands.length; i++) {
        const s = splitPair.strands[i];
        const snapOuter = (i >= 2 && crackU > 0.65) || i === 3;
        s.visible = !snapOuter;
        if (!s.visible) continue;
        const offY = ((i % 2) - .5) * .038 * scale;
        const offZ = (Math.floor(i / 2) - .5) * .045 * scale;
        s.position.set(centerPos.x, centerPos.y + offY, centerPos.z + offZ);
        s.rotation.set(0, yaw * .5, -0.35);
        s.scale.set(span, Math.max(.25, 1 - crackU * .50) * scale, Math.max(.25, 1 - crackU * .50) * scale);
      }
    }
  }

  function poseHero(t) {
    plateGroup.visible = true;
    rest.visible = false;
    glass.root.visible = true;
    envControl?.setPropsVisible(true);
    bottleSpout.visible = false;
    matchaStream.item.visible = false;
    splashes.visible = false;
    steam.visible = true;
    glass.setFill(1.0, (t / DURATION) * TAU * 4);
    poseSteam(t);

    // Upright/diagonal hero claw centered over warm-dimmed cooked crab plate (0.00 matches 32.00 wrap!)
    const introPos = v(-.18, .96, 1.10);
    setMoundDim(t < 1.55 ? 0.50 + 0.25 * Math.sin(clamp(t / 1.55) * Math.PI) : t >= 31.40 ? lerp(0, 0.50, ease(31.40, 32.00, t)) : 0);

    if (t < 1.55) {
      splitPair.left.visible = true;
      splitPair.right.visible = true;
      const crack = t < 0.10 ? 0 : handSnap(clamp((t - 0.10) / .82)) * 0.75;
      const exitDrop = ease(1.15, 1.55, t) * .62;
      poseClawCrack(v(introPos.x, introPos.y - exitDrop, introPos.z), crack, 1.24, { baseTilt: 0.44 });
    } else if (t >= 31.40) {
      // Intact claw rises smoothly from plate to match t=0 pose (1.24 scale, 0.50 warm dim) seamlessly!
      const rise = ease(31.40, 32.00, t);
      splitPair.left.visible = true;
      splitPair.right.visible = true;
      poseClawCrack(v(introPos.x, lerp(.68, introPos.y, rise), lerp(.75, introPos.z, rise)), 0, lerp(1.00, 1.24, rise), { baseTilt: 0.44 });
    } else {
      splitPair.left.visible = false;
      splitPair.right.visible = false;
      setStrandsVisible(false);
    }
  }

  function posePayoff(t) {
    const isDrinkShot = t >= 27.50;
    // Isolate sunlit goldfish glass shot cleanly at 27.50s
    plateGroup.visible = !isDrinkShot;
    rest.visible = !isDrinkShot;
    glass.root.visible = true;
    envControl?.setPropsVisible(!isDrinkShot);
    steam.visible = !isDrinkShot;
    setMoundDim(isDrinkShot ? 0 : 0.72);
    if (steam.visible) poseSteam(t);

    // 1. Living hero cracked claw hold centered vertically between HUD and bottom for entire 24.90 - 27.50s
    const tearVis = !isDrinkShot;
    splitPair.left.visible = tearVis;
    splitPair.right.visible = tearVis;
    if (tearVis) {
      const holdPos = v(-.18, 1.06, .92);
      const rise = ease(24.90, 25.18, t);
      const initialCrack = handSnap(clamp((t - 25.15) / .55)) * 0.64;
      const livePull = ease(25.70, 27.50, t) * 0.16;
      const crack = t < 25.15 ? 0 : Math.min(0.80, initialCrack + livePull);
      const yawOsc = Math.sin((t - 25.50) * 1.9) * 0.10;
      const pitchOsc = Math.cos((t - 25.50) * 1.5) * 0.05;
      const breathY = Math.sin((t - 25.20) * 2.4) * 0.025;
      poseClawCrack(
        v(holdPos.x, lerp(.86, holdPos.y, rise) + breathY, holdPos.z),
        crack,
        1.22,
        { baseTilt: 0.42, yaw: yawOsc, pitch: pitchOsc },
      );
    } else {
      setStrandsVisible(false);
    }

    // 2. Matcha glass pour from left-side bottle opening (27.50s -> 29.42s), steady hold through 30.90s
    const fill = !isDrinkShot ? 0 : ease(27.70, 29.18, t);
    glass.setFill(fill, t);

    const pouring = isDrinkShot && t >= 27.62 && t <= 29.22;
    bottleSpout.visible = isDrinkShot && t >= 27.50 && t <= 29.42;
    if (bottleSpout.visible) {
      const spIn = ease(27.50, 27.64, t);
      const spOut = ease(29.15, 29.42, t);
      bottleSpout.position.set(
        lerp(0.42, 0.65, spIn) - spOut * 0.42,
        lerp(1.42, 1.35, spIn) + spOut * 0.22,
        -.52,
      );
      bottleSpout.rotation.set(0, 0, lerp(-1.25, -1.85, spIn) + spOut * 0.68);
      bottleSpout.updateMatrixWorld(true);
    }

    matchaStream.item.visible = pouring;
    splashes.visible = pouring && t >= 27.70;
    if (pouring) {
      const botCut = ease(27.62, 27.74, t);
      const topCut = ease(29.08, 29.22, t);
      const targetX = 1.48;
      const targetY = .14 + fill * .70;
      const lipWorld = v(0.045, 0.675, 0).applyMatrix4(bottleSpout.matrixWorld);
      const neckDir = v(0, 1, 0).transformDirection(bottleSpout.matrixWorld).normalize();
      const p0 = lipWorld;
      const p1 = lipWorld.clone().addScaledVector(neckDir, 0.09).add(v(0, -0.02, 0));
      const p2 = v(lerp(p1.x, targetX, 0.68), lerp(p1.y, targetY, 0.36), -.52);
      const p3 = v(targetX, targetY, -.52);
      matchaStream.poseCurve([p0, p1, p2, p3], 0.30, topCut, botCut);
      for (let i = 0; i < 18; i++) {
        const u = ((t * 3.8 + i * .12) % 1);
        const a = (i * TAU) / 18 + t * 2.2;
        const r = .05 + u * .23;
        dummy.position.set(
          1.48 + Math.cos(a) * r,
          .02 + targetY + Math.sin(u * Math.PI) * .15,
          -.52 + Math.sin(a) * r,
        );
        dummy.scale.setScalar(Math.sin(u * Math.PI));
        dummy.updateMatrix();
        splashes.setMatrixAt(i, dummy.matrix);
      }
      splashes.instanceMatrix.needsUpdate = true;
    }
  }

  return {
    hero: { root, pose: poseHero },
    payoff: { root, pose: posePayoff },
  };
}
