import { createFixtureReel } from './base.mjs';

createFixtureReel({
  onPose(f, t, { cookie }) {
    if (f >= 20 && f < 60) cookie.position.y = 0.22;
  },
});
