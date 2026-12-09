#!/usr/bin/env node
import { createServer } from 'node:http';
import { existsSync } from 'node:fs';
import { mkdir, readFile, readdir, rename, rm, writeFile } from 'node:fs/promises';
import { dirname, extname, isAbsolute, join, relative, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { once } from 'node:events';

const MOTION_QA_SCRIPT = fileURLToPath(new URL('../scripts/motion_qa.mjs', import.meta.url));

function printHelp() {
  console.log(`Usage:
  node render-runner.mjs --entry <scene.mjs> [options]

Options:
  --entry <path>         Path to scene entry ES module (must set window.reel or window.recipe)
  --out <path>           Output MP4 path (default: <qa-dir>/replica_candidate.mp4)
  --qa-dir <dir>         Directory for preview sheets and temp encode files
  --audio <path>         Optional WAV/MP3/AAC soundtrack to mux with the pixel render
  --preview              Render preview contact sheet + wrap strip only (fast QA)
  --diff                 Render still PNG frames across chapter midpoints
  --qa-spec <path>       Motion QA spec JSON to enforce before encoding
  --root <dir>           Project root for motion_qa (default: entry file directory)
  --width <px>           Internal pixel width (default: 270)
  --height <px>          Internal pixel height (default: 480)
  --scale <int>          Nearest-neighbor upscale multiplier (default: 4)
  --fps <num>            Frame rate (default: 60)
  --duration <sec>       Total duration in seconds (default: 32)
  --help                 Show this help message`);
}

function parseArgs(argv) {
  const opts = {
    width: 270,
    height: 480,
    scale: 4,
    fps: 60,
    duration: 32,
    preview: false,
    diff: false,
    qaDir: join(tmpdir(), 'pixel-reel-qa'),
  };
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === '--help' || arg === '-h') {
      printHelp();
      process.exit(0);
    } else if (arg === '--entry') {
      opts.entry = resolve(argv[++i]);
    } else if (arg === '--out') {
      opts.out = resolve(argv[++i]);
    } else if (arg === '--qa-dir') {
      opts.qaDir = resolve(argv[++i]);
    } else if (arg === '--audio') {
      opts.audio = resolve(argv[++i]);
    } else if (arg === '--preview') {
      opts.preview = true;
    } else if (arg === '--diff') {
      opts.diff = true;
    } else if (arg === '--qa-spec') {
      opts.qaSpec = resolve(argv[++i]);
    } else if (arg === '--root') {
      opts.root = resolve(argv[++i]);
    } else if (arg === '--width') {
      opts.width = Number(argv[++i]);
    } else if (arg === '--height') {
      opts.height = Number(argv[++i]);
    } else if (arg === '--scale') {
      opts.scale = Number(argv[++i]);
    } else if (arg === '--fps') {
      opts.fps = Number(argv[++i]);
    } else if (arg === '--duration') {
      opts.duration = Number(argv[++i]);
    } else {
      throw new Error(`Unknown option: ${arg}`);
    }
  }
  if (!opts.entry) throw new Error('--entry <scene.mjs> is required. Run with --help.');
  if (!existsSync(opts.entry)) throw new Error(`Entry script not found: ${opts.entry}`);
  if (opts.audio && !existsSync(opts.audio)) throw new Error(`Audio file not found: ${opts.audio}`);
  if (opts.qaSpec && !existsSync(opts.qaSpec)) throw new Error(`QA spec not found: ${opts.qaSpec}`);
  if (opts.root && !existsSync(opts.root)) throw new Error(`Project root not found: ${opts.root}`);
  opts.out = opts.out ?? join(opts.qaDir, 'replica_candidate.mp4');
  return opts;
}

async function runMotionQaGate(opts, entryDir) {
  const rootDir = opts.root ?? entryDir;
  const entryRel = relative(rootDir, opts.entry);
  if (entryRel.startsWith('..') || isAbsolute(entryRel)) {
    throw new Error(`--entry (${opts.entry}) must live inside --root (${rootDir}).`);
  }
  const reportOut = join(opts.qaDir, 'motion-report.json');
  const flagsOut = join(opts.qaDir, 'motion-flags.png');
  const args = [
    MOTION_QA_SCRIPT,
    '--root', rootDir,
    '--entry', entryRel.replace(/\\/g, '/'),
    '--spec', opts.qaSpec,
    '--out', reportOut,
    '--flags-sheet', flagsOut,
  ];
  const child = spawn(process.execPath, args, { stdio: 'inherit', windowsHide: true });
  const [code] = await once(child, 'exit');
  if (code !== 0) {
    throw new Error(`Motion QA failed (exit ${code}); encoding aborted. See ${reportOut}`);
  }
}

