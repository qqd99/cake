#!/usr/bin/env node
import { execFile } from 'node:child_process';
import { existsSync } from 'node:fs';
import { mkdir, readFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { promisify } from 'node:util';

const execFileAsync = promisify(execFile);

function printHelp() {
  console.log(`Usage:
  node verify_replica.mjs --video <replica.mp4> [options]

Options:
  --ref-video <orig.mp4>      Assert identical video stream properties (after -c:v copy mux)
  --wav <audio.wav>           Check PCM WAV duration, RMS dBFS, peak dBFS, and zero clipped samples
  --max-duration-diff <sec>   Allowed duration delta vs ref-video (default: 0.05)
  --extract-at <t1,t2,...>    Comma-separated timestamps in seconds to extract PNG frames
  --out-dir <dir>             Directory for extracted verification PNGs (required with --extract-at)
  --help                      Show this help message`);
}

function parseArgs(argv) {
  const opts = { maxDurationDiff: 0.05, extractAt: [] };
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === '--help' || arg === '-h') {
      printHelp();
      process.exit(0);
    } else if (arg === '--video') {
      opts.video = argv[++i];
    } else if (arg === '--ref-video') {
      opts.refVideo = argv[++i];
    } else if (arg === '--wav') {
      opts.wav = argv[++i];
    } else if (arg === '--max-duration-diff') {
      opts.maxDurationDiff = Number(argv[++i]);
    } else if (arg === '--extract-at') {
      opts.extractAt = (argv[++i] ?? '').split(',').map(s => Number(s.trim())).filter(Number.isFinite);
    } else if (arg === '--out-dir') {
      opts.outDir = argv[++i];
    } else {
      throw new Error(`Unknown option: ${arg}`);
    }
  }
  if (!opts.video) throw new Error('--video is required. Run with --help.');
  if (!existsSync(opts.video)) throw new Error(`Video not found: ${opts.video}`);
  if (opts.refVideo && !existsSync(opts.refVideo)) throw new Error(`Reference video not found: ${opts.refVideo}`);
  if (opts.wav && !existsSync(opts.wav)) throw new Error(`WAV file not found: ${opts.wav}`);
  if (opts.extractAt.length > 0 && !opts.outDir) throw new Error('--out-dir is required when using --extract-at.');
  return opts;
}

async function probeMedia(path) {
  const { stdout } = await execFileAsync('ffprobe', [
    '-v', 'error',
    '-show_entries', 'format=duration,size',
    '-show_entries', 'stream=index,codec_type,codec_name,pix_fmt,width,height,r_frame_rate,nb_frames,sample_rate,channels',
    '-of', 'json',
    path,
  ]);
  return JSON.parse(stdout);
}

