#!/usr/bin/env node
import { execFile } from 'node:child_process';
import { existsSync } from 'node:fs';
import { mkdir, readdir, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { promisify } from 'node:util';

const execFileAsync = promisify(execFile);

function printHelp() {
  console.log(`Usage:
  node extract_reference_frames.mjs --input <ref.mp4> --out <dir> [options]

Options:
  --fps <n>              Overview frame extraction rate (default: 1)
  --window <a-b:fps>     High-FPS window sweep, repeatable (e.g. 1.5-4.5:3)
  --width <px>           Optional output width keeping aspect ratio (default: 480)
  --contact-sheet        Build a 4-column tiled PNG overview from extracted frames
  --help                 Show this help message`);
}

function parseArgs(argv) {
  const opts = { fps: 1, width: 480, windows: [], contactSheet: false };
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === '--help' || arg === '-h') {
      printHelp();
      process.exit(0);
    } else if (arg === '--input') {
      opts.input = argv[++i];
    } else if (arg === '--out') {
      opts.out = argv[++i];
    } else if (arg === '--fps') {
      opts.fps = Number(argv[++i]);
    } else if (arg === '--width') {
      opts.width = Number(argv[++i]);
    } else if (arg === '--window') {
      const raw = argv[++i] ?? '';
      const m = raw.match(/^(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?):(\d+(?:\.\d+)?)$/);
      if (!m) throw new Error(`Invalid --window "${raw}". Expected <start>-<end>:<fps>, e.g. 1.5-4.5:3`);
      opts.windows.push({ start: Number(m[1]), end: Number(m[2]), fps: Number(m[3]) });
    } else if (arg === '--contact-sheet') {
      opts.contactSheet = true;
    } else {
      throw new Error(`Unknown option: ${arg}`);
    }
  }
  if (!opts.input || !opts.out) throw new Error('--input and --out are required. Run with --help.');
  if (!existsSync(opts.input)) throw new Error(`Input video not found: ${opts.input}`);
  if (!Number.isFinite(opts.fps) || opts.fps <= 0) throw new Error('--fps must be positive.');
  if (!Number.isFinite(opts.width) || opts.width <= 0) throw new Error('--width must be positive.');
  return opts;
}

async function runTool(cmd, args) {
  try {
    return await execFileAsync(cmd, args, { maxBuffer: 16 * 1024 * 1024 });
  } catch (err) {
    throw new Error(`${cmd} failed (${err.code ?? 'error'}): ${err.stderr || err.message}`);
  }
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  const outDir = resolve(opts.out);
  const overviewDir = join(outDir, 'overview');
  await mkdir(overviewDir, { recursive: true });

  const { stdout: probeJson } = await runTool('ffprobe', [
    '-v', 'error',
    '-show_entries', 'format=duration,size,bit_rate',
    '-show_entries', 'stream=index,codec_type,codec_name,pix_fmt,width,height,r_frame_rate,nb_frames,sample_rate,channels',
    '-of', 'json',
    opts.input,
  ]);
  await writeFile(join(outDir, 'probe.json'), probeJson, 'utf8');
  const probe = JSON.parse(probeJson);
  const vStream = probe.streams?.find(s => s.codec_type === 'video');
  console.log(`Probed: ${vStream?.width}x${vStream?.height} ${vStream?.codec_name} @ ${vStream?.r_frame_rate} fps | duration=${probe.format?.duration}s`);

  await runTool('ffmpeg', [
    '-y', '-loglevel', 'error',
    '-i', opts.input,
    '-vf', `fps=${opts.fps},scale=${opts.width}:-2`,
    join(overviewDir, 'frame_%04d.png'),
  ]);
  const overviewFiles = (await readdir(overviewDir)).filter(f => f.endsWith('.png'));
  console.log(`Extracted ${overviewFiles.length} overview frames at ${opts.fps} FPS -> ${overviewDir}`);

  if (opts.contactSheet && overviewFiles.length > 0) {
    const cols = 4;
    const rows = Math.ceil(overviewFiles.length / cols);
    const sheetPath = join(outDir, 'overview_contact_sheet.png');
    await runTool('ffmpeg', [
      '-y', '-loglevel', 'error',
      '-framerate', '1',
      '-i', join(overviewDir, 'frame_%04d.png'),
      '-vf', `tile=${cols}x${rows}:padding=4:color=#1a1c2e`,
      '-frames:v', '1',
      sheetPath,
    ]);
    console.log(`Wrote overview contact sheet -> ${sheetPath}`);
  }

  for (const [idx, w] of opts.windows.entries()) {
    const dur = Math.max(0.01, w.end - w.start);
    const winDir = join(outDir, `window_${idx + 1}_${w.start.toFixed(2)}-${w.end.toFixed(2)}_${w.fps}fps`);
    await mkdir(winDir, { recursive: true });
    await runTool('ffmpeg', [
      '-y', '-loglevel', 'error',
      '-ss', String(w.start), '-t', String(dur),
      '-i', opts.input,
      '-vf', `fps=${w.fps},scale=${opts.width}:-2`,
      join(winDir, 'frame_%04d.png'),
    ]);
    const count = (await readdir(winDir)).filter(f => f.endsWith('.png')).length;
    console.log(`Window ${idx + 1} (${w.start}-${w.end}s @ ${w.fps} FPS): ${count} frames -> ${winDir}`);
  }
}

main().catch(err => {
  console.error(err.message);
  process.exit(1);
});