function findDeps(startDir) {
  const candidates = [process.env.REEL_NODE_MODULES];
  let cur = startDir;
  for (let i = 0; i < 6; i++) {
    candidates.push(join(cur, 'node_modules'));
    const parent = dirname(cur);
    if (parent === cur) break;
    cur = parent;
  }
  if (process.env.LOCALAPPDATA) {
    candidates.push(join(process.env.LOCALAPPDATA, 'HamsterPixelProof', 'node_modules'));
  }
  for (const base of candidates) {
    if (!base || !existsSync(join(base, 'three', 'build', 'three.module.js'))) continue;
    try {
      const { chromium } = createRequire(join(dirname(base), 'package.json'))('playwright');
      return { base, chromium };
    } catch {
      // Keep searching ancestor node_modules folders.
    }
  }
  throw new Error('Could not find "three" and "playwright" in node_modules (or REEL_NODE_MODULES).');
}

async function findChromiumExecutable() {
  if (process.env.REEL_CHROMIUM_PATH && existsSync(process.env.REEL_CHROMIUM_PATH)) {
    return process.env.REEL_CHROMIUM_PATH;
  }
  const browserHome = process.env.LOCALAPPDATA && join(process.env.LOCALAPPDATA, 'ms-playwright');
  const localBuilds = browserHome && existsSync(browserHome) ? await readdir(browserHome) : [];
  return [
    ...localBuilds
      .filter(p => p.startsWith('chromium_headless_shell-'))
      .sort()
      .reverse()
      .map(p => join(browserHome, p, 'chrome-headless-shell-win64', 'chrome-headless-shell.exe')),
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  ].find(p => p && existsSync(p));
}

const MIME = {
  '.mjs': 'text/javascript',
  '.js': 'text/javascript',
  '.json': 'application/json',
  '.png': 'image/png',
};

function pngBuffer(dataUrl) {
  return Buffer.from(dataUrl.slice(dataUrl.indexOf(',') + 1), 'base64');
}

