import { createServer } from 'node:http';
import { existsSync } from 'node:fs';
import { mkdir, readFile, writeFile, readdir, rm, rename } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { DURATION, FPS, FRAMES } from './timeline.mjs';

const dir = dirname(fileURLToPath(import.meta.url));
const root = resolve(dir, '../..');
const fallback = process.env.LOCALAPPDATA && join(process.env.LOCALAPPDATA, 'HamsterPixelProof', 'node_modules');
let chromium;
const deps = [process.env.REEL_NODE_MODULES, join(root, 'node_modules'), fallback].find(base => {
  if (!base || !existsSync(join(base, 'three', 'build', 'three.module.js'))) return false;
  try {
    chromium = createRequire(join(dirname(base), 'package.json'))('playwright').chromium;
    return true;
  } catch {
    return false;
  }
});
if (!deps) throw Error('Three.js and Playwright are required.');

const browserHome = process.env.LOCALAPPDATA && join(process.env.LOCALAPPDATA, 'ms-playwright');
const localBuilds = browserHome && existsSync(browserHome) ? await readdir(browserHome) : [];
const installedShell = [
  process.env.REEL_CHROMIUM_PATH,
  ...localBuilds
    .filter(p => p.startsWith('chromium_headless_shell-'))
    .sort()
    .reverse()
    .map(p => join(browserHome, p, 'chrome-headless-shell-win64', 'chrome-headless-shell.exe')),
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
].find(p => p && existsSync(p));

const preview = process.argv.includes('--preview');
const diff = process.argv.includes('--diff');
const audioArgIdx = process.argv.indexOf('--audio');
const explicitAudio = audioArgIdx !== -1 ? process.argv[audioArgIdx + 1] : null;

const html = '<!doctype html><meta charset="utf-8"><script type="importmap">{"imports":{"three":"/vendor/three.module.js"}}</script><script type="module" src="/src/salted_egg_crab/reel.mjs"></script><body style="margin:0;background:#1a1c2e"></body>';

const files = new Map([
  ...['reel', 'models', 'geometry', 'physics', 'prep', 'cook', 'finish', 'timeline'].map(name => ['/src/salted_egg_crab/' + name + '.mjs', join(dir, name + '.mjs')]),
  ...['models', 'cutting', 'timeline'].map(name => ['/src/potato_bites/' + name + '.mjs', join(root, 'src', 'potato_bites', name + '.mjs')]),
  ...['clock', 'pixel', 'hud', 'timeline', 'branding'].map(name => ['/src/' + name + '.mjs', join(root, 'src', name + '.mjs')]),
  ...['kitchen', 'timeline', 'grid'].map(name => ['/src/matcha_yogurt/' + name + '.mjs', join(root, 'src', 'matcha_yogurt', name + '.mjs')]),
  ...['three.module.js', 'three.core.js'].map(name => ['/vendor/' + name, join(deps, 'three', 'build', name)]),
  ['/refs/watermark/Avatar.png', join(root, 'refs', 'watermark', 'Avatar.png')],
]);

const server = createServer(async (req, res) => {
  const key = new URL(req.url, 'http://localhost').pathname;
  if (key === '/') {
    res.writeHead(200, { 'Content-Type': 'text/html' });
    res.end(html);
    return;
  }
  const path = files.get(key);
  if (!path) {
    res.writeHead(404).end();
    return;
  }
  try {
    const data = await readFile(path);
    res.writeHead(200, { 'Content-Type': path.endsWith('.png') ? 'image/png' : 'text/javascript' });
    res.end(data);
  } catch (error) {
    res.writeHead(500).end(error.message);
  }
});

const out = join(root, 'out');
const imageDir = join(out, 'image');
const stem = 'salted_egg_crab_pixel';
const qa = join(tmpdir(), 'salted-egg-crab-qa');
const savedAudio = explicitAudio ?? join(out, 'audio', '38', 'full-mix.wav');
const file = join(qa, stem + '_candidate.mp4');
const pending = join(qa, stem + '_pending.mp4');

function png(url) {
  return Buffer.from(url.slice(url.indexOf(',') + 1), 'base64');
}

async function encode(page, audio) {
  const child = spawn(
    'ffmpeg',
    [
      '-nostdin', '-y', '-v', 'error',
      '-f', 'image2pipe', '-vcodec', 'png', '-framerate', String(FPS), '-i', 'pipe:0',
      '-i', audio,
      '-map', '0:v:0', '-map', '1:a:0',
      '-vf', 'scale=1080:1920:flags=neighbor:out_color_matrix=bt709,format=yuv420p',
      '-c:v', 'libx264', '-crf', '17', '-preset', 'fast', '-threads:v', '8', '-x264-params', 'no-deblock=1',
      '-colorspace', 'bt709', '-color_trc', 'bt709', '-color_primaries', 'bt709',
      '-c:a', 'aac', '-b:a', '256k', '-use_editlist', '1', '-movflags', '+faststart',
      pending,
    ],
    { stdio: ['pipe', 'inherit', 'inherit'], windowsHide: true },
  );
  const end = Promise.race([
    once(child, 'exit').then(([c]) => { if (c) throw Error('FFmpeg exited ' + c); }),
    once(child.stdin, 'error').then(([error]) => { throw error; }),
  ]);
  end.catch(() => {});
  try {
    for (let start = 0; start < FRAMES; start += 12) {
      const images = await page.evaluate(
        ({ start, count }) => window.recipe.frames(start, count),
        { start, count: Math.min(12, FRAMES - start) },
      );
      for (const data of images) {
        if (!child.stdin.write(png(data))) await Promise.race([once(child.stdin, 'drain'), end]);
      }
      if (start % 240 === 0) console.log((start + images.length) + ' / ' + FRAMES);
    }
    child.stdin.end();
    await end;
    await rename(pending, file);
  } finally {
    if (child.exitCode === null) child.kill();
    await rm(pending, { force: true });
  }
}

