import { createFixtureReel } from './base.mjs';

let drift = 0;
createFixtureReel({
  onPose(f, t, { knife }) {
    drift += 0.01;
    knife.position.y += drift;
  },
});
