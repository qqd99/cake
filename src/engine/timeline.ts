import { DEFAULT_PALETTE } from '../../templates/pixel-renderer.mjs';
import type { PixelPalette } from '../types/studio';

export const FPS = 60;
export const AUDIO_TRACK_URL = '/assets/aistudio/obsidian_tears_dark_grit_20s_loop_fe021162.wav';
export const AUDIO_BPM = 144;
export const BEAT_SEC = 60 / AUDIO_BPM; // Exact 5/12 s = 25 frames @ 60 FPS
export const BAR_SEC = BEAT_SEC * 4; // Exact 5/3 s = 100 frames @ 60 FPS
export const TOTAL_BEATS = 48; // Exact 12 bars = 20.000000s seamless loop
export const DURATION = 20;
export const FRAMES = DURATION * FPS; // 1200 frames @ 60 FPS (exact 25 frames/beat)
export const TOTAL_STAGES = 7;

export const REFERENCE_VIDEO_URL = '/assets/aistudio/__________________4b6552d6.mp4';
export const REFERENCE_VIDEO_DURATION = 68.29;

/** Convert beat index to seconds at the active soundtrack tempo (144 BPM -> 25 frames/beat). */
export function beatToSec(beat: number): number {
  return (beat * 60) / AUDIO_BPM;
}

export type StationId =
  | 'hero_bite'
  | 'crust_press'
  | 'cream_cheese'
  | 'ganache_bath'
  | 'pipe_mousse'
  | 'crunch_glaze'
  | 'fork_crack';

export interface ReelChapter {
  id: string;
  at: number;
  end: number;
  beatStart: number;
  beatEnd: number;
  refAt: number;
  refEnd: number;
  station: StationId;
  stepLabel: string;
  title: string;
  sub: string;
  stageIndex: number;
  description: string;
  cameraMove: string;
}

/**
 * 8-chapter 20.00s (1200-frame, 144 BPM = 48 beats = 12 bars) seamless loop
 * locked to Obsidian Tears (20s loop) with shot-director cinematic camera moves.
 */
