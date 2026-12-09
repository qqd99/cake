import * as T from 'three';
import { setOutlineGroup } from '../pixel.mjs';
import {
  C, group, box, slab, lathe, rng, wokPaint,
  makeWholeCrab, makeCrabHalf, makeCrabQuarter, makeShears,
} from './models.mjs';
import { handSnap, bowlWallY, wokWallY, gravityDrop, resolveCollisions, clampVesselAboveFloor } from './physics.mjs';
import { clamp, lerp, ease } from './timeline.mjs';

export function makePrep(scene, branding) {
  // === STATION 1: PREP (4.80 - 9.90s) ===
  const prepRoot = group(scene);

  const board = group(prepRoot, 0, 0, .12);
  const boardMesh = slab(board, C.woodMid, 3.80, 2.90, .20, .03, .16, null, .02);
  setOutlineGroup(boardMesh);
  const grainRand = rng(211);
  for (let i = 0; i < 20; i++) {
    box(
      board,
      i % 3 === 0 ? C.weave : C.woodLight,
      (grainRand() - .5) * 3.2,
      .212,
      (grainRand() - .5) * 2.3,
      .24 + grainRand() * .44,
      .002,
      .015 + grainRand() * .014,
      true,
    );
  }
  let plaque = null;
  if (branding) {
    plaque = branding.makePlate({ width: 1.04, surface: 'metal' });
    plaque.position.set(-.06, .216, .88);
    plaque.rotation.x = -Math.PI / 2;
    board.add(plaque);
  }

  // Brushed metal tray starting dead-center holding 4 welded-leg swimming crabs
  const tray = group(prepRoot, 0, .03, 0);
  slab(tray, C.paper, 1.95, 3.10, .14, 0, .05, null, .01);
  slab(tray, C.cream, 1.95, 3.10, .14, .05, .14, [1.77, 2.92, .10], .008);
  setOutlineGroup(tray);

  const trayCrabs = [];
  for (let i = 0; i < 4; i++) {
    const crab = makeWholeCrab(tray, { tied: true, detachable: i === 2, scale: .78 });
    crab.root.position.set(0, .065, -.90 + i * .60);
    trayCrabs.push(crab);
  }

  // Active crab on cutting board (scaled comfortably to 55-65% screen width)
  const activeCrab = makeWholeCrab(prepRoot, { tied: false, detachable: true, scale: .92 });
  activeCrab.root.position.set(-.06, .21, .02);

  // Two distinct solid halves (for 8.35 - 9.45s two-stage cut: 1 -> 2 -> 4)
  const halfL = makeCrabHalf(prepRoot, -1);
  const halfR = makeCrabHalf(prepRoot, 1);
  halfL.root.scale.setScalar(.92);
  halfR.root.scale.setScalar(.92);
  halfL.root.visible = false;
  halfR.root.visible = false;

  // 4 distinct crab quarters grouped tightly in center 60% (no empty center void!)
  const quarterSlots = [
    { x: -.21, z: .16, side: -1, isClaw: true, rotY: .16 },
    { x: .20, z: .15, side: 1, isClaw: true, rotY: -.18 },
    { x: -.20, z: -.16, side: -1, isClaw: false, rotY: -.14 },
    { x: .21, z: -.15, side: 1, isClaw: false, rotY: .16 },
  ];
  const quarters = quarterSlots.map(slot => {
    const q = makeCrabQuarter(prepRoot, { side: slot.side, isClaw: slot.isClaw });
    q.root.scale.setScalar(.92);
    q.root.visible = false;
    return { ...q, slot };
  });

  const shears = makeShears(prepRoot);

  // === STATION 2: COAT (9.90 - 12.60s) ===
  const coatRoot = group(scene);
  const bowlGroup = group(coatRoot, 0, .04, .08);
  const bowlProfile = [
    [0, 0], [.58, 0], [.82, .08], [1.14, .36], [1.30, .74],
    [1.26, .78], [1.19, .75], [1.04, .41], [.76, .14], [.52, .08], [0, .075],
  ];
  lathe(bowlGroup, bowlProfile, C.ivory, false, 40);
  lathe(bowlGroup, [[1.19, .75], [1.26, .78], [1.28, .74], [1.24, .70]], C.steel, true, 40);
  setOutlineGroup(bowlGroup);

  // Target black wok appearing on right at 11.90-12.58s so bowl pours coated crab into wok (Ref 12.0s)
  const coatWok = group(coatRoot, 1.32, .06, .08);
  lathe(coatWok, [
    [0, 0], [.58, 0], [1.08, .12], [1.46, .34], [1.66, .58],
    [1.62, .62], [1.38, .37], [1.02, .16], [.54, .06], [0, .06],
  ], wokPaint(), true, 40);
  lathe(coatWok, [[1.62, .62], [1.66, .58], [1.68, .62], [1.64, .65]], C.wokRim, false, 40);
  setOutlineGroup(coatWok);
  coatWok.visible = false;

  // 12 larger proportionate crab quarters parented to coatRoot (world-transformed cleanly across toss & dump)
  const coatRand = rng(641);
  const bowlQuarters = Array.from({ length: 12 }, (_, idx) => {
    const side = idx % 2 ? 1 : -1;
    const isClaw = idx < 5;
    const q = makeCrabQuarter(coatRoot, { side, isClaw });
    const baseScale = 1.16 + (idx % 3) * .06;
    q.root.scale.setScalar(baseScale);
    const layer = idx < 7 ? 0 : 1;
    const a = (idx * Math.PI * 2) / (layer === 0 ? 7 : 5) + layer * .48;
    const r = layer === 0 ? .58 : .26;
    const wRad = layer === 0 ? .66 : .28;
    const wAngle = (idx * Math.PI * 2) / (layer === 0 ? 7 : 5) + layer * .55;
    q.base = [Math.cos(a) * r, .16 + layer * .20, Math.sin(a) * r * .90];
    q.rot = [.22 * (coatRand() - .5), a + 1.1, .24 * side];
    q.baseScale = baseScale;
    q.wokLayer = layer;
    q.wokTarget = [Math.cos(wAngle) * wRad, 0, Math.sin(wAngle) * wRad * .88];
    q.pos = { x: 0, y: 0, z: 0 };
    q.radius = 0.25;
    q.active = true;
    return q;
  });
  const tmpVec = new T.Vector3();
  const tmpQuat = new T.Quaternion();
  const tmpEuler = new T.Euler();

  const grainGeo = new T.IcosahedronGeometry(.028, 0);
  const starchMat = new T.ShaderMaterial({
    vertexShader: 'void main(){gl_Position=projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.);}',
    fragmentShader: 'void main(){gl_FragColor=vec4(.98,.96,.90,1.);}',
  });
  const starchCount = 128;
  const starchMesh = new T.InstancedMesh(grainGeo, starchMat, starchCount);
  starchMesh.frustumCulled = false;
  starchMesh.layers.set(1);
  coatRoot.add(starchMesh);
  const starchRand = rng(733);
  const starchSeeds = Array.from({ length: starchCount }, () => ({
    x: (starchRand() - .5) * 1.15,
    z: (starchRand() - .5) * 1.05,
    delay: starchRand() * .55,
    speed: 1.55 + starchRand() * .65,
    scale: .65 + starchRand() * .65,
  }));
  const dummy = new T.Object3D();

  function posePrep(t) {
    if (plaque) plaque.visible = t >= 5.35;
    // 4.33 - 5.55s: Tray starts locked dead-center; crab lifts cleanly centered without oversizing
    const trayRecede = ease(4.95, 5.45, t);
    tray.position.x = lerp(0.0, 2.75, trayRecede);

    const crabOnTray = t < 4.78;
    trayCrabs[2].root.visible = crabOnTray;
    const isWhole = !crabOnTray && t < 8.35;
    activeCrab.root.visible = isWhole;

    if (!crabOnTray && isWhole) {
      const liftU = clamp((t - 4.78) / .68);
      const upFirst = ease(0.0, 0.45, liftU);
      const moveCenter = ease(0.25, 1.0, liftU);
      const dropBoard = ease(0.62, 1.0, liftU);
      activeCrab.root.scale.setScalar(lerp(.78, .92, upFirst));
      activeCrab.root.position.set(
        lerp(0.0, -.06, moveCenter),
        lerp(.09, .46, upFirst) - lerp(0, .25, dropBoard),
        lerp(.30, .02, moveCenter),
      );
      activeCrab.root.rotation.set(
        .12 * Math.sin(liftU * Math.PI),
        lerp(0, .05, liftU),
        -.18 * Math.sin(liftU * Math.PI),
      );
    }

    // 5.65 - 7.15s: Carapace hinges open from rear pivot with resistance tug
    const tugU = clamp((t - 5.65) / .82);
    const peelSnap = handSnap(tugU);
    const capMove = ease(6.40, 7.08, t);
    activeCrab.carapace.visible = isWhole;
    if (isWhole) {
      activeCrab.carapace.position.set(
        lerp(0, -1.16, capMove),
        lerp(.105, .36, clamp(peelSnap)) - lerp(0, .27, ease(6.72, 7.08, t)),
        lerp(0, -.84, capMove),
      );
      activeCrab.carapace.rotation.x = -.68 * clamp(peelSnap) * (1 - capMove * .65);
      activeCrab.carapace.rotation.z = .28 * capMove;
    }

    // Gills & mouth trimmed cleanly at 7.25s, 7.55s, 7.85s
    const gillLOut = ease(7.25, 7.52, t);
    const gillROut = ease(7.55, 7.82, t);
    const mouthOut = ease(7.85, 8.10, t);
    activeCrab.gills[0].visible = isWhole && t < 7.54;
    activeCrab.gills[1].visible = isWhole && t < 7.84;
    activeCrab.mouth.visible = isWhole && t < 8.12;
    activeCrab.gills[0].position.set(-.28 - .90 * gillLOut, .112 + .36 * Math.sin(gillLOut * Math.PI), .01 - .55 * gillLOut);
    activeCrab.gills[1].position.set(.28 + .90 * gillROut, .112 + .36 * Math.sin(gillROut * Math.PI), .01 - .55 * gillROut);
    activeCrab.mouth.position.set(0, .100 + .38 * Math.sin(mouthOut * Math.PI), .23 + .75 * mouthOut);

    // Two-stage cut: 8.35s splits body into 2 distinct halves; 9.05s & 9.45s quarter cleanly inside center 60%
    const halfSplit = ease(8.35, 8.75, t);
    const halfSep = .03 + .09 * handSnap(halfSplit);
    halfR.root.visible = t >= 8.35 && t < 9.05;
    halfL.root.visible = t >= 8.35 && t < 9.45;
    if (halfR.root.visible) {
      const rotR = ease(8.78, 9.00, t);
      halfR.root.position.set(-.06 + halfSep, .21, .02);
      halfR.root.rotation.set(0, -.16 * rotR, -.10 * Math.sin(halfSplit * Math.PI));
    }
    if (halfL.root.visible) {
      const rotL = ease(9.12, 9.38, t);
      halfL.root.position.set(-.06 - halfSep, .21, .02);
      halfL.root.rotation.set(0, .16 * rotL, .10 * Math.sin(halfSplit * Math.PI));
    }

    const sepR = handSnap(ease(9.05, 9.40, t));
    const sepL = handSnap(ease(9.45, 9.82, t));
    for (const q of quarters) {
      const isRight = q.slot.side > 0;
      const cutAt = isRight ? 9.05 : 9.45;
      const sep = isRight ? sepR : sepL;
      q.root.visible = t >= cutAt;
      if (q.root.visible) {
        const { x, z, rotY } = q.slot;
        q.root.position.set(-.06 + x * (1 + .12 * sep), .21, .02 + z * (1 + .12 * sep));
        q.root.rotation.y = rotY * sep;
      }
    }

    // Beveled angled shears enter at 7.12s -> snip gills -> bisect half (8.35s) -> quarter right (9.05s) -> quarter left (9.45s)
    const shearsVis = t >= 7.12 && t < 9.90;
    shears.root.visible = shearsVis;
    if (shearsVis) {
      let sx = 1.65, sy = .95, sz = 1.15, ry = -2.3, rz = -.24, angle = .34;
      if (t < 7.25) {
        const u = ease(7.12, 7.25, t);
        sx = lerp(1.65, -.38, u); sy = lerp(.95, .48, u); sz = lerp(1.15, .18, u);
        ry = lerp(-2.3, -1.65, u); angle = .34;
      } else if (t < 7.52) {
        sx = -.38; sy = .48; sz = .18; ry = -1.65;
        angle = .32 * (1 - handSnap((t - 7.24) / .18));
      } else if (t < 7.82) {
        const u = ease(7.50, 7.62, t);
        sx = lerp(-.38, .22, u); sy = .62 + .24 * Math.sin(u * Math.PI); sz = .18; ry = lerp(-1.65, -1.35, u);
        angle = .30 * (1 - handSnap((t - 7.54) / .18));
      } else if (t < 8.12) {
        const u = ease(7.80, 7.90, t);
        sx = lerp(.22, -.08, u); sy = .62 + .24 * Math.sin(u * Math.PI); sz = lerp(.18, .38, u); ry = lerp(-1.35, -1.57, u);
        angle = .30 * (1 - handSnap((t - 7.84) / .18));
      } else if (t < 8.70) {
        const u = ease(8.12, 8.32, t);
        const lift = ease(8.46, 8.68, t);
        sx = -.08; sy = lerp(.56, .48, u) + .36 * lift; sz = lerp(.38, .08, u); ry = -1.57;
        angle = .36 * (1 - clamp(handSnap((t - 8.32) / .18)));
      } else if (t < 9.25) {
        const move = ease(8.70, 8.98, t);
        const lift = ease(9.12, 9.24, t);
        sx = lerp(-.08, .24, move); sy = .84 - .34 * ease(8.94, 9.04, t) + .32 * lift; sz = lerp(.08, .02, move);
        ry = lerp(-1.57, 0.0, move);
        angle = .38 * (1 - clamp(handSnap((t - 9.02) / .16)));
      } else if (t < 9.70) {
        const move = ease(9.25, 9.42, t);
        const exit = ease(9.55, 9.86, t);
        sx = lerp(.24, -.26, move) + 1.8 * exit;
        sy = .82 - .32 * ease(9.38, 9.45, t) + .60 * exit;
        sz = .02 + .9 * exit;
        ry = lerp(0.0, Math.PI, move);
        angle = .38 * (1 - clamp(handSnap((t - 9.42) / .16)));
      } else {
        const exit = ease(9.55, 9.86, t);
        sx = lerp(-.26, 1.85, exit); sy = lerp(.65, 1.35, exit); sz = lerp(.02, 1.05, exit);
        ry = Math.PI; angle = .25;
      }
      shears.root.position.set(sx, sy, sz);
      shears.root.rotation.set(0, ry, rz);
      shears.setAngle(angle);
    }
  }

  function poseCoat(t) {
    const pourActive = t >= 10.00 && t <= 10.78;
    let visibleCount = 0;
    if (pourActive) {
      const localT = t - 10.00;
      for (const s of starchSeeds) {
        const u = localT - s.delay;
        if (u > 0 && u < .52) {
          const y = 1.75 - u * s.speed * 2.6;
          if (y > .26) {
            dummy.position.set(s.x, y, s.z + .08);
            dummy.scale.setScalar(s.scale);
            dummy.rotation.set(u * 4, u * 3, 0);
            dummy.updateMatrix();
            starchMesh.setMatrixAt(visibleCount++, dummy.matrix);
          }
        }
      }
    }
    starchMesh.count = visibleCount;
    starchMesh.instanceMatrix.needsUpdate = true;

    const starchAmount = ease(10.05, 10.88, t);

    // Dip-snap bowl toss impulses at 10.75s and 11.30s, then bowl-tilt dump into wok at 11.95-12.58s
    const impulse = (start) => {
      const u = clamp((t - start) / .52);
      if (u <= 0 || u >= 1) return { bowlY: 0, bowlRotX: 0, pieceY: 0, pieceZ: 0 };
      if (u < 0.25) {
        const p = u / 0.25;
        return { bowlY: -0.07 * Math.sin(p * Math.PI * .5), bowlRotX: 0.10 * p, pieceY: -0.04 * p, pieceZ: 0 };
      }
      const wu = (u - 0.25) / 0.75;
      const snap = Math.sin(wu * Math.PI);
      return {
        bowlY: 0.14 * Math.sin(Math.min(1, wu * 1.4) * Math.PI),
        bowlRotX: -0.18 * Math.sin(Math.min(1, wu * 1.4) * Math.PI),
        pieceY: 0.36 * 4 * wu * (1 - wu),
        pieceZ: -0.14 * snap,
      };
    };
    const imp1 = impulse(10.75);
    const imp2 = impulse(11.30);

    if (t < 11.90) {
      // Tabletop toss: keep wok hidden, clamp bowl above floor, resolve collisions in bowl-local space
      coatWok.visible = false;
      const rotX = imp1.bowlRotX + imp2.bowlRotX;
      const desiredY = 0.04 + imp1.bowlY + imp2.bowlY;
      const safeBowlY = clampVesselAboveFloor(desiredY, rotX, 0, 1.30, 0.02, 0.03);
      bowlGroup.scale.setScalar(1.0);
      bowlGroup.position.set(0, safeBowlY, .08);
      bowlGroup.rotation.set(rotX, 0, 0);
      bowlGroup.updateMatrix();

      for (let i = 0; i < bowlQuarters.length; i++) {
        const q = bowlQuarters[i];
        const launch = (imp1.pieceY + imp2.pieceY) * (.85 + .22 * (i % 3));
        q.pos.x = q.base[0];
        q.pos.y = q.base[1] + launch;
        q.pos.z = q.base[2] + (imp1.pieceZ + imp2.pieceZ);
        q.setState({ starch: starchAmount });
      }
      resolveCollisions(bowlQuarters, { wallY: bowlWallY, maxR: 0.96, iterations: 5 });

      for (let i = 0; i < bowlQuarters.length; i++) {
        const q = bowlQuarters[i];
        tmpVec.set(q.pos.x, q.pos.y, q.pos.z).applyMatrix4(bowlGroup.matrix);
        q.root.position.copy(tmpVec);
        q.root.scale.setScalar(q.baseScale);
        tmpEuler.set(
          q.rot[0] + (imp1.pieceY + imp2.pieceY) * 1.4,
          q.rot[1] + (imp1.pieceY + imp2.pieceY) * .8 * (i % 2 ? 1 : -1),
          q.rot[2],
        );
        tmpQuat.setFromEuler(tmpEuler);
        q.root.quaternion.copy(bowlGroup.quaternion).multiply(tmpQuat);
      }
    } else {
      // Wok dump cut: centered black wok; bowl elevated strictly above upper-right wok rim (minBowlY >= 0.84 > wokRimY = 0.67)
      coatWok.visible = true;
      coatWok.position.set(0, .05, .08);
      const u = ease(11.90, 12.60, t);
      const tiltZ = lerp(.58, 1.02, ease(11.90, 12.42, t));
      bowlGroup.scale.setScalar(.80);
      bowlGroup.position.set(lerp(1.06, .94, u), lerp(1.48, 1.38, u), -.24);
      bowlGroup.rotation.set(.34, 0, tiltZ);
      bowlGroup.updateMatrix();

      const fallingItems = [];
      for (let i = 0; i < bowlQuarters.length; i++) {
        const q = bowlQuarters[i];
        q.setState({ starch: starchAmount });
        const startAt = 11.91 + i * .026;
        const slideDur = .16;
        const lipZ = clamp(q.base[2] * .38, -.26, .26);
        const slideU = clamp((t - startAt) / slideDur);
        const lipX = lerp(q.base[0], -1.12, slideU);
        const lipZCur = lerp(q.base[2], lipZ, slideU);
        const lr = Math.hypot(lipX, lipZCur);
        const minLocalY = bowlWallY(Math.min(lr, 1.15)) + .14;

        if (t < startAt + slideDur) {
          // Phase 1 (inside bowl): slide to pouring lip above ceramic wall
          const ly = Math.max(minLocalY, lerp(q.base[1], .78, slideU));
          tmpVec.set(lipX, ly, lipZCur).applyMatrix4(bowlGroup.matrix);
          q.root.position.copy(tmpVec);
          q.root.scale.setScalar(q.baseScale * .82);
          tmpEuler.set(q.rot[0], q.rot[1], q.rot[2] + slideU * .45);
          tmpQuat.setFromEuler(tmpEuler);
          q.root.quaternion.copy(bowlGroup.quaternion).multiply(tmpQuat);
        } else {
          // Phase 2 (past lip): gravity drop into centered coatWok
          const dt = t - (startAt + slideDur);
          tmpVec.set(-1.12, Math.max(minLocalY, .78), lipZ).applyMatrix4(bowlGroup.matrix);
          const horizon = ease(0, .30, dt);
          const wx = lerp(tmpVec.x, q.wokTarget[0], horizon);
          const wzLocal = lerp(tmpVec.z - .08, q.wokTarget[2], horizon);
          const wR = Math.hypot(wx, wzLocal);
          const yFloor = .05 + wokWallY(wR) + q.wokLayer * .16 + .08;
          const drop = gravityDrop(dt, tmpVec.y, yFloor, { g: 15.0, v0: .65, restitution: .14 });
          q.pos.x = wx;
          q.pos.y = drop.y;
          q.pos.z = wzLocal;
          q._dropTumble = drop.settled ? 0 : Math.max(0, 1 - dt * 2.2);
          fallingItems.push(q);
        }
      }

      if (fallingItems.length > 0) {
        resolveCollisions(fallingItems, { wallY: r => .05 + wokWallY(r), maxR: 1.25, iterations: 4 });
        for (const q of fallingItems) {
          q.root.position.set(q.pos.x, q.pos.y, q.pos.z + .08);
          q.root.scale.setScalar(q.baseScale * .90);
          q.root.rotation.set(
            q.rot[0] + q._dropTumble * .95,
            q.rot[1] + q._dropTumble * .55,
            q.rot[2] + q._dropTumble * .40,
          );
        }
      }
    }
  }

  return {
    prep: { root: prepRoot, pose: posePrep },
    coat: { root: coatRoot, pose: poseCoat },
  };
}
