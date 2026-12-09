import type { CookingReelEngine } from './cookingScene';
import { AUDIO_TRACK_URL, DURATION, FPS } from './timeline';

export interface VideoExportOptions {
  /** Nearest-neighbor integer pixel scale (default 2 => 540x960 crisp vertical video). */
  scale?: number;
  /** Output video framerate (default 30 fps for smooth browser recording). */
  exportFps?: number;
  /** Progress callback receiving [0..1]. */
  onProgress?: (progress: number) => void;
  /** Optional AbortSignal to cancel recording cleanly. */
  signal?: AbortSignal;
}

function pickSupportedMimeType(hasAudio: boolean): string {
  if (typeof MediaRecorder === 'undefined') return '';
  const candidates = hasAudio
    ? ['video/webm;codecs=vp9,opus', 'video/webm;codecs=vp8,opus', 'video/webm']
    : ['video/webm;codecs=vp9', 'video/webm;codecs=vp8', 'video/webm'];
  for (const mime of candidates) {
    if (MediaRecorder.isTypeSupported(mime)) return mime;
  }
  return '';
}

/**
 * Records the complete 20-second (144 BPM) beat-synced Gateau Chocolat 3D pixel-art reel
 * with the uploaded anime rave audio track muxed into a downloadable WebM Blob.
 */
export async function exportGateauVideoBlob(
  engine: CookingReelEngine,
  options: VideoExportOptions = {},
): Promise<Blob> {
  const scale = options.scale ?? 2;
  const exportFps = options.exportFps ?? 30;
  const totalExportFrames = Math.round(DURATION * exportFps);
  const frameStep = FPS / exportFps;

  if (typeof MediaRecorder === 'undefined') {
    throw new Error('Video recording is not supported in this browser.');
  }

  const outW = engine.width * scale;
  const outH = engine.height * scale;

  const recCanvas = document.createElement('canvas');
  recCanvas.width = outW;
  recCanvas.height = outH;
  const ctx = recCanvas.getContext('2d', { alpha: false });
  if (!ctx) throw new Error('Could not initialize video export canvas.');
  ctx.imageSmoothingEnabled = false;

  const videoStream = recCanvas.captureStream(exportFps);
  const tracks: MediaStreamTrack[] = [...videoStream.getVideoTracks()];

  // Mux the uploaded 20s anime rave WAV directly into the WebM recording
  let exportAudioCtx: AudioContext | null = null;
  let exportAudioSrc: AudioBufferSourceNode | null = null;
  try {
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (AudioCtx) {
      const resp = await fetch(AUDIO_TRACK_URL);
      if (resp.ok) {
        const arr = await resp.arrayBuffer();
        exportAudioCtx = new AudioCtx();
        const buf = await exportAudioCtx.decodeAudioData(arr);
        const dest = exportAudioCtx.createMediaStreamDestination();
        const src = exportAudioCtx.createBufferSource();
        src.buffer = buf;
        const gain = exportAudioCtx.createGain();
        gain.gain.setValueAtTime(0.85, exportAudioCtx.currentTime);
        src.connect(gain).connect(dest);
        exportAudioSrc = src;
        tracks.push(...dest.stream.getAudioTracks());
      }
    }
  } catch {
    // Fallback gracefully to video-only WebM if audio muxing fails
  }

  const combinedStream = new MediaStream(tracks);
  const mimeType = pickSupportedMimeType(combinedStream.getAudioTracks().length > 0);
  const recorder = new MediaRecorder(
    combinedStream,
    mimeType ? { mimeType, videoBitsPerSecond: 6_000_000 } : undefined,
  );
  const chunks: BlobPart[] = [];

  recorder.ondataavailable = e => {
    if (e.data && e.data.size > 0) chunks.push(e.data);
  };

  const cleanupAudio = () => {
    if (exportAudioSrc) {
      try {
        exportAudioSrc.stop();
      } catch {
        // Ignore already stopped
      }
      exportAudioSrc = null;
    }
    if (exportAudioCtx) {
      void exportAudioCtx.close();
      exportAudioCtx = null;
    }
  };

  const finished = new Promise<Blob>((resolve, reject) => {
    recorder.onstop = () => {
      cleanupAudio();
      resolve(new Blob(chunks, { type: mimeType || 'video/webm' }));
    };
    recorder.onerror = () => {
      cleanupAudio();
      reject(new Error('MediaRecorder failed during video capture.'));
    };
  });

  recorder.start(250);
  if (exportAudioSrc) {
    exportAudioSrc.start(0);
  }

  const startMs = performance.now();
  const frameDurationMs = 1000 / exportFps;

  for (let i = 0; i < totalExportFrames; i++) {
    if (options.signal?.aborted) {
      recorder.stop();
      throw new DOMException('Video export cancelled', 'AbortError');
    }

    const reelFrame = Math.min(Math.round(i * frameStep), DURATION * FPS - 1);
    engine.render(reelFrame);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(engine.canvas, 0, 0, outW, outH);

    options.onProgress?.((i + 1) / totalExportFrames);

    // Real-time paced sleep so video frames stay locked to the live audio track
    const targetMs = startMs + (i + 1) * frameDurationMs;
    const waitMs = Math.max(4, targetMs - performance.now());
    await new Promise<void>(resolve => window.setTimeout(resolve, waitMs));
  }

  recorder.stop();
  return finished;
}