export const CHAPTERS: ReelChapter[] = [
  {
    id: 'intro',
    at: beatToSec(0), // 0.000s / f0
    end: beatToSec(4), // 1.667s / f100
    beatStart: 0,
    beatEnd: 4,
    refAt: 5.2,
    refEnd: 9.2,
    station: 'hero_bite',
    stepLabel: 'INTRO',
    title: 'CHOCO CHEESECAKE',
    sub: 'CRUNCHY HAZELNUT CUPS',
    stageIndex: 0,
    cameraMove: 'Hero Orbit + Pull-Out',
    description:
      'Opens on the lifted 3-layer crunchy chocolate cheesecake fork bite over the ribbed plate, matching 20.00s bit-for-bit.',
  },
  {
    id: 'crust_press',
    at: beatToSec(4), // 1.667s / f100
    end: beatToSec(11), // 4.583s / f275 (internal cut on beat 7 = 2.917s / f175)
    beatStart: 4,
    beatEnd: 11,
    refAt: 10.0,
    refEnd: 19.0,
    station: 'crust_press',
    stepLabel: 'STEP 01',
    title: 'OREO CRUST BASE',
    sub: '60G CRUMBS + 30G BUTTER',
    stageIndex: 1,
    cameraMove: 'Dolly Push + Lateral Truck',
    description:
      'Melted butter pours over dark Oreo crumbs and stirs glossy, then scoops into white fluted cups and tamps flat on the beat.',
  },
  {
    id: 'cream_cheese',
    at: beatToSec(11), // 4.583s / f275
    end: beatToSec(16), // 6.667s / f400
    beatStart: 11,
    beatEnd: 16,
    refAt: 20.0,
    refEnd: 23.5,
    station: 'cream_cheese',
    stepLabel: 'STEP 02',
    title: 'WHIP CREAM CHEESE',
    sub: '180G CHEESE + 45G SUGAR',
    stageIndex: 2,
    cameraMove: 'Counter-Orbit + Slow Push',
    description:
      'Sugar showers onto still softened cream cheese before the silicone spatula sweeps smooth ribbons inside the glass bowl.',
  },
  {
    id: 'ganache_bath',
    at: beatToSec(16), // 6.667s / f400
    end: beatToSec(24), // 10.000s / f600
    beatStart: 16,
    beatEnd: 24,
    refAt: 24.0,
    refEnd: 34.0,
    station: 'ganache_bath',
    stepLabel: 'STEP 03',
    title: 'MELT CHOCO + GELATIN',
    sub: '30G DARK CHOCO + CREAM',
    stageIndex: 3,
    cameraMove: 'Pedestal Down + Held Push',
    description:
      'Heavy cream pours onto still dark chocolate coins in a warm water bath; mini whisk melts ganache and pauses cleanly for gelatin.',
  },
  {
    id: 'pipe_mousse',
    at: beatToSec(24), // 10.000s / f600
    end: beatToSec(32), // 13.333s / f800 (internal cut on beat 27 = 11.250s / f675)
    beatStart: 24,
    beatEnd: 32,
    refAt: 35.0,
    refEnd: 43.5,
    station: 'pipe_mousse',
    stepLabel: 'STEP 04',
    title: 'FOLD + PIPE MOUSSE',
    sub: 'FILL ALL 4 FLUTED CUPS',
    stageIndex: 4,
    cameraMove: 'Orbit Push + Follow Crane',
    description:
      'Chocolate ganache folds into cream cheese, then a piping bag fills all four fluted paper cups on exact 144 BPM beats.',
  },
  {
    id: 'crunch_glaze',
    at: beatToSec(32), // 13.333s / f800
    end: beatToSec(39), // 16.250s / f975 (internal cut on beat 35 = 14.583s / f875)
    beatStart: 32,
    beatEnd: 39,
    refAt: 45.0,
    refEnd: 57.0,
    station: 'crunch_glaze',
    stepLabel: 'STEP 05',
    title: 'HAZELNUT SHELL',
    sub: '60G CHOCO + 20G NUTS',
    stageIndex: 5,
    cameraMove: 'Spiral Push + High Crane',
    description:
      'Roasted chopped hazelnuts drop into still dark chocolate, whisk glossy, and pour over each chilled cup to form a crunchy cap.',
  },
  {
    id: 'fork_crack',
    at: beatToSec(39), // 16.250s / f975
    end: beatToSec(45), // 18.750s / f1125
    beatStart: 39,
    beatEnd: 45,
    refAt: 58.5,
    refEnd: 65.0,
    station: 'fork_crack',
    stepLabel: 'STEP 06',
    title: 'CRACK + FORK BITE',
    sub: '3-LAYER CRUNCH REVEAL',
    stageIndex: 6,
    cameraMove: 'Push -> Beat Punch -> Lift',
    description:
      'Dessert fork taps the intact hazelnut shell on the beat, plunges cleanly on beat 41, and lifts the 3-layer bite into hero pose.',
  },
  {
    id: 'finale',
    at: beatToSec(45), // 18.750s / f1125
    end: beatToSec(48), // 20.000s / f1200 === f0
    beatStart: 45,
    beatEnd: 48,
    refAt: 65.0,
    refEnd: 67.8,
    station: 'hero_bite',
    stepLabel: 'FINALE',
    title: 'CHOCO CHEESECAKE',
    sub: 'SEAMLESS 20S LOOP',
    stageIndex: 0,
    cameraMove: 'Hero Orbit Seam Wrap',
    description:
      'Lifted 3-layer crunchy chocolate cheesecake bite orbits smoothly back into frame 1199, wrapping seamlessly into frame 0.',
  },
];

/** Deliberate beat-locked in-station bowl-to-tray sub-cuts (beats 7, 27, 35 -> f175, f675, f875). */
export const INTERNAL_CUT_TIMES = [beatToSec(7), beatToSec(27), beatToSec(35)] as const;

export interface ReelState extends ReelChapter {
  frame: number;
  t: number;
  beat: number;
  refTime: number;
  chapterIndex: number;
  localT: number;
  localProgress: number;
}

export function wrapFrame(frame: number): number {
  const mod = frame % FRAMES;
  const wrapped = mod < 0 ? mod + FRAMES : mod;
  return wrapped === 0 ? 0 : wrapped;
}

