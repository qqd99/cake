const TAU = Math.PI * 2;

/**
 * Depth-tested dark ink contour helpers for Layer 1 glass, translucent liquids, and crisp structural rims.
 */
export function createInkHelpers(T, inkHex = [26 / 255, 28 / 255, 46 / 255]) {
  const inkStroke = new T.ShaderMaterial({
    uniforms: { ink: { value: new T.Vector3(...inkHex) } },
    vertexShader: 'void main(){gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: 'uniform vec3 ink; void main(){gl_FragColor=vec4(ink,1.);}',
    transparent: true,
    depthTest: true,
    depthWrite: false,
  });

  function inkSegments(parent, points) {
    const geo = new T.BufferGeometry();
    geo.setAttribute('position', new T.Float32BufferAttribute(points, 3));
    const line = new T.LineSegments(geo, inkStroke);
    line.layers.set(1);
    line.renderOrder = 100;
    line.frustumCulled = false;
    parent.add(line);
    return line;
  }

  function ringPoints(r, y, n = 48) {
    const pts = [];
    for (let i = 0; i < n; i++) {
      for (const k of [i, i + 1]) {
        const t = (k * TAU) / n;
        pts.push(r * Math.cos(t), y, r * Math.sin(t));
      }
    }
    return pts;
  }

  function inkRing(parent, r, y, n = 48) {
    return inkSegments(parent, ringPoints(r, y, n));
  }

  function inkRect(parent, x, y, z, w, d) {
    const p = [
      [x - w / 2, y, z - d / 2],
      [x + w / 2, y, z - d / 2],
      [x + w / 2, y, z + d / 2],
      [x - w / 2, y, z + d / 2],
    ];
    return inkSegments(parent, p.flatMap((v, i) => [...v, ...p[(i + 1) % 4]]));
  }

  /** Perspective-tangent side silhouettes + fixed structural rings for lathe glassware. */
  function inkLatheGlass(parent, profile, rings) {
    const fixed = rings.flatMap(([r, y]) => ringPoints(r + 0.002, y));
    const line = inkSegments(parent, [...fixed, ...new Array((profile.length - 1) * 12).fill(0)]);
    line.userData.updateInk = camera => {
      const eye = parent.worldToLocal(camera.getWorldPosition(new T.Vector3()));
      const rho = Math.hypot(eye.x, eye.z);
      const phi = Math.atan2(eye.z, eye.x);
      const pos = line.geometry.attributes.position;
      let j = fixed.length / 3;
      for (let i = 0; i < profile.length - 1; i++) {
        const [r0, y0] = profile[i];
        const [r1, y1] = profile[i + 1];
        const k = (r1 - r0) / (y1 - y0);
        const c = (r0 + k * (eye.y - y0)) / Math.max(rho, 1e-6);
        if (Math.abs(c) > 1 || rho < 1e-6) {
          for (let n = 0; n < 4; n++) pos.setXYZ(j++, 0, y0, 0);
          continue;
        }
        const a = Math.acos(c);
        for (const sign of [-1, 1]) {
          const theta = phi + sign * a;
          const cx = Math.cos(theta);
          const sz = Math.sin(theta);
          pos.setXYZ(j++, (r0 + 0.004) * cx, y0, (r0 + 0.004) * sz);
          pos.setXYZ(j++, (r1 + 0.004) * cx, y1, (r1 + 0.004) * sz);
        }
      }
      pos.needsUpdate = true;
    };
    return line;
  }

  return { inkStroke, inkSegments, ringPoints, inkRing, inkRect, inkLatheGlass };
}

/**
 * Iterative perspective camera framing that fits all sample world points inside maxWidthNDC / maxHeightNDC
 * and centers the action safely beneath the compact top HUD (desiredY = -0.08 in NDC).
 */
