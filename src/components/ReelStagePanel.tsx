import { useEffect, useRef } from 'react';
import {
  Camera,
  ChevronLeft,
  ChevronRight,
  Columns2,
  Film,
  Pause,
  Play,
  RotateCcw,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import {
  CHAPTERS,
  DURATION,
  FRAMES,
  REFERENCE_VIDEO_DURATION,
  REFERENCE_VIDEO_URL,
  formatTimecode,
  type ReelState,
} from '../engine/timeline';

interface ReelStagePanelProps {
  canvas: HTMLCanvasElement | null;
  currentState: ReelState;
  isPlaying: boolean;
  speed: number;
  audioSync: boolean;
  showReference: boolean;
  videoExportProgress: number | null;
  onTogglePlay: () => void;
  onStepFrame: (delta: number) => void;
  onSeekFrame: (frame: number) => void;
  onCycleSpeed: () => void;
  onToggleAudioSync: () => void;
  onToggleReference: () => void;
  onExportFrame: () => void;
  onExportVideo: () => void;
  onCancelExportVideo: () => void;
}

export function ReelStagePanel({
  canvas,
  currentState,
  isPlaying,
  speed,
  audioSync,
  showReference,
  videoExportProgress,
  onTogglePlay,
  onStepFrame,
  onSeekFrame,
  onCycleSpeed,
  onToggleAudioSync,
  onToggleReference,
  onExportFrame,
  onExportVideo,
  onCancelExportVideo,
}: ReelStagePanelProps) {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    const container = mountRef.current;
    if (!container || !canvas) return;
    canvas.className = 'pixel-canvas w-full h-full block';
    container.innerHTML = '';
    container.appendChild(canvas);
    return () => {
      if (canvas.parentElement === container) {
        container.removeChild(canvas);
      }
    };
  }, [canvas]);

  // Keep reference video synced to the active chapter timestamp when scrubbing or toggling playback
  useEffect(() => {
    const video = videoRef.current;
    if (!showReference || !video) return;
    if (Math.abs(video.currentTime - currentState.refTime) > 0.35) {
      try {
        video.currentTime = currentState.refTime;
      } catch {
        // Ignore seek before metadata is loaded
      }
    }
  }, [showReference, currentState.refTime]);

  useEffect(() => {
    const video = videoRef.current;
    if (!showReference || !video) return;
    video.playbackRate = speed * (REFERENCE_VIDEO_DURATION / DURATION);
    if (isPlaying) {
      void video.play().catch(() => {
        // Autoplay may be blocked until user gesture
      });
    } else {
      video.pause();
    }
  }, [showReference, isPlaying, speed]);

  return (
    <div className="flex flex-col items-center">
      {/* Studio Monitor Frame — 100% unobstructed 9:16 pixel-art viewport (+ optional side-by-side reference) */}
      <div
        className={`w-full rounded-lg bg-[#141720] border border-[#262b3a] p-3 transition-all ${
          showReference ? 'max-w-[620px]' : 'max-w-[330px] sm:max-w-[360px]'
        }`}
      >
        <div className="flex items-center justify-between gap-2 text-xs pb-2.5 mb-2.5 border-b border-[#222736]">
          <span className="font-mono text-[#f3f1ea] truncate">
            {currentState.stepLabel} · {currentState.title}
          </span>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={onToggleReference}
              aria-pressed={showReference}
              className={`inline-flex items-center gap-1.5 px-2 py-1 rounded text-[11px] font-medium border transition-colors whitespace-nowrap ${
                showReference
                  ? 'border-[#f5b82e] text-[#f5b82e] bg-[#1e212e]'
                  : 'border-[#2c3245] text-[#b8bece] hover:border-[#4b5470] hover:text-[#f3f1ea]'
              }`}
            >
              <Columns2 className="w-3 h-3" aria-hidden="true" />
              <span>{showReference ? 'Hide Ref' : 'Compare Ref'}</span>
            </button>
            <span
              data-testid="stage-timecode"
              className="font-mono tabular-nums text-[#f5b82e] whitespace-nowrap"
            >
              {formatTimecode(currentState.frame)}
            </span>
          </div>
        </div>

        <div className={showReference ? 'grid grid-cols-2 gap-2.5' : ''}>
          <div>
            {showReference && (
              <div className="text-[11px] font-mono text-[#8d94a8] mb-1.5 flex items-center justify-between">
                <span>3D Pixel Replica</span>
                <span className="tabular-nums">{currentState.t.toFixed(1)}s</span>
              </div>
            )}
            <div
              ref={mountRef}
              data-testid="reel-stage-canvas"
              data-station={currentState.station}
              data-playing={isPlaying ? 'true' : 'false'}
              className="relative w-full aspect-[9/16] bg-[#090c18] rounded-[4px] overflow-hidden border border-[#222736]"
            />
          </div>

          {showReference && (
            <div>
              <div className="text-[11px] font-mono text-[#8d94a8] mb-1.5 flex items-center justify-between">
                <span>Reference Video</span>
                <span className="tabular-nums">{currentState.refTime.toFixed(1)}s</span>
              </div>
              <div className="relative w-full aspect-[9/16] bg-[#090c18] rounded-[4px] overflow-hidden border border-[#222736]">
                <video
                  ref={videoRef}
                  src={REFERENCE_VIDEO_URL}
                  data-testid="reference-video"
                  muted
                  playsInline
                  loop
                  preload="metadata"
                  onLoadedMetadata={e => {
                    e.currentTarget.currentTime = currentState.refTime;
                  }}
                  className="w-full h-full object-cover block"
                />
              </div>
            </div>
          )}
        </div>

        {/* Frame Scrubber with chapter markers */}
        <div className="mt-3.5">
          <div className="relative flex items-center">
            <input
              type="range"
              aria-label="Timeline frame scrubber"
              min={0}
              max={FRAMES - 1}
              step={1}
              value={Math.floor(currentState.frame)}
              onChange={e => onSeekFrame(Number(e.target.value))}
              className="w-full studio-slider"
            />
          </div>
          <div className="relative h-2 mt-1" aria-hidden="true">
            {CHAPTERS.map(ch => (
              <span
                key={ch.id}
                className="absolute top-0 w-px h-2 bg-[#4a526a]"
                style={{ left: `${(ch.at / DURATION) * 100}%` }}
              />
            ))}
          </div>
          <div className="flex items-center justify-between text-[11px] font-mono tabular-nums text-[#8d94a8] mt-0.5">
            <span>00.00s</span>
            <span>Frame {Math.floor(currentState.frame)} / {FRAMES}</span>
            <span>{DURATION.toFixed(2)}s</span>
          </div>
        </div>

        {/* Transport Controls */}
        <div className="mt-3 pt-3 border-t border-[#222736] flex items-center justify-between gap-1.5">
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={onTogglePlay}
              aria-label={isPlaying ? 'Pause reel playback' : 'Play reel playback'}
              className="inline-flex items-center justify-center h-8 px-2.5 rounded-md bg-[#f5b82e] text-[#0e1016] hover:bg-[#ffc647] transition-colors font-semibold text-xs gap-1 whitespace-nowrap focus-visible:outline-2 focus-visible:outline-[#f5b82e] focus-visible:outline-offset-2"
            >
              {isPlaying ? (
                <>
                  <Pause className="w-3.5 h-3.5 fill-current" aria-hidden="true" />
                  <span>Pause</span>
                </>
              ) : (
                <>
                  <Play className="w-3.5 h-3.5 fill-current" aria-hidden="true" />
                  <span>Play</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={() => onStepFrame(-1)}
              aria-label="Previous frame"
              className="h-8 w-8 inline-flex items-center justify-center rounded-md border border-[#2c3245] text-[#d6dae6] hover:border-[#4b5470] hover:text-[#f3f1ea] transition-colors"
            >
              <ChevronLeft className="w-4 h-4" aria-hidden="true" />
            </button>

            <button
              type="button"
              onClick={() => onStepFrame(1)}
              aria-label="Next frame"
              className="h-8 w-8 inline-flex items-center justify-center rounded-md border border-[#2c3245] text-[#d6dae6] hover:border-[#4b5470] hover:text-[#f3f1ea] transition-colors"
            >
              <ChevronRight className="w-4 h-4" aria-hidden="true" />
            </button>

            <button
              type="button"
              onClick={() => onSeekFrame(0)}
              aria-label="Restart loop at frame 0"
              className="h-8 w-8 inline-flex items-center justify-center rounded-md border border-[#2c3245] text-[#d6dae6] hover:border-[#4b5470] hover:text-[#f3f1ea] transition-colors"
            >
              <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
          </div>

          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={onCycleSpeed}
              aria-label={`Playback speed ${speed}x`}
              className="h-8 px-2 rounded-md border border-[#2c3245] font-mono text-xs tabular-nums text-[#d6dae6] hover:border-[#4b5470] hover:text-[#f3f1ea] transition-colors whitespace-nowrap"
            >
              {speed}×
            </button>

            <button
              type="button"
              onClick={onToggleAudioSync}
              aria-label={audioSync ? 'Mute synced audio track and Foley' : 'Enable synced audio track and Foley'}
              aria-pressed={audioSync}
              className={`h-8 w-8 inline-flex items-center justify-center rounded-md border transition-colors ${
                audioSync
                  ? 'border-[#f5b82e] text-[#f5b82e] bg-[#1e212e]'
                  : 'border-[#2c3245] text-[#8d94a8] hover:text-[#f3f1ea]'
              }`}
            >
              {audioSync ? (
                <Volume2 className="w-4 h-4" aria-hidden="true" />
              ) : (
                <VolumeX className="w-4 h-4" aria-hidden="true" />
              )}
            </button>

            <button
              type="button"
              onClick={onExportFrame}
              disabled={videoExportProgress !== null}
              aria-label="Download current frame as PNG"
              title="Download PNG frame"
              className="h-8 w-8 inline-flex items-center justify-center rounded-md border border-[#2c3245] text-[#d6dae6] hover:border-[#f5b82e] hover:text-[#f5b82e] disabled:opacity-40 transition-colors"
            >
              <Camera className="w-4 h-4" aria-hidden="true" />
            </button>

            <button
              type="button"
              onClick={onExportVideo}
              disabled={videoExportProgress !== null}
              aria-label="Export 20-second Crunchy Chocolate Cheesecake video as WebM"
              title="Export Crunchy Chocolate Cheesecake reel with audio (.webm)"
              className="h-8 w-8 inline-flex items-center justify-center rounded-md border border-[#2c3245] text-[#d6dae6] hover:border-[#f5b82e] hover:text-[#f5b82e] disabled:opacity-40 transition-colors"
            >
              <Film className="w-4 h-4" aria-hidden="true" />
            </button>
          </div>
        </div>

        {videoExportProgress !== null && (
          <div className="mt-3 pt-2.5 border-t border-[#222736] flex items-center gap-2.5 text-xs">
            <span className="font-mono text-[#f5b82e] whitespace-nowrap">
              Exporting Video {Math.round(videoExportProgress * 100)}%
            </span>
            <div className="flex-1 h-1.5 rounded bg-[#222736] overflow-hidden">
              <div
                className="h-full bg-[#f5b82e] transition-all duration-150"
                style={{ width: `${Math.round(videoExportProgress * 100)}%` }}
              />
            </div>
            <button
              type="button"
              onClick={onCancelExportVideo}
              aria-label="Cancel video export"
              className="p-1 text-[#8d94a8] hover:text-[#f3f1ea] transition-colors"
            >
              <X className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
