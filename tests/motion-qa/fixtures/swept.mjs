import { FRAMES, createFixtureReel } from './base.mjs';

createFixtureReel({
  onPose(f, t, { knife }) {
    // Periodic smooth motion, step = 0.052/frame. Crosses x=-0.60 only at f=100.5 and f=220.5.
    // At integer frames 100/101 and 220/221, |x - (-0.60)| = 0.02618 > 0.020 (clear!).
    const x = -0.60 + 2.0 * Math.sin(((f - 100.5) / FRAMES) * Math.PI * 2);
    knife.position.set(x, 0.35, 0.0);
  },
});