export function fitCameraEnvelope(T, camera, {
  target: baseTarget,
  azDeg,
  elDeg,
  dist: baseDist,
  fov,
  points,
  desiredY = -0.08,
  maxWidthNDC = 1.72,
  maxHeightNDC = 1.43,
}) {
  camera.fov = fov;
  camera.updateProjectionMatrix();
  const a = (azDeg * Math.PI) / 180;
  const b = (elDeg * Math.PI) / 180;
  const dir = new T.Vector3(Math.cos(b) * Math.sin(a), Math.sin(b), Math.cos(b) * Math.cos(a));
  const target = baseTarget.clone();
  let dist = baseDist;
  const up = new T.Vector3();
  const right = new T.Vector3();

  if (points && points.length > 0) {
    for (let k = 0; k < 12; k++) {
      camera.position.copy(target).addScaledVector(dir, dist);
      camera.lookAt(target);
      camera.updateMatrixWorld(true);
      const q = points.map(p => p.clone().project(camera));
      const minX = Math.min(...q.map(p => p.x));
      const maxX = Math.max(...q.map(p => p.x));
      const minY = Math.min(...q.map(p => p.y));
      const maxY = Math.max(...q.map(p => p.y));
      const centerX = (minX + maxX) * 0.5;
      const centerY = (minY + maxY) * 0.5;
      const hw = dist * Math.tan((fov * Math.PI) / 360) * camera.aspect;
      const hh = hw / camera.aspect;
      right.setFromMatrixColumn(camera.matrixWorld, 0);
      up.setFromMatrixColumn(camera.matrixWorld, 1);
      target.addScaledVector(right, centerX * hw).addScaledVector(up, (centerY - desiredY) * hh);
      const scale = Math.max(1, (maxX - minX) / maxWidthNDC, (maxY - minY) / maxHeightNDC);
      if (scale > 1.001) dist *= scale * 1.006;
      if (scale <= 1.001 && Math.abs(centerX) < 0.001 && Math.abs(centerY - desiredY) < 0.001) break;
    }
  }
  camera.position.copy(target).addScaledVector(dir, dist);
  camera.lookAt(target);
  camera.updateMatrixWorld(true);
}

/**
 * Slice a closed triangle mesh against a local Z plane and synthesize closed section caps on both halves.
 */
export function sliceGeometryZ(T, source, cutZ, keepFront = true) {
  const geo = source.index ? source.toNonIndexed() : source;
  const pos = geo.getAttribute('position');
  const norm = geo.getAttribute('normal');
  const output = [];
  const normals = [];
  const boundary = [];
  const vertex = i => ({
    p: new T.Vector3().fromBufferAttribute(pos, i),
    n: new T.Vector3().fromBufferAttribute(norm, i),
  });
  const inside = vtx => (keepFront ? vtx.p.z >= cutZ - 1e-8 : vtx.p.z <= cutZ + 1e-8);
  const put = vtx => {
    output.push(vtx.p.x, vtx.p.y, vtx.p.z);
    normals.push(vtx.n.x, vtx.n.y, vtx.n.z);
  };

  for (let i = 0; i < pos.count; i += 3) {
    const tri = [vertex(i), vertex(i + 1), vertex(i + 2)];
    const poly = [];
    for (let j = 0; j < 3; j++) {
      const a = tri[j];
      const b = tri[(j + 1) % 3];
      const ia = inside(a);
      const ib = inside(b);
      if (ia) poly.push(a);
      if (ia !== ib) {
        const u = (cutZ - a.p.z) / (b.p.z - a.p.z);
        const c = {
          p: a.p.clone().lerp(b.p, u),
          n: a.n.clone().lerp(b.n, u).normalize(),
        };
        c.p.z = cutZ;
        poly.push(c);
        boundary.push(c.p.clone());
      }
    }
    for (let j = 1; j + 1 < poly.length; j++) {
      put(poly[0]);
      put(poly[j]);
      put(poly[j + 1]);
    }
  }

  const unique = [];
  for (const pt of boundary) {
    if (!unique.some(q => q.distanceToSquared(pt) < 1e-12)) unique.push(pt);
  }
  if (unique.length >= 3) {
    const center = new T.Vector3();
    for (const pt of unique) center.add(pt);
    center.divideScalar(unique.length);
    unique.sort((a, b) => Math.atan2(a.y - center.y, a.x - center.x) - Math.atan2(b.y - center.y, b.x - center.x));
    if (keepFront) unique.reverse();
    const capNorm = new T.Vector3(0, 0, keepFront ? -1 : 1);
    for (let j = 0; j < unique.length; j++) {
      put({ p: center, n: capNorm });
      put({ p: unique[j], n: capNorm });
      put({ p: unique[(j + 1) % unique.length], n: capNorm });
    }
  }

  const result = new T.BufferGeometry();
  result.setAttribute('position', new T.Float32BufferAttribute(output, 3));
  result.setAttribute('normal', new T.Float32BufferAttribute(normals, 3));
  result.computeBoundingSphere();
  if (geo !== source) geo.dispose();
  return result;
}
