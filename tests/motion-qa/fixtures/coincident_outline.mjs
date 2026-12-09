import * as THREE from 'three';
import { createFixtureReel, setOutlineGroup } from './base.mjs';

createFixtureReel({
  setup({ scene }) {
    const dup = new THREE.Mesh(
      new THREE.CylinderGeometry(0.15, 0.15, 0.06, 12),
      new THREE.MeshBasicMaterial({ color: 0x668844 }),
    );
    dup.name = 'cookie_dup';
    dup.position.set(0.55, 0.15, 0.1);
    scene.add(dup);
    setOutlineGroup(dup);
  },
});
