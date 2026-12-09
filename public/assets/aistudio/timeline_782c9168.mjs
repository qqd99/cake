export const FPS = 60;
export const DURATION = 32;
export const FRAMES = DURATION * FPS;
export const BPM = 120;
export const TAU = Math.PI * 2;

export const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
export const lerp = (a, b, x) => a + (b - a) * x;
export const ease = (a, b, t) => {
  const u = clamp((t - a) / (b - a));
  return u * u * (3 - 2 * u);
};
export const within = (a, b, t) => t >= a && t < b;

export const cues = {
  introTear: 0.35,
  spinStart: 1.65,
  spinTransform: 3.00,
  spinSettle: 3.85,
  trayIn: 4.38,
  crabLift: 4.85,
  shellPeel: 5.65,
  snipGillsL: 7.25,
  snipGillsR: 7.55,
  snipMouth: 7.85,
  cutHalf: 8.35,
  cutQuarterR: 9.05,
  cutQuarterL: 9.45,
  starchPour: 10.05,
  bowlToss1: 10.75,
  bowlToss2: 11.30,
  bowlDump: 11.95,
  fryClawMacro: 13.20,
  spatulaTurn: 14.10,
  chopstickLift: 15.15,
  spiderDrain: 15.95,
  saucePour: 17.33,
  sauceBloom: 18.45,
  dropCrab: 20.95,
  dropCake: 21.50,
  dropScallion: 21.95,
  wokToss: [22.25, 22.90, 23.55, 24.20],
  meatTear: 25.15,
  clawClimax: 26.00,
  drinkPour: 27.50,
  drinkDone: 29.15,
  heroReturn: 30.90,
};

export const chapters = [
  { at: 0.00, station: 'hero', stepLabel: 'RECIPE', title: 'SALTED EGG CRAB', sub: 'SANDY YOLK + SWEET CRAB', stageIndex: 0 },
  { at: 1.60, station: 'spin', stepLabel: 'STEP 01', title: 'WOK MAGIC', sub: 'RAW CRAB TO GOLDEN FEAST', stageIndex: 1 },
  { at: 4.33, station: 'prep', stepLabel: 'STEP 02', title: 'CLEAN THE CRAB', sub: 'PEEL, HALVE, THEN QUARTER', stageIndex: 2 },
  { at: 9.90, station: 'coat', stepLabel: 'STEP 03', title: 'CORNSTARCH COAT', sub: 'DUST CUT MEAT, TOSS IN BOWL', stageIndex: 3 },
  { at: 12.60, station: 'fry', stepLabel: 'STEP 04', title: 'FRY TIL GOLDEN', sub: 'HOT OIL FRY, DRAIN CRISP', stageIndex: 4 },
  { at: 17.33, station: 'sauce', stepLabel: 'STEP 05', title: 'BLOOM YOLK SAUCE', sub: 'LOW HEAT TIL SANDY + FOAMY', stageIndex: 5 },
  { at: 20.90, station: 'toss', stepLabel: 'STEP 06', title: 'WOK TOSS ALL', sub: 'CRAB + 100G RICE CAKES + SCALLION', stageIndex: 6 },
  { at: 24.90, station: 'payoff', stepLabel: 'STEP 07', title: 'SANDY + SWEET', sub: 'CRACK CLAW, PAIR ICED MATCHA', stageIndex: 7 },
  { at: 30.90, station: 'hero', stepLabel: 'RECIPE', title: 'SALTED EGG CRAB', sub: 'SANDY YOLK + SWEET CRAB', stageIndex: 0 },
];

export function stateAt(frame) {
  const t = (((frame % FRAMES) + FRAMES) % FRAMES) / FPS;
  const number = chapters.findLastIndex(c => c.at <= t);
  return { ...chapters[number], t, number };
}