function analyzeWavBuffer(buf) {
  if (buf.toString('ascii', 0, 4) !== 'RIFF' || buf.toString('ascii', 8, 12) !== 'WAVE') {
    throw new Error('Not a valid RIFF/WAVE file.');
  }
  let offset = 12;
  let fmt = null;
  let dataChunk = null;

  while (offset + 8 <= buf.length) {
    const id = buf.toString('ascii', offset, offset + 4);
    const size = buf.readUInt32LE(offset + 4);
    const payloadStart = offset + 8;
    const payloadEnd = Math.min(buf.length, payloadStart + size);
    if (id === 'fmt ') {
      let audioFormat = buf.readUInt16LE(payloadStart);
      const channels = buf.readUInt16LE(payloadStart + 2);
      const sampleRate = buf.readUInt32LE(payloadStart + 4);
      const bitsPerSample = buf.readUInt16LE(payloadStart + 14);
      if (audioFormat === 0xfffe && size >= 26) {
        audioFormat = buf.readUInt16LE(payloadStart + 24);
      }
      fmt = { audioFormat, channels, sampleRate, bitsPerSample };
    } else if (id === 'data') {
      dataChunk = buf.subarray(payloadStart, payloadEnd);
    }
    offset = payloadStart + size + (size % 2);
  }

  if (!fmt || !dataChunk) throw new Error('WAV missing fmt or data chunk.');
  const bytesPerSample = fmt.bitsPerSample / 8;
  const totalSamples = Math.floor(dataChunk.length / bytesPerSample);
  const totalFrames = Math.floor(totalSamples / fmt.channels);

  let clipped = 0;
  let peak = 0;
  let sumSq = 0;

  for (let i = 0; i < totalSamples; i++) {
    const byteOff = i * bytesPerSample;
    let norm = 0;
    if (fmt.audioFormat === 1 && fmt.bitsPerSample === 16) {
      const s = dataChunk.readInt16LE(byteOff);
      if (s >= 32767 || s <= -32768) clipped++;
      norm = s / 32768.0;
    } else if (fmt.audioFormat === 1 && fmt.bitsPerSample === 24) {
      let s = dataChunk[byteOff] | (dataChunk[byteOff + 1] << 8) | (dataChunk[byteOff + 2] << 16);
      if (s & 0x800000) s |= ~0xffffff;
      if (s >= 8388607 || s <= -8388608) clipped++;
      norm = s / 8388608.0;
    } else if (fmt.audioFormat === 1 && fmt.bitsPerSample === 32) {
      const s = dataChunk.readInt32LE(byteOff);
      if (s >= 2147483647 || s <= -2147483648) clipped++;
      norm = s / 2147483648.0;
    } else if (fmt.audioFormat === 3 && fmt.bitsPerSample === 32) {
      const s = dataChunk.readFloatLE(byteOff);
      if (Math.abs(s) >= 1.0) clipped++;
      norm = s;
    } else {
      throw new Error(`Unsupported WAV encoding: format=${fmt.audioFormat} bits=${fmt.bitsPerSample}`);
    }
    const absVal = Math.abs(norm);
    if (absVal > peak) peak = absVal;
    sumSq += norm * norm;
  }

  const rms = Math.sqrt(sumSq / Math.max(1, totalSamples));
  return {
    ...fmt,
    durationS: totalFrames / fmt.sampleRate,
    clippedSamples: clipped,
    peakDbfs: peak > 0 ? 20 * Math.log10(peak) : -120,
    rmsDbfs: rms > 0 ? 20 * Math.log10(rms) : -120,
  };
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  const info = await probeMedia(opts.video);
  const v = info.streams?.find(s => s.codec_type === 'video');
  const a = info.streams?.find(s => s.codec_type === 'audio');
  const dur = Number(info.format?.duration ?? 0);

  if (!v) throw new Error('Video stream missing.');
  console.log(`Video: ${v.codec_name} ${v.pix_fmt} ${v.width}x${v.height} @ ${v.r_frame_rate} fps | frames=${v.nb_frames ?? '?'} | dur=${dur.toFixed(6)}s`);
  if (a) {
    console.log(`Audio: ${a.codec_name} ${a.sample_rate}Hz ch=${a.channels}`);
  } else {
    console.log('Audio: none');
  }

  let ok = true;
  if (opts.refVideo) {
    const refInfo = await probeMedia(opts.refVideo);
    const rv = refInfo.streams?.find(s => s.codec_type === 'video');
    const rDur = Number(refInfo.format?.duration ?? 0);
    const diff = Math.abs(dur - rDur);
    const parity = Boolean(
      rv &&
      v.codec_name === rv.codec_name &&
      v.pix_fmt === rv.pix_fmt &&
      v.width === rv.width &&
      v.height === rv.height &&
      v.r_frame_rate === rv.r_frame_rate &&
      v.nb_frames === rv.nb_frames &&
      diff <= opts.maxDurationDiff,
    );
    console.log(`Ref video parity: ${parity} (durDiff=${diff.toFixed(6)}s)`);
    if (!parity) ok = false;
  }

  if (opts.wav) {
    const wavStats = analyzeWavBuffer(await readFile(opts.wav));
    const wavOk = wavStats.clippedSamples === 0 && wavStats.peakDbfs <= -0.6;
    console.log(
      `WAV: ${wavStats.sampleRate}Hz ${wavStats.bitsPerSample}-bit ch=${wavStats.channels} ` +
      `dur=${wavStats.durationS.toFixed(3)}s | clipped=${wavStats.clippedSamples} | ` +
      `peak=${wavStats.peakDbfs.toFixed(2)} dBFS | rms=${wavStats.rmsDbfs.toFixed(2)} dBFS | ok=${wavOk}`,
    );
    if (!wavOk) ok = false;
  }

  if (opts.extractAt.length > 0) {
    const outDir = resolve(opts.outDir);
    await mkdir(outDir, { recursive: true });
    for (const t of opts.extractAt) {
      const pngPath = join(outDir, `verify_${t.toFixed(2).replace('.', '_')}s.png`);
      await execFileAsync('ffmpeg', [
        '-y', '-loglevel', 'error',
        '-ss', String(t), '-i', opts.video, '-frames:v', '1', pngPath,
      ]);
      console.log(`Extracted verification frame -> ${pngPath}`);
    }
  }

  if (!ok) {
    throw new Error('Verification checks failed.');
  }
}

main().catch(err => {
  console.error(err.stderr || err.message);
  process.exit(1);
});
