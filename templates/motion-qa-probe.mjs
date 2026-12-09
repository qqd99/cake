const EPS = 1e-9;

function globToRegex(pattern) {
  let re = '^';
  for (let i = 0; i < pattern.length; i++) {
    const ch = pattern[i];
    if (ch === '*') re += '.*';
    else if (ch === '?') re += '.';
    else if ('\\^$.|+()[]{}'.includes(ch)) re += '\\' + ch;
    else re += ch;
  }
  re += '$';
  return new RegExp(re);
}

function compileGlobs(list) {
  if (!Array.isArray(list) || !list.length) return [];
  return list.map(globToRegex);
}

function matchesAny(globs, name, path) {
  if (!globs.length) return false;
  for (const re of globs) {
    if ((name && re.test(name)) || re.test(path)) return true;
  }
  return false;
}

export function objectPath(obj, root) {
  const parts = [];
  let cur = obj;
  while (cur && cur !== root) {
    const label = cur.name ? cur.name : `${cur.type || 'Object3D'}#${cur.parent ? cur.parent.children.indexOf(cur) : 0}`;
    parts.push(label);
    cur = cur.parent;
  }
  if (cur === root) parts.push(root.name || 'Scene');
  parts.reverse();
  return parts.join('/');
}

function isEffectivelyVisible(obj, root) {
  let cur = obj;
  while (cur) {
    if (!cur.visible) return false;
    if (cur === root) break;
    cur = cur.parent;
  }
  return true;
}

function isLayer0(obj) {
  return (obj.layers.mask & 1) !== 0;
}

function matrixElementsEqual(a, b, tol = 1e-6) {
  for (let i = 0; i < 16; i++) {
    const diff = Math.abs(a[i] - b[i]);
    if (!Number.isFinite(diff) || diff > tol) return false;
  }
  return true;
}

function distPointToSegment(THREE, p, a, b) {
  const ab = new THREE.Vector3().subVectors(b, a);
  const ap = new THREE.Vector3().subVectors(p, a);
  const lenSq = ab.lengthSq();
  if (lenSq <= 1e-12) return ap.length();
  const t = Math.max(0, Math.min(1, ap.dot(ab) / lenSq));
  const closest = a.clone().addScaledVector(ab, t);
  return p.distanceTo(closest);
}

function distSegmentToSegment(THREE, p1, q1, p2, q2) {
  const d1 = new THREE.Vector3().subVectors(q1, p1);
  const d2 = new THREE.Vector3().subVectors(q2, p2);
  const r = new THREE.Vector3().subVectors(p1, p2);
  const a = d1.dot(d1);
  const e = d2.dot(d2);
  const f = d2.dot(r);

  let s = 0;
  let t = 0;
  if (a <= 1e-12 && e <= 1e-12) {
    return p1.distanceTo(p2);
  }
  if (a <= 1e-12) {
    t = Math.max(0, Math.min(1, f / e));
  } else {
    const c = d1.dot(r);
    if (e <= 1e-12) {
      s = Math.max(0, Math.min(1, -c / a));
    } else {
      const b = d1.dot(d2);
      const denom = a * e - b * b;
      s = denom !== 0 ? Math.max(0, Math.min(1, (b * f - c * e) / denom)) : 0;
      t = (b * s + f) / e;
      if (t < 0) {
        t = 0;
        s = Math.max(0, Math.min(1, -c / a));
      } else if (t > 1) {
        t = 1;
        s = Math.max(0, Math.min(1, (b - c) / a));
      }
    }
  }
  const c1 = p1.clone().addScaledVector(d1, s);
  const c2 = p2.clone().addScaledVector(d2, t);
  return c1.distanceTo(c2);
}

function sphereOBBDepth(THREE, sphere, box) {
  const d = new THREE.Vector3().subVectors(sphere.c, box.c);
  const local = [d.dot(box.u[0]), d.dot(box.u[1]), d.dot(box.u[2])];
  const clamped = [
    Math.max(-box.e[0], Math.min(box.e[0], local[0])),
    Math.max(-box.e[1], Math.min(box.e[1], local[1])),
    Math.max(-box.e[2], Math.min(box.e[2], local[2])),
  ];
  const dx = local[0] - clamped[0];
  const dy = local[1] - clamped[1];
  const dz = local[2] - clamped[2];
  const distSq = dx * dx + dy * dy + dz * dz;
  if (distSq > 1e-12) {
    return sphere.r - Math.sqrt(distSq);
  }
  const faceDist = Math.min(
    box.e[0] - Math.abs(local[0]),
    box.e[1] - Math.abs(local[1]),
    box.e[2] - Math.abs(local[2]),
  );
  return sphere.r + faceDist;
}

function obbOBBDepth(THREE, a, b) {
  const T = new THREE.Vector3().subVectors(b.c, a.c);
  let minOverlap = Infinity;
  const axes = [a.u[0], a.u[1], a.u[2], b.u[0], b.u[1], b.u[2]];
  for (let i = 0; i < 3; i++) {
    for (let j = 0; j < 3; j++) {
      const cross = new THREE.Vector3().crossVectors(a.u[i], b.u[j]);
      const lenSq = cross.lengthSq();
      if (lenSq > 1e-10) axes.push(cross.divideScalar(Math.sqrt(lenSq)));
    }
  }
  for (const L of axes) {
    const ra =
      a.e[0] * Math.abs(a.u[0].dot(L)) +
      a.e[1] * Math.abs(a.u[1].dot(L)) +
      a.e[2] * Math.abs(a.u[2].dot(L));
    const rb =
      b.e[0] * Math.abs(b.u[0].dot(L)) +
      b.e[1] * Math.abs(b.u[1].dot(L)) +
      b.e[2] * Math.abs(b.u[2].dot(L));
    const dist = Math.abs(T.dot(L));
    const overlap = ra + rb - dist;
    if (overlap <= 0) return 0;
    if (overlap < minOverlap) minOverlap = overlap;
  }
  return Number.isFinite(minOverlap) ? minOverlap : 0;
}

function maxAxisScale(matrixWorld, THREE) {
  const e = matrixWorld.elements;
  const sx = Math.hypot(e[0], e[1], e[2]);
  const sy = Math.hypot(e[4], e[5], e[6]);
  const sz = Math.hypot(e[8], e[9], e[10]);
  return Math.max(sx, sy, sz);
}

