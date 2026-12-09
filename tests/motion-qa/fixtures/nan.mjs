import { createFixtureReel } from './base.mjs';

createFixtureReel({
  onPose(f, t, { cookie }) {
    if (f === 50) cookie.position.y = Number.NaN;
  },
});
