#!/usr/bin/env node
import { createHash } from 'node:crypto';
import { createServer } from 'node:http';
import { existsSync } from 'node:fs';
import { mkdir, readFile, readdir, writeFile } from 'node:fs/promises';
import { dirname, extname, isAbsolute, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
import { once } from 'node:events';

const SKILL_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const PROBE_PATH = join(SKILL_ROOT, 'templates', 'motion-qa-probe.mjs');

const MIME = {
  '.mjs': 'text/javascript',
  '.js': 'text/javascript',
  '.json': 'application/json',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
};

function printHelp() {
  console.log(`Usage:
  node motion_qa.mjs --root <projectRoot> --entry <relPath> --spec <qa-spec.json> --out <report.json> [options]

Options:
  --root <dir>           Project root served over HTTP (entry and imports live under it)
  --entry <relPath>      Entry ES module relative to --root (e.g. src/slug/reel.mjs)
  --spec <path>          Path to motion QA spec JSON
  --out <path>           Output report JSON path
  --candidate <mp4>      Optional candidate MP4 whose SHA-256 will be bound into the report
  --flags-sheet <png>    Optional contact sheet PNG of up to 16 flagged frames (if reel.sheet exists)
  --help                 Show this help message`);
}

function parseArgs(argv) {
  const opts = {};
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === '--help' || arg === '-h') {
      printHelp();
      process.exit(0);
    } else if (arg === '--root') {
      opts.root = resolve(argv[++i]);
    } else if (arg === '--entry') {
      opts.entry = argv[++i];
    } else if (arg === '--spec') {
      opts.spec = resolve(argv[++i]);
    } else if (arg === '--out') {
      opts.out = resolve(argv[++i]);
    } else if (arg === '--candidate') {
      opts.candidate = resolve(argv[++i]);
    } else if (arg === '--flags-sheet') {
      opts.flagsSheet = resolve(argv[++i]);
    } else {
      throw new Error(`Unknown option: ${arg}`);
    }
  }
  if (!opts.root || !opts.entry || !opts.spec || !opts.out) {
    throw new Error('--root, --entry, --spec, and --out are required. Run with --help.');
  }
  if (!existsSync(opts.root)) throw new Error(`Project root not found: ${opts.root}`);
  if (!existsSync(opts.spec)) throw new Error(`QA spec not found: ${opts.spec}`);
  if (opts.candidate && !existsSync(opts.candidate)) throw new Error(`Candidate MP4 not found: ${opts.candidate}`);

  const relEntry = opts.entry.replace(/\\/g, '/').replace(/^\/+/, '');
  const resolvedEntry = resolve(opts.root, relEntry);
  const relCheck = relative(opts.root, resolvedEntry);
  if (relCheck.startsWith('..') || isAbsolute(relCheck) || !existsSync(resolvedEntry)) {
    throw new Error(`Entry module not found under --root: ${opts.entry}`);
  }
  opts.entryRel = relCheck.replace(/\\/g, '/');
  return opts;
}

function sha256Buffer(buf) {
  return createHash('sha256').update(buf).digest('hex');
}

async function sha256File(path) {
  return sha256Buffer(await readFile(path));
}

