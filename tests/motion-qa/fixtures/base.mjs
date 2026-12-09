import * as THREE from 'three';

export const FPS = 60;
export const FRAMES = 240;

const outlineGroups = new WeakMap();
export function setOutlineGroup(obj, group = obj) {
  outlineGroups.set(obj, group);
}
export function outlineGroupOf(obj) {
  for (let cur = obj; cur; cur = cur.parent) {
    if (outlineGroups.has(cur)) return outlineGroups.get(cur);
  }
  return undefined;
}

export function createFixtureReel({ onPose, setup } = {}) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(35, 270 / 480, 0.04, 55);
  camera.position.set(0, 1.6, 3.8);
  camera.lookAt(0, 0.3, 0);
  camera.updateMatrixWorld(true);

  const matBoard = new THREE.MeshBasicMaterial({ color: 0x8b5a2b });
  const matBowl = new THREE.MeshBasicMaterial({ color: 0xeeeeee });
  const matKnife = new THREE.MeshBasicMaterial({ color: 0xcccccc });
  const matCookie = new THREE.MeshBasicMaterial({ color: 0x88aa66 });
  const matSpoon = new THREE.MeshBasicMaterial({ color: 0xaaaaaa });
  const matPlaque = new THREE.MeshBasicMaterial({ color: 0x222233 });

  const boardGeo = new THREE.BoxGeometry(2.6, 0.12, 1.8);
  boardGeo.translate(0, 0.06, 0);
  const board = new THREE.Mesh(boardGeo, matBoard);
  board.name = 'board';
  scene.add(board);
  setOutlineGroup(board);

  const bowlGeo = new THREE.CylinderGeometry(0.45, 0.30, 0.45, 16);
  bowlGeo.translate(0, 0.225, 0);
  const bowl = new THREE.Mesh(bowlGeo, matBowl);
  bowl.name = 'bowl';
  bowl.position.set(-0.6, 0.12, 0);
  scene.add(bowl);
  setOutlineGroup(bowl);

  const cookie = new THREE.Mesh(new THREE.CylinderGeometry(0.15, 0.15, 0.06, 12), matCookie);
  cookie.name = 'cookie_1';
  cookie.position.set(0.55, 0.15, 0.1);
  scene.add(cookie);
  setOutlineGroup(cookie);

  const knife = new THREE.Mesh(new THREE.BoxGeometry(0.50, 0.02, 0.10), matKnife);
  knife.name = 'knife';
  knife.position.set(0.15, 0.55, 0.35);
  scene.add(knife);
  setOutlineGroup(knife);

  const spoon = new THREE.Mesh(new THREE.SphereGeometry(0.03, 8, 8), matSpoon);
  spoon.name = 'spoon';
  spoon.position.set(-0.6, 0.32, 0);
  scene.add(spoon);
  setOutlineGroup(spoon);

  const plaque = new THREE.Mesh(new THREE.PlaneGeometry(0.8, 0.22), matPlaque);
  plaque.name = 'Deconstructia plaque front';
  plaque.layers.set(1);
  plaque.position.set(0, 0.25, 0.92);
  scene.add(plaque);

  const objects = { scene, camera, board, bowl, cookie, knife, spoon, plaque };
  if (setup) setup(objects);

  function pose(frame) {
    const f = ((frame % FRAMES) + FRAMES) % FRAMES;
    const t = f / FPS;
    // Default smooth deterministic motion on knife and spoon
    knife.position.set(0.25, 0.55 + 0.04 * Math.sin((t / 4) * Math.PI * 2), 0.35);
    knife.rotation.set(0, 0, 0.08 * Math.sin((t / 4) * Math.PI * 2));
    knife.scale.set(1, 1, 1);
    cookie.position.set(0.55, 0.15, 0.1);
    cookie.rotation.set(0, 0, 0);
    cookie.scale.set(1, 1, 1);
    spoon.position.set(-0.6 + 0.05 * Math.cos((t / 4) * Math.PI * 2), 0.32, 0.05 * Math.sin((t / 4) * Math.PI * 2));
    if (onPose) onPose(f, t, objects);
    scene.updateMatrixWorld(true);
    return { t };
  }

  pose(0);

  globalThis.reel = {
    still: () => 'data:image/png;base64,',
    qa: {
      scene,
      camera,
      fps: FPS,
      frames: FRAMES,
      pose,
      shotAt: () => 'main',
      outlineGroupOf,
    },
  };
}
