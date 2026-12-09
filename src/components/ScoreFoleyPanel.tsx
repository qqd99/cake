import { Download, Music2, Square, Volume2 } from 'lucide-react';
import {
  AUDIO_TRACK_URL,
  FOLEY_CUES,
  FPS,
  SOUND_WORLDS,
  type FoleyCue,
  type SoundWorldPreset,
} from '../engine/timeline';

export interface MusicParams {
  darkness: number;
  brightness: number;
  grit: number;
  density: number;
  seed: number;
}

interface ScoreFoleyPanelProps {
  selectedWorld: SoundWorldPreset;
  params: MusicParams;
  isGroovePlaying: boolean;
  playingSample: string | null;
  currentTimeSec: number;
  onSelectWorld: (world: SoundWorldPreset) => void;
  onChangeParams: (next: Partial<MusicParams>) => void;
  onToggleGroove: () => void;
  onTriggerFoley: (cue: FoleyCue) => void;
  onSeekFrame: (frame: number) => void;
  onPlaySample: (id: string, url: string) => void;
  onExportScorePlan: () => void;
}

const BUNDLED_SAMPLES = [
  {
    id: 'obsidian-tears-master',
    title: 'Obsidian Tears Dark Grit (20s · 144 BPM)',
    source: 'obsidian_tears_dark_grit_20s_loop_fe021162.wav',
    url: AUDIO_TRACK_URL,
  },
  {
    id: 'sonatina-choir',
    title: 'Sonatina Choir Demo',
    source: 'music_engine/out/Sonatina Choir - Demo Chorus.wav',
    url: '/audio/sonatina-choir.wav',
  },
  {
    id: 'salamander-c4',
    title: 'Salamander Grand C4',
    source: 'music_engine/Salamander/C4v12.wav',
    url: '/audio/salamander-c4.wav',
  },
];

