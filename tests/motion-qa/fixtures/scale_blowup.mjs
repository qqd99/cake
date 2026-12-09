import { createFixtureReel } from './base.mjs';

createFixtureReel({
  onPose(f, t, { cookie }) {
    if (f >= 50 && f < 55) cookie.scale.setScalar(200);
  },
});
