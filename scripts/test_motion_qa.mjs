#!/usr/bin/env node
import { createHash } from 'node:crypto';
import { existsSync } from 'node:fs';
import { copyFile, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const SKILL_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const MOTION_QA = join(SKILL_ROOT, 'scripts', 'motion_qa.mjs');
const PUBLISH_PY = join(SKILL_ROOT, 'scripts', 'publish_reel.py');
const FIXTURES_DIR = join(SKILL_ROOT, 'tests', 'motion-qa', 'fixtures');

const PYTHON = process.env.PYTHON || join(process.env.USERPROFILE || '', 'miniconda3', 'python.exe');
const ENV = {
  ...process.env,
  REEL_NODE_MODULES: process.env.REEL_NODE_MODULES || 'E:\\QStuffs\\pixel-explainer-reels\\node_modules',
};

function runNode(args) {
  return spawnSync(process.execPath, args, { env: ENV, encoding: 'utf8', windowsHide: true });
}

function runPython(args) {
  const py = existsSync(PYTHON) ? PYTHON : 'python';
  return spawnSync(py, ['-B', ...args], { env: ENV, encoding: 'utf8', windowsHide: true });
}

function runFfmpeg(args) {
  const res = spawnSync('ffmpeg', args, { env: ENV, encoding: 'utf8', windowsHide: true });
  if (res.status !== 0) throw new Error(`ffmpeg failed: ${res.stderr}`);
}

function sha256(buf) {
  return createHash('sha256').update(buf).digest('hex');
}

async function main() {
  const work = join(tmpdir(), 'motion-qa-test-suite');
  await rm(work, { recursive: true, force: true });
  await mkdir(work, { recursive: true });

  const swept1Spec = join(work, 'swept_1sub.json');
  const sweptOrig = JSON.parse(await readFile(join(FIXTURES_DIR, 'swept.json'), 'utf8'));
  await writeFile(swept1Spec, JSON.stringify({ ...sweptOrig, substeps: 1 }, null, 2));

  const cases = [
    { name: 'clean', entry: 'clean.mjs', spec: join(FIXTURES_DIR, 'clean.json'), expectExit: 0, expectCodes: [], requireZeroWarnings: true },
    { name: 'clip', entry: 'clip.mjs', spec: join(FIXTURES_DIR, 'clean.json'), expectExit: 1, expectCodes: ['collision'] },
    { name: 'swept_4sub', entry: 'swept.mjs', spec: join(FIXTURES_DIR, 'swept.json'), expectExit: 1, expectCodes: ['collision'] },
    { name: 'swept_1sub', entry: 'swept.mjs', spec: swept1Spec, expectExit: 0, expectCodes: [] },
    { name: 'teleport', entry: 'teleport.mjs', spec: join(FIXTURES_DIR, 'clean.json'), expectExit: 1, expectCodes: ['trajectory-jump'] },
    { name: 'snap_rotation', entry: 'snap_rotation.mjs', spec: join(FIXTURES_DIR, 'clean.json'), expectExit: 1, expectCodes: ['rotation-jump'] },
    { name: 'symmetric_spin', entry: 'symmetric_spin.mjs', spec: join(FIXTURES_DIR, 'clean.json'), expectExit: 0, expectCodes: [] },
    { name: 'scale_blowup', entry: 'scale_blowup.mjs', spec: join(FIXTURES_DIR, 'clean.json'), expectExit: 1, expectCodes: ['shape-blowup'] },
    { name: 'nan', entry: 'nan.mjs', spec: join(FIXTURES_DIR, 'clean.json'), expectExit: 1, expectCodes: ['shape-invalid'] },
    { name: 'occluded_nameplate', entry: 'occluded_nameplate.mjs', spec: join(FIXTURES_DIR, 'clean.json'), expectExit: 1, expectCodes: ['nameplate-occluded'] },
    { name: 'hover', entry: 'hover.mjs', spec: join(FIXTURES_DIR, 'clean.json'), expectExit: 1, expectCodes: ['rest-gap'] },
    { name: 'escape_container', entry: 'escape_container.mjs', spec: join(FIXTURES_DIR, 'clean.json'), expectExit: 1, expectCodes: ['containment'] },
    { name: 'nondeterministic', entry: 'nondeterministic.mjs', spec: join(FIXTURES_DIR, 'clean.json'), expectExit: 1, expectCodes: ['nondeterministic'] },
    { name: 'integer_only_pose', entry: 'integer_only_pose.mjs', spec: join(FIXTURES_DIR, 'clean.json'), expectExit: 1, expectCodes: ['pose-ignores-substeps'] },
    { name: 'coincident_outline', entry: 'coincident_outline.mjs', spec: join(FIXTURES_DIR, 'clean.json'), expectExit: 1, expectCodes: ['outline-coincident'] },
  ];

  let failures = 0;
  for (const c of cases) {
    const outPath = join(work, `${c.name}_report.json`);
    const res = runNode([
      MOTION_QA,
      '--root', FIXTURES_DIR,
      '--entry', c.entry,
      '--spec', c.spec,
      '--out', outPath,
    ]);
    let report = null;
    if (existsSync(outPath)) {
      report = JSON.parse(await readFile(outPath, 'utf8'));
    }
    const codes = new Set((report?.errors ?? []).map(e => e.code));
    const missing = c.expectCodes.filter(code => !codes.has(code));
    const okExit = res.status === c.expectExit;
    const okZero = c.expectExit === 0 ? (report?.errors?.length === 0) : true;
    const okWarn = c.requireZeroWarnings ? (report?.warnings?.length === 0) : true;

    if (okExit && missing.length === 0 && okZero && okWarn) {
      console.log(`PASS fixture/${c.name} (exit=${res.status}, errors=[${[...codes].join(',')}], ${report?.stats?.elapsedMs}ms)`);
    } else {
      failures++;
      console.error(`FAIL fixture/${c.name}: exit=${res.status} (expected ${c.expectExit}), codes=[${[...codes].join(',')}], missing=[${missing.join(',')}], warnings=${report?.warnings?.length}`);
      if (res.stderr) console.error(res.stderr.trim());
    }
  }

  // Publisher gate tests
  const pubProj = join(work, 'pub_proj');
  await mkdir(pubProj, { recursive: true });
  await copyFile(join(FIXTURES_DIR, 'base.mjs'), join(pubProj, 'base.mjs'));
  await copyFile(join(FIXTURES_DIR, 'clean.mjs'), join(pubProj, 'clean.mjs'));

  const cleanSpec = JSON.parse(await readFile(join(FIXTURES_DIR, 'clean.json'), 'utf8'));
  cleanSpec.frames = 60;
  cleanSpec.contain[0].to = 60;
  cleanSpec.rest[0].to = 60;
  const spec1s = join(pubProj, 'clean_1s.json');
  await writeFile(spec1s, JSON.stringify(cleanSpec, null, 2));

  const candidateMp4 = join(work, 'candidate_1s.mp4');
  runFfmpeg([
    '-y', '-v', 'error',
    '-f', 'lavfi', '-i', 'testsrc2=size=1080x1920:rate=60:duration=1',
    '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=48000:duration=1',
    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-ac', '2', '-ar', '48000',
    candidateMp4,
  ]);
  const candSha = sha256(await readFile(candidateMp4));

  const reviewPath = join(work, 'review.json');
  await writeFile(reviewPath, JSON.stringify({
    candidate_sha256: candSha,
    fps: 60,
    frame_count: 60,
    playback: { status: 'pass', evidence: 'Synthetic 1s testsrc2 playback verified.' },
    loop: { status: 'pass', evidence: 'Test loop frame boundary verified.' },
    shots: [
      {
        id: 'main',
        start_frame: 0,
        end_frame: 60,
        collision: { status: 'pass', evidence: 'Verified via motion_qa fixture.' },
        branding: { status: 'pass', evidence: 'Deconstructia plaque visible across all 60 frames.' },
        motion: { status: 'pass', evidence: 'Smooth motion across all 60 frames.' },
        outlines: { status: 'pass', evidence: 'Distinct outline groups verified.' },
        encoded_native_frames: { status: 'pass', evidence: 'Test frames 0..59.' },
        second_view: { status: 'not_applicable', reason: 'All geometry visible from front camera.' },
        critical_spans: [{ start_frame: 0, end_frame: 60, status: 'pass', evidence: 'Full 1s span.' }],
      },
    ],
  }, null, 2));

  const validReportPath = join(work, 'valid_motion_report.json');
  const qaValid = runNode([
    MOTION_QA,
    '--root', pubProj,
    '--entry', 'clean.mjs',
    '--spec', spec1s,
    '--candidate', candidateMp4,
    '--out', validReportPath,
  ]);
  if (qaValid.status !== 0) {
    failures++;
    console.error('FAIL publisher setup: motion_qa on clean 1s fixture failed', qaValid.stdout, qaValid.stderr);
  }

  const basePubArgs = [
    PUBLISH_PY, candidateMp4,
    '--review', reviewPath,
    '--duration', '1',
    '--project-root', pubProj,
    '--slug', 'test_reel',
    '--check-only',
  ];

  // (a) No --motion-report
  const pubNoReport = runPython(basePubArgs);
  if (pubNoReport.status !== 0) {
    console.log('PASS publish/no_motion_report blocked');
  } else {
    failures++;
    console.error('FAIL publish/no_motion_report should be blocked');
  }

  // (b) Failing report
  const failingReportPath = join(work, 'failing_report.json');
  const validObj = JSON.parse(await readFile(validReportPath, 'utf8'));
  await writeFile(failingReportPath, JSON.stringify({
    ...validObj,
    passed: false,
    errors: [{ code: 'collision', from: 10, to: 11, objects: ['a', 'b'] }],
  }, null, 2));
  const pubFailing = runPython([...basePubArgs, '--motion-report', failingReportPath]);
  if (pubFailing.status !== 0) {
    console.log('PASS publish/failing_report blocked');
  } else {
    failures++;
    console.error('FAIL publish/failing_report should be blocked');
  }

  // (c) Wrong candidate hash
  const wrongHashPath = join(work, 'wrong_hash_report.json');
  await writeFile(wrongHashPath, JSON.stringify({
    ...validObj,
    candidate_sha256: '0'.repeat(64),
  }, null, 2));
  const pubWrongHash = runPython([...basePubArgs, '--motion-report', wrongHashPath]);
  if (pubWrongHash.status !== 0) {
    console.log('PASS publish/wrong_candidate_hash blocked');
  } else {
    failures++;
    console.error('FAIL publish/wrong_candidate_hash should be blocked');
  }

  // (e) Valid report BEFORE source edit -> must PASS
  const pubPass = runPython([...basePubArgs, '--motion-report', validReportPath]);
  if (pubPass.status === 0 && pubPass.stdout.includes('"checks_passed"')) {
    console.log('PASS publish/valid_report allowed');
  } else {
    failures++;
    console.error('FAIL publish/valid_report should pass:', pubPass.stdout, pubPass.stderr);
  }

  // (d) Source file edited after report -> must BLOCK
  await writeFile(join(pubProj, 'clean.mjs'), (await readFile(join(pubProj, 'clean.mjs'), 'utf8')) + '\n// modified\n');
  const pubEdited = runPython([...basePubArgs, '--motion-report', validReportPath]);
  if (pubEdited.status !== 0 && pubEdited.stderr.includes('Scene sources changed after motion QA')) {
    console.log('PASS publish/edited_source blocked');
  } else {
    failures++;
    console.error('FAIL publish/edited_source should be blocked with source-changed message:', pubEdited.stderr);
  }

  if (failures > 0) {
    console.error(`\n${failures} test(s) FAILED.`);
    process.exit(1);
  }
  console.log('\nAll motion QA & publisher gate tests PASSED.');
}

main().catch(err => {
  console.error(err);
  process.exit(1);
});