export function ScoreFoleyPanel({
  selectedWorld,
  params,
  isGroovePlaying,
  playingSample,
  currentTimeSec,
  onSelectWorld,
  onChangeParams,
  onToggleGroove,
  onTriggerFoley,
  onSeekFrame,
  onPlaySample,
  onExportScorePlan,
}: ScoreFoleyPanelProps) {
  return (
    <div className="flex flex-col gap-7">
      {/* Sound World Selector */}
      <section aria-labelledby="sound-world-heading">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <div>
            <h2 id="sound-world-heading" className="text-base font-semibold text-[#f3f1ea] tracking-tight">
              Procedural Symphony v2 Score
            </h2>
            <p className="text-xs text-[#8d94a8] mt-0.5">
              Select a sound world preset and preview synth harmony with synchronized Foley cues.
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={onToggleGroove}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold rounded-md transition-colors whitespace-nowrap ${
                isGroovePlaying
                  ? 'bg-[#dc2626] text-white hover:bg-[#ef4444]'
                  : 'bg-[#f5b82e] text-[#0e1016] hover:bg-[#ffc647]'
              }`}
            >
              {isGroovePlaying ? (
                <>
                  <Square className="w-3.5 h-3.5 fill-current" aria-hidden="true" />
                  <span>Stop Preview</span>
                </>
              ) : (
                <>
                  <Music2 className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>Preview Groove</span>
                </>
              )}
            </button>
            <button
              type="button"
              onClick={onExportScorePlan}
              className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium rounded-md border border-[#343b50] text-[#f3f1ea] hover:border-[#f5b82e] hover:text-[#f5b82e] transition-colors whitespace-nowrap"
            >
              <Download className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Export JSON</span>
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 mt-4">
          {SOUND_WORLDS.map(world => {
            const active = world.id === selectedWorld.id;
            return (
              <button
                key={world.id}
                type="button"
                onClick={() => onSelectWorld(world)}
                className={`text-left p-3 rounded-md border transition-colors focus-visible:outline-2 focus-visible:outline-[#f5b82e] ${
                  active
                    ? 'border-[#f5b82e] bg-[#1b1f2c]'
                    : 'border-[#262b3a] bg-[#13161f] hover:border-[#3c445c]'
                }`}
              >
                <div className="flex items-baseline justify-between gap-2">
                  <span className="text-xs font-semibold text-[#f3f1ea] truncate">{world.name}</span>
                  <span className="font-mono text-[11px] tabular-nums text-[#f5b82e] shrink-0">
                    {world.bpm} BPM
                  </span>
                </div>
                <div className="text-[11px] text-[#8d94a8] mt-1">{world.category}</div>
                <p className="text-xs text-[#a5acc0] mt-1.5 leading-snug line-clamp-2">
                  {world.summary}
                </p>
              </button>
            );
          })}
        </div>
      </section>

      {/* Expressive Synthesis Sliders */}
      <section aria-labelledby="synth-params-heading" className="pt-6 border-t border-[#262b3a]">
        <h3 id="synth-params-heading" className="text-sm font-semibold text-[#f3f1ea] mb-4">
          Score Shaping Parameters
        </h3>
        <div className="grid grid-cols-2 gap-x-6 gap-y-4">
          {(
            [
              ['darkness', 'Darkness'],
              ['brightness', 'Brightness'],
              ['grit', 'Grit'],
              ['density', 'Density'],
            ] as const
          ).map(([key, label]) => (
            <div key={key} className="space-y-1.5">
              <div className="flex items-center justify-between text-xs">
                <label htmlFor={`param-${key}`} className="text-[#b8bece]">
                  {label}
                </label>
                <span className="font-mono tabular-nums text-[#f3f1ea]">
                  {params[key].toFixed(2)}
                </span>
              </div>
              <input
                id={`param-${key}`}
                type="range"
                min={0}
                max={1}
                step={0.02}
                value={params[key]}
                onChange={e => onChangeParams({ [key]: Number(e.target.value) })}
                className="w-full studio-slider"
              />
            </div>
          ))}
        </div>
      </section>

      {/* Synchronized Cooking Foley Cues */}
      <section aria-labelledby="foley-cues-heading" className="pt-6 border-t border-[#262b3a]">
        <div className="flex items-baseline justify-between mb-3">
          <h3 id="foley-cues-heading" className="text-sm font-semibold text-[#f3f1ea]">
            Action-Exact Foley Cues
          </h3>
          <span className="text-xs font-mono tabular-nums text-[#8d94a8]">
            {FOLEY_CUES.length} triggers synced to timeline
          </span>
        </div>

        <div className="border-t border-[#262b3a] divide-y divide-[#1e2230] max-h-56 overflow-y-auto">
          {FOLEY_CUES.map(cue => {
            const isNearPlayhead = Math.abs(currentTimeSec - cue.at) < 0.35;
            return (
              <div
                key={cue.id}
                className={`py-2.5 px-2 flex items-center justify-between gap-3 text-xs transition-colors ${
                  isNearPlayhead ? 'bg-[#1b1f2c]' : 'hover:bg-[#151822]'
                }`}
              >
                <div className="flex items-center gap-3 min-w-0">
                  <button
                    type="button"
                    onClick={() => onSeekFrame(Math.round(cue.at * FPS))}
                    className="font-mono tabular-nums text-[#f5b82e] hover:underline whitespace-nowrap shrink-0"
                  >
                    {cue.at.toFixed(2)}s
                  </button>
                  <span className="text-[#f3f1ea] truncate">{cue.label}</span>
                  <span className="text-[#7c8399] font-mono hidden sm:inline">· {cue.kind}</span>
                </div>
                <button
                  type="button"
                  onClick={() => onTriggerFoley(cue)}
                  aria-label={`Audition ${cue.label}`}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-[#343b50] text-[#d6dae6] hover:border-[#f5b82e] hover:text-[#f5b82e] transition-colors whitespace-nowrap shrink-0"
                >
                  <Volume2 className="w-3 h-3" aria-hidden="true" />
                  <span>Audition</span>
                </button>
              </div>
            );
          })}
        </div>
      </section>

      {/* Bundled Acoustic Sample Banks */}
      <section aria-labelledby="sample-bank-heading" className="pt-6 border-t border-[#262b3a]">
        <h3 id="sample-bank-heading" className="text-sm font-semibold text-[#f3f1ea] mb-3">
          Bundled Repository Sample Banks
        </h3>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          {BUNDLED_SAMPLES.map(sample => {
            const active = playingSample === sample.id;
            return (
              <button
                key={sample.id}
                type="button"
                onClick={() => onPlaySample(sample.id, sample.url)}
                className={`text-left p-3 rounded-md border transition-colors ${
                  active
                    ? 'border-[#f5b82e] bg-[#1b1f2c]'
                    : 'border-[#262b3a] bg-[#13161f] hover:border-[#3c445c]'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-[#f3f1ea] truncate">
                    {sample.title}
                  </span>
                  <Volume2
                    className={`w-3.5 h-3.5 shrink-0 ${active ? 'text-[#f5b82e]' : 'text-[#8d94a8]'}`}
                    aria-hidden="true"
                  />
                </div>
                <div className="text-[11px] font-mono text-[#7c8399] mt-1 truncate" title={sample.source}>
                  {sample.source.split('/').pop()}
                </div>
              </button>
            );
          })}
        </div>
      </section>
    </div>
  );
}
