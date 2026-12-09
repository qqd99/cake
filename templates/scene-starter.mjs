import * as THREE from 'three';
import { WIDTH, HEIGHT, DEFAULT_PALETTE, createPixelRenderer, paint, setOutlineGroup, outlineGroupOf } from './pixel-renderer.mjs';
import { drawCompactHud, drawContactCaption } from './hud-primitives.mjs';
import { TAU, ease, lerp, handSnap, gravityDrop, clampVesselAboveFloor } from './physics-helpers.mjs';

const FPS = 60;
const DURATION = 32;
const FRAMES = DURATION * FPS;

const PALETTE = {
  ...DEFAULT_PALETTE,
  // Append domain-specific prop/liquid ramps here without removing existing swatches.
};

const chapters = [
  { at: 0.0, station: 'hero', stepLabel: 'INTRO', title: 'HERO SHOT', sub: 'REPLACE WITH SHOT SPEC', stageIndex: 0 },
  { at: 2.0, station: 'action', stepLabel: 'STEP 01', title: 'PRIMARY ACTION', sub: 'MATCH REF CAMERA + TIMING', stageIndex: 1 },
  { at: 30.0, station: 'hero', stepLabel: 'INTRO', title: 'HERO SHOT', sub: 'REPLACE WITH SHOT SPEC', stageIndex: 0 },
];

function stateAt(frame) {
  const t = (((frame % FRAMES) + FRAMES) % FRAMES) / FPS;
  const index = chapters.findLastIndex(c => c.at <= t);
  return { ...chapters[index], t, index };
}

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(34, WIDTH / HEIGHT, 0.04, 55);
const raster = createPixelRenderer(scene, camera, { width: WIDTH, height: HEIGHT, palette: PALETTE });

// Example station builders: keep transforms strictly deterministic from `t`.
function makeHeroStation(parent) {
  const root = new THREE.Group();
  parent.add(root);
  const vessel = new THREE.Mesh(
    new THREE.CylinderGeometry(0.9, 0.72, 0.35, 24),
    paint(PALETTE.dark),
  );
  vessel.name = 'hero_bowl';
  vessel.position.y = 0.2;
  root.add(vessel);
  setOutlineGroup(vessel);
  return {
    root,
    pose(t) {
      const tilt = Math.sin((t / DURATION) * TAU) * 0.08;
      vessel.rotation.z = tilt;
      vessel.position.y = clampVesselAboveFloor(0.2, 0, tilt, 0.9, 0.175, 0.02);
    },
  };
}

function makeActionStation(parent) {
  const root = new THREE.Group();
  parent.add(root);
  const ball = new THREE.Mesh(new THREE.SphereGeometry(0.24, 14, 10), paint(PALETTE.gold));
  ball.name = 'drop_ball';
  root.add(ball);
  setOutlineGroup(ball);
  return {
    root,
    pose(t) {
      // Deterministic anticipation/snap + gravity drop reset cleanly per frame.
      const drop = gravityDrop(t - 2.0, 1.35, 0.26);
      const u = ease(2.0, 3.0, t);
      ball.position.set(0, drop.y, 0);
      ball.scale.setScalar(0.95 + 0.1 * handSnap(u));
    },
  };
}

const sets = {
  hero: makeHeroStation(scene),
  action: makeActionStation(scene),
};
const stations = [...new Set(Object.values(sets))];

function view(s) {
  // [targetX, targetY, targetZ, azDeg, elDeg, dist, fov]
  if (s.station === 'hero') {
    const u = (TAU * s.t) / DURATION;
    return [0, 0.45, 0, 4 * Math.sin(u), 32, 4.6, 34];
  }
  const x = ease(2.0, 4.0, s.t);
  return [0, 0.55, 0, lerp(-8, 8, x), 42, 4.4, 35];
}

function cameraPose(s) {
  const [x, y, z, az, el, d, fov] = view(s);
  if (Math.abs(camera.fov - fov) > 0.01) {
    camera.fov = fov;
    camera.updateProjectionMatrix();
  }
  const a = (az * Math.PI) / 180;
  const b = (el * Math.PI) / 180;
  camera.position.set(
    x + d * Math.cos(b) * Math.sin(a),
    y + d * Math.sin(b),
    z + d * Math.cos(b) * Math.cos(a),
  );
  camera.lookAt(x, y, z);
  camera.updateMatrixWorld();
}

function makeCanvas(w, h) {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  const ctx = c.getContext('2d', { alpha: false });
  ctx.imageSmoothingEnabled = false;
  return { canvas: c, ctx };
}

const { canvas, ctx } = makeCanvas(WIDTH, HEIGHT);

function pose(frameIndex) {
  const s = stateAt(frameIndex);
  const stage = sets[s.station];
  for (const other of stations) other.root.visible = other.root === stage.root;
  cameraPose(s);
  stage.pose(s.t);
  scene.updateMatrixWorld(true);
  return s;
}

function render(frameIndex) {
  const s = pose(frameIndex);
  raster.draw();
  ctx.drawImage(raster.canvas, 0, 0);
  drawCompactHud(ctx, { ...s, totalStages: 8, palette: PALETTE, width: WIDTH });
  return canvas;
}

function sheet(frameIndices) {
  const out = makeCanvas(WIDTH * 4, (HEIGHT + 23) * Math.ceil(frameIndices.length / 4));
  out.ctx.fillStyle = PALETTE.ink;
  out.ctx.fillRect(0, 0, out.canvas.width, out.canvas.height);
  for (const [i, idx] of frameIndices.entries()) {
    const x = (i % 4) * WIDTH;
    const y = Math.floor(i / 4) * (HEIGHT + 23);
    out.ctx.drawImage(render(idx), x, y);
    drawContactCaption(out.ctx, 1 + Math.floor(idx / 120), idx / FPS, x + 9, y + HEIGHT + 8, PALETTE.lemon);
  }
  return out.canvas.toDataURL('image/png');
}

const still = n => render(n).toDataURL('image/png');
document.body.appendChild(canvas);
render(0);
globalThis.reel = {
  still,
  sheet,
  frames: (first, count) => Array.from({ length: count }, (_, i) => still(first + i)),
  qa: {
    scene,
    camera,
    fps: FPS,
    frames: FRAMES,
    pose,
    shotAt: frame => stateAt(frame).station,
    outlineGroupOf,
  },
};
