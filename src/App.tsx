import { useCallback, useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import type { MotionQaReport } from './types/studio';
import { ContactSheetModal } from './components/ContactSheetModal';
import { MotionQaPanel } from './components/MotionQaPanel';
import { ReelStagePanel } from './components/ReelStagePanel';
import { ScoreFoleyPanel, type MusicParams } from './components/ScoreFoleyPanel';
import { StageTimelinePanel } from './components/StageTimelinePanel';
import { studioAudio } from './engine/audioEngine';
import { createCookingReelEngine, type CookingReelEngine } from './engine/cookingScene';
import { executeReelMotionQa, type QaSummary } from './engine/qaRunner';
import { exportGateauVideoBlob } from './engine/videoExporter';
import {
  FPS,
  PALETTE_PRESETS,
  SOUND_WORLDS,
  buildScorePlanJson,
  getFoleyCuesInRange,
  stateAt,
  wrapFrame,
  type FoleyCue,
  type ReelState,
  type SoundWorldPreset,
} from './engine/timeline';

type WorkspaceTab = 'stage' | 'qa' | 'score';

const INITIAL_FRAME = 0;

export function App() {
  const [activeTab, setActiveTab] = useState<WorkspaceTab>('stage');
  const [canvasEl, setCanvasEl] = useState<HTMLCanvasElement | null>(null);
  const [currentState, setCurrentState] = useState<ReelState>(() => stateAt(INITIAL_FRAME));
  const [isPlaying, setIsPlaying] = useState<boolean>(() => {
    if (typeof window === 'undefined') return false;
    return new URLSearchParams(window.location.search).get('autostart') === '1';
  });
  const [speed, setSpeed] = useState<number>(1);
  const [audioSync, setAudioSync] = useState<boolean>(true);
  const [paletteId, setPaletteId] = useState<string>(PALETTE_PRESETS[0].id);
  const [showHud, setShowHud] = useState<boolean>(true);
  const [showBranding, setShowBranding] = useState<boolean>(true);
  const [showReference, setShowReference] = useState<boolean>(false);

  // Motion QA state
  const [qaReport, setQaReport] = useState<MotionQaReport | null>(null);
  const [qaSummary, setQaSummary] = useState<QaSummary | null>(null);
  const [isRunningQa, setIsRunningQa] = useState<boolean>(false);
  const [sampleStride, setSampleStride] = useState<number>(6);
  const [injectFault, setInjectFault] = useState<boolean>(false);

  // Score & Foley state
  const [selectedWorld, setSelectedWorld] = useState<SoundWorldPreset>(SOUND_WORLDS[0]);
  const [musicParams, setMusicParams] = useState<MusicParams>({
    darkness: SOUND_WORLDS[0].darkness,
    brightness: SOUND_WORLDS[0].brightness,
    grit: SOUND_WORLDS[0].grit,
    density: SOUND_WORLDS[0].density,
    seed: 202,
  });
  const [isGroovePlaying, setIsGroovePlaying] = useState<boolean>(false);
  const [playingSample, setPlayingSample] = useState<string | null>(null);

  // Contact sheet modal & WebM video export
  const [contactSheetUrl, setContactSheetUrl] = useState<string | null>(null);
  const [videoExportProgress, setVideoExportProgress] = useState<number | null>(null);
  const videoAbortRef = useRef<AbortController | null>(null);

  const engineRef = useRef<CookingReelEngine | null>(null);
  const frameRef = useRef<number>(INITIAL_FRAME);
  const playingRef = useRef<boolean>(isPlaying);
  const speedRef = useRef<number>(speed);
  const audioSyncRef = useRef<boolean>(audioSync);
  const loopHandleRef = useRef<number>(0);

  playingRef.current = isPlaying;
  speedRef.current = speed;
  audioSyncRef.current = audioSync;

  const renderAtFrame = useCallback((frame: number) => {
    const wrapped = wrapFrame(frame);
    frameRef.current = wrapped;
    const engine = engineRef.current;
    if (engine) {
      const next = engine.render(wrapped);
      setCurrentState(next);
    } else {
      setCurrentState(stateAt(wrapped));
    }
  }, []);

  // Initialize Three.js pixel-art engine once on mount
  useEffect(() => {
    const engine = createCookingReelEngine({
      palette: PALETTE_PRESETS[0].palette,
      showHud: true,
      showBranding: true,
      injectFault: false,
      avatarUrl: '/assets/Avatar.png',
      onBrandingLoaded: () => {
        if (engineRef.current && !playingRef.current) {
          engineRef.current.render(frameRef.current);
        }
      },
    });
    engineRef.current = engine;
    setCanvasEl(engine.canvas);
    const initial = engine.render(INITIAL_FRAME);
    setCurrentState(initial);

    return () => {
      videoAbortRef.current?.abort();
      cancelAnimationFrame(loopHandleRef.current);
      window.clearTimeout(loopHandleRef.current);
      studioAudio.dispose();
      engine.dispose();
      engineRef.current = null;
    };
  }, []);

  // Sync engine options on toggle
  useEffect(() => {
    const engine = engineRef.current;
    if (!engine) return;
    engine.setOptions({ showHud, showBranding, injectFault });
    engine.render(frameRef.current);
  }, [showHud, showBranding, injectFault]);

  // Sync looping 144 BPM anime rave audio track with Play/Pause, Mute, and Speed controls
  useEffect(() => {
    if (isPlaying && audioSync) {
      const startSec = wrapFrame(frameRef.current) / FPS;
      void studioAudio.startSoundtrack(startSec, speedRef.current);
    } else {
      studioAudio.stopSoundtrack();
    }
    return () => {
      studioAudio.stopSoundtrack();
    };
  }, [isPlaying, audioSync]);

  useEffect(() => {
    studioAudio.setSoundtrackRate(speed);
  }, [speed]);

  // Software-WebGL-safe playback loop (afterDraw fenceSync + 80ms cooldown on SwiftShader; rAF on GPU)
  useEffect(() => {
    cancelAnimationFrame(loopHandleRef.current);
    window.clearTimeout(loopHandleRef.current);

    if (!isPlaying) return;
    const engine = engineRef.current;
    if (!engine) return;

    let cancelled = false;
    let lastMs = performance.now();
    let lastUiSyncMs = lastMs;

    const afterDraw = (cb: () => void) => {
      const gl = engine.glCanvas.getContext('webgl2');
      if (!gl) {
        loopHandleRef.current = window.setTimeout(cb, 80);
        return;
      }
      const sync = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
      gl.flush();
      const poll = () => {
        if (cancelled) {
          if (sync) gl.deleteSync(sync);
          return;
        }
        const status = sync ? gl.getSyncParameter(sync, gl.SYNC_STATUS) : gl.SIGNALED;
        if (status === gl.UNSIGNALED) {
          loopHandleRef.current = window.setTimeout(poll, 5);
        } else {
          if (sync) gl.deleteSync(sync);
          loopHandleRef.current = window.setTimeout(cb, 80);
        }
      };
      loopHandleRef.current = window.setTimeout(poll, 5);
    };

    const tick = () => {
      if (cancelled || !playingRef.current) return;
      const now = performance.now();
      const dtSec = Math.min(0.15, (now - lastMs) / 1000);
      lastMs = now;

      const prevT = wrapFrame(frameRef.current) / FPS;
      const audioPosSec = audioSyncRef.current ? studioAudio.getSoundtrackPositionSec() : null;
      const nextFrame =
        audioPosSec !== null
          ? wrapFrame(audioPosSec * FPS)
          : wrapFrame(frameRef.current + dtSec * FPS * speedRef.current);
      const currT = nextFrame / FPS;
      frameRef.current = nextFrame;

      if (audioSyncRef.current) {
        const triggered = getFoleyCuesInRange(prevT, currT);
        for (const cue of triggered) {
          studioAudio.triggerFoley(cue.kind, cue.gain * 0.55);
        }
      }

      const st = engine.render(nextFrame);
      if (now - lastUiSyncMs >= 100) {
        lastUiSyncMs = now;
        setCurrentState(st);
      }

      if (engine.isSoftwareGl) {
        afterDraw(tick);
      } else {
        loopHandleRef.current = requestAnimationFrame(tick);
      }
    };

    if (engine.isSoftwareGl) {
      loopHandleRef.current = window.setTimeout(tick, 16);
    } else {
      loopHandleRef.current = requestAnimationFrame(tick);
    }

    return () => {
      cancelled = true;
      cancelAnimationFrame(loopHandleRef.current);
      window.clearTimeout(loopHandleRef.current);
    };
  }, [isPlaying]);

  // Keyboard shortcuts (Space: play/pause, Left/Right: step frame)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT')
      ) {
        return;
      }
      if (e.code === 'Space') {
        e.preventDefault();
        setIsPlaying(p => !p);
      } else if (e.code === 'ArrowRight') {
        e.preventDefault();
        setIsPlaying(false);
        renderAtFrame(Math.floor(frameRef.current) + 1);
      } else if (e.code === 'ArrowLeft') {
        e.preventDefault();
        setIsPlaying(false);
        renderAtFrame(Math.floor(frameRef.current) - 1);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [renderAtFrame]);

  const handleSelectPalette = useCallback((id: string) => {
    const preset = PALETTE_PRESETS.find(p => p.id === id);
    if (!preset) return;
    setPaletteId(id);
    const engine = engineRef.current;
    if (engine) {
      engine.setPalette(preset.palette);
      engine.render(frameRef.current);
    }
  }, []);

  const handleSeekFrame = useCallback(
    (frame: number) => {
      setIsPlaying(false);
      renderAtFrame(frame);
    },
    [renderAtFrame],
  );

  const handleStepFrame = useCallback(
    (delta: number) => {
      setIsPlaying(false);
      renderAtFrame(Math.floor(frameRef.current) + delta);
    },
    [renderAtFrame],
  );

  const handleCycleSpeed = useCallback(() => {
    setSpeed(prev => (prev === 1 ? 0.5 : 1));
  }, []);

  const handleExportFrame = useCallback(() => {
    const engine = engineRef.current;
    if (!engine) return;
    const url = engine.exportFrameDataUrl(frameRef.current);
    const link = document.createElement('a');
    link.href = url;
    link.download = `deconstructia-frame-${String(Math.floor(frameRef.current)).padStart(4, '0')}.png`;
    link.click();
  }, []);

  const handleOpenContactSheet = useCallback(() => {
    const engine = engineRef.current;
    if (!engine) return;
    setIsPlaying(false);
    const savedFrame = frameRef.current;
    const url = engine.exportContactSheetDataUrl();
    engine.render(savedFrame);
    setContactSheetUrl(url);
  }, []);

  const handleExportVideo = useCallback(() => {
    const engine = engineRef.current;
    if (!engine || videoExportProgress !== null) return;
    setIsPlaying(false);
    const savedFrame = frameRef.current;
    const controller = new AbortController();
    videoAbortRef.current = controller;
    setVideoExportProgress(0);

    void exportGateauVideoBlob(engine, {
      scale: 2,
      exportFps: 30,
      signal: controller.signal,
      onProgress: p => setVideoExportProgress(p),
    })
      .then(blob => {
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = 'crunchy-choco-cheesecake-reel.webm';
        link.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 4000);
      })
      .catch(() => {
        // Silently ignore user cancellation or unsupported browser recording
      })
      .finally(() => {
        videoAbortRef.current = null;
        setVideoExportProgress(null);
        engine.render(savedFrame);
      });
  }, [videoExportProgress]);

  const handleCancelExportVideo = useCallback(() => {
    videoAbortRef.current?.abort();
  }, []);

  const handleRunQa = useCallback(() => {
    const engine = engineRef.current;
    if (!engine || isRunningQa) return;
    setIsPlaying(false);
    setIsRunningQa(true);
    const savedFrame = frameRef.current;

    window.setTimeout(() => {
      try {
        const result = executeReelMotionQa({
          THREE,
          scene: engine.scene,
          camera: engine.camera,
          pose: engine.pose,
          shotAt: engine.shotAt,
          outlineGroupOf: engine.outlineGroupOf,
          sampleStride,
          substeps: 2,
        });
        setQaReport(result.report);
        setQaSummary(result.summary);
      } finally {
        engine.render(savedFrame);
        setIsRunningQa(false);
      }
    }, 30);
  }, [isRunningQa, sampleStride]);

  const handleSelectWorld = useCallback(
    (world: SoundWorldPreset) => {
      setSelectedWorld(world);
      const nextParams: MusicParams = {
        darkness: world.darkness,
        brightness: world.brightness,
        grit: world.grit,
        density: world.density,
        seed: musicParams.seed,
      };
      setMusicParams(nextParams);
      if (isGroovePlaying) {
        studioAudio.startGroove(world, nextParams);
      }
    },
    [isGroovePlaying, musicParams.seed],
  );

  const handleChangeMusicParams = useCallback(
    (patch: Partial<MusicParams>) => {
      setMusicParams(prev => {
        const next = { ...prev, ...patch };
        if (isGroovePlaying) {
          studioAudio.startGroove(selectedWorld, next);
        }
        return next;
      });
    },
    [isGroovePlaying, selectedWorld],
  );

  const handleToggleGroove = useCallback(() => {
    if (isGroovePlaying) {
      studioAudio.stopGroove();
      setIsGroovePlaying(false);
    } else {
      studioAudio.startGroove(selectedWorld, musicParams);
      setIsGroovePlaying(true);
    }
  }, [isGroovePlaying, selectedWorld, musicParams]);

  const handleTriggerFoley = useCallback((cue: FoleyCue) => {
    studioAudio.triggerFoley(cue.kind, cue.gain);
  }, []);

  const handlePlaySample = useCallback(
    (id: string, url: string) => {
      if (playingSample === id) {
        studioAudio.stopSample();
        setPlayingSample(null);
        return;
      }
      setPlayingSample(id);
      void studioAudio.playSampleWav(url).catch(() => {
        setPlayingSample(null);
      });
    },
    [playingSample],
  );

  const handleExportScorePlan = useCallback(() => {
    const plan = buildScorePlanJson(selectedWorld, musicParams);
    const blob = new Blob([JSON.stringify(plan, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `score-plan-${selectedWorld.id}.json`;
    link.click();
    URL.revokeObjectURL(url);
  }, [selectedWorld, musicParams]);

  return (
    <div className="min-h-screen flex flex-col bg-[#0e1016] text-[#f3f1ea]">
      {/* Exact 3-Zone Top Bar Contract (desktop) with clean mobile reflow */}
      <header className="border-b border-[#222736] bg-[#0e1016]">
        <div className="max-w-[1360px] mx-auto px-4 sm:px-8 h-14 md:h-16 flex items-center justify-between gap-4 md:gap-8">
          {/* Zone 1: Single-line Brand Wordmark */}
          <a
            href="#top"
            onClick={e => {
              e.preventDefault();
              setActiveTab('stage');
            }}
            className="text-base sm:text-lg font-bold tracking-tight text-[#f3f1ea] whitespace-nowrap shrink-0"
            style={{ fontFamily: 'var(--font-display)' }}
          >
            Deconstructia Workshop
          </a>

          {/* Zone 2: Clean single-line text navigation (desktop) */}
          <nav aria-label="Studio workspaces" className="hidden md:flex items-center gap-6">
            {(
              [
                ['stage', 'Stage & Timeline'],
                ['qa', 'Motion QA'],
                ['score', 'Score & Foley'],
              ] as const
            ).map(([id, label]) => {
              const active = activeTab === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => setActiveTab(id)}
                  aria-current={active ? 'page' : undefined}
                  className={`relative py-5 text-sm font-medium transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-[#f5b82e] ${
                    active ? 'text-[#f3f1ea]' : 'text-[#8d94a8] hover:text-[#d6dae6]'
                  }`}
                >
                  {label}
                  {active && (
                    <span
                      aria-hidden="true"
                      className="absolute bottom-0 inset-x-0 h-[2px] bg-[#f5b82e]"
                    />
                  )}
                </button>
              );
            })}
          </nav>

          {/* Zone 3: Single Primary Action */}
          <div className="shrink-0">
            <button
              type="button"
              onClick={handleOpenContactSheet}
              className="px-3 sm:px-4 py-2 text-xs font-semibold rounded-md bg-[#f5b82e] text-[#0e1016] hover:bg-[#ffc647] transition-colors whitespace-nowrap shrink-0 focus-visible:outline-2 focus-visible:outline-[#f5b82e] focus-visible:outline-offset-2"
            >
              Export Contact Sheet
            </button>
          </div>
        </div>
      </header>

      {/* Main Studio Workspace */}
      <main id="top" className="flex-1 max-w-[1360px] w-full mx-auto px-4 sm:px-8 py-5 sm:py-8">
        {/* Mobile Workspace Switcher (< md) */}
        <nav
          aria-label="Mobile studio workspaces"
          className="flex md:hidden items-center gap-1 p-1 mb-5 rounded-lg bg-[#141720] border border-[#262b3a]"
        >
          {(
            [
              ['stage', 'Stage & Timeline'],
              ['qa', 'Motion QA'],
              ['score', 'Score & Foley'],
            ] as const
          ).map(([id, label]) => {
            const active = activeTab === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => setActiveTab(id)}
                aria-current={active ? 'page' : undefined}
                className={`flex-1 py-2 px-2 text-xs font-medium rounded-md transition-colors whitespace-nowrap text-center ${
                  active
                    ? 'bg-[#262b3a] text-[#f3f1ea]'
                    : 'text-[#8d94a8] hover:text-[#d6dae6]'
                }`}
              >
                {label}
              </button>
            );
          })}
        </nav>
        <div
          className={`grid grid-cols-1 gap-8 xl:gap-10 items-start ${
            showReference
              ? 'xl:grid-cols-[620px_minmax(0,1fr)]'
              : 'lg:grid-cols-[380px_minmax(0,1fr)]'
          }`}
        >
          {/* Left Column: Live 270x480 Pixel-Art 3D Stage */}
          <aside aria-label="3D Reel Preview Stage" className="lg:sticky lg:top-6">
            <ReelStagePanel
              canvas={canvasEl}
              currentState={currentState}
              isPlaying={isPlaying}
              speed={speed}
              audioSync={audioSync}
              showReference={showReference}
              videoExportProgress={videoExportProgress}
              onTogglePlay={() => setIsPlaying(p => !p)}
              onStepFrame={handleStepFrame}
              onSeekFrame={handleSeekFrame}
              onCycleSpeed={handleCycleSpeed}
              onToggleAudioSync={() => setAudioSync(a => !a)}
              onToggleReference={() => setShowReference(r => !r)}
              onExportFrame={handleExportFrame}
              onExportVideo={handleExportVideo}
              onCancelExportVideo={handleCancelExportVideo}
            />
          </aside>

          {/* Right Column: Active Workbench */}
          <div className="min-w-0">
            <div className="pb-5 mb-6 border-b border-[#222736] flex flex-wrap items-baseline justify-between gap-4">
              <div>
                <h1 className="text-2xl font-bold tracking-tight text-[#f3f1ea]">
                  No-Bake Crunchy Chocolate Cheesecake Cups
                </h1>
                <p className="text-xs text-[#8d94a8] mt-1">
                  Deconstructia Skill Replica · Sunlit Patisserie Kitchen · 20.00s · 144 BPM Beat-Locked Loop (60 FPS)
                </p>
              </div>
              <div className="text-xs font-mono tabular-nums text-[#8d94a8]">
                Station: <span className="text-[#f3f1ea]">{currentState.station}</span>
              </div>
            </div>

            {activeTab === 'stage' && (
              <StageTimelinePanel
                currentState={currentState}
                paletteId={paletteId}
                showHud={showHud}
                showBranding={showBranding}
                onSeekFrame={handleSeekFrame}
                onSelectPalette={handleSelectPalette}
                onToggleHud={setShowHud}
                onToggleBranding={setShowBranding}
              />
            )}

            {activeTab === 'qa' && (
              <MotionQaPanel
                report={qaReport}
                summary={qaSummary}
                isRunning={isRunningQa}
                sampleStride={sampleStride}
                injectFault={injectFault}
                onChangeStride={setSampleStride}
                onToggleInjectFault={setInjectFault}
                onRunQa={handleRunQa}
                onJumpToFrame={handleSeekFrame}
              />
            )}

            {activeTab === 'score' && (
              <ScoreFoleyPanel
                selectedWorld={selectedWorld}
                params={musicParams}
                isGroovePlaying={isGroovePlaying}
                playingSample={playingSample}
                currentTimeSec={currentState.t}
                onSelectWorld={handleSelectWorld}
                onChangeParams={handleChangeMusicParams}
                onToggleGroove={handleToggleGroove}
                onTriggerFoley={handleTriggerFoley}
                onSeekFrame={handleSeekFrame}
                onPlaySample={handlePlaySample}
                onExportScorePlan={handleExportScorePlan}
              />
            )}
          </div>
        </div>
      </main>

      <ContactSheetModal dataUrl={contactSheetUrl} onClose={() => setContactSheetUrl(null)} />
    </div>
  );
}

export default App;