let browser;
try {
  await Promise.all([imageDir, qa].map(path => mkdir(path, { recursive: true })));
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  browser = await chromium.launch({
    headless: true,
    executablePath: process.env.REEL_CHROMIUM_PATH || installedShell,
    args: ['--enable-gpu', '--use-angle=d3d11', '--enable-unsafe-swiftshader'],
  });
  const page = await browser.newPage({ viewport: { width: 270, height: 480 } });
  const errors = [];
  page.on('pageerror', err => { errors.push(err.message); console.error(err); });
  page.on('console', m => { if (m.type() === 'error' && !m.text().includes('404')) errors.push(m.text()); });

  await page.goto('http://127.0.0.1:' + server.address().port);
  await page.waitForFunction(() => Boolean(window.recipe));

  const inFrames = list => list.map(t => Math.round(FPS * t));
  const atChapters = inFrames([0.5, 2.2, 3.1, 4.4, 6.2, 9.5, 10.9, 12.25, 13.6, 15.5, 16.9, 17.65, 19.2, 22.5, 23.8, 25.6, 26.8, 28.5, 30.6, 31.6]);
  const actionChecks = {
    intro_claw_qa: [0.05, 0.25, 0.45, 0.70, 0.95, 1.20, 1.40, 1.55],
    v6_spin_scale_qa: [1.80, 2.20, 2.55, 2.85, 3.02, 3.25, 3.45, 3.85],
    v6_tray_prep_qa: [4.35, 4.65, 4.95, 5.30, 5.85, 6.45, 8.35, 9.65],
    v6_bowl_floor_qa: [10.10, 10.75, 11.05, 11.45, 11.95, 12.15, 12.35, 12.55],
    v6_fry_spider_qa: [13.45, 13.85, 15.55, 16.05, 16.45, 16.85, 17.10, 17.28],
    v6_sauce_ribbon_qa: [17.35, 17.50, 17.68, 17.85, 18.02, 18.22, 18.45, 19.20],
    v6_toss_height_qa: [22.25, 22.48, 22.62, 22.90, 23.22, 23.85, 24.48, 24.80],
    v6_claw_cooked_qa: [25.00, 25.35, 25.70, 26.00, 26.40, 26.75, 27.10, 27.45],
    v6_big_ice_qa: [27.52, 27.85, 28.25, 28.70, 29.15, 29.70, 30.25, 30.80],
  };

  const makeSheet = frames => page.evaluate(n => window.recipe.sheet(n), frames).then(png);
  await writeFile(join(qa, stem + '_preview_sheet.png'), await makeSheet(atChapters));

  if (diff) {
    const diffTimes = [0.55, 2.25, 3.10, 4.45, 6.20, 8.45, 9.65, 11.20, 12.25, 13.60, 15.55, 16.90, 17.75, 23.20, 26.15, 28.90];
    for (let i = 0; i < diffTimes.length; i++) {
      const n = Math.round(FPS * diffTimes[i]);
      const url = await page.evaluate(idx => window.recipe.still(idx), n);
      await writeFile(join(qa, `v6_mid_${String(i).padStart(2, '0')}.png`), png(url));
    }
    console.log('Midpoint diff frames written to', qa);
  }
  if (preview) {
    for (const [name, times] of Object.entries(actionChecks)) {
      await writeFile(join(qa, name + '.png'), await makeSheet(inFrames(times)));
    }
    await writeFile(join(qa, 'wrap.png'), await makeSheet([FRAMES - 4, FRAMES - 3, FRAMES - 2, FRAMES - 1, 0, 1, 2, 3]));
    console.log('Preview sheets written to', qa);
  } else if (!diff) {
    if (!existsSync(savedAudio)) throw Error('Missing audio file at ' + savedAudio);
    const loop = await page.evaluate(last => {
      const a = window.recipe.still(0);
      const previous = window.recipe.still(last - 1);
      const boundary = window.recipe.still(last);
      return { wrap: a === boundary, repeat: a === window.recipe.still(0), moves: a !== previous };
    }, FRAMES);
    console.log('Loop check:', loop);
    if (!loop.wrap || !loop.repeat || !loop.moves) throw Error('Loop check failed: ' + JSON.stringify(loop));
    await encode(page, savedAudio);
    console.log('Candidate MP4 encoded to', file);
  }
  if (errors.length) throw Error('Browser errors: ' + errors.join('; '));
} finally {
  await browser?.close();
  server.close();
}
