declare module '../../templates/pixel-renderer.mjs' {
  import type * as THREE from 'three';

  export const WIDTH: number;
  export const HEIGHT: number;
  export const SCALE: number;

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

  export const DEFAULT_PALETTE: PixelPalette;
  export const glassPaint: THREE.ShaderMaterial;

  export function setOutlineGroup(object: THREE.Object3D, group?: unknown): void;
  export function outlineGroupOf(object: THREE.Object3D): unknown;
  export function withOutlineCreases(
    geometry: THREE.BufferGeometry,
    edges: Array<[number, number]>,
  ): THREE.BufferGeometry;
  export function paint(hex: string): THREE.ShaderMaterial;
  export function createPixelRenderer(
    scene: THREE.Scene,
    camera: THREE.Camera,
    options?: {
      width?: number;
      height?: number;
      palette?: PixelPalette;
      backgroundShader?: string;
      backgroundUniforms?: Record<string, { value: unknown }>;
    },
  ): {
    draw: () => void;
    canvas: HTMLCanvasElement;
  };
}

declare module '../../templates/hud-primitives.mjs' {
  import type { PixelPalette } from '../../templates/pixel-renderer.mjs';

  export function rect(
    ctx: CanvasRenderingContext2D,
    x: number,
    y: number,
    w: number,
    h: number,
    fill: string,
  ): void;
  export function textWidth(text: string, size?: number, gap?: number): number;
  export function drawText(
    ctx: CanvasRenderingContext2D,
    text: string,
    x: number,
    y: number,
    options?: {
      size?: number;
      gap?: number;
      fill?: string;
      bold?: boolean;
      italic?: boolean;
    },
  ): void;
  export function centered(
    ctx: CanvasRenderingContext2D,
    text: string,
    x: number,
    y: number,
    options?: {
      size?: number;
      gap?: number;
      fill?: string;
      bold?: boolean;
      italic?: boolean;
    },
  ): void;
  export function drawCompactHud(
    ctx: CanvasRenderingContext2D,
    options: {
      stepLabel: string;
      title: string;
      sub?: string;
      stageIndex?: number;
      totalStages?: number;
      palette?: PixelPalette;
      width?: number;
    },
  ): void;
  export function drawContactCaption(
    ctx: CanvasRenderingContext2D,
    bar: number,
    seconds: number,
    x: number,
    y: number,
    fill?: string,
  ): void;
}

declare module '../../templates/branding.mjs' {
  import type * as THREE from 'three';

  export const HANDLE: string;
  export const HANDLE_WIDTH: number;
  export function drawHandle(
    ctx: CanvasRenderingContext2D,
    x: number,
    y: number,
    fill: string,
  ): void;
  export function drawAvatar(
    ctx: CanvasRenderingContext2D,
    image: HTMLImageElement,
    x: number,
    y: number,
    size: number,
  ): void;
  export function loadVideoBranding(path?: string): Promise<{
    image: HTMLImageElement;
    makePlate: (options: {
      width: number;
      variant?: 'full' | 'handle' | 'avatar';
      surface?: 'metal' | 'concrete' | 'rug' | 'red';
    }) => THREE.Mesh;
  }>;
}

declare module '../../templates/workshop-primitives.mjs' {
  import type * as THREE from 'three';

  export function createInkHelpers(
    T: typeof THREE,
    inkHex?: [number, number, number],
  ): {
    inkStroke: THREE.ShaderMaterial;
    inkSegments: (parent: THREE.Object3D, points: number[]) => THREE.LineSegments;
    ringPoints: (r: number, y: number, n?: number) => number[];
    inkRing: (parent: THREE.Object3D, r: number, y: number, n?: number) => THREE.LineSegments;
    inkRect: (
      parent: THREE.Object3D,
      x: number,
      y: number,
      z: number,
      w: number,
      d: number,
    ) => THREE.LineSegments;
    inkLatheGlass: (
      parent: THREE.Object3D,
      profile: Array<[number, number]>,
      rings: Array<[number, number]>,
    ) => THREE.LineSegments;
  };

