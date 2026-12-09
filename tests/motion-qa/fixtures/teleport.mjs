import { createFixtureReel } from './base.mjs';

createFixtureReel({
  onPose(f, t, { knife }) {
    if (f >= 51 && f < 80) knife.position.x = 1.75;
  },
});
