import * as THREE from 'three';
import { createFixtureReel, setOutlineGroup } from './base.mjs';

// A rolling pin spinning 40 deg/frame about its own length must not raise rotation-jump.
let pin;
createFixtureReel({
  setup({ scene }) {
    pin = new THREE.Mesh(
      new THREE.CylinderGeometry(0.05, 0.05, 0.9, 12),
      new THREE.MeshBasicMaterial({ color: 0xc08040 }),
    );
    pin.name = 'rolling_pin';
    pin.position.set(0.3, 0.2, -0.3);
    pin.rotation.z = Math.PI / 2;
    scene.add(pin);
    setOutlineGroup(pin);
  },
  onPose(f) {
    pin.rotation.set(0, f * (40 * Math.PI / 180), Math.PI / 2, 'ZYX');
  },
});
