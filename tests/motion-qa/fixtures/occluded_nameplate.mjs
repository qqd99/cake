import * as THREE from 'three';
import { createFixtureReel, setOutlineGroup } from './base.mjs';

let blocker;
createFixtureReel({
  setup({ scene }) {
    blocker = new THREE.Mesh(
      new THREE.BoxGeometry(1.4, 0.8, 0.1),
      new THREE.MeshBasicMaterial({ color: 0xff0000 }),
    );
    blocker.name = 'occluder_box';
    blocker.position.set(0, 0.35, 1.2);
    scene.add(blocker);
    setOutlineGroup(blocker);
  },
  onPose(f) {
    blocker.visible = f >= 40 && f < 50;
  },
});