  export function fitCameraEnvelope(
    T: typeof THREE,
    camera: THREE.PerspectiveCamera,
    options: {
      target: THREE.Vector3;
      azDeg: number;
      elDeg: number;
      dist: number;
      fov: number;
      points?: THREE.Vector3[];
      desiredY?: number;
      maxWidthNDC?: number;
      maxHeightNDC?: number;
    },
  ): void;

  export function sliceGeometryZ(
    T: typeof THREE,
    source: THREE.BufferGeometry,
    cutZ: number,
    keepFront?: boolean,
  ): THREE.BufferGeometry;
}

declare module '../../templates/physics-helpers.mjs' {
  import type * as THREE from 'three';

  export const TAU: number;
  export function clamp(x: number, a?: number, b?: number): number;
  export function lerp(a: number, b: number, x: number): number;
  export function within(a: number, b: number, t: number): boolean;
  export function ease(a: number, b: number, t: number): number;
  export function rng(seed?: number): () => number;
  export function handSnap(u: number): number;
  export function expDragSpin(
    dt: number,
    omega0: number,
    lambda?: number,
  ): { angle: number; omega: number };
  export function centrifugalRadius(
    rBase: number,
    omega: number,
    k: number,
    rMin: number,
    rMax: number,
  ): number;
  export function parabolicWallY(r: number, floorOffset?: number, curvature?: number): number;
  export function parabolicWallTilt(r: number, curvature?: number): number;
  export function gravityDrop(
    dt: number,
    yStart: number,
    yFloor: number,
    options?: { g?: number; v0?: number; restitution?: number },
  ): { y: number; settled: boolean; bounced: boolean; tHit: number };
  export function clampVesselAboveFloor(
    y: number,
    tiltX: number,
    tiltZ: number,
    outerRadius: number,
    halfHeight?: number,
    floorY?: number,
  ): number;
  export function waveTossState(
    t: number,
    starts: number[],
    dur?: number,
  ): { active: boolean; y: number; z: number; pitch: number; u: number };
  export function wavePieceOffset(
    baseZ: number,
    u: number,
    jitter?: number,
  ): { dy: number; dz: number; spread: number; tumble: number };
  export function makeRibbon(
    THREE_NS: typeof THREE,
    parent: THREE.Object3D,
    material: THREE.Material,
    radius?: number,
  ): {
    item: THREE.Mesh;
    pose: (
      a: THREE.Vector3,
      b: THREE.Vector3,
      sag?: number,
      tap?: number,
      topCut?: number,
      botCut?: number,
    ) => void;
    poseCurve: (
      points: THREE.Vector3[],
      tap?: number,
      topCut?: number,
      botCut?: number,
    ) => void;
  };
  export function separateCircles2D(
    points: Array<{ x: number; z: number }>,
    options?: { minDist?: number; maxR?: number; iterations?: number },
  ): void;
  export function makeHighCrestPourPath(
    lipInner: { x: number; y: number; z: number },
    lipCrest: { x: number; y: number; z: number },
    impactPos: { x: number; y: number; z: number },
    dirSign?: number,
    t?: number,
  ): (u: number) => { x: number; y: number; z: number; rMul: number };
}

declare module '../../templates/motion-qa-probe.mjs' {
  import type * as THREE from 'three';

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

  export function runMotionQa(options: {
    THREE: typeof THREE;
    scene: THREE.Scene;
    camera: THREE.Camera;
    pose: (frame: number) => unknown;
    shotAt?: (frame: number) => string;
    frames: number;
    substeps?: number;
    spec?: Record<string, unknown>;
    outlineGroupOf?: (obj: THREE.Object3D) => unknown;
    mode?: 'contract' | 'legacy';
    width?: number;
    height?: number;
  }): MotionQaReport;
}
