export interface PixelPalette {
  flash: string;
  ink: string;
  navy: string;
  dark: string;
  panel: string;
  slate: string;
  steel: string;
  sky: string;
  gold: string;
  lemon: string;
  ivory: string;
  paper: string;
  red: string;
  peach: string;
  tan: string;
  blue: string;
  ice: string;
  mint: string;
  rust: string;
  umber: string;
  honey: string;
  sand: string;
  pine: string;
  leaf: string;
  teal: string;
  [key: string]: string;
}

export interface QaFindingSpan {
  code: string;
  objects: string[];
  shot: string;
  from: number;
  to: number;
  worstFrame: number;
  worstSub: number;
  worstValue: number;
  limit: number;
  count: number;
  message: string;
}

export interface MotionQaReport {
  ok: boolean;
  mode: string;
  frames: number;
  substeps: number;
  totalPoses: number;
  durationMs: number;
  errors: QaFindingSpan[];
  warnings: QaFindingSpan[];
  totalErrorSpans?: number;
  totalWarningSpans?: number;
}