export function stateAt(frame: number): ReelState {
  const wrapped = wrapFrame(frame);
  const t = wrapped / FPS;
  const beat = (t * AUDIO_BPM) / 60;
  let chapterIndex = 0;
  for (let i = CHAPTERS.length - 1; i >= 0; i--) {
    if (CHAPTERS[i].at <= t + 1e-6) {
      chapterIndex = i;
      break;
    }
  }
  const chapter = CHAPTERS[chapterIndex];
  const localT = Math.max(0, t - chapter.at);
  const span = Math.max(0.001, chapter.end - chapter.at);
  const localProgress = Math.min(1, localT / span);
  const refTime = chapter.refAt + (chapter.refEnd - chapter.refAt) * localProgress;
  return {
    ...chapter,
    frame: wrapped,
    t,
    beat,
    refTime,
    chapterIndex,
    localT,
    localProgress,
  };
}

export function formatTimecode(frame: number): string {
  const wrapped = wrapFrame(frame);
  const totalSec = wrapped / FPS;
  const secs = Math.floor(totalSec);
  const hundredths = Math.floor((totalSec - secs) * 100);
  const f = Math.floor(wrapped) % FPS;
  return `${String(secs).padStart(2, '0')}.${String(hundredths).padStart(2, '0')}s · f${String(f).padStart(2, '0')}`;
}

export type FoleyKind =
  | 'chop'
  | 'crack'
  | 'whisk'
  | 'pour'
  | 'sizzle'
  | 'toss'
  | 'herbs'
  | 'click'
  | 'sift'
  | 'fork';

export interface FoleyCue {
  id: string;
  at: number;
  kind: FoleyKind;
  label: string;
  length?: number;
  gain: number;
  chapterId: string;
}

export const FOLEY_CUES: FoleyCue[] = [
  { id: 'cue-butter-pour', at: beatToSec(4.3), kind: 'pour', label: 'Melted butter pour over Oreo crumbs', length: 0.65, gain: 0.24, chapterId: 'crust_press' },
  { id: 'cue-crumb-stir', at: beatToSec(5.8), kind: 'whisk', label: 'Wooden spoon crumb stir', length: 0.50, gain: 0.20, chapterId: 'crust_press' },
  { id: 'cue-scoop-crust', at: beatToSec(7.3), kind: 'sift', label: 'Oreo crumb scoop into paper cups', gain: 0.22, chapterId: 'crust_press' },
  { id: 'cue-tamp-1', at: beatToSec(8.0), kind: 'chop', label: 'Steel tamper hit cup 1 & 2 (Beat 8)', gain: 0.26, chapterId: 'crust_press' },
  { id: 'cue-tamp-2', at: beatToSec(9.5), kind: 'chop', label: 'Steel tamper hit cup 3 & 4 (Beat 9.5)', gain: 0.26, chapterId: 'crust_press' },
  { id: 'cue-sugar-pour', at: beatToSec(11.4), kind: 'sift', label: '45g sugar pour onto still cream cheese', length: 0.55, gain: 0.20, chapterId: 'cream_cheese' },
  { id: 'cue-cheese-fold', at: beatToSec(13.0), kind: 'whisk', label: 'Silicone spatula whips smooth cream cheese', length: 1.15, gain: 0.18, chapterId: 'cream_cheese' },
  { id: 'cue-cream-pour', at: beatToSec(16.5), kind: 'pour', label: '80g heavy cream pour over dark chocolate', length: 0.90, gain: 0.24, chapterId: 'ganache_bath' },
  { id: 'cue-ganache-whisk', at: beatToSec(19.2), kind: 'whisk', label: 'Water-bath ganache whisk', length: 1.05, gain: 0.22, chapterId: 'ganache_bath' },
  { id: 'cue-gelatin-drop', at: beatToSec(22.0), kind: 'herbs', label: '10g gelatin sheet dip & dissolve (Beat 22)', gain: 0.20, chapterId: 'ganache_bath' },
  { id: 'cue-ganache-fold', at: beatToSec(24.3), kind: 'pour', label: 'Ganache pour into still cream cheese bowl', length: 0.55, gain: 0.24, chapterId: 'pipe_mousse' },
  { id: 'cue-mousse-whip', at: beatToSec(25.7), kind: 'whisk', label: 'Cocoa cheesecake mousse whip', length: 0.52, gain: 0.22, chapterId: 'pipe_mousse' },
  { id: 'cue-pipe-cups', at: beatToSec(27.8), kind: 'pour', label: 'Piping bag fills fluted paper cups on beat', length: 1.55, gain: 0.22, chapterId: 'pipe_mousse' },
  { id: 'cue-nuts-drop', at: beatToSec(32.4), kind: 'sift', label: '20g roasted hazelnuts drop into dark chocolate', length: 0.55, gain: 0.25, chapterId: 'crunch_glaze' },
  { id: 'cue-glaze-pour', at: beatToSec(35.4), kind: 'pour', label: 'Crunchy hazelnut shell poured over cups', length: 1.30, gain: 0.24, chapterId: 'crunch_glaze' },
  { id: 'cue-shell-tap', at: beatToSec(40.0), kind: 'click', label: 'Dessert fork tap on intact shell (Beat 40)', gain: 0.28, chapterId: 'fork_crack' },
  { id: 'cue-shell-crack', at: beatToSec(41.0), kind: 'crack', label: 'Fork plunges & cracks shell on Beat 41', gain: 0.34, chapterId: 'fork_crack' },
  { id: 'cue-bite-lift', at: beatToSec(42.0), kind: 'fork', label: '3-layer cheesecake bite lift (Beat 42)', gain: 0.26, chapterId: 'fork_crack' },
];

