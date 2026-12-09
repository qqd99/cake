import { createFixtureReel } from './base.mjs';

createFixtureReel({
  onPose(f, t, { spoon }) {
    if (f >= 20 && f < 40) {
      const u = Math.sin(((f - 20) / 20) * Math.PI);
      spoon.position.set(-0.6 + 0.55 * u, 0.32, 0);
    }
  },
});