async function encodeMp4(page, opts) {
  const frames = Math.round(opts.duration * opts.fps);
  const outW = opts.width * opts.scale;
  const outH = opts.height * opts.scale;
  const pending = join(dirname(opts.out), 'replica_pending.mp4');
  await mkdir(dirname(opts.out), { recursive: true });

  const ffArgs = [
    '-nostdin', '-y', '-v', 'error',
    '-f', 'image2pipe', '-vcodec', 'png', '-framerate', String(opts.fps), '-i', 'pipe:0',
  ];
  if (opts.audio) {
    ffArgs.push('-i', opts.audio, '-map', '0:v:0', '-map', '1:a:0', '-c:a', 'aac', '-b:a', '256k', '-ar', '48000');
  } else {
    ffArgs.push('-map', '0:v:0');
  }
  ffArgs.push(
    '-vf', `scale=${outW}:${outH}:flags=neighbor:out_color_matrix=bt709,format=yuv420p`,
    '-c:v', 'libx264', '-crf', '17', '-preset', 'fast', '-threads:v', '8', '-x264-params', 'no-deblock=1',
    '-colorspace', 'bt709', '-color_trc', 'bt709', '-color_primaries', 'bt709',
    '-use_editlist', '1', '-movflags', '+faststart',
    pending,
  );

  const child = spawn('ffmpeg', ffArgs, { stdio: ['pipe', 'inherit', 'inherit'], windowsHide: true });
  const end = Promise.race([
    once(child, 'exit').then(([code]) => { if (code) throw new Error(`FFmpeg exited ${code}`); }),
    once(child.stdin, 'error').then(([err]) => { throw err; }),
  ]);
  end.catch(() => {});

  try {
    for (let start = 0; start < frames; start += 12) {
      const images = await page.evaluate(({ first, count }) => {
        const api = window.reel || window.recipe;
        return api.frames(first, count);
      }, { first: start, count: Math.min(12, frames - start) });
      for (const data of images) {
        if (!child.stdin.write(pngBuffer(data))) await Promise.race([once(child.stdin, 'drain'), end]);
      }
      if (start % 240 === 0) console.log(`${start + images.length} / ${frames}`);
    }
    child.stdin.end();
    await end;
    await rename(pending, opts.out);
  } finally {
    if (child.exitCode === null) child.kill();
    await rm(pending, { force: true });
  }
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  const entryDir = dirname(opts.entry);
  const entryName = opts.entry.slice(entryDir.length + 1).replace(/\\/g, '/');
  const { base: nodeModules, chromium } = findDeps(entryDir);
  const installedShell = await findChromiumExecutable();

  const html = `<!doctype html><meta charset="utf-8"><script type="importmap">{"imports":{"three":"/vendor/three.module.js"}}</script><script type="module" src="/app/${entryName}"></script><body style="margin:0;background:#1a1c2e"></body>`;

  const server = createServer(async (req, res) => {
    const pathname = new URL(req.url, 'http://localhost').pathname;
    if (pathname === '/') {
      res.writeHead(200, { 'Content-Type': 'text/html' });
      res.end(html);
      return;
    }
    let filePath = null;
    if (pathname.startsWith('/vendor/')) {
      filePath = join(nodeModules, 'three', 'build', pathname.slice('/vendor/'.length));
    } else if (pathname.startsWith('/app/')) {
      const candidate = resolve(entryDir, pathname.slice('/app/'.length));
      if (candidate.startsWith(entryDir)) filePath = candidate;
    }
    if (!filePath || !existsSync(filePath)) {
      res.writeHead(404).end();
      return;
    }
    try {
      const data = await readFile(filePath);
      res.writeHead(200, { 'Content-Type': MIME[extname(filePath)] ?? 'application/octet-stream' });
      res.end(data);
    } catch (err) {
      res.writeHead(500).end(err.message);
    }
  });

  let browser;
  try {
    await mkdir(opts.qaDir, { recursive: true });
    server.listen(0, '127.0.0.1');
    await once(server, 'listening');
    browser = await chromium.launch({
      headless: true,
      executablePath: installedShell,
      args: ['--enable-gpu', '--use-angle=d3d11', '--enable-unsafe-swiftshader'],
    });
    const page = await browser.newPage({ viewport: { width: opts.width, height: opts.height } });
    const errors = [];
    page.on('pageerror', err => { errors.push(err.message); console.error(err); });
    page.on('console', m => { if (m.type() === 'error' && !m.text().includes('404')) errors.push(m.text()); });

    await page.goto(`http://127.0.0.1:${server.address().port}`);
    await page.waitForFunction(() => Boolean(window.reel || window.recipe));

    const frames = Math.round(opts.duration * opts.fps);
    const makeSheet = list => page.evaluate(idxs => (window.reel || window.recipe).sheet(idxs), list).then(pngBuffer);
    const sampleTimes = Array.from({ length: 16 }, (_, i) => Math.round(((i + 0.5) / 16) * (frames - 1)));
    await writeFile(join(opts.qaDir, 'preview_sheet.png'), await makeSheet(sampleTimes));

    if (opts.diff) {
      for (const [i, idx] of sampleTimes.entries()) {
        const url = await page.evaluate(n => (window.reel || window.recipe).still(n), idx);
        await writeFile(join(opts.qaDir, `mid_${String(i).padStart(2, '0')}.png`), pngBuffer(url));
      }
      console.log('Midpoint diff frames written to', opts.qaDir);
    }

    if (opts.preview) {
      await writeFile(
        join(opts.qaDir, 'wrap.png'),
        await makeSheet([frames - 4, frames - 3, frames - 2, frames - 1, 0, 1, 2, 3]),
      );
      console.log('Preview sheets written to', opts.qaDir);
    } else if (!opts.diff) {
      if (opts.qaSpec) {
        await runMotionQaGate(opts, entryDir);
      } else {
        console.log('No --qa-spec: publish_reel.py will refuse this candidate without a passing motion report.');
      }
      const loop = await page.evaluate(last => {
        const api = window.reel || window.recipe;
        const a = api.still(0);
        const previous = api.still(last - 1);
        const boundary = api.still(last);
        return { wrap: a === boundary, repeat: a === api.still(0), moves: a !== previous };
      }, frames);
      console.log('Loop check:', loop);
      if (!loop.wrap || !loop.repeat || !loop.moves) throw new Error(`Loop check failed: ${JSON.stringify(loop)}`);
      await encodeMp4(page, opts);
      console.log('Replica MP4 encoded ->', opts.out);
    }

    if (errors.length) throw new Error(`Browser errors: ${errors.join('; ')}`);
  } finally {
    await browser?.close();
    server.close();
  }
}

main().catch(err => {
  console.error(err.message);
  process.exit(1);
});
