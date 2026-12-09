import { createFixtureReel } from './base.mjs';

createFixtureReel({
  onPose(f, t, { knife, spoon }) {
    const fi = Math.floor(f);
    const ti = fi / 60;
    knife.position.set(0.25, 0.55 + 0.04 * Math.sin((ti / 4) * Math.PI * 2), 0.35);
    knife.rotation.set(0, 0, 0.08 * Math.sin((ti / 4) * Math.PI * 2));
    spoon.position.set(-0.6 + 0.05 * Math.cos((ti / 4) * Math.PI * 2), 0.32, 0.05 * Math.sin((ti / 4) * Math.PI * 2));
  },
});