function buildWorldCollider(THREE, def, obj) {
  if (def.shape === 'sphere') {
    const offset = def.offset ?? [0, 0, 0];
    const c = new THREE.Vector3(offset[0], offset[1], offset[2]).applyMatrix4(obj.matrixWorld);
    const r = def.radius * maxAxisScale(obj.matrixWorld, THREE);
    return { shape: 'sphere', c, r };
  }
  if (def.shape === 'capsule') {
    const pa = def.a ?? [0, 0, 0];
    const pb = def.b ?? [0, 0.5, 0];
    const a = new THREE.Vector3(pa[0], pa[1], pa[2]).applyMatrix4(obj.matrixWorld);
    const b = new THREE.Vector3(pb[0], pb[1], pb[2]).applyMatrix4(obj.matrixWorld);
    const r = def.radius * maxAxisScale(obj.matrixWorld, THREE);
    return { shape: 'capsule', a, b, r };
  }
  if (def.shape === 'box') {
    const offset = def.offset ?? [0, 0, 0];
    const rot = def.rotationDeg ?? [0, 0, 0];
    const size = def.size ?? [0.1, 0.1, 0.1];
    const localM = new THREE.Matrix4().compose(
      new THREE.Vector3(offset[0], offset[1], offset[2]),
      new THREE.Quaternion().setFromEuler(new THREE.Euler(
        (rot[0] * Math.PI) / 180,
        (rot[1] * Math.PI) / 180,
        (rot[2] * Math.PI) / 180,
        'XYZ',
      )),
      new THREE.Vector3(1, 1, 1),
    );
    const worldM = new THREE.Matrix4().multiplyMatrices(obj.matrixWorld, localM);
    const e = worldM.elements;
    const c = new THREE.Vector3(e[12], e[13], e[14]);
    const cols = [
      new THREE.Vector3(e[0], e[1], e[2]),
      new THREE.Vector3(e[4], e[5], e[6]),
      new THREE.Vector3(e[8], e[9], e[10]),
    ];
    const half = [
      size[0] * 0.5 * cols[0].length(),
      size[1] * 0.5 * cols[1].length(),
      size[2] * 0.5 * cols[2].length(),
    ];
    // Orthonormalize basis for SAT
    const u0 = cols[0].lengthSq() > 1e-12 ? cols[0].clone().normalize() : new THREE.Vector3(1, 0, 0);
    const u1Raw = cols[1].clone().addScaledVector(u0, -cols[1].dot(u0));
    const u1 = u1Raw.lengthSq() > 1e-12 ? u1Raw.normalize() : new THREE.Vector3(0, 1, 0);
    const u2 = new THREE.Vector3().crossVectors(u0, u1).normalize();
    return { shape: 'box', c, u: [u0, u1, u2], e: half };
  }
  throw new Error(`Unsupported collider shape: ${def.shape}`);
}

function intersectColliders(THREE, a, b) {
  if (a.shape === 'sphere' && b.shape === 'sphere') {
    return a.r + b.r - a.c.distanceTo(b.c);
  }
  if (a.shape === 'sphere' && b.shape === 'capsule') {
    return a.r + b.r - distPointToSegment(THREE, a.c, b.a, b.b);
  }
  if (a.shape === 'capsule' && b.shape === 'sphere') {
    return a.r + b.r - distPointToSegment(THREE, b.c, a.a, a.b);
  }
  if (a.shape === 'capsule' && b.shape === 'capsule') {
    return a.r + b.r - distSegmentToSegment(THREE, a.a, a.b, b.a, b.b);
  }
  if (a.shape === 'sphere' && b.shape === 'box') {
    return sphereOBBDepth(THREE, a, b);
  }
  if (a.shape === 'box' && b.shape === 'sphere') {
    return sphereOBBDepth(THREE, b, a);
  }
  if (a.shape === 'capsule' && b.shape === 'box') {
    let worst = -Infinity;
    for (let i = 0; i <= 8; i++) {
      const p = new THREE.Vector3().lerpVectors(a.a, a.b, i / 8);
      worst = Math.max(worst, sphereOBBDepth(THREE, { c: p, r: a.r }, b));
    }
    return worst;
  }
  if (a.shape === 'box' && b.shape === 'capsule') {
    let worst = -Infinity;
    for (let i = 0; i <= 8; i++) {
      const p = new THREE.Vector3().lerpVectors(b.a, b.b, i / 8);
      worst = Math.max(worst, sphereOBBDepth(THREE, { c: p, r: b.r }, a));
    }
    return worst;
  }
  if (a.shape === 'box' && b.shape === 'box') {
    return obbOBBDepth(THREE, a, b);
  }
  return 0;
}

function colliderSamplePoints(THREE, col) {
  if (col.shape === 'sphere') return [col.c];
  if (col.shape === 'capsule') return [col.a, col.b];
  const pts = [];
  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      for (const sz of [-1, 1]) {
        pts.push(
          col.c.clone()
            .addScaledVector(col.u[0], sx * col.e[0])
            .addScaledVector(col.u[1], sy * col.e[1])
            .addScaledVector(col.u[2], sz * col.e[2]),
        );
      }
    }
  }
  return pts;
}

function evalProfileRadius(profile, y) {
  if (y <= profile[0][0]) return profile[0][1];
  const last = profile.length - 1;
  if (y >= profile[last][0]) return profile[last][1];
  for (let i = 0; i < last; i++) {
    const [y0, r0] = profile[i];
    const [y1, r1] = profile[i + 1];
    if (y >= y0 && y <= y1) {
      const t = y1 === y0 ? 0 : (y - y0) / (y1 - y0);
      return r0 + (r1 - r0) * t;
    }
  }
  return profile[last][1];
}

function computeWorldBoxFromGeometry(THREE, mesh) {
  const geo = mesh.geometry;
  if (!geo) return null;
  if (!geo.boundingBox) geo.computeBoundingBox();
  const bb = geo.boundingBox;
  if (!bb) return null;
  const min = bb.min;
  const max = bb.max;
  if (
    !Number.isFinite(min.x) || !Number.isFinite(min.y) || !Number.isFinite(min.z) ||
    !Number.isFinite(max.x) || !Number.isFinite(max.y) || !Number.isFinite(max.z)
  ) {
    return null;
  }
  const e = mesh.matrixWorld.elements;
  for (let i = 0; i < 16; i++) {
    if (!Number.isFinite(e[i])) return null;
  }
  const out = new THREE.Box3();
  const v = new THREE.Vector3();
  for (let i = 0; i < 8; i++) {
    v.set(
      (i & 1) ? max.x : min.x,
      (i & 2) ? max.y : min.y,
      (i & 4) ? max.z : min.z,
    ).applyMatrix4(mesh.matrixWorld);
    out.expandByPoint(v);
  }
  return out;
}

function computeObjectWorldBox(THREE, obj, root) {
  const box = new THREE.Box3();
  let hasMesh = false;
  obj.traverse(node => {
    if (!node.isMesh || !isEffectivelyVisible(node, root)) return;
    const mb = computeWorldBoxFromGeometry(THREE, node);
    if (mb) {
      box.union(mb);
      hasMesh = true;
    }
  });
  return hasMesh ? box : null;
}

function getBoxCorners(THREE, box) {
  const { min, max } = box;
  return [
    new THREE.Vector3(min.x, min.y, min.z),
    new THREE.Vector3(max.x, min.y, min.z),
    new THREE.Vector3(min.x, max.y, min.z),
    new THREE.Vector3(max.x, max.y, min.z),
    new THREE.Vector3(min.x, min.y, max.z),
    new THREE.Vector3(max.x, min.y, max.z),
    new THREE.Vector3(min.x, max.y, max.z),
    new THREE.Vector3(max.x, max.y, max.z),
  ];
}