function findDeps(...startDirs) {
  const candidates = [process.env.REEL_NODE_MODULES];
  for (const startDir of startDirs) {
    let cur = startDir;
    for (let i = 0; i < 6; i++) {
      candidates.push(join(cur, 'node_modules'));
      const parent = dirname(cur);
      if (parent === cur) break;
      cur = parent;
    }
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
      // Keep searching.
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

function specHintForCode(code) {
  if (code === 'collision') return 'colliders / pairs / pairs[].allow';
  if (code === 'containment') return 'contain / colliders';
  if (code === 'rest-gap') return 'rest';
  if (code.startsWith('trajectory') || code === 'rotation-jump' || code === 'visibility-pop') return 'trajectory / cuts';
  if (code.startsWith('shape')) return 'shape / cuts';
  if (code.startsWith('nameplate')) return 'nameplate';
  if (code.startsWith('outline')) return 'outline.acknowledge';
  if (code === 'nondeterministic' || code === 'pose-ignores-substeps') return 'reel.qa.pose(frame)';
  return 'spec';
}

const THREE_SHIM = `
import * as THREE_REAL from '/vendor/__real/three.module.js';
export * from '/vendor/__real/three.module.js';
const recorded = globalThis.__qaRecordedRenders || (globalThis.__qaRecordedRenders = []);
function record(scene, camera) {
  if (!scene || !camera || !camera.isPerspectiveCamera) return;
  let rec = recorded.find(r => r.scene === scene);
  if (!rec) {
    rec = { scene, camera, meshCount: 0 };
    recorded.push(rec);
  }
  rec.camera = camera;
  let count = 0;
  scene.traverse(o => { if (o.isMesh) count++; });
  if (count > rec.meshCount) rec.meshCount = count;
}
// WebGLRenderer assigns render() in its constructor, so wrap per instance.
export class WebGLRenderer extends THREE_REAL.WebGLRenderer {
  constructor(...args) {
    super(...args);
    const origRender = this.render;
    this.render = (scene, camera, ...rest) => {
      record(scene, camera);
      return origRender.call(this, scene, camera, ...rest);
    };
  }
}
`;

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  const { base: nodeModules, chromium } = findDeps(opts.root, SKILL_ROOT);
  const installedShell = await findChromiumExecutable();

  const specBytes = await readFile(opts.spec);
  const spec = JSON.parse(specBytes.toString('utf8'));
  const specSha = sha256Buffer(specBytes);
  const candidateSha = opts.candidate ? await sha256File(opts.candidate) : null;

  const servedFiles = new Map();
  const threeBuildDir = resolve(nodeModules, 'three', 'build');

  const html = `<!doctype html><meta charset="utf-8"><script type="importmap">{"imports":{"three":"/vendor/three.module.js"}}</script><script type="module" src="/${opts.entryRel}"></script><body style="margin:0;background:#1a1c2e"></body>`;

  const server = createServer(async (req, res) => {
    const pathname = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
    if (pathname === '/') {
      res.writeHead(200, { 'Content-Type': 'text/html' });
      res.end(html);
      return;
    }
    if (pathname === '/favicon.ico') {
      res.writeHead(204).end();
      return;
    }
    if (pathname === '/vendor/three.module.js') {
      res.writeHead(200, { 'Content-Type': 'text/javascript' });
      res.end(THREE_SHIM);
      return;
    }
    if (pathname.startsWith('/vendor/__real/')) {
      const sub = pathname.slice('/vendor/__real/'.length);
      const target = resolve(threeBuildDir, sub);
      const rel = relative(threeBuildDir, target);
      if (rel.startsWith('..') || isAbsolute(rel) || !existsSync(target)) {
        res.writeHead(404).end();
        return;
      }
      const data = await readFile(target);
      res.writeHead(200, { 'Content-Type': MIME[extname(target)] ?? 'application/octet-stream' });
      res.end(data);
      return;
    }
    if (pathname === '/__qa/motion-qa-probe.mjs') {
      const data = await readFile(PROBE_PATH);
      res.writeHead(200, { 'Content-Type': 'text/javascript' });
      res.end(data);
      return;
    }

    const relReq = pathname.replace(/^\/+/, '');
    const target = resolve(opts.root, relReq);
    const rel = relative(opts.root, target);
    if (rel.startsWith('..') || isAbsolute(rel) || !existsSync(target)) {
      res.writeHead(404).end();
      return;
    }
    try {
      const data = await readFile(target);
      servedFiles.set(rel.replace(/\\/g, '/'), sha256Buffer(data));
      res.writeHead(200, { 'Content-Type': MIME[extname(target)] ?? 'application/octet-stream' });
      res.end(data);
    } catch (err) {
      res.writeHead(500).end(err.message);
    }
  });

  let browser;
  try {
    await mkdir(dirname(opts.out), { recursive: true });
    server.listen(0, '127.0.0.1');
    await once(server, 'listening');

    browser = await chromium.launch({
      headless: true,
      executablePath: installedShell,
      args: ['--enable-gpu', '--use-angle=d3d11', '--enable-unsafe-swiftshader'],
    });
    const page = await browser.newPage({ viewport: { width: 270, height: 480 } });
    const browserErrors = [];
    page.on('pageerror', err => { browserErrors.push(err.message); console.error(err); });
    page.on('console', m => {
      if (m.type() === 'error' && !m.text().includes('404')) browserErrors.push(m.text());
    });

    await page.goto(`http://127.0.0.1:${server.address().port}/`);
    await page.waitForFunction(() => Boolean(window.reel || window.recipe), { timeout: 60000 });

    const probeResult = await page.evaluate(async ({ spec }) => {
      const THREE = await import('/vendor/three.module.js');
      const { runMotionQa } = await import('/__qa/motion-qa-probe.mjs');
      const api = window.reel || window.recipe;
      if (api.qa) {
        const qa = api.qa;
        const frames = spec.frames ?? qa.frames ?? Math.round(32 * (spec.fps ?? qa.fps ?? 60));
        const fps = spec.fps ?? qa.fps ?? 60;
        const substeps = spec.substeps ?? 4;
        const result = runMotionQa({
          THREE,
          scene: qa.scene,
          camera: qa.camera,
          pose: qa.pose,
          shotAt: qa.shotAt,
          frames,
          substeps,
          spec,
          outlineGroupOf: qa.outlineGroupOf,
          mode: 'contract',
        });
        return { mode: 'contract', fps, frames, substeps, hasSheet: typeof api.sheet === 'function', ...result };
      }

      // Legacy fallback: capture (scene, camera) via Three WebGLRenderer shim
      const recorded = globalThis.__qaRecordedRenders || [];
      if (recorded.length === 0) {
        if (typeof api.render === 'function') api.render(0);
        else if (typeof api.still === 'function') api.still(0);
      }
      if (recorded.length === 0) {
        throw new Error('Legacy scene did not render any PerspectiveCamera scene.');
      }
      recorded.sort((a, b) => b.meshCount - a.meshCount);
      const { scene, camera } = recorded[0];
      const pose = typeof api.render === 'function'
        ? frame => api.render(Math.round(frame))
        : frame => api.still(Math.round(frame));
      const fps = spec.fps ?? 60;
      const frames = spec.frames ?? Math.round(32 * fps);
      const result = runMotionQa({
        THREE,
        scene,
        camera,
        pose,
        shotAt: undefined,
        frames,
        substeps: 1,
        spec,
        outlineGroupOf: undefined,
        mode: 'legacy',
      });
      return { mode: 'legacy', fps, frames, substeps: 1, hasSheet: typeof api.sheet === 'function', ...result };
    }, { spec });

    if (opts.flagsSheet && probeResult.hasSheet) {
      const picked = [];
      const seen = new Set();
      for (const span of [...probeResult.errors, ...probeResult.warnings]) {
        if (!seen.has(span.worstFrame)) {
          seen.add(span.worstFrame);
          picked.push(span.worstFrame);
          if (picked.length >= 16) break;
        }
      }
      if (picked.length > 0) {
        const sheetUrl = await page.evaluate(idxs => (window.reel || window.recipe).sheet(idxs), picked);
        await mkdir(dirname(opts.flagsSheet), { recursive: true });
        await writeFile(opts.flagsSheet, Buffer.from(sheetUrl.slice(sheetUrl.indexOf(',') + 1), 'base64'));
      }
    }

    const passed = probeResult.errors.length === 0 && browserErrors.length === 0;
    const sourceFiles = Object.fromEntries([...servedFiles.entries()].sort((a, b) => a[0].localeCompare(b[0])));

    const report = {
      tool: 'motion_qa',
      version: 1,
      mode: probeResult.mode,
      passed,
      substeps: probeResult.substeps,
      frames_checked: probeResult.frames,
      fps: probeResult.fps,
      spec_sha256: specSha,
      candidate_sha256: candidateSha,
      root: opts.root,
      entry: opts.entryRel,
      source_files: sourceFiles,
      errors: probeResult.errors,
      warnings: probeResult.warnings,
      browser_errors: browserErrors,
      stats: probeResult.stats,
    };

    await writeFile(opts.out, JSON.stringify(report, null, 2));

    console.log(
      `motion_qa ${passed ? 'PASS' : 'FAIL'} [${report.mode}] ` +
      `frames=${report.frames_checked} substeps=${report.substeps} ` +
      `errors=${report.errors.length} warnings=${report.warnings.length} ` +
      `(${report.stats.elapsedMs}ms) -> ${opts.out}`,
    );
    for (const span of report.errors.slice(0, 10)) {
      console.log(
        `  ERROR ${span.code} frames ${span.from}..${span.to} (worst=${span.worstFrame}) ` +
        `objects=[${span.objects.join(', ')}] spec=${specHintForCode(span.code)} :: ${span.message}`,
      );
    }
    if (browserErrors.length) {
      for (const e of browserErrors) console.log(`  BROWSER_ERROR :: ${e}`);
    }

    if (!passed) process.exitCode = 1;
  } finally {
    await browser?.close();
    server.close();
  }
}

main().catch(err => {
  console.error(err.message);
  process.exit(1);
});
