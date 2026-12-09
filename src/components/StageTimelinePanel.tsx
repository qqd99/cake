import {
  AUDIO_BPM,
  CHAPTERS,
  DURATION,
  FPS,
  FRAMES,
  PALETTE_PRESETS,
  type ReelState,
} from '../engine/timeline';

interface StageTimelinePanelProps {
  currentState: ReelState;
  paletteId: string;
  showHud: boolean;
  showBranding: boolean;
  onSeekFrame: (frame: number) => void;
  onSelectPalette: (id: string) => void;
  onToggleHud: (value: boolean) => void;
  onToggleBranding: (value: boolean) => void;
}

export function StageTimelinePanel({
  currentState,
  paletteId,
  showHud,
  showBranding,
  onSeekFrame,
  onSelectPalette,
  onToggleHud,
  onToggleBranding,
}: StageTimelinePanelProps) {
  return (
    <div className="flex flex-col gap-8">
      {/* Chapter Sequencer */}
      <section aria-labelledby="chapters-heading">
        <div className="flex items-baseline justify-between mb-3">
          <h2 id="chapters-heading" className="text-base font-semibold text-[#f3f1ea] tracking-tight">
            Shot Chapters
          </h2>
          <span className="text-xs font-mono tabular-nums text-[#8d94a8]">
            {CHAPTERS.length} cuts · {DURATION.toFixed(2)}s · {FRAMES} frames · {AUDIO_BPM} BPM
          </span>
        </div>

        <div className="border-t border-[#262b3a] divide-y divide-[#1e2230]">
          {CHAPTERS.map(chapter => {
            const isActive = currentState.id === chapter.id;
            const startFrame = Math.round(chapter.at * FPS);
            return (
              <button
                key={chapter.id}
                type="button"
                onClick={() => onSeekFrame(startFrame)}
                className={`w-full text-left py-3 px-3 flex items-start justify-between gap-4 transition-colors focus-visible:outline-2 focus-visible:outline-[#f5b82e] focus-visible:outline-offset-[-2px] ${
                  isActive
                    ? 'bg-[#1b1f2c] text-[#f3f1ea]'
                    : 'bg-transparent text-[#b8bece] hover:bg-[#151822] hover:text-[#f3f1ea]'
                }`}
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <span
                      className={`font-mono text-xs tabular-nums ${
                        isActive ? 'text-[#f5b82e]' : 'text-[#7c8399]'
                      }`}
                    >
                      {chapter.stepLabel}
                    </span>
                    <span className="truncate">{chapter.title}</span>
                  </div>
                  <p className="text-xs text-[#8d94a8] mt-1 leading-relaxed">
                    {chapter.description}
                  </p>
                </div>
                <div className="text-right font-mono text-xs tabular-nums whitespace-nowrap shrink-0 pt-0.5">
                  <div className="text-[#8d94a8]">
                    {chapter.at.toFixed(2)}s – {chapter.end.toFixed(2)}s
                  </div>
                  <div className="text-[11px] text-[#666e85] mt-0.5">
                    Beats {chapter.beatStart}–{chapter.beatEnd} · {chapter.cameraMove}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* Palette LUT & Pipeline Overlays */}
      <section aria-labelledby="pipeline-heading" className="pt-6 border-t border-[#262b3a]">
        <h2 id="pipeline-heading" className="text-base font-semibold text-[#f3f1ea] tracking-tight mb-4">
          Pixel LUT & Stage Contract
        </h2>

        <div className="space-y-3 mb-6">
          <p className="text-xs text-[#8d94a8]">Quantized Bayer Dither Palette</p>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            {PALETTE_PRESETS.map(preset => {
              const selected = preset.id === paletteId;
              const swatches = [
                preset.palette.ink,
                preset.palette.ganache ?? preset.palette.dark,
                preset.palette.choco ?? preset.palette.rust,
                preset.palette.butter ?? preset.palette.gold,
                preset.palette.olive ?? preset.palette.leaf,
                preset.palette.cream ?? preset.palette.ivory,
              ];
              return (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => onSelectPalette(preset.id)}
                  className={`text-left p-3 rounded-md border transition-colors focus-visible:outline-2 focus-visible:outline-[#f5b82e] ${
                    selected
                      ? 'border-[#f5b82e] bg-[#1b1f2c]'
                      : 'border-[#262b3a] bg-[#13161f] hover:border-[#3c445c]'
                  }`}
                >
                  <div className="text-xs font-semibold text-[#f3f1ea] whitespace-nowrap truncate">
                    {preset.name}
                  </div>
                  <div className="flex items-center gap-1 mt-2" aria-hidden="true">
                    {swatches.map((hex, i) => (
                      <span
                        key={i}
                        className="h-3 flex-1 rounded-[2px] border border-white/10"
                        style={{ backgroundColor: hex }}
                      />
                    ))}
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-6 py-3 border-y border-[#262b3a]">
          <label className="inline-flex items-center gap-2.5 text-sm text-[#d6dae6] cursor-pointer">
            <input
              type="checkbox"
              checked={showHud}
              onChange={e => onToggleHud(e.target.checked)}
              className="h-4 w-4 rounded accent-[#f5b82e]"
            />
            <span>Compact 5×7 Pixel HUD</span>
          </label>
          <label className="inline-flex items-center gap-2.5 text-sm text-[#d6dae6] cursor-pointer">
            <input
              type="checkbox"
              checked={showBranding}
              onChange={e => onToggleBranding(e.target.checked)}
              className="h-4 w-4 rounded accent-[#f5b82e]"
            />
            <span>In-World @deconstructia Plaque</span>
          </label>
        </div>

        <dl className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-5 text-xs">
          <div>
            <dt className="text-[#8d94a8]">Internal Raster</dt>
            <dd className="font-mono tabular-nums text-[#f3f1ea] mt-1">270 × 480 px</dd>
          </div>
          <div>
            <dt className="text-[#8d94a8]">Delivery Scale</dt>
            <dd className="font-mono tabular-nums text-[#f3f1ea] mt-1">4× Nearest (1080p)</dd>
          </div>
          <div>
            <dt className="text-[#8d94a8]">Camera Rig</dt>
            <dd className="font-mono tabular-nums text-[#f3f1ea] mt-1">Perspective 35°</dd>
          </div>
          <div>
            <dt className="text-[#8d94a8]">Outline Pass</dt>
            <dd className="font-mono tabular-nums text-[#f3f1ea] mt-1">Layer 0 Ink / L1 Glass</dd>
          </div>
        </dl>
      </section>
    </div>
  );
}
