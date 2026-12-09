#!/usr/bin/env node
import { execFile } from 'node:child_process';
import { existsSync } from 'node:fs';
import { mkdir } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { promisify } from 'node:util';

const execFileAsync = promisify(execFile);

function printHelp() {
  console.log(`Usage:
  node make_side_by_side.mjs --ref <ref.mp4> --replica <replica.mp4> --out <side_by_side.mp4> [options]

Options:
  --height <px>          Target common height for both videos (default: 1280, even number)
  --audio <ref|replica>  Which audio stream to keep in the comparison MP4 (default: replica)
  --timestamps           Burn a clean running seconds timestamp overlay on the output
  --help                 Show this help message`);
}

function parseArgs(argv) {
  const opts = { height: 1280, audio: 'replica', timestamps: false };
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === '--help' || arg === '-h') {
      printHelp();
      process.exit(0);
    } else if (arg === '--ref') {
      opts.ref = argv[++i];
    } else if (arg === '--replica') {
      opts.replica = argv[++i];
    } else if (arg === '--out') {
      opts.out = argv[++i];
    } else if (arg === '--height') {
      opts.height = Number(argv[++i]);
    } else if (arg === '--audio') {
      opts.audio = argv[++i];
    } else if (arg === '--timestamps') {
      opts.timestamps = true;
    } else {
      throw new Error(`Unknown option: ${arg}`);
    }
  }
  if (!opts.ref || !opts.replica || !opts.out) {
    throw new Error('--ref, --replica, and --out are required. Run with --help.');
  }
  if (!existsSync(opts.ref)) throw new Error(`Reference video not found: ${opts.ref}`);
  if (!existsSync(opts.replica)) throw new Error(`Replica video not found: ${opts.replica}`);
  if (!Number.isFinite(opts.height) || opts.height <= 0 || opts.height % 2 !== 0) {
    throw new Error('--height must be a positive even integer.');
  }
  if (!['ref', 'replica'].includes(opts.audio)) {
    throw new Error('--audio must be "ref" or "replica".');
  }
  return opts;
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  const outPath = resolve(opts.out);
  await mkdir(dirname(outPath), { recursive: true });

  const h = opts.height;
  // Preserve sharp edges on the pixel-art replica while smoothly scaling the live-action reference.
  let filter = `[0:v]scale=-2:${h}:flags=lanczos,setsar=1[refv];[1:v]scale=-2:${h}:flags=neighbor,setsar=1[repv];[refv][repv]hstack=inputs=2`;
  if (opts.timestamps) {
    filter += `,drawtext=text='%{pts\\:hms}':x=(w-text_w)/2:y=h-44:fontsize=24:fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=6`;
  }
  filter += '[vout]';

  const audioMap = opts.audio === 'ref' ? '0:a?' : '1:a?';
  const args = [
    '-y', '-loglevel', 'error',
    '-i', opts.ref,
    '-i', opts.replica,
    '-filter_complex', filter,
    '-map', '[vout]',
    '-map', audioMap,
    '-c:v', 'libx264', '-crf', '18', '-preset', 'fast', '-pix_fmt', 'yuv420p',
    '-c:a', 'aac', '-b:a', '192k',
    '-shortest', '-movflags', '+faststart',
    outPath,
  ];

  await execFileAsync('ffmpeg', args, { maxBuffer: 16 * 1024 * 1024 });
  console.log(`Side-by-side comparison written -> ${outPath}`);
}

main().catch(err => {
  console.error(err.stderr || err.message);
  process.exit(1);
});