export function getFoleyCuesInRange(prevT: number, currT: number): FoleyCue[] {
  if (currT === prevT) return [];
  if (currT > prevT) {
    return FOLEY_CUES.filter(c => c.at > prevT && c.at <= currT);
  }
  return FOLEY_CUES.filter(c => c.at > prevT || c.at <= currT);
}

const CHOCOLATE_SWATCHES = {
  ganache: '#3a1f1b',
  cocoa: '#522e24',
  choco: '#744231',
  chocoHi: '#965c42',
  mousse: '#a67c63',
  oreo: '#221c22',
  nutGold: '#dfaa66',
  butter: '#f6df86',
  cream: '#faf4e6',
  olive: '#475142',
  oliveHi: '#6b7762',
  woodLight: '#cfa97b',
  woodMid: '#b48758',
  woodDeep: '#5b3c28',
  tileA: '#68857d',
  tileB: '#7a988f',
  tileC: '#526f6c',
  berry: '#c83e4d',
  leaf: '#5a9464',
  latteMid: '#8a5233',
  latteFoam: '#efe2c6',
};

export interface PalettePreset {
  id: string;
  name: string;
  summary: string;
  palette: PixelPalette;
}

export const PALETTE_PRESETS: PalettePreset[] = [
  {
    id: 'patisserie',
    name: 'Patisserie Crunch',
    summary: 'Roasted hazelnut gold, velvety cocoa mousse, Oreo crumb dark, and Deconstructia indigo ink.',
    palette: {
      ...DEFAULT_PALETTE,
      ...CHOCOLATE_SWATCHES,
    },
  },
  {
    id: 'mocha',
    name: 'Toasted Hazelnut',
    summary: 'Warmer espresso shadow, toasted praline glaze, and sunlit honey counter highlights.',
    palette: {
      ...DEFAULT_PALETTE,
      ...CHOCOLATE_SWATCHES,
      ink: '#150d1c',
      dark: '#231828',
      panel: '#382838',
      ganache: '#42221b',
      cocoa: '#5e3528',
      choco: '#854e38',
      mousse: '#b48668',
      gold: '#f7b93c',
    },
  },
  {
    id: 'midnight',
    name: 'Dark 70% Cacao',
    summary: 'Deep Belgian dark chocolate shell, cool ceramic porcelain, and crisp fluted paper contrast.',
    palette: {
      ...DEFAULT_PALETTE,
      ...CHOCOLATE_SWATCHES,
      ink: '#090c1a',
      navy: '#0d152e',
      dark: '#161c30',
      panel: '#242c44',
      ganache: '#2c1717',
      cocoa: '#44241e',
      choco: '#663a2e',
      mousse: '#8f6956',
    },
  },
];

