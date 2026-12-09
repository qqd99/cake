import { beatToSec } from './timeline';

/**
 * Canonical shot specification for the 20.00s (144 BPM, 12-bar) No-Bake Crunchy Chocolate
 * Cheesecake Cups pixel-art reel with shot-director cinematic camera moves.
 */
export interface ShotSpecCamera {
  target: [number, number, number];
  az_deg: number;
  el_deg: number;
  dist: number;
  fov: number;
  move?: string;
}

export interface ShotSpecItem {
  id: string;
  start_s: number;
  end_s: number;
  title: string;
  station: string;
  camera: ShotSpecCamera;
  props: string[];
  action: string;
  ref_span_s: [number, number];
}

export interface RecipeShotSpec {
  schema_version: string;
  recipe: string;
  duration_s: number;
  fps: number;
  bpm: number;
  resolution: [number, number];
  shots: ShotSpecItem[];
}

export const GATEAU_SHOT_SPEC: RecipeShotSpec = {
  schema_version: '2.1',
  recipe: 'no_bake_crunchy_chocolate_cheesecake_cups',
  duration_s: 20.0,
  fps: 60,
  bpm: 144,
  resolution: [270, 480],
  shots: [
    {
      id: 'intro_hero_bite',
      start_s: beatToSec(0),
      end_s: beatToSec(4),
      title: 'INTRO · CHOCO CHEESECAKE',
      station: 'hero_bite',
      camera: { target: [-0.02, 0.24, -0.02], az_deg: 7, el_deg: 28, dist: 3.98, fov: 35, move: 'Hero Orbit + Pull-Out' },
      props: ['ribbed_plate', 'cheesecake_hero_cup', 'dessert_fork_bite', 'hero_cup_tray'],
      action: 'Lifted 3-layer crunchy hazelnut chocolate cheesecake bite orbits smoothly; matches 20.00s bit-for-bit.',
      ref_span_s: [5.2, 9.2],
    },
    {
      id: 'step_01_crust_press',
      start_s: beatToSec(4),
      end_s: beatToSec(11),
      title: 'STEP 01 · OREO CRUST BASE',
      station: 'crust_press',
      camera: { target: [0.0, 0.22, 0.0], az_deg: -10, el_deg: 35, dist: 4.30, fov: 35, move: 'Dolly Push + Lateral Truck' },
      props: ['crumb_glass_bowl', 'butter_pitcher', 'wood_spoon', 'cup_tray_base', 'fluted_paper_cups', 'crust_tamper'],
      action: 'Melted butter pours over 60g Oreo crumbs, stirs glossy, scoops into fluted paper cups, and steel tamper strikes on 144 BPM beats.',
      ref_span_s: [10.0, 19.0],
    },
    {
      id: 'step_02_cream_cheese',
      start_s: beatToSec(11),
      end_s: beatToSec(16),
      title: 'STEP 02 · WHIP CREAM CHEESE',
      station: 'cream_cheese',
      camera: { target: [0.0, 0.22, 0.0], az_deg: 11, el_deg: 36, dist: 4.22, fov: 35, move: 'Counter-Orbit + Slow Push' },
      props: ['cheese_glass_bowl', 'sugar_ramekin', 'cheesecake_spatula_tip', 'gingham_mat'],
      action: '45g sugar pours onto still cream cheese, then silicone spatula sweeps smooth ribbons inside the glass bowl.',
      ref_span_s: [20.0, 23.5],
    },
    {
      id: 'step_03_ganache_bath',
      start_s: beatToSec(16),
      end_s: beatToSec(24),
      title: 'STEP 03 · MELT CHOCO + GELATIN',
      station: 'ganache_bath',
      camera: { target: [0.0, 0.24, 0.0], az_deg: -10, el_deg: 34, dist: 4.28, fov: 35, move: 'Pedestal Down + Held Push' },
      props: ['water_bath_pan', 'ganache_glass_bowl', 'cream_beaker', 'ganache_whisk_tip', 'gelatin_sheet_drop'],
      action: 'Heavy cream pours onto still dark chocolate coins inside warm double-boiler ring; mini whisk melts ganache and pauses cleanly for gelatin.',
      ref_span_s: [24.0, 34.0],
    },
    {
      id: 'step_04_pipe_mousse',
      start_s: beatToSec(24),
      end_s: beatToSec(32),
      title: 'STEP 04 · FOLD + PIPE MOUSSE',
      station: 'pipe_mousse',
      camera: { target: [0.0, 0.23, 0.0], az_deg: 10, el_deg: 36, dist: 4.25, fov: 35, move: 'Orbit Push + Follow Crane' },
      props: ['mousse_mix_bowl', 'ganache_pour_bowl', 'mousse_piping_bag', 'fluted_paper_cups'],
      action: 'Ganache pours onto still cream cheese and whips into mousse, then piping bag fills 4 fluted cups on beats 28–31.',
      ref_span_s: [35.0, 43.5],
    },
    {
      id: 'step_05_crunch_glaze',
      start_s: beatToSec(32),
      end_s: beatToSec(39),
      title: 'STEP 05 · HAZELNUT SHELL',
      station: 'crunch_glaze',
      camera: { target: [0.0, 0.23, 0.0], az_deg: -9, el_deg: 36, dist: 4.28, fov: 35, move: 'Spiral Push + High Crane' },
      props: ['glaze_glass_bowl', 'nut_ramekin', 'nut_chunks', 'glaze_whisk', 'chilled_mousse_cups'],
      action: 'Roasted chopped hazelnuts drop onto still dark chocolate, whisk glossy, and pour over each chilled cup on the beat.',
      ref_span_s: [45.0, 57.0],
    },
    {
      id: 'step_06_fork_crack',
      start_s: beatToSec(39),
      end_s: beatToSec(45),
      title: 'STEP 06 · CRACK + FORK BITE',
      station: 'fork_crack',
      camera: { target: [-0.02, 0.24, -0.02], az_deg: -6, el_deg: 32, dist: 4.08, fov: 35, move: 'Push -> Beat Punch -> Lift' },
      props: ['ribbed_plate', 'cheesecake_rest_cup', 'dessert_fork_tines', 'hero_cup_tray'],
      action: 'Dessert fork taps the intact hazelnut shell, plunges cleanly on beat 41 with impact push, and lifts the 3-layer bite into hero pose.',
      ref_span_s: [58.5, 65.0],
    },
    {
      id: 'finale_hero_bite',
      start_s: beatToSec(45),
      end_s: beatToSec(48),
      title: 'FINALE · CHOCO CHEESECAKE',
      station: 'hero_bite',
      camera: { target: [-0.02, 0.24, -0.02], az_deg: 7, el_deg: 28, dist: 3.98, fov: 35, move: 'Hero Orbit Seam Wrap' },
      props: ['ribbed_plate', 'cheesecake_hero_cup', 'dessert_fork_bite', 'hero_cup_tray'],
      action: 'Lifted 3-layer fork bite smoothly orbits back into frame 0 for an exact bit-for-bit 20-second seamless loop.',
      ref_span_s: [65.0, 67.8],
    },
  ],
};
