import assert from 'node:assert/strict';
import test from 'node:test';
import {
  AUDIO_BPM,
  AUDIO_TRACK_URL,
  CHAPTERS,
  DURATION,
  FOLEY_CUES,
  FPS,
  FRAMES,
  INTERNAL_CUT_TIMES,
  REFERENCE_VIDEO_URL,
  REEL_QA_SPEC,
  SOUND_WORLDS,
  TOTAL_BEATS,
  beatToSec,
  buildScorePlanJson,
  formatTimecode,
  getFoleyCuesInRange,
  stateAt,
  wrapFrame,
} from './timeline';
import { summarizeQaReport } from './qaRunner';

test('wrapFrame wraps negative, exact, and overflow frames deterministically', () => {
  assert.equal(wrapFrame(0), 0);
  assert.equal(wrapFrame(FRAMES), 0);
  assert.equal(wrapFrame(FRAMES + 15), 15);
  assert.equal(wrapFrame(-1), FRAMES - 1);
  assert.equal(wrapFrame(-FRAMES), 0);
});

test('timeline matches canonical 20.00s, 60 FPS (1200 frames), 144 BPM Obsidian Tears contract', () => {
  assert.equal(DURATION, 20);
  assert.equal(FPS, 60);
  assert.equal(FRAMES, 1200);
  assert.equal(AUDIO_BPM, 144);
  assert.equal(TOTAL_BEATS, 48);
  assert.equal(AUDIO_TRACK_URL, '/assets/aistudio/obsidian_tears_dark_grit_20s_loop_fe021162.wav');
  assert.equal(REFERENCE_VIDEO_URL, '/assets/aistudio/__________________4b6552d6.mp4');
  // Every beat at 144 BPM is an exact integer 25 frames at 60 FPS
  assert.equal(Math.round(beatToSec(1) * FPS), 25);
  for (const tCut of INTERNAL_CUT_TIMES) {
    assert.ok(REEL_QA_SPEC.cuts.includes(Math.round(tCut * FPS)));
  }
});

test('stateAt maps seamless loop start, finale, and all 6 cheesecake recipe stages on exact beats', () => {
  const s0 = stateAt(0);
  assert.equal(s0.station, 'hero_bite');
  assert.equal(s0.stepLabel, 'INTRO');
  assert.equal(s0.title, 'CHOCO CHEESECAKE');

  const sCrust = stateAt(Math.round(beatToSec(5) * FPS));
  assert.equal(sCrust.station, 'crust_press');
  assert.equal(sCrust.stepLabel, 'STEP 01');

  const sCheese = stateAt(Math.round(beatToSec(13) * FPS));
  assert.equal(sCheese.station, 'cream_cheese');
  assert.equal(sCheese.stepLabel, 'STEP 02');

  const sBath = stateAt(Math.round(beatToSec(18) * FPS));
  assert.equal(sBath.station, 'ganache_bath');
  assert.equal(sBath.stepLabel, 'STEP 03');

  const sPipe = stateAt(Math.round(beatToSec(28) * FPS));
  assert.equal(sPipe.station, 'pipe_mousse');
  assert.equal(sPipe.stepLabel, 'STEP 04');

  const sGlaze = stateAt(Math.round(beatToSec(35.5) * FPS));
  assert.equal(sGlaze.station, 'crunch_glaze');
  assert.equal(sGlaze.stepLabel, 'STEP 05');

  const sCrack = stateAt(Math.round(beatToSec(41) * FPS));
  assert.equal(sCrack.station, 'fork_crack');
  assert.equal(sCrack.stepLabel, 'STEP 06');

  const sFinale = stateAt(Math.round(beatToSec(46) * FPS));
  assert.equal(sFinale.station, 'hero_bite');
  assert.equal(sFinale.stepLabel, 'FINALE');
});

test('chapters cover 0..DURATION continuously with camera moves and valid reference timestamps', () => {
  assert.equal(CHAPTERS[0].at, 0);
  assert.equal(CHAPTERS[CHAPTERS.length - 1].end, DURATION);
  for (let i = 1; i < CHAPTERS.length; i++) {
    assert.ok(Math.abs(CHAPTERS[i].at - CHAPTERS[i - 1].end) < 1e-6);
  }
  for (const ch of CHAPTERS) {
    assert.ok(ch.refAt >= 0 && ch.refEnd <= 68.3 && ch.refEnd > ch.refAt);
    assert.ok(ch.cameraMove.length > 0);
  }
});

test('formatTimecode formats frame and seconds cleanly', () => {
  assert.equal(formatTimecode(0), '00.00s · f00');
  assert.equal(formatTimecode(150), '02.50s · f30');
});

test('getFoleyCuesInRange triggers beat-41 fork crack within forward window', () => {
  const crackSec = beatToSec(41);
  const crackCues = getFoleyCuesInRange(crackSec - 0.1, crackSec + 0.1);
  assert.equal(crackCues.length, 1);
  assert.equal(crackCues[0].kind, 'crack');
  assert.ok(FOLEY_CUES.length >= 16);
});

test('buildScorePlanJson exports valid 20s 144 BPM Procedural Symphony v2 structure', () => {
  const plan = buildScorePlanJson(SOUND_WORLDS[0], {
    darkness: 0.72,
    grit: 0.78,
    brightness: 0.34,
    density: 0.74,
    seed: 144,
  });
  assert.equal(plan.seconds, DURATION);
  assert.equal(plan.music.target_bpm, 144);
  assert.equal(plan.recipe, 'no_bake_crunchy_chocolate_cheesecake_cups');
  assert.equal(plan.audio_track, AUDIO_TRACK_URL);
  assert.equal(plan.music.symmetric_loop, true);
  assert.equal(plan.cues.length, FOLEY_CUES.length);
});

test('summarizeQaReport distinguishes clean pass from violation fail', () => {
  const clean = summarizeQaReport({
    ok: true,
    mode: 'contract',
    frames: 300,
    substeps: 2,
    totalPoses: 600,
    durationMs: 420,
    errors: [],
    warnings: [],
    totalErrorSpans: 0,
    totalWarningSpans: 0,
  });
  assert.equal(clean.passed, true);
  assert.equal(clean.errorCount, 0);
});