export interface SoundWorldPreset {
  id: string;
  name: string;
  category: string;
  voiceProfile: string;
  bpm: number;
  darkness: number;
  grit: number;
  brightness: number;
  density: number;
  summary: string;
}

export const SOUND_WORLDS: SoundWorldPreset[] = [
  {
    id: 'obsidian_tears_dark_grit',
    name: 'Obsidian Tears Dark Grit (Uploaded Loop)',
    category: 'Active Audio Track (144 BPM)',
    voiceProfile: 'dark_grit_synth',
    bpm: 144,
    darkness: 0.68,
    grit: 0.74,
    brightness: 0.72,
    density: 0.82,
    summary: 'Exact 20.00-second 48 kHz seamless loop (144 BPM · 12 bars · 25 frames/beat) synced directly to cuts, camera moves, and cooking impacts.',
  },
  {
    id: 'velvet_rhodes_lofi',
    name: 'Velvet Rhodes Patisserie',
    category: 'Melodic Reel',
    voiceProfile: 'soft_rhodes',
    bpm: 144,
    darkness: 0.14,
    grit: 0.22,
    brightness: 0.88,
    density: 0.68,
    summary: 'Cozy electric piano chords aligned to the 144 BPM dessert edit grid.',
  },
  {
    id: 'chip_trance_parallel',
    name: 'Chip Workshop Arcade',
    category: 'Chiptune Boss',
    voiceProfile: 'progressive_house',
    bpm: 144,
    darkness: 0.30,
    grit: 0.56,
    brightness: 0.88,
    density: 0.84,
    summary: 'Bright 8-bit arpeggios and crisp pulse bass locked to 144 BPM.',
  },
  {
    id: 'grand_piano_pulse',
    name: 'Salamander Grand Cafe',
    category: 'Acoustic Sample Bank',
    voiceProfile: 'acoustic_piano',
    bpm: 144,
    darkness: 0.18,
    grit: 0.10,
    brightness: 0.85,
    density: 0.64,
    summary: 'Uses bundled Salamander Grand Piano notes for crisp dessert-cafe warmth.',
  },
  {
    id: 'coraline_choir_harp',
    name: 'Sonatina Choir + Harp',
    category: 'Orchestral Sample Bank',
    voiceProfile: 'choir_harp',
    bpm: 144,
    darkness: 0.36,
    grit: 0.12,
    brightness: 0.72,
    density: 0.56,
    summary: 'Plucked harp and bundled Sonatina Symphonic Chorus for silky ganache unveilings.',
  },
];

const ALL_CUT_FRAMES = Array.from(
  new Set([
    ...CHAPTERS.filter(c => c.at > 0).map(c => Math.round(c.at * FPS)),
    ...INTERNAL_CUT_TIMES.map(t => Math.round(t * FPS)),
  ]),
).sort((a, b) => a - b);