// A spin about a geometry axis whose cross-section is round (e.g. a rolling pin
// turning about its length) leaves the silhouette unchanged, so it is not a snap.
function isSymmetricSpin(THREE, mesh, prevQuat, currQuat) {
  const geo = mesh.geometry;
  if (!geo) return false;
  if (!geo.boundingBox) geo.computeBoundingBox();
  const bb = geo.boundingBox;
  if (!bb) return false;
  const ext = [bb.max.x - bb.min.x, bb.max.y - bb.min.y, bb.max.z - bb.min.z];
  const delta = prevQuat.clone().invert().multiply(currQuat);
  const s = Math.hypot(delta.x, delta.y, delta.z);
  if (s < 1e-9) return true;
  const axis = [delta.x / s, delta.y / s, delta.z / s];
  for (let k = 0; k < 3; k++) {
    if (Math.abs(axis[k]) < 0.98) continue;
    const others = [0, 1, 2].filter(j => j !== k).map(j => ext[j]);
    const big = Math.max(others[0], others[1]);
    if (big > 0 && Math.abs(others[0] - others[1]) / big < 0.05) return true;
  }
  return false;
}

function checkAcknowledged(ackList, finding) {
  if (!Array.isArray(ackList) || !ackList.length) return false;
  const fObjs = [...finding.objects].sort();
  return ackList.some(entry => {
    if (!entry || entry.code !== finding.code || typeof entry.reason !== 'string' || !entry.reason.trim()) {
      return false;
    }
    const eObjs = [...(entry.objects ?? [])].sort();
    return eObjs.length === fObjs.length && eObjs.every((v, i) => v === fObjs[i]);
  });
}

function isWorse(code, candidate, existing) {
  if (code === 'nameplate-occluded' || code === 'nameplate-too-small' || code === 'nameplate-under-hud' || code === 'nameplate-offscreen') {
    return candidate < existing;
  }
  if (code === 'shape-degenerate') {
    return Math.abs(candidate) < Math.abs(existing);
  }
  if (code === 'rest-gap') {
    return Math.abs(candidate) > Math.abs(existing);
  }
  return candidate > existing;
}

function collapseSpans(findings, cap = 200) {
  const sorted = [...findings].sort((a, b) => {
    if (a.code !== b.code) return a.code < b.code ? -1 : 1;
    const ak = a.objects.join('|');
    const bk = b.objects.join('|');
    if (ak !== bk) return ak < bk ? -1 : 1;
    if (a.frame !== b.frame) return a.frame - b.frame;
    return (a.sub ?? 0) - (b.sub ?? 0);
  });

  const spans = [];
  for (const f of sorted) {
    const key = `${f.code}\0${f.objects.join('\0')}`;
    const prev = spans.at(-1);
    if (prev && prev._key === key && (f.frame === prev.to - 1 || f.frame === prev.to)) {
      prev.to = f.frame + 1;
      prev.count += 1;
      if (isWorse(f.code, f.value, prev.worstValue)) {
        prev.worstFrame = f.frame;
        prev.worstSub = f.sub ?? 0;
        prev.worstValue = f.value;
        prev.shot = f.shot;
        prev.message = f.message;
      }
    } else {
      spans.push({
        _key: key,
        code: f.code,
        objects: f.objects,
        shot: f.shot,
        from: f.frame,
        to: f.frame + 1,
        worstFrame: f.frame,
        worstSub: f.sub ?? 0,
        worstValue: f.value,
        limit: f.limit,
        count: 1,
        message: f.message,
      });
    }
  }
  for (const s of spans) delete s._key;
  spans.sort((a, b) => (a.from - b.from) || (a.code < b.code ? -1 : a.code > b.code ? 1 : 0));
  const totalSpans = spans.length;
  return {
    spans: spans.slice(0, cap),
    truncated: totalSpans > cap,
    totalSpans,
  };
}

