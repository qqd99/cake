import { createFixtureReel } from './base.mjs';

createFixtureReel({
  onPose(f, t, { knife }) {
    // Smoothly approach and penetrate bowl on frames 100..110 without triggering trajectory-jump
    if (f >= 85 && f < 125) {
      const u = Math.sin(((f - 85) / 40) * Math.PI);
      const baseY = 0.55 + 0.04 * Math.sin((t / 4) * Math.PI * 2);
      knife.position.set(0.25 - 0.80 * u, baseY - 0.22 * u, 0.35 * (1 - u));
    }
  },
});