export const REEL_QA_SPEC = {
  fps: FPS,
  frames: FRAMES,
  substeps: 4,
  cuts: ALL_CUT_FRAMES,
  trajectory: {
    maxStep: 0.44,
    maxAngleStepDeg: 46,
    accelWarn: 0.50,
    ignore: [
      'pour_stream*',
      'crumb_particle*',
      'sugar_crystal*',
      'nut_chunk*',
      'gelatin_sheet*',
      'choco_coin*',
      'shell_crack*',
      'cheesecake_bite*',
      'cheesecake_cup_whole*',
      'cheesecake_cup_notched*',
      'cup_mousse_fill*',
      'cup_glaze_cap*',
      'cup_crumb_base*',
      'steam*',
    ],
  },
  shape: {
    maxBoxStepRatio: 0.40,
    maxWorldSize: 30,
    ignore: [
      'pour_stream*',
      'crumb_particle*',
      'sugar_crystal*',
      'nut_chunk*',
      'gelatin_sheet*',
      'choco_coin*',
      'shell_crack*',
      'cheesecake_bite*',
      'cheesecake_cup_whole*',
      'cheesecake_cup_notched*',
      'cup_mousse_fill*',
      'cup_glaze_cap*',
      'cup_crumb_base*',
      'steam*',
    ],
  },
  colliders: {
    crust_tamper_head: {
      object: 'crust_tamper_head',
      shape: 'sphere',
      radius: 0.10,
      offset: [0, 0, 0],
    },
    cup_tray_base: {
      object: 'cup_tray_base',
      shape: 'box',
      size: [1.84, 0.08, 1.38],
      offset: [0, 0, 0],
    },
    dessert_fork_tines: {
      object: 'dessert_fork_tines',
      shape: 'box',
      size: [0.14, 0.03, 0.24],
      offset: [0, 0, 0],
    },
    ribbed_plate: {
      object: 'ribbed_plate',
      shape: 'box',
      size: [1.34, 0.07, 1.34],
      offset: [0, 0, 0],
    },
    cheesecake_spatula_tip: {
      object: 'cheesecake_spatula_tip',
      shape: 'sphere',
      radius: 0.07,
      offset: [0, 0, 0],
    },
    ganache_whisk_tip: {
      object: 'ganache_whisk_tip',
      shape: 'sphere',
      radius: 0.06,
      offset: [0, 0, 0],
    },
  },
  pairs: [
    {
      a: 'crust_tamper_head',
      b: 'cup_tray_base',
      maxDepth: 0.008,
    },
    {
      a: 'dessert_fork_tines',
      b: 'ribbed_plate',
      maxDepth: 0.008,
    },
  ],
  contain: [
    {
      collider: 'cheesecake_spatula_tip',
      container: 'cheese_glass_bowl',
      profile: [
        [0.06, 0.44],
        [0.44, 0.64],
      ],
      margin: 0.015,
      from: Math.round(beatToSec(13.2) * FPS),
      to: Math.round(beatToSec(15.8) * FPS),
    },
    {
      collider: 'ganache_whisk_tip',
      container: 'ganache_glass_bowl',
      profile: [
        [0.05, 0.34],
        [0.38, 0.48],
      ],
      margin: 0.015,
      from: Math.round(beatToSec(19.5) * FPS),
      to: Math.round(beatToSec(21.4) * FPS),
    },
  ],
  rest: [
    {
      object: 'cheesecake_rest_cup',
      topOf: 'ribbed_plate',
      topY: 0.04,
      tolerance: 0.015,
      from: Math.round(beatToSec(39.2) * FPS),
      to: Math.round(beatToSec(44.8) * FPS),
    },
  ],
  nameplate: {
    match: 'Deconstructia',
    samples: [5, 3],
    minVisible: 0.85,
    minPixelHeight: 6,
    hudFraction: 0.14,
  },
  outline: {
    acknowledge: [],
  },
};

export function buildScorePlanJson(
  world: SoundWorldPreset,
  params: { darkness: number; grit: number; brightness: number; density: number; seed: number },
) {
  return {
    seconds: DURATION,
    recipe: 'no_bake_crunchy_chocolate_cheesecake_cups',
    audio_track: AUDIO_TRACK_URL,
    music: {
      sound_world: world.id,
      voice_profile: world.voiceProfile,
      target_bpm: world.bpm,
      seed: params.seed,
      symmetric_loop: true,
      darkness: Number(params.darkness.toFixed(2)),
      grit: Number(params.grit.toFixed(2)),
      brightness: Number(params.brightness.toFixed(2)),
      density: Number(params.density.toFixed(2)),
      beat_anchors: [
        [0, 0],
        [5, 12],
        [10, 24],
        [15, 36],
        [20, 48],
      ],
      climax_times_s: [
        Number(beatToSec(16).toFixed(3)),
        Number(beatToSec(35).toFixed(3)),
        Number(beatToSec(41).toFixed(3)),
      ],
      cue_points_sec: CHAPTERS.map(ch => [Number(ch.at.toFixed(3)), ch.id]),
      action_cues: FOLEY_CUES.map(c => ({
        time_s: Number(c.at.toFixed(3)),
        kind: 'melody_duck',
        depth: 0.16,
        pre_ms: 15,
        hold_ms: 30,
        rel_ms: 140,
        snap_16th: false,
      })),
    },
    cues: FOLEY_CUES.map(c => ({
      at: Number(c.at.toFixed(3)),
      kind: c.kind,
      ...(c.length ? { length: c.length } : {}),
      gain: c.gain,
    })),
  };
}