export function runMotionQa({
  THREE,
  scene,
  camera,
  pose,
  shotAt,
  frames,
  substeps = 4,
  spec = {},
  outlineGroupOf,
  mode = 'contract',
  width = 270,
  height = 480,
}) {
  const t0 = performance.now();
  const rawErrors = [];
  const rawWarnings = [];

  const trajCfg = {
    maxStep: 0.30,
    maxAngleStepDeg: 30,
    accelWarn: 0.12,
    ignore: [],
    ...(spec.trajectory ?? {}),
  };
  const shapeCfg = {
    maxBoxStepRatio: 0.25,
    maxWorldSize: 50,
    ignore: [],
    ...(spec.shape ?? {}),
  };
  const trajIgnore = compileGlobs(trajCfg.ignore);
  const shapeIgnore = compileGlobs(shapeCfg.ignore);
  const explicitCuts = new Set(spec.cuts ?? []);
  const ackList = spec.outline?.acknowledge ?? [];
  const nameplateCfg = spec.nameplate
    ? {
        match: 'Deconstructia',
        samples: [5, 3],
        minVisible: 0.9,
        minPixelHeight: 6,
        hudFraction: 0.13,
        ...(typeof spec.nameplate === 'object' ? spec.nameplate : {}),
      }
    : null;

  const pushFinding = (severity, finding) => {
    (severity === 'error' ? rawErrors : rawWarnings).push(finding);
  };

  // Resolve named objects from the scene
  const nameMap = new Map();
  const allObjects = [];
  scene.traverse(obj => {
    allObjects.push(obj);
    if (obj.name) {
      if (!nameMap.has(obj.name)) nameMap.set(obj.name, []);
      nameMap.get(obj.name).push(obj);
    }
  });

  const resolveNamed = (name, context) => {
    const matches = nameMap.get(name) ?? [];
    if (matches.length === 1) return matches[0];
    if (matches.length === 0) {
      pushFinding('error', {
        code: 'spec-object-missing',
        frame: 0,
        sub: 0,
        shot: 'setup',
        objects: [name],
        value: 0,
        limit: 1,
        message: `${context}: object "${name}" not found in scene.`,
      });
      return null;
    }
    const paths = matches.map(m => objectPath(m, scene)).join(', ');
    pushFinding('error', {
      code: 'spec-object-ambiguous',
      frame: 0,
      sub: 0,
      shot: 'setup',
      objects: [name],
      value: matches.length,
      limit: 1,
      message: `${context}: object "${name}" is ambiguous (${paths}).`,
    });
    return null;
  };

  // Resolve colliders, pairs, contain, rest
  const colliderDefs = new Map();
  for (const [colName, def] of Object.entries(spec.colliders ?? {})) {
    const obj = resolveNamed(def.object, `colliders.${colName}`);
    if (obj) colliderDefs.set(colName, { ...def, _obj: obj });
  }
  const pairRules = [];
  for (const p of spec.pairs ?? []) {
    const ca = colliderDefs.get(p.a);
    const cb = colliderDefs.get(p.b);
    if (!ca && !(spec.colliders && p.a in spec.colliders)) {
      pushFinding('error', {
        code: 'spec-collider-missing', frame: 0, sub: 0, shot: 'setup',
        objects: [p.a], value: 0, limit: 1, message: `pairs: unknown collider "${p.a}".`,
      });
    }
    if (!cb && !(spec.colliders && p.b in spec.colliders)) {
      pushFinding('error', {
        code: 'spec-collider-missing', frame: 0, sub: 0, shot: 'setup',
        objects: [p.b], value: 0, limit: 1, message: `pairs: unknown collider "${p.b}".`,
      });
    }
    if (ca && cb) pairRules.push(p);
  }
  const containRules = [];
  for (const r of spec.contain ?? []) {
    const col = colliderDefs.get(r.collider);
    if (!col && !(spec.colliders && r.collider in spec.colliders)) {
      pushFinding('error', {
        code: 'spec-collider-missing', frame: 0, sub: 0, shot: 'setup',
        objects: [r.collider], value: 0, limit: 1, message: `contain: unknown collider "${r.collider}".`,
      });
    }
    const container = resolveNamed(r.container, `contain(${r.collider})`);
    if (col && container) {
      const sortedProfile = [...r.profile].sort((a, b) => a[0] - b[0]);
      containRules.push({ ...r, _container: container, _profile: sortedProfile });
    }
  }
  const restRules = [];
  for (const r of spec.rest ?? []) {
    const obj = resolveNamed(r.object, 'rest.object');
    const support = resolveNamed(r.topOf, 'rest.topOf');
    if (obj && support) restRules.push({ ...r, _obj: obj, _support: support });
  }

  // Collect tracked meshes (non-InstancedMesh Mesh)
  const trackedMeshes = [];
  const allMeshesForRaycast = [];
  scene.traverse(obj => {
    if (obj.isMesh && !obj.isInstancedMesh) {
      const path = objectPath(obj, scene);
      const label = obj.name || path;
      trackedMeshes.push({ mesh: obj, path, label });
    }
    if (obj.isMesh) {
      allMeshesForRaycast.push(obj);
    }
  });

  // 1. Determinism check on 5 spread frames
  const detFrames = [...new Set([
    0,
    Math.floor(frames * 0.25),
    Math.floor(frames * 0.5),
    Math.floor(frames * 0.75),
    Math.max(0, frames - 1),
  ])];
  for (const df of detFrames) {
    pose(df);
    scene.updateMatrixWorld(true);
    const snapA = trackedMeshes.map(m => m.mesh.matrixWorld.elements.slice());
    const camSnapA = camera.matrixWorld.elements.slice();
    const fovA = camera.fov;
    pose((df + 1) % frames);
    pose(df);
    scene.updateMatrixWorld(true);
    const bad = [];
    for (let i = 0; i < trackedMeshes.length; i++) {
      if (!matrixElementsEqual(snapA[i], trackedMeshes[i].mesh.matrixWorld.elements)) {
        bad.push(trackedMeshes[i].label);
      }
    }
    if (!matrixElementsEqual(camSnapA, camera.matrixWorld.elements) || Math.abs(fovA - camera.fov) > 1e-6) {
      bad.push('camera');
    }
    if (bad.length) {
      pushFinding('error', {
        code: 'nondeterministic',
        frame: df,
        sub: 0,
        shot: shotAt ? String(shotAt(df)) : `frame_${df}`,
        objects: bad.slice(0, 5),
        value: bad.length,
        limit: 0,
        message: `pose(${df}) produced different transforms after visiting another frame.`,
      });
    }
  }

  // Integer-frame loop: store per-frame mesh states & run nameplate + outline lint
  const N = frames;
  const meshCount = trackedMeshes.length;
  const frameStates = new Array(N);
  const frameShots = new Array(N);
  const frameCuts = new Uint8Array(N); // frameCuts[n] = 1 means transition (prev -> n) is a cut

  const camPosPrev = new THREE.Vector3();
  const camPosCurr = new THREE.Vector3();
  let prevTopVisibleKey = '';
  let prevFov = 0;
  let prevShot = null;
  let legacyShotIdx = 0;

  // Fractional-pose probe tracking (contract mode)
  let movingPairs = 0;
  let smoothMidpoints = 0;
  let firstMovingFrame = -1;

  const raycaster = new THREE.Raycaster();
  raycaster.layers.enableAll();

  const tempMat = new THREE.Matrix4();
  const tempPos = new THREE.Vector3();
  const tempQuat = new THREE.Quaternion();
  const tempScale = new THREE.Vector3();
  const tempBox = new THREE.Box3();
  const tempProj = new THREE.Vector3();

  for (let n = 0; n < N; n++) {
    pose(n);
    scene.updateMatrixWorld(true);
    camera.updateMatrixWorld(true);

    camPosCurr.setFromMatrixPosition(camera.matrixWorld);
    const topVis = [];
    for (let i = 0; i < scene.children.length; i++) {
      if (scene.children[i].visible) topVis.push(i);
    }
    const topVisibleKey = topVis.join(',');

    if (n > 0) {
      let isCut = explicitCuts.has(n);
      if (mode === 'contract' && shotAt) {
        if (String(shotAt(n)) !== prevShot) isCut = true;
      } else {
        if (topVisibleKey !== prevTopVisibleKey) isCut = true;
        if (camPosCurr.distanceTo(camPosPrev) > 0.5) isCut = true;
        if (Math.abs(camera.fov - prevFov) > 2) isCut = true;
        if (isCut) legacyShotIdx++;
      }
      frameCuts[n] = isCut ? 1 : 0;
    }
    const shot = shotAt ? String(shotAt(n)) : `shot_${legacyShotIdx}`;
    frameShots[n] = shot;
    camPosPrev.copy(camPosCurr);
    prevTopVisibleKey = topVisibleKey;
    prevFov = camera.fov;
    prevShot = shot;

    const states = new Array(meshCount);
    const visibleLayer0 = [];
    const nameplateMeshes = [];

    for (let i = 0; i < meshCount; i++) {
      const { mesh, path, label } = trackedMeshes[i];
      const vis = isEffectivelyVisible(mesh, scene);
      const l0 = isLayer0(mesh);
      const tIgn = matchesAny(trajIgnore, mesh.name, path);
      const sIgn = matchesAny(shapeIgnore, mesh.name, path);

      if (nameplateCfg && vis) {
        let cur = mesh;
        let isNp = false;
        while (cur) {
          if (cur.name && cur.name.startsWith(nameplateCfg.match)) {
            isNp = true;
            break;
          }
          if (cur === scene) break;
          cur = cur.parent;
        }
        if (isNp) nameplateMeshes.push(mesh);
      }

      if (!vis) {
        states[i] = null;
        continue;
      }

      const det = mesh.matrixWorld.determinant();
      const box = computeWorldBoxFromGeometry(THREE, mesh);
      let pos = null;
      let quat = null;
      let diag = 0;
      let maxDim = 0;

      if (!Number.isFinite(det) || !box) {
        if (l0 && !sIgn) {
          pushFinding('error', {
            code: 'shape-invalid',
            frame: n,
            sub: 0,
            shot,
            objects: [label],
            value: Number.isFinite(det) ? 0 : NaN,
            limit: 0,
            message: `Mesh "${label}" has non-finite transform or geometry bounds.`,
          });
        }
      } else {
        const dimX = box.max.x - box.min.x;
        const dimY = box.max.y - box.min.y;
        const dimZ = box.max.z - box.min.z;
        diag = Math.hypot(dimX, dimY, dimZ);
        maxDim = Math.max(dimX, dimY, dimZ);

        if (l0 && !sIgn) {
          if (Math.abs(det) <= 1e-12) {
            pushFinding('error', {
              code: 'shape-degenerate',
              frame: n,
              sub: 0,
              shot,
              objects: [label],
              value: det,
              limit: 1e-12,
              message: `Mesh "${label}" has near-zero determinant (${det.toExponential(2)}).`,
            });
          }
          if (maxDim > shapeCfg.maxWorldSize) {
            pushFinding('error', {
              code: 'shape-blowup',
              frame: n,
              sub: 0,
              shot,
              objects: [label],
              value: maxDim,
              limit: shapeCfg.maxWorldSize,
              message: `Mesh "${label}" world extent ${maxDim.toFixed(2)} exceeds ${shapeCfg.maxWorldSize}.`,
            });
          }
        }

        if (l0 && !tIgn) {
          tempMat.copy(mesh.matrixWorld);
          tempMat.decompose(tempPos, tempQuat, tempScale);
          pos = tempPos.clone();
          quat = Math.abs(det) > 1e-12 ? tempQuat.clone().normalize() : null;
        }
      }

      if (l0) visibleLayer0.push({ idx: i, mesh, label, box, tIgn });

      // Project screen bounds for visibility-pop test
      let onScreen = false;
      if (box) {
        let sMinX = Infinity, sMaxX = -Infinity, sMinY = Infinity, sMaxY = -Infinity, anyInZ = false;
        for (const c of getBoxCorners(THREE, box)) {
          tempProj.copy(c).project(camera);
          if (Number.isFinite(tempProj.x) && Number.isFinite(tempProj.y) && Number.isFinite(tempProj.z)) {
            sMinX = Math.min(sMinX, tempProj.x);
            sMaxX = Math.max(sMaxX, tempProj.x);
            sMinY = Math.min(sMinY, tempProj.y);
            sMaxY = Math.max(sMaxY, tempProj.y);
            if (tempProj.z >= -1 && tempProj.z <= 1) anyInZ = true;
          }
        }
        onScreen = anyInZ && sMaxX >= -1 && sMinX <= 1 && sMaxY >= -1 && sMinY <= 1;
      }

      states[i] = {
        pos,
        quat,
        diag,
        box,
        onScreen,
        tIgn,
        sIgn,
        l0,
        mw: mode === 'contract' ? mesh.matrixWorld.elements.slice() : null,
      };
    }
    frameStates[n] = states;

    // 6. Nameplate check (integer frame)
    if (nameplateCfg) {
      if (nameplateMeshes.length === 0) {
        pushFinding('error', {
          code: 'nameplate-missing',
          frame: n,
          sub: 0,
          shot,
          objects: [nameplateCfg.match],
          value: 0,
          limit: 1,
          message: `No visible mesh matching "${nameplateCfg.match}".`,
        });
      } else {
        const npSet = new Set(nameplateMeshes);
        // Pick primary nameplate mesh with largest projected area
        let bestMesh = null;
        let bestFace = null;
        let bestArea = -1;
        for (const nm of nameplateMeshes) {
          const geo = nm.geometry;
          if (!geo) continue;
          if (!geo.boundingBox) geo.computeBoundingBox();
          const bb = geo.boundingBox;
          if (!bb) continue;
          const bmin = bb.min, bmax = bb.max;
          const faces = [
            { n: new THREE.Vector3(0, 0, 1), o: new THREE.Vector3(bmin.x, bmin.y, bmax.z), u: new THREE.Vector3(bmax.x - bmin.x, 0, 0), v: new THREE.Vector3(0, bmax.y - bmin.y, 0) },
            { n: new THREE.Vector3(0, 0, -1), o: new THREE.Vector3(bmax.x, bmin.y, bmin.z), u: new THREE.Vector3(bmin.x - bmax.x, 0, 0), v: new THREE.Vector3(0, bmax.y - bmin.y, 0) },
            { n: new THREE.Vector3(1, 0, 0), o: new THREE.Vector3(bmax.x, bmin.y, bmax.z), u: new THREE.Vector3(0, 0, bmin.z - bmax.z), v: new THREE.Vector3(0, bmax.y - bmin.y, 0) },
            { n: new THREE.Vector3(-1, 0, 0), o: new THREE.Vector3(bmin.x, bmin.y, bmin.z), u: new THREE.Vector3(0, 0, bmax.z - bmin.z), v: new THREE.Vector3(0, bmax.y - bmin.y, 0) },
            { n: new THREE.Vector3(0, 1, 0), o: new THREE.Vector3(bmin.x, bmax.y, bmax.z), u: new THREE.Vector3(bmax.x - bmin.x, 0, 0), v: new THREE.Vector3(0, 0, bmin.z - bmax.z) },
            { n: new THREE.Vector3(0, -1, 0), o: new THREE.Vector3(bmin.x, bmin.y, bmin.z), u: new THREE.Vector3(bmax.x - bmin.x, 0, 0), v: new THREE.Vector3(0, 0, bmax.z - bmin.z) },
          ];
          const normMat = new THREE.Matrix3().getNormalMatrix(nm.matrixWorld);
          let chosen = null;
          let bestDot = -Infinity;
          for (const f of faces) {
            if (f.u.lengthSq() < 1e-12 || f.v.lengthSq() < 1e-12) continue;
            const centerLocal = f.o.clone().addScaledVector(f.u, 0.5).addScaledVector(f.v, 0.5);
            const centerWorld = centerLocal.applyMatrix4(nm.matrixWorld);
            const worldN = f.n.clone().applyMatrix3(normMat).normalize();
            const toCam = camPosCurr.clone().sub(centerWorld).normalize();
            const dot = worldN.dot(toCam);
            if (dot > bestDot) {
              bestDot = dot;
              chosen = { ...f, worldN };
            }
          }
          if (!chosen) continue;
          const corners = [
            chosen.o.clone().applyMatrix4(nm.matrixWorld),
            chosen.o.clone().add(chosen.u).applyMatrix4(nm.matrixWorld),
            chosen.o.clone().add(chosen.v).applyMatrix4(nm.matrixWorld),
            chosen.o.clone().add(chosen.u).add(chosen.v).applyMatrix4(nm.matrixWorld),
          ];
          let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
          for (const c of corners) {
            tempProj.copy(c).project(camera);
            minX = Math.min(minX, tempProj.x);
            maxX = Math.max(maxX, tempProj.x);
            minY = Math.min(minY, tempProj.y);
            maxY = Math.max(maxY, tempProj.y);
          }
          const area = Math.max(0, maxX - minX) * Math.max(0, maxY - minY);
          if (area >= bestArea) {
            bestArea = area;
            bestMesh = nm;
            bestFace = { chosen, minX, maxX, minY, maxY, corners };
          }
        }

        if (bestMesh && bestFace) {
          const npLabel = bestMesh.name || objectPath(bestMesh, scene);
          const [nx, ny] = nameplateCfg.samples;
          const totalSamples = nx * ny;
          const { chosen, minX, maxX, minY, maxY, corners } = bestFace;
          const maxCornerDist = Math.max(...corners.map(c => c.distanceTo(camPosCurr)));

          // Build candidate occluder list once per frame
          const candidates = [];
          for (const m of allMeshesForRaycast) {
            if (npSet.has(m)) continue;
            if (!isEffectivelyVisible(m, scene)) continue;
            const mat = Array.isArray(m.material) ? m.material[0] : m.material;
            if (mat && (mat.visible === false || (mat.transparent && mat.opacity <= 0.05))) continue;
            const mb = m.isInstancedMesh ? null : computeWorldBoxFromGeometry(THREE, m);
            if (mb) {
              let mMinX = Infinity, mMaxX = -Infinity, mMinY = Infinity, mMaxY = -Infinity, mMinDist = Infinity;
              for (const c of getBoxCorners(THREE, mb)) {
                mMinDist = Math.min(mMinDist, c.distanceTo(camPosCurr));
                tempProj.copy(c).project(camera);
                mMinX = Math.min(mMinX, tempProj.x);
                mMaxX = Math.max(mMaxX, tempProj.x);
                mMinY = Math.min(mMinY, tempProj.y);
                mMaxY = Math.max(mMaxY, tempProj.y);
              }
              if (mMinDist > maxCornerDist + 0.01) continue;
              if (mMaxX < minX - 0.02 || mMinX > maxX + 0.02 || mMaxY < minY - 0.02 || mMinY > maxY + 0.02) continue;
            }
            candidates.push(m);
          }

          let offscreen = 0;
          let underHud = 0;
          let occluded = 0;
          let visibleCount = 0;
          const dir = new THREE.Vector3();

          for (let ix = 0; ix < nx; ix++) {
            const su = (ix + 0.5) / nx;
            for (let iy = 0; iy < ny; iy++) {
              const sv = (iy + 0.5) / ny;
              const worldPt = chosen.o.clone()
                .addScaledVector(chosen.u, su)
                .addScaledVector(chosen.v, sv)
                .applyMatrix4(bestMesh.matrixWorld)
                .addScaledVector(chosen.worldN, 1e-4);

              tempProj.copy(worldPt).project(camera);
              if (
                !Number.isFinite(tempProj.x) || !Number.isFinite(tempProj.y) || !Number.isFinite(tempProj.z) ||
                tempProj.x < -1 || tempProj.x > 1 || tempProj.y < -1 || tempProj.y > 1 || tempProj.z < -1 || tempProj.z > 1
              ) {
                offscreen++;
                continue;
              }
              const screenY = (1 - tempProj.y) * 0.5 * height;
              if (screenY < nameplateCfg.hudFraction * height) {
                underHud++;
                continue;
              }
              const sampleDist = worldPt.distanceTo(camPosCurr);
              dir.copy(worldPt).sub(camPosCurr).normalize();
              raycaster.set(camPosCurr, dir);
              raycaster.near = 0.01;
              raycaster.far = sampleDist;
              const hits = candidates.length ? raycaster.intersectObjects(candidates, false) : [];
              const blocked = hits.some(h => !npSet.has(h.object) && h.distance < sampleDist - 1e-3);
              if (blocked) {
                occluded++;
              } else {
                visibleCount++;
              }
            }
          }

          const visibleFraction = visibleCount / totalSamples;
          if (visibleFraction < nameplateCfg.minVisible) {
            if (offscreen > 0 && (totalSamples - offscreen) / totalSamples < nameplateCfg.minVisible) {
              pushFinding('error', {
                code: 'nameplate-offscreen',
                frame: n, sub: 0, shot, objects: [npLabel],
                value: (totalSamples - offscreen) / totalSamples,
                limit: nameplateCfg.minVisible,
                message: `Nameplate "${npLabel}" has ${offscreen}/${totalSamples} sample(s) offscreen.`,
              });
            } else if (underHud > 0 && (totalSamples - offscreen - underHud) / totalSamples < nameplateCfg.minVisible) {
              pushFinding('error', {
                code: 'nameplate-under-hud',
                frame: n, sub: 0, shot, objects: [npLabel],
                value: (totalSamples - offscreen - underHud) / totalSamples,
                limit: nameplateCfg.minVisible,
                message: `Nameplate "${npLabel}" overlaps top HUD (${underHud}/${totalSamples} sample(s)).`,
              });
            } else {
              pushFinding('error', {
                code: 'nameplate-occluded',
                frame: n, sub: 0, shot, objects: [npLabel],
                value: visibleFraction,
                limit: nameplateCfg.minVisible,
                message: `Nameplate "${npLabel}" visibility ${(visibleFraction * 100).toFixed(0)}% < ${(nameplateCfg.minVisible * 100).toFixed(0)}%.`,
              });
            }
          }

          const pxHeight = ((maxY - minY) * 0.5) * height;
          if (offscreen < totalSamples && pxHeight < nameplateCfg.minPixelHeight) {
            pushFinding('error', {
              code: 'nameplate-too-small',
              frame: n, sub: 0, shot, objects: [npLabel],
              value: pxHeight,
              limit: nameplateCfg.minPixelHeight,
              message: `Nameplate "${npLabel}" projected height ${pxHeight.toFixed(1)}px < ${nameplateCfg.minPixelHeight}px.`,
            });
          }
        }
      }
    }

    // 7. Outline lint (every 30th frame + each shot's first frame)
    if (n === 0 || n % 30 === 0 || frameCuts[n]) {
      for (const item of visibleLayer0) {
        if (item.tIgn) continue;
        const mats = Array.isArray(item.mesh.material) ? item.mesh.material : [item.mesh.material];
        if (mats.some(mat => mat && (mat.transparent === true || mat.opacity < 1))) {
          const finding = {
            code: 'outline-transparent-layer0',
            frame: n, sub: 0, shot, objects: [item.label],
            value: mats[0]?.opacity ?? 0, limit: 1,
            message: `Layer-0 mesh "${item.label}" uses transparent/translucent material.`,
          };
          const sev = mode === 'contract' && !checkAcknowledged(ackList, finding) ? 'error' : 'warning';
          pushFinding(sev, finding);
        }
      }

      for (let i = 0; i < visibleLayer0.length; i++) {
        const a = visibleLayer0[i];
        if (a.tIgn || !a.box) continue;
        const gA = outlineGroupOf ? (outlineGroupOf(a.mesh) ?? a.mesh) : a.mesh;
        const sA = a.box.getSize(new THREE.Vector3());
        const vA = sA.x * sA.y * sA.z;
        if (vA <= 1e-12) continue;

        for (let j = i + 1; j < visibleLayer0.length; j++) {
          const b = visibleLayer0[j];
          if (b.tIgn || !b.box) continue;
          const gB = outlineGroupOf ? (outlineGroupOf(b.mesh) ?? b.mesh) : b.mesh;
          if (gA === gB) continue;
          if (!a.box.intersectsBox(b.box)) continue;

          const sB = b.box.getSize(new THREE.Vector3());
          const vB = sB.x * sB.y * sB.z;
          if (vB <= 1e-12) continue;

          tempBox.copy(a.box).intersect(b.box);
          const sI = tempBox.getSize(new THREE.Vector3());
          const vI = Math.max(0, sI.x) * Math.max(0, sI.y) * Math.max(0, sI.z);
          const union = vA + vB - vI;
          const iou = union > 0 ? vI / union : 0;
          if (iou > 0.9) {
            const objs = [a.label, b.label].sort();
            const finding = {
              code: 'outline-coincident',
              frame: n, sub: 0, shot, objects: objs,
              value: iou, limit: 0.9,
              message: `Coincident Layer-0 meshes with distinct outline groups (IoU=${iou.toFixed(2)}).`,
            };
            const sev = mode === 'contract' && !checkAcknowledged(ackList, finding) ? 'error' : 'warning';
            pushFinding(sev, finding);
          }
        }
      }
    }
  }

  // Wrap pair (N-1 -> 0) cut check
  {
    let wrapCut = explicitCuts.has(0);
    if (mode === 'contract' && shotAt) {
      if (frameShots[0] !== frameShots[N - 1]) wrapCut = true;
    } else {
      pose(N - 1);
      scene.updateMatrixWorld(true);
      camera.updateMatrixWorld(true);
      const pPos = new THREE.Vector3().setFromMatrixPosition(camera.matrixWorld);
      const pFov = camera.fov;
      const pTop = scene.children.map((c, i) => c.visible ? i : -1).filter(i => i >= 0).join(',');

      pose(0);
      scene.updateMatrixWorld(true);
      camera.updateMatrixWorld(true);
      const cPos = new THREE.Vector3().setFromMatrixPosition(camera.matrixWorld);
      const cTop = scene.children.map((c, i) => c.visible ? i : -1).filter(i => i >= 0).join(',');

      if (pTop !== cTop || cPos.distanceTo(pPos) > 0.5 || Math.abs(camera.fov - pFov) > 2) {
        wrapCut = true;
      }
    }
    frameCuts[0] = wrapCut ? 1 : 0;
  }

  // 2. Fractional pose check (contract mode)
  if (mode === 'contract' && N >= 2) {
    for (let n = 0; n < N - 1; n++) {
      if (frameCuts[n + 1]) continue;
      const sA = frameStates[n];
      const sB = frameStates[n + 1];
      let anyMoved = false;
      for (let i = 0; i < meshCount; i++) {
        if (sA[i]?.mw && sB[i]?.mw && !matrixElementsEqual(sA[i].mw, sB[i].mw, 1e-5)) {
          anyMoved = true;
          break;
        }
      }
      if (!anyMoved) continue;
      if (firstMovingFrame < 0) firstMovingFrame = n;
      movingPairs++;
      pose(n + 0.5);
      scene.updateMatrixWorld(true);
      let differsFromBoth = false;
      for (let i = 0; i < meshCount; i++) {
        if (!sA[i]?.mw || !sB[i]?.mw) continue;
        const curMw = trackedMeshes[i].mesh.matrixWorld.elements;
        if (!matrixElementsEqual(curMw, sA[i].mw, 1e-6) && !matrixElementsEqual(curMw, sB[i].mw, 1e-6)) {
          differsFromBoth = true;
          break;
        }
      }
      if (differsFromBoth) {
        smoothMidpoints++;
        if (smoothMidpoints >= 3) break;
      }
    }
    if (movingPairs > 0 && smoothMidpoints === 0) {
      pushFinding('error', {
        code: 'pose-ignores-substeps',
        frame: firstMovingFrame,
        sub: 0,
        shot: frameShots[firstMovingFrame],
        objects: ['pose'],
        value: 0,
        limit: 1,
        message: 'pose(frame + 0.5) produced identical transforms to integer frames across moving frames.',
      });
    }
  }

  // 3 & 4. Trajectory & Shape step checks across all pairs (incl. wrap N-1 -> 0)
  const maxDiagByMesh = new Float64Array(meshCount);
  for (let n = 0; n < N; n++) {
    const st = frameStates[n];
    for (let i = 0; i < meshCount; i++) {
      if (st[i] && st[i].diag > maxDiagByMesh[i]) maxDiagByMesh[i] = st[i].diag;
    }
  }

  const velVec = new THREE.Vector3();
  const prevVelVec = new THREE.Vector3();
  const diffVel = new THREE.Vector3();

  for (let i = 0; i < meshCount; i++) {
    const { label } = trackedMeshes[i];
    const maxDiag = maxDiagByMesh[i];

    for (let n = 0; n < N; n++) {
      const prevIdx = (n - 1 + N) % N;
      if (frameCuts[n]) continue;
      const prev = frameStates[prevIdx][i];
      const curr = frameStates[n][i];
      const shot = frameShots[n];

      // Visibility pop outside cuts (only Layer-0 meshes not trajectory-ignored)
      if ((prev === null) !== (curr === null)) {
        const active = curr ?? prev;
        if (active.l0 && !active.tIgn && active.onScreen) {
          pushFinding('warning', {
            code: 'visibility-pop',
            frame: n,
            sub: 0,
            shot,
            objects: [label],
            value: curr ? 1 : 0,
            limit: 0,
            message: `Mesh "${label}" ${curr ? 'appeared' : 'disappeared'} mid-shot without a cut.`,
          });
        }
        continue;
      }
      if (!prev || !curr) continue;

      // Trajectory step
      if (prev.pos && curr.pos && !curr.tIgn) {
        const step = prev.pos.distanceTo(curr.pos);
        if (step > trajCfg.maxStep) {
          pushFinding('error', {
            code: 'trajectory-jump',
            frame: n,
            sub: 0,
            shot,
            objects: [label],
            value: step,
            limit: trajCfg.maxStep,
            message: `Mesh "${label}" jumped ${step.toFixed(3)} units (> ${trajCfg.maxStep}).`,
          });
        }
        if (prev.quat && curr.quat) {
          const dot = Math.min(1, Math.abs(prev.quat.dot(curr.quat)));
          const angleDeg = (2 * Math.acos(dot) * 180) / Math.PI;
          if (angleDeg > trajCfg.maxAngleStepDeg && !isSymmetricSpin(THREE, trackedMeshes[i].mesh, prev.quat, curr.quat)) {
            pushFinding('error', {
              code: 'rotation-jump',
              frame: n,
              sub: 0,
              shot,
              objects: [label],
              value: angleDeg,
              limit: trajCfg.maxAngleStepDeg,
              message: `Mesh "${label}" rotated ${angleDeg.toFixed(1)} deg (> ${trajCfg.maxAngleStepDeg}).`,
            });
          }
        }
        // Acceleration spike check (n-2 -> n-1 -> n)
        const prev2Idx = (n - 2 + N) % N;
        if (!frameCuts[prevIdx]) {
          const prev2 = frameStates[prev2Idx][i];
          if (prev2 && prev2.pos) {
            prevVelVec.subVectors(prev.pos, prev2.pos);
            velVec.subVectors(curr.pos, prev.pos);
            diffVel.subVectors(velVec, prevVelVec);
            const accel = diffVel.length();
            if (accel > trajCfg.accelWarn) {
              pushFinding('warning', {
                code: 'trajectory-accel',
                frame: n,
                sub: 0,
                shot,
                objects: [label],
                value: accel,
                limit: trajCfg.accelWarn,
                message: `Mesh "${label}" acceleration spike ${accel.toFixed(3)} (> ${trajCfg.accelWarn}).`,
              });
            }
          }
        }
      }

      // Shape diagonal step
      if (curr.l0 && !curr.sIgn && maxDiag > 1e-6) {
        const ratio = Math.abs(curr.diag - prev.diag) / maxDiag;
        if (ratio > shapeCfg.maxBoxStepRatio) {
          pushFinding('error', {
            code: 'shape-step',
            frame: n,
            sub: 0,
            shot,
            objects: [label],
            value: ratio,
            limit: shapeCfg.maxBoxStepRatio,
            message: `Mesh "${label}" bbox diagonal changed ${(ratio * 100).toFixed(1)}% (> ${(shapeCfg.maxBoxStepRatio * 100).toFixed(0)}%).`,
          });
        }
      }
    }
  }

  // 5. Collisions, Containment, Rest across frames & substeps
  const effectiveSubsteps = mode === 'contract' ? Math.max(1, substeps) : 1;
  const hasSpatialRules = pairRules.length > 0 || containRules.length > 0 || restRules.length > 0;
  let totalPoses = N;

  if (hasSpatialRules) {
    const invMatrix = new THREE.Matrix4();
    const localPt = new THREE.Vector3();

    for (let n = 0; n < N; n++) {
      for (let sub = 0; sub < effectiveSubsteps; sub++) {
        const f = n + sub / effectiveSubsteps;
        if (sub > 0) totalPoses++;
        pose(f);
        scene.updateMatrixWorld(true);

        const shot = frameShots[n];

        // Build active colliders for this pose
        const built = new Map();
        const getCollider = colName => {
          if (built.has(colName)) return built.get(colName);
          const def = colliderDefs.get(colName);
          if (!def || !isEffectivelyVisible(def._obj, scene)) {
            built.set(colName, null);
            return null;
          }
          const c = buildWorldCollider(THREE, def, def._obj);
          built.set(colName, c);
          return c;
        };

        // Pairs
        for (const p of pairRules) {
          const cA = getCollider(p.a);
          const cB = getCollider(p.b);
          if (!cA || !cB) continue;
          const depth = intersectColliders(THREE, cA, cB);
          if (depth <= 0) continue;

          let limit = p.maxDepth ?? 0.003;
          if (Array.isArray(p.allow)) {
            const matched = p.allow.filter(w => f >= w.from && f < w.to);
            if (matched.length > 0) {
              limit = Math.max(...matched.map(w => w.maxDepth));
            }
          }
          if (depth > limit) {
            pushFinding('error', {
              code: 'collision',
              frame: n,
              sub,
              shot,
              objects: [p.a, p.b],
              value: depth,
              limit,
              message: `Colliders "${p.a}" and "${p.b}" overlap by ${depth.toFixed(4)} (> ${limit}).`,
            });
          }
        }

        // Containment
        for (const r of containRules) {
          const from = r.from ?? 0;
          const to = r.to ?? N;
          if (f < from || f >= to) continue;
          const col = getCollider(r.collider);
          if (!col || !isEffectivelyVisible(r._container, scene)) continue;
          invMatrix.copy(r._container.matrixWorld).invert();
          const margin = r.margin ?? 0.01;
          const floorY = r._profile[0][0];
          const pts = colliderSamplePoints(THREE, col);
          let worstExcess = 0;
          for (const wp of pts) {
            localPt.copy(wp).applyMatrix4(invMatrix);
            const floorExcess = (floorY + margin) - localPt.y;
            const radial = Math.hypot(localPt.x, localPt.z);
            const maxR = evalProfileRadius(r._profile, localPt.y) - margin;
            const radialExcess = radial - maxR;
            worstExcess = Math.max(worstExcess, floorExcess, radialExcess);
          }
          if (worstExcess > 0) {
            pushFinding('error', {
              code: 'containment',
              frame: n,
              sub,
              shot,
              objects: [r.collider, r.container],
              value: worstExcess,
              limit: margin,
              message: `"${r.collider}" breached "${r.container}" boundary by ${worstExcess.toFixed(4)}.`,
            });
          }
        }

        // Rest
        for (const r of restRules) {
          const from = r.from ?? 0;
          const to = r.to ?? N;
          if (f < from || f >= to) continue;
          if (!isEffectivelyVisible(r._obj, scene) || !isEffectivelyVisible(r._support, scene)) continue;
          const objBox = computeObjectWorldBox(THREE, r._obj, scene);
          if (!objBox) continue;
          const topWorldY = new THREE.Vector3(0, r.topY, 0).applyMatrix4(r._support.matrixWorld).y;
          const gap = objBox.min.y - topWorldY;
          const tol = r.tolerance ?? 0.01;
          if (Math.abs(gap) > tol) {
            pushFinding('error', {
              code: 'rest-gap',
              frame: n,
              sub,
              shot,
              objects: [r.object, r.topOf],
              value: gap,
              limit: tol,
              message: `"${r.object}" ${gap > 0 ? 'hovering' : 'sinking'} ${Math.abs(gap).toFixed(4)} relative to "${r.topOf}" (tol ${tol}).`,
            });
          }
        }
      }
    }
  }

  const errCollapsed = collapseSpans(rawErrors);
  const warnCollapsed = collapseSpans(rawWarnings);

  return {
    errors: errCollapsed.spans,
    warnings: warnCollapsed.spans,
    stats: {
      framesChecked: N,
      substeps: effectiveSubsteps,
      totalPoses,
      trackedMeshes: meshCount,
      cuts: frameCuts.reduce((a, b) => a + b, 0),
      rawErrorCount: rawErrors.length,
      rawWarningCount: rawWarnings.length,
      errorSpans: errCollapsed.totalSpans,
      warningSpans: warnCollapsed.totalSpans,
      errorsTruncated: errCollapsed.truncated,
      warningsTruncated: warnCollapsed.truncated,
      elapsedMs: Math.round(performance.now() - t0),
    },
  };
}
