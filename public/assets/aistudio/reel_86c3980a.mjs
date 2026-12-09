import * as T from 'three';
import { loadVideoBranding } from '../branding.mjs';
import { WIDTH, HEIGHT, createPixelRenderer } from '../pixel.mjs';
import { centered, hazard, rect, surround, drawContactCaption } from '../hud.mjs';
import { C, makeSet } from './models.mjs';
import { makePrep } from './prep.mjs';
import { makeCook } from './cook.mjs';
import { makeFinish } from './finish.mjs';
import { FPS, DURATION, TAU, ease, lerp, stateAt } from './timeline.mjs';

const scene = new T.Scene();
const camera = new T.PerspectiveCamera(33, WIDTH / HEIGHT, .04, 55);
const branding = await loadVideoBranding();
const envControl = makeSet(scene);

const sets = {
  ...makePrep(scene, branding),
  ...makeCook(scene, branding),
  ...makeFinish(scene, branding, envControl),
};
const stations = [...new Set(Object.values(sets))];
const raster = createPixelRenderer(scene, camera, { palette: C });

function paper(w, h) {
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d', { alpha: false });
  ctx.imageSmoothingEnabled = false;
  return { canvas, ctx };
}
const { canvas, ctx } = paper(WIDTH, HEIGHT);

function hero(t) {
  const u = (TAU * t) / DURATION;
  return [-.26, .52 + .025 * Math.sin(u), .28, 3 + 2.5 * Math.sin(u), 29 + 1.8 * Math.sin(u), 4.75 - .06 * Math.sin(u), 33];
}

function view(s) {
  const t = s.t;
  if (s.station === 'hero') return hero(t);
  if (s.station === 'spin') {
    const x = ease(1.60, 4.30, t);
    return [0, .72, .04, 6 + 3 * x, 58 - 4 * x, 5.40 - .10 * x, 36];
  }
  if (s.station === 'prep') {
    const trayCam = [0.0, .25, .04, 3, 72, 5.45, 36];
    const cleanCam = [-.06, .24, .02, 5, 56, 3.85, 32];
    if (t < 5.05) return trayCam;
    if (t < 5.55) {
      const u = ease(5.05, 5.55, t);
      return trayCam.map((v, i) => lerp(v, cleanCam[i], u));
    }
    const z = ease(7.15, 9.55, t);
    return [-.06, .24, .02, 5 + 2 * z, 56 - 4 * z, 3.85 - .12 * z, 32];
  }
  if (s.station === 'coat') {
    if (t >= 11.90) {
      const u = ease(11.90, 12.60, t);
      return [.12, .58, .04, 8 + 2 * u, 48 - 2 * u, 5.15, 36];
    }
    const x = ease(9.90, 11.90, t);
    return [0, .38, .08, 6 + 3 * x, 54 - 2 * x, 5.25 - .12 * x, 36];
  }
  if (s.station === 'fry') {
    const entryCam = [0, .90, .08, 12, 48, 4.55, 36];
    const clawMacroCam = [0, 1.02, .12, 12, 24, 2.35, 28];
    const stirCam = [0, .92, .08, 12, 48, 4.45, 35];
    const pinchCam = [0.0, 1.36, .14, 12, 18, 2.50, 28];
    const spiderCam = [0, 1.25, .08, 12, 38, 4.05, 34];
    if (t < 13.18) return entryCam;
    if (t < 14.05) return clawMacroCam;
    if (t < 15.08) return stirCam;
    if (t < 15.90) return pinchCam;
    return spiderCam;
  }
  if (s.station === 'sauce') {
    const x = ease(17.33, 20.80, t);
    return [0.0, .78, .08, 12 + 2 * x, 44, 4.15 - .10 * x, 35];
  }
  if (s.station === 'toss') {
    const addCam = [0, .86, .08, 14, 46, 4.45, 35];
    const sideCam = [0, 1.56, .06, 20, 14, 5.10, 35];
    if (t < 22.05) return addCam;
    if (t < 22.25) {
      const u = ease(22.05, 22.25, t);
      return addCam.map((v, i) => lerp(v, sideCam[i], u));
    }
    const x = ease(22.25, 24.85, t);
    return [0, 1.56, .06, 20 + 4 * x, 14, 5.10 - .10 * x, 35];
  }
  // payoff (24.90 - 30.90s): centered living hero cracked claw hold -> centered sunlit glass (~70% width)
  if (t < 27.50) {
    const push = ease(25.55, 27.50, t);
    return [-.18, 1.06, .92, 4 + 4 * push, 15 - 2 * push, 2.58 - .12 * push, 30];
  }
  return [1.48, .56, -.52, 4, 11, 3.65, 30];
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

function info(s) {
  const isHero = s.station === 'hero';
  surround(ctx, 12, 8, 68, 14, C.ink, C.ink, C.teal);
  centered(ctx, s.stepLabel, 46, 11, { fill: C.ivory });
  surround(ctx, 84, 8, 174, 14, C.ink, C.ink, C.teal);
  for (let i = 0; i < 8; i++) {
    rect(
      ctx,
      91 + i * 20,
      i === s.stageIndex ? 12 : 13,
      14,
      i === s.stageIndex ? 6 : 4,
      i === s.stageIndex ? C.gold : i < s.stageIndex ? C.teal : C.slate,
    );
  }
  surround(ctx, 12, 24, 246, 20, C.paper, C.ink, C.weave);
  hazard(ctx, 15, 27, 8, 14);
  hazard(ctx, 247, 27, 8, 14);
  centered(ctx, s.title, 135, 27, { size: 2, fill: isHero ? C.yolkDark : C.ink, bold: true });
  surround(ctx, 18, 45, 234, 13, C.ink, C.ink, C.bamboo);
  centered(ctx, s.sub, 135, 48, { fill: C.ivory });
}

function render(i) {
  const s = stateAt(i);
  const stage = sets[s.station];
  for (const other of stations) other.root.visible = other.root === stage.root;
  if (s.station !== 'payoff') envControl.setPropsVisible(true);
  cameraPose(s);
  stage.pose(s.t);
  raster.draw();
  ctx.drawImage(raster.canvas, 0, 0);
  info(s);
  return canvas;
}

function sheet(list) {
  const frame = paper(WIDTH * 4, (HEIGHT + 23) * Math.ceil(list.length / 4));
  frame.ctx.fillStyle = C.ink;
  frame.ctx.fillRect(0, 0, frame.canvas.width, frame.canvas.height);
  for (const [i, n] of list.entries()) {
    const x = (i % 4) * WIDTH;
    const y = Math.floor(i / 4) * (HEIGHT + 23);
    frame.ctx.drawImage(render(n), x, y);
    drawContactCaption(frame.ctx, 1 + Math.floor(n / 120), n / FPS, x + 9, y + HEIGHT + 8);
  }
  return frame.canvas.toDataURL('image/png');
}

const still = n => render(n).toDataURL('image/png');
document.body.appendChild(canvas);
render(0);
globalThis.recipe = { still, sheet, frames: (first, count) => Array.from({ length: count }, (_, i) => still(first + i)) };
