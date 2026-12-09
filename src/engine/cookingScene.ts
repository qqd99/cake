import * as THREE from 'three';
import { loadVideoBranding } from '../../templates/branding.mjs';
import { drawCompactHud } from '../../templates/hud-primitives.mjs';
import {
  DEFAULT_PALETTE,
  createPixelRenderer,
  glassPaint,
  outlineGroupOf,
  paint,
  setOutlineGroup,
} from '../../templates/pixel-renderer.mjs';
import { createInkHelpers, fitCameraEnvelope } from '../../templates/workshop-primitives.mjs';
import type { PixelPalette } from '../types/studio';
import {
  createCeramicPourCupGeometry,
  createClearGlassBowlGeometry,
  createDessertForkGeos,
  createFlutedCheesecakeLayerGeometry,
  createFlutedPaperCupGeometry,
  createMiniWhiskGeos,
  createNutChunkGeometry,
  createPipingBagGeos,
  createRibbedCeramicPlateGeometry,
  createSiliconeSpatulaGeos,
  createSteelTamperGeos,
  createWaterBathPanGeometry,
  createWhitePatisserieTrayGeometry,
  createWoodenSpoonGeos,
} from './cheesecakeGeometry';
import {
  GATEAU_COLORS,
  batterEmulsionPaint,
  gateauPaint,
  makeKitchenSet,
  setGateauState,
} from './gateauMaterials';
import { computeCinematicCamera } from './cinematicCamera';
import {
  HERO_FORK_ANCHOR,
  TAU,
  TRAY_CUP_SLOTS,
  beatSec,
  clamp,
  clampVesselAboveFloor,
  computeCrustTamperPose,
  computeForkCrackBitePose,
  computePipingBagPose,
  computeStirState,
  ease,
  gravityDrop,
  highCrestPourPoint,
  lerp,
  rng,
  smoothstep,
} from './gateauPhysics';
import {
  DURATION,
  FPS,
  FRAMES,
  TOTAL_STAGES,
  stateAt,
  type ReelState,
  type StationId,
} from './timeline';

export const WIDTH = 270;
export const HEIGHT = 480;

export interface ReelEngineOptions {
  palette?: PixelPalette;
  showHud?: boolean;
  showBranding?: boolean;
  injectFault?: boolean;
  avatarUrl?: string;
  onBrandingLoaded?: () => void;
}

export interface CookingReelEngine {
  width: number;
  height: number;
  canvas: HTMLCanvasElement;
  glCanvas: HTMLCanvasElement;
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  isSoftwareGl: boolean;
  pose: (frame: number) => ReelState;
  render: (frame: number) => ReelState;
  setPalette: (palette: PixelPalette) => void;
  setOptions: (opts: Partial<ReelEngineOptions>) => void;
  exportFrameDataUrl: (frame: number) => string;
  exportContactSheetDataUrl: (frames?: number[]) => string;
  shotAt: (frame: number) => string;
  outlineGroupOf: typeof outlineGroupOf;
  dispose: () => void;
}

const CHEESECAKE_COLORS = {
  oreo: '#221c22',
  oreoWet: '#191418',
  mousse: '#a2775f',
  mousseRich: '#8e624b',
  shellDark: '#3c1e16',
  shellGloss: '#4e271c',
  nutGold: '#e2ae64',
  nutToast: '#c98e46',
  creamCheese: '#f7efd6',
  creamWhisk: '#fbf6e6',
  paperWhite: '#f6f2ea',
  trayWhite: '#ede8de',
  clothBeige: '#d8cbb8',
  clothStripe: '#332928',
  clothBrown: '#6f4837',
  clothYellow: '#e6c978',
  waterBlue: '#b8d7e0',
  gelatinGold: '#f2d37a',
  rubberDark: '#232533',
  terracotta: '#8e4b3a',
};

function makeFallbackPlate(width: number): THREE.Mesh {
  const c = document.createElement('canvas');
  c.width = 187;
  c.height = 112;
  const ctx = c.getContext('2d');
  if (ctx) {
    const iconSize = 72;
    const iconX = Math.floor((c.width - iconSize) / 2);
    const iconY = 4;
    ctx.fillStyle = '#1b1a33';
    ctx.fillRect(iconX - 4, iconY - 4, iconSize + 8, iconSize + 8);
    ctx.fillStyle = '#db9c68';
    ctx.fillRect(iconX - 2, iconY - 2, iconSize + 4, iconSize + 4);
    ctx.fillStyle = '#fcdb61';
    ctx.fillRect(iconX - 2, iconY - 2, iconSize + 4, 2);
    ctx.fillStyle = '#fcc121';
    ctx.fillRect(iconX, iconY, iconSize, iconSize);
    ctx.fillStyle = '#1b1a33';
    ctx.fillRect(4, 82, c.width - 8, 27);
    ctx.fillStyle = '#fef5dd';
    ctx.fillRect(10, 88, c.width - 20, 6);
    ctx.fillRect(22, 97, c.width - 44, 6);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.minFilter = THREE.NearestFilter;
  tex.magFilter = THREE.NearestFilter;
  tex.generateMipmaps = false;
  const mat = new THREE.MeshBasicMaterial({ map: tex, transparent: true, alphaTest: 0.5 });
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(width, width * (112 / 187)), mat);
  mesh.name = 'Deconstructia stacked wall';
  mesh.layers.set(1);
  return mesh;
}

const SUNLIT_PATISSERIE_BG_FRAGMENT = `
varying vec2 screenUV;

void main() {
  vec2 uv = screenUV;
  vec3 lowerWarm = vec3(0.36, 0.44, 0.43);
  vec3 upperPlaster = vec3(0.54, 0.50, 0.44);
  vec3 topHeader = vec3(0.24, 0.25, 0.30);

  vec3 col = mix(lowerWarm, upperPlaster, smoothstep(0.32, 0.80, uv.y));
  float beam = smoothstep(0.0, 0.55, 1.0 - abs((uv.x * 0.85 - uv.y * 0.45) - 0.12));
  col += vec3(0.14, 0.11, 0.07) * beam * smoothstep(0.25, 0.85, uv.y);

  float headerBand = smoothstep(0.84, 0.90, uv.y);
  col = mix(col, topHeader, headerBand * 0.72);
  gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`;

function detectSoftwareWebGL(): boolean {
  try {
    const gl = document.createElement('canvas').getContext('webgl2');
    if (!gl) return true;
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    const param = ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER;
    const gpu = String(gl.getParameter(param) ?? '');
    gl.getExtension('WEBGL_lose_context')?.loseContext();
    return /SwiftShader|llvmpipe|softpipe|Software|Basic Render/i.test(gpu);
  } catch {
    return true;
  }
}

interface StationController {
  root: THREE.Group;
  envelopePoints: THREE.Vector3[];
  pose: (t: number) => void;
}

export function createCookingReelEngine(initialOptions: ReelEngineOptions = {}): CookingReelEngine {
  let palette: PixelPalette = { ...DEFAULT_PALETTE, ...(initialOptions.palette ?? {}) };
  let showHud = initialOptions.showHud ?? true;
  let showBranding = initialOptions.showBranding ?? true;
  let injectFault = initialOptions.injectFault ?? false;
  const avatarUrl = initialOptions.avatarUrl ?? '/assets/Avatar.png';

  const isSoftwareGl = detectSoftwareWebGL();
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(35, WIDTH / HEIGHT, 0.04, 55);
  let raster = createPixelRenderer(scene, camera, {
    width: WIDTH,
    height: HEIGHT,
    palette,
    backgroundShader: SUNLIT_PATISSERIE_BG_FRAGMENT,
  });

  const outCanvas = document.createElement('canvas');
  outCanvas.width = WIDTH;
  outCanvas.height = HEIGHT;
  const outCtx = outCanvas.getContext('2d', { alpha: false });
  if (!outCtx) throw new Error('Could not initialize 2D pixel compositor canvas.');
  outCtx.imageSmoothingEnabled = false;

  // Keep the EXACT same sunlit Deconstructia kitchen set (wooden counter, teal-sage tiles, oak shelf, canisters)
  const kitchenSet = makeKitchenSet(scene);

  const ink = createInkHelpers(THREE);
  const inkUpdaters: Array<(cam: THREE.Camera) => void> = [];
  const plateHolders: Array<{ holder: THREE.Group; width: number }> = [];

  // Keep the enlarged wall-fitting stacked avatar + @deconstructia handle cleanly below the HUD band on the tiled wall
  const wallWatermarkHolder = new THREE.Group();
  wallWatermarkHolder.name = 'branding_wall_holder';
  wallWatermarkHolder.position.set(0, 1.08, kitchenSet.wallSurfaceZ + 0.016);
  const wallWatermarkWidth = 1.88;
  wallWatermarkHolder.add(makeFallbackPlate(wallWatermarkWidth));
  scene.add(wallWatermarkHolder);
  plateHolders.push({ holder: wallWatermarkHolder, width: wallWatermarkWidth });

  void loadVideoBranding(avatarUrl)
    .then(branding => {
      for (const entry of plateHolders) {
        while (entry.holder.children.length > 0) {
          entry.holder.remove(entry.holder.children[0]);
        }
        const realPlate = branding.makePlate({
          width: entry.width,
          variant: 'stacked',
          surface: 'wall',
        });
        entry.holder.add(realPlate);
      }
      initialOptions.onBrandingLoaded?.();
    })
    .catch(() => {
      // Keep crisp fallback plate if avatar fails to load
    });

  // Shared sculpted geometries reused across stations
  const nutGeo = createNutChunkGeometry();
  const paperCupGeo = createFlutedPaperCupGeometry(0.235, 0.285, 0.31, 20);
  const trayGeos = createWhitePatisserieTrayGeometry(1.84, 1.38, 0.042, 0.105);
  const ribbedPlateGeo = createRibbedCeramicPlateGeometry(0.68);
  const _dummy = new THREE.Object3D();

  /** Build a tactile woven cloth mat (striped or gingham) grounded cleanly on counter top y = -0.075. */
  function createKitchenClothMat(
    name: string,
    baseHex: string,
    stripeHex: string,
    width = 1.65,
    depth = 1.42,
    checkered = false,
  ): THREE.Group {
    const g = new THREE.Group();
    g.name = name;
    const base = new THREE.Mesh(new THREE.BoxGeometry(width, 0.026, depth), paint(baseHex));
    base.position.set(0, -0.068, 0);
    setOutlineGroup(base);
    g.add(base);

    const stripeMat = paint(stripeHex);
    const count = 6;
    for (let i = 0; i < count; i++) {
      const z = lerp(-depth * 0.42, depth * 0.42, i / (count - 1));
      const strip = new THREE.Mesh(new THREE.BoxGeometry(width - 0.05, 0.004, 0.055), stripeMat);
      strip.position.set(0, -0.053, z);
      strip.layers.set(1);
      g.add(strip);
    }
    if (checkered) {
      for (let i = 0; i < count; i++) {
        const x = lerp(-width * 0.42, width * 0.42, i / (count - 1));
        const strip = new THREE.Mesh(new THREE.BoxGeometry(0.055, 0.004, depth - 0.05), stripeMat);
        strip.position.set(x, -0.052, 0);
        strip.layers.set(1);
        g.add(strip);
      }
    }
    return g;
  }

  /** Build a clear borosilicate glass mixing bowl with crisp Layer 1 ink rim contours. */
  function createGlassBowlAssembly(
    name: string,
    outerR = 0.66,
    baseR = 0.35,
    height = 0.46,
  ): THREE.Group {
    const g = new THREE.Group();
    g.name = name;
    const mat = glassPaint.clone();
    mat.uniforms.coverage.value = 0.24;
    const body = new THREE.Mesh(createClearGlassBowlGeometry(outerR, baseR, height), mat);
    body.layers.set(1);
    g.add(body);

    const rim = new THREE.Mesh(
      new THREE.TorusGeometry(outerR + 0.004, 0.014, 6, 30),
      paint(GATEAU_COLORS.ice),
    );
    rim.rotation.x = -Math.PI / 2;
    rim.position.y = height;
    setOutlineGroup(rim);
    g.add(rim);

    const baseRing = new THREE.Mesh(
      new THREE.TorusGeometry(baseR, 0.011, 6, 26),
      paint(GATEAU_COLORS.ice),
    );
    baseRing.rotation.x = -Math.PI / 2;
    baseRing.position.y = 0.014;
    setOutlineGroup(baseRing);
    g.add(baseRing);

    const inkLine = ink.inkLatheGlass(
      g,
      [
        [baseR, 0.014],
        [outerR * 0.88, height * 0.45],
        [outerR, height],
      ],
      [
        [outerR, height],
        [baseR, 0.014],
      ],
    );
    inkUpdaters.push(cam => inkLine.userData.updateInk?.(cam));
    return g;
  }

  /** Build a rounded white ceramic patisserie tray with subtle glaze sheen (deck top at y = 0.042). */
  function createWhiteTrayAssembly(name: string): THREE.Group {
    const g = new THREE.Group();
    g.name = name;
    const trayMat = gateauPaint(CHEESECAKE_COLORS.trayWhite, 0.14, 0.42, CHEESECAKE_COLORS.trayWhite);
    const deck = new THREE.Mesh(trayGeos.deckGeo, trayMat);
    deck.name = `${name}_deck`;
    const rim = new THREE.Mesh(trayGeos.rimGeo, trayMat);
    rim.name = `${name}_rim`;
    g.add(deck, rim);
    setOutlineGroup(g);
    return g;
  }

  /**
   * Build ONE complete unmolded 3-layer Crunchy Chocolate Cheesecake Cup (bottom flush at y = 0, top at y = 0.34):
   * - Layer 1 (0.00..0.068): Dark speckled Oreo cookie crumb base
   * - Layer 2 (0.068..0.290): Fluted velvety milk-chocolate cheesecake mousse with 20 paper-cup pleats
   * - Layer 3 (0.290..0.340): Glossy dark chocolate magic shell studded with protruding roasted hazelnut nuggets!
   */
  function createCheesecakeCupAssembly(
    name: string,
    options: { notched?: boolean; nutSeed?: number; scale?: number } = {},
  ): THREE.Group {
    const g = new THREE.Group();
    g.name = name;
    const s = options.scale ?? 1.0;
    const notched = options.notched ?? false;
    // Cutaway notch sector centered on front (+Z, angle = PI/2 in ExtrudeGeometry rotated -PI/2 -> z = -sin(a))
    // In rotateX(-PI/2), shape (x, y) maps to world (x, 0, -y). So angle -PI/2 maps to +Z (front facing camera)!
    const notchHalf = 0.44;
    const startA = notched ? -Math.PI * 0.5 + notchHalf : 0;
    const endA = notched ? -Math.PI * 0.5 + TAU - notchHalf : TAU;

    const oreoMat = gateauPaint(CHEESECAKE_COLORS.oreo, 0.85, 0.06, CHEESECAKE_COLORS.oreo);
    const mousseMat = gateauPaint(CHEESECAKE_COLORS.mousse, 0.44, 0.16, CHEESECAKE_COLORS.mousseRich);
    const shellMat = gateauPaint(CHEESECAKE_COLORS.shellDark, 0.25, 0.82, CHEESECAKE_COLORS.shellGloss);

    const oreoGeo = createFlutedCheesecakeLayerGeometry(0.245 * s, 0.250 * s, 0, 0.068 * s, {
      flutes: 20,
      fluteDepth: 0.005 * s,
      startAngle: startA,
      endAngle: endA,
    });
    const oreoMesh = new THREE.Mesh(oreoGeo, oreoMat);
    oreoMesh.name = `${name}_oreo`;
    g.add(oreoMesh);

    const mousseGeo = createFlutedCheesecakeLayerGeometry(0.248 * s, 0.278 * s, 0.066 * s, 0.292 * s, {
      flutes: 20,
      fluteDepth: 0.011 * s,
      startAngle: startA,
      endAngle: endA,
    });
    const mousseMesh = new THREE.Mesh(mousseGeo, mousseMat);
    mousseMesh.name = `${name}_mousse`;
    g.add(mousseMesh);

    const shellGeo = createFlutedCheesecakeLayerGeometry(0.276 * s, 0.282 * s, 0.288 * s, 0.340 * s, {
      flutes: 20,
      fluteDepth: 0.008 * s,
      startAngle: startA,
      endAngle: endA,
    });
    const shellMesh = new THREE.Mesh(shellGeo, shellMat);
    shellMesh.name = `${name}_shell`;
    g.add(shellMesh);

    // Protruding roasted hazelnut / peanut nuggets embedded in the glossy chocolate cap (Layer 1)
    const rand = rng(options.nutSeed ?? 71);
    const nutMatA = gateauPaint(CHEESECAKE_COLORS.nutGold, 0.35, 0.45);
    const nutMatB = gateauPaint(CHEESECAKE_COLORS.nutToast, 0.45, 0.35);
    const nutCount = 26;
    for (let i = 0; i < nutCount; i++) {
      const a = rand() * TAU;
      // Skip nuggets inside the cutaway notch sector when notched
      if (notched) {
        const diff = Math.atan2(Math.sin(a - -Math.PI * 0.5), Math.cos(a - -Math.PI * 0.5));
        if (Math.abs(diff) < notchHalf + 0.08) continue;
      }
      const rad = Math.sqrt(rand()) * 0.235 * s;
      const nut = new THREE.Mesh(nutGeo, i % 2 === 0 ? nutMatA : nutMatB);
      nut.name = `nut_chunk_${name}_${i}`;
      nut.position.set(Math.cos(a) * rad, 0.336 * s, -Math.sin(a) * rad);
      nut.scale.setScalar((0.68 + rand() * 0.44) * s);
      nut.rotation.set(rand() * 2, rand() * 3, rand() * 2);
      nut.layers.set(1);
      g.add(nut);
    }

    setOutlineGroup(g);
    return g;
  }

  /**
   * Build the clean 3-layer wedge bite carried on the lifted dessert fork (00:06 & 01:04):
   * visibly showcases Oreo cookie base + thick velvety cocoa mousse + crunchy hazelnut chocolate top!
   */
  function createCheesecakeBiteAssembly(name: string, scale = 1.0): THREE.Group {
    const g = new THREE.Group();
    g.name = name;
    const notchHalf = 0.43;
    const startA = -Math.PI * 0.5 - notchHalf;
    const endA = -Math.PI * 0.5 + notchHalf;
    const s = scale;

    const oreoMat = gateauPaint(CHEESECAKE_COLORS.oreo, 0.85, 0.06);
    const mousseMat = gateauPaint(CHEESECAKE_COLORS.mousse, 0.44, 0.16, CHEESECAKE_COLORS.mousseRich);
    const shellMat = gateauPaint(CHEESECAKE_COLORS.shellDark, 0.25, 0.85, CHEESECAKE_COLORS.shellGloss);

    const oreo = new THREE.Mesh(
      createFlutedCheesecakeLayerGeometry(0.245 * s, 0.250 * s, 0, 0.068 * s, {
        flutes: 20,
        fluteDepth: 0.005 * s,
        startAngle: startA,
        endAngle: endA,
      }),
      oreoMat,
    );
    oreo.name = `${name}_oreo`;
    const mousse = new THREE.Mesh(
      createFlutedCheesecakeLayerGeometry(0.248 * s, 0.278 * s, 0.066 * s, 0.292 * s, {
        flutes: 20,
        fluteDepth: 0.011 * s,
        startAngle: startA,
        endAngle: endA,
      }),
      mousseMat,
    );
    mousse.name = `${name}_mousse`;
    const shell = new THREE.Mesh(
      createFlutedCheesecakeLayerGeometry(0.276 * s, 0.282 * s, 0.288 * s, 0.340 * s, {
        flutes: 20,
        fluteDepth: 0.008 * s,
        startAngle: startA,
        endAngle: endA,
      }),
      shellMat,
    );
    shell.name = `${name}_shell`;

    // Offset so the bite is centered cleanly on the fork tines
    const inner = new THREE.Group();
    inner.position.set(0, -0.14 * s, -0.13 * s);
    inner.add(oreo, mousse, shell);

    const nutMat = gateauPaint(CHEESECAKE_COLORS.nutGold, 0.35, 0.45);
    const rand = rng(313);
    for (let i = 0; i < 7; i++) {
      const a = lerp(startA + 0.12, endA - 0.12, rand());
      const rad = lerp(0.08, 0.22, rand()) * s;
      const nut = new THREE.Mesh(nutGeo, nutMat);
      nut.name = `nut_chunk_${name}_${i}`;
      nut.position.set(Math.cos(a) * rad, 0.336 * s, -Math.sin(a) * rad);
      nut.scale.setScalar(0.78 * s);
      nut.rotation.set(rand() * 2, rand() * 3, rand() * 2);
      nut.layers.set(1);
      inner.add(nut);
    }

    g.add(inner);
    setOutlineGroup(g);
    return g;
  }

  /** Build sculpted stainless 3-tine dessert fork (pivot at tine tip y = 0). */
  function createDessertForkAssembly(name: string, tinesColliderName?: string): THREE.Group {
    const g = new THREE.Group();
    g.name = name;
    const steelMat = gateauPaint(GATEAU_COLORS.steel, 0.12, 0.92, GATEAU_COLORS.steel);
    const geos = createDessertForkGeos();
    const head = new THREE.Mesh(geos.headGeo, steelMat);
    head.name = `${name}_head`;
    const handle = new THREE.Mesh(geos.handleGeo, steelMat);
    handle.name = `${name}_handle`;
    g.add(head, handle);

    const tineGroup = new THREE.Group();
    tineGroup.name = tinesColliderName ?? `${name}_tines`;
    geos.tinesGeo.forEach((tg, i) => {
      const m = new THREE.Mesh(tg, steelMat);
      m.name = `${tineGroup.name}_${i}`;
      tineGroup.add(m);
    });
    g.add(tineGroup);
    setOutlineGroup(g);
    return g;
  }

  /** Reusable dynamic beaded high-crest pour stream (Layer 1 — zero clipping over vessel rims!). */
  function createHighCrestStream(
    name: string,
    colorHex: string,
    count = 16,
    baseRadius = 0.032,
  ): {
    group: THREE.Group;
    update: (
      lipInner: [number, number, number],
      lipCrest: [number, number, number],
      impact: [number, number, number],
      flow: number,
      t: number,
    ) => void;
  } {
    const group = new THREE.Group();
    group.name = name;
    const mat = gateauPaint(colorHex, 0.18, 0.85, colorHex);
    const geo = new THREE.SphereGeometry(baseRadius, 8, 6);
    const droplets: THREE.Mesh[] = [];
    for (let i = 0; i < count; i++) {
      const m = new THREE.Mesh(geo, mat);
      m.name = `pour_stream_${name}_${i}`;
      m.layers.set(1);
      m.renderOrder = 4;
      group.add(m);
      droplets.push(m);
    }
    return {
      group,
      update(lipInner, lipCrest, impact, flow, t) {
        const active = flow > 0.03;
        group.visible = active;
        if (!active) {
          for (let i = 0; i < count; i++) {
            droplets[i].position.set(0, -10, 0);
            droplets[i].scale.setScalar(1);
          }
          return;
        }
        for (let i = 0; i < count; i++) {
          const u = ((i / count + t * 2.4) % 1 + 1) % 1;
          const [px, py, pz] = highCrestPourPoint(lipInner, lipCrest, impact, u);
          const m = droplets[i];
          m.position.set(px, py, pz);
          const taper = lerp(1.12, 0.72, u) * flow;
          m.scale.set(taper, taper * (1.25 + u * 0.55), taper);
        }
      },
    };
  }

  // =========================================================================
  // STATION 0 & 7: HERO BITE (0.00-1.67s INTRO & 18.75-20.00s FINALE)
  // =========================================================================
  function buildHeroBiteStation(): StationController {
    const root = new THREE.Group();
    root.name = 'station_hero_bite';
    scene.add(root);

    // Background tray holding 4 whole unmolded crunchy chocolate cheesecake cups cleanly behind plate
    const bgTray = createWhiteTrayAssembly('hero_cup_tray');
    bgTray.position.set(0.46, -0.055, -0.94);
    bgTray.rotation.y = -0.14;
    bgTray.scale.setScalar(0.72);
    for (let i = 0; i < 4; i++) {
      const [sx, sz] = TRAY_CUP_SLOTS[i];
      const cup = createCheesecakeCupAssembly(`hero_tray_cup_${i}`, {
        notched: false,
        nutSeed: 101 + i * 23,
        scale: 0.94,
      });
      cup.position.set(sx, 0.042, sz);
      bgTray.add(cup);
    }
    root.add(bgTray);

    // Foreground ribbed white ceramic plate on subtle woven mat
    const mat = createKitchenClothMat('hero_linen_mat', CHEESECAKE_COLORS.clothBeige, CHEESECAKE_COLORS.clothStripe, 1.56, 1.32, false);
    mat.position.set(-0.08, 0, 0.14);
    root.add(mat);

    const plate = new THREE.Mesh(
      ribbedPlateGeo,
      gateauPaint(CHEESECAKE_COLORS.paperWhite, 0.14, 0.45),
    );
    plate.name = 'hero_ribbed_plate';
    plate.position.set(-0.08, -0.04, 0.14);
    setOutlineGroup(plate);
    root.add(plate);

    // Foreground unmolded fluted cheesecake cup with clean cutaway notch (matching lifted fork bite!)
    const heroCup = createCheesecakeCupAssembly('cheesecake_hero_cup', {
      notched: true,
      nutSeed: 55,
      scale: 1.12,
    });
    heroCup.position.set(-0.08, 0.0, 0.14);
    root.add(heroCup);

    // Scattered tiny Oreo crumbs on the ribbed plate right beneath the notch
    const crumbMat = gateauPaint(CHEESECAKE_COLORS.oreo, 0.8, 0.05);
    const crumbRand = rng(88);
    for (let i = 0; i < 9; i++) {
      const c = new THREE.Mesh(new THREE.DodecahedronGeometry(0.018, 0), crumbMat);
      c.name = `crumb_particle_hero_${i}`;
      c.position.set(
        -0.08 + (crumbRand() - 0.5) * 0.24,
        0.012,
        0.34 + crumbRand() * 0.14,
      );
      c.layers.set(1);
      root.add(c);
    }

    // Lifted stainless steel 3-tine dessert fork holding the 3-layer crunchy cheesecake bite!
    const forkGroup = createDessertForkAssembly('hero_dessert_fork');
    const bite = createCheesecakeBiteAssembly('cheesecake_bite_hero', 1.12);
    bite.position.set(0, 0.02, 0.02);
    forkGroup.add(bite);
    root.add(forkGroup);

    return {
      root,
      envelopePoints: [
        new THREE.Vector3(-0.92, -0.08, -1.10),
        new THREE.Vector3(0.98, 1.06, 0.88),
      ],
      pose(t: number) {
        const fp = computeForkCrackBitePose(t, DURATION);
        forkGroup.position.set(-0.08 + fp.forkX, fp.forkY - 0.04, 0.14 + fp.forkZ);
        forkGroup.rotation.set(fp.forkPitch, fp.forkYaw, fp.forkRoll);
      },
    };
  }

  // =========================================================================
  // STATION 1: OREO CRUST BASE (2.50-7.00s, Phase A bowl + Phase B tray tamper)
  // =========================================================================
  function buildCrustPressStation(): StationController {
    const root = new THREE.Group();
    root.name = 'station_crust_press';
    scene.add(root);

    // --- Phase A (2.50-4.70s): Glass bowl + Oreo crumbs + butter pour + wooden spoon stir ---
    const phaseA = new THREE.Group();
    phaseA.name = 'crust_phase_a_bowl';
    root.add(phaseA);

    phaseA.add(
      createKitchenClothMat(
        'crust_striped_mat',
        CHEESECAKE_COLORS.clothBeige,
        CHEESECAKE_COLORS.clothStripe,
        1.64,
        1.42,
        false,
      ),
    );

    const glassBowl = createGlassBowlAssembly('crumb_glass_bowl', 0.68, 0.36, 0.46);
    glassBowl.position.set(0, -0.04, 0);
    phaseA.add(glassBowl);

    const crumbMoundMat = gateauPaint(CHEESECAKE_COLORS.oreo, 0.88, 0.06, CHEESECAKE_COLORS.oreoWet);
    const crumbMound = new THREE.Mesh(
      new THREE.CylinderGeometry(0.44, 0.34, 0.17, 22),
      crumbMoundMat,
    );
    crumbMound.name = 'oreo_crumb_mound';
    crumbMound.position.set(0, 0.09, 0);
    setOutlineGroup(crumbMound);
    phaseA.add(crumbMound);

    // Individual dark Oreo crumb nuggets swirling on top of the mound (Layer 1)
    const crumbSwirlGroup = new THREE.Group();
    crumbSwirlGroup.name = 'crumb_particle_swirl_group';
    crumbSwirlGroup.position.set(0, 0.175, 0);
    const crumbRand = rng(211);
    const crumbNuggetGeo = new THREE.DodecahedronGeometry(0.032, 0);
    for (let i = 0; i < 24; i++) {
      const a = crumbRand() * TAU;
      const r = Math.sqrt(crumbRand()) * 0.38;
      const m = new THREE.Mesh(crumbNuggetGeo, crumbMoundMat);
      m.name = `crumb_particle_nugget_${i}`;
      m.position.set(Math.cos(a) * r, (crumbRand() - 0.4) * 0.028, Math.sin(a) * r);
      m.scale.set(1.1, 0.65, 0.9);
      m.layers.set(1);
      crumbSwirlGroup.add(m);
    }
    phaseA.add(crumbSwirlGroup);

    // Golden melted butter pool absorbing into crumbs
    const butterPool = new THREE.Mesh(
      new THREE.CylinderGeometry(0.28, 0.28, 0.022, 20),
      gateauPaint(GATEAU_COLORS.butter, 0.18, 0.86, GATEAU_COLORS.gold),
    );
    butterPool.name = 'pour_stream_butter_puddle';
    butterPool.position.set(0, 0.175, 0);
    butterPool.layers.set(1);
    phaseA.add(butterPool);

    // White ceramic butter pouring cup
    const butterCup = new THREE.Group();
    butterCup.name = 'butter_pitcher';
    const cupMesh = new THREE.Mesh(
      createCeramicPourCupGeometry(0.18, 0.23, 0.30),
      gateauPaint(CHEESECAKE_COLORS.paperWhite, 0.16, 0.42),
    );
    const cupLiquid = new THREE.Mesh(
      new THREE.CylinderGeometry(0.19, 0.16, 0.16, 16),
      gateauPaint(GATEAU_COLORS.butter, 0.12, 0.88),
    );
    cupLiquid.position.y = 0.14;
    cupLiquid.layers.set(1);
    butterCup.add(cupMesh, cupLiquid);
    setOutlineGroup(cupMesh);
    phaseA.add(butterCup);

    const butterStream = createHighCrestStream('butter_pour', GATEAU_COLORS.gold, 15, 0.028);
    phaseA.add(butterStream.group);

    // Wooden stirring spoon
    const spoonGroup = new THREE.Group();
    spoonGroup.name = 'crust_wood_spoon';
    const spoonGeos = createWoodenSpoonGeos();
    const spoonMat = gateauPaint(CHEESECAKE_COLORS.terracotta, 0.42, 0.25);
    spoonGroup.add(
      new THREE.Mesh(spoonGeos.bowlGeo, spoonMat),
      new THREE.Mesh(spoonGeos.handleGeo, spoonMat),
    );
    setOutlineGroup(spoonGroup);
    phaseA.add(spoonGroup);

    // --- Phase B (4.70-7.00s): White tray + 4 fluted paper cups + scoop & steel tamper ---
    const phaseB = new THREE.Group();
    phaseB.name = 'crust_phase_b_tray';
    root.add(phaseB);

    const tray = createWhiteTrayAssembly('cup_tray_base');
    tray.position.set(0, -0.04, 0);
    phaseB.add(tray);

    const paperMat = gateauPaint(CHEESECAKE_COLORS.paperWhite, 0.24, 0.12);
    const cupCrumbBases: THREE.Mesh[] = [];
    for (let i = 0; i < 4; i++) {
      const [sx, sz] = TRAY_CUP_SLOTS[i];
      const cup = new THREE.Mesh(paperCupGeo, paperMat);
      cup.name = `fluted_paper_cup_${i}`;
      cup.position.set(sx, 0.002, sz);
      setOutlineGroup(cup);
      phaseB.add(cup);

      const base = new THREE.Mesh(
        new THREE.CylinderGeometry(0.228, 0.215, 0.085, 18),
        crumbMoundMat,
      );
      base.name = `cup_crumb_base_${i}`;
      base.position.set(sx, 0.065, sz);
      base.layers.set(1);
      phaseB.add(base);
      cupCrumbBases.push(base);
    }

    // Stainless steel crust tamper with black tapered rubber foot (00:16-00:18!)
    const tamperGroup = new THREE.Group();
    tamperGroup.name = 'crust_tamper';
    const tamperGeos = createSteelTamperGeos();
    const tamperFoot = new THREE.Mesh(
      tamperGeos.footGeo,
      gateauPaint(CHEESECAKE_COLORS.rubberDark, 0.42, 0.18),
    );
    tamperFoot.name = 'crust_tamper_head';
    const tamperShaft = new THREE.Mesh(
      tamperGeos.shaftGeo,
      gateauPaint(GATEAU_COLORS.steel, 0.16, 0.90),
    );
    tamperShaft.name = 'crust_tamper_shaft';
    tamperGroup.add(tamperFoot, tamperShaft);
    setOutlineGroup(tamperGroup);
    phaseB.add(tamperGroup);

    // Quick crumb scoop spoon for 4.70..5.35s before tamper enters
    const scoopSpoon = new THREE.Group();
    scoopSpoon.name = 'crust_scoop_spoon';
    scoopSpoon.add(
      new THREE.Mesh(spoonGeos.bowlGeo, spoonMat),
      new THREE.Mesh(spoonGeos.handleGeo, spoonMat),
    );
    const scoopMound = new THREE.Mesh(new THREE.SphereGeometry(0.085, 10, 8), crumbMoundMat);
    scoopMound.name = 'crumb_particle_scoop';
    scoopMound.position.set(0, 0.085, 0);
    scoopMound.scale.set(0.95, 0.65, 1.1);
    scoopMound.layers.set(1);
    scoopSpoon.add(scoopMound);
    setOutlineGroup(scoopSpoon);
    phaseB.add(scoopSpoon);

    return {
      root,
      envelopePoints: [
        new THREE.Vector3(-1.02, -0.08, -0.82),
        new THREE.Vector3(1.02, 1.04, 0.84),
      ],
      pose(t: number) {
        const cutT = beatSec(7); // 2.917s (Beat 7)
        const isPhaseB = t >= cutT;
        phaseA.visible = !isPhaseB;
        phaseB.visible = isPhaseB;

        if (!isPhaseB) {
          // Beats 4.0..5.65 (1.667..2.354s): Melted butter pours cleanly high above rim; crumbs sit STILL!
          const enterU = ease(beatSec(4.02), beatSec(4.32), t);
          const tiltU = ease(beatSec(4.28), beatSec(4.52), t) * (1 - ease(beatSec(5.28), beatSec(5.54), t));
          const exitU = ease(beatSec(5.40), beatSec(5.85), t);
          const tiltZ = tiltU * 0.90;
          const cupX = lerp(2.15, 0.66, enterU) + exitU * 1.55;
          const cupY = clampVesselAboveFloor(lerp(0.98, 0.78, enterU) + exitU * 0.45, 0, tiltZ, 0.23, 0.16, 0.50);
          butterCup.visible = true;
          butterCup.position.set(cupX, cupY, -0.04);
          butterCup.rotation.set(0, 0, tiltZ);

          const flow = ease(beatSec(4.36), beatSec(4.52), t) * (1 - ease(beatSec(5.20), beatSec(5.38), t));
          butterStream.update(
            [cupX - 0.08, cupY + 0.18, -0.04],
            [cupX - 0.25, cupY + 0.15, -0.04],
            [0.06, 0.18, 0.0],
            flow,
            t,
          );

          const wetU = ease(beatSec(4.75), beatSec(6.65), t);
          setGateauState(crumbMoundMat, { baked: wetU, gloss: 0.06 + wetU * 0.34 });
          const poolScale = ease(beatSec(4.50), beatSec(5.25), t) * (1 - ease(beatSec(5.85), beatSec(6.75), t) * 0.72);
          butterPool.visible = poolScale > 0.04;
          butterPool.scale.set(Math.max(0.05, poolScale), 1, Math.max(0.05, poolScale));

          // Beats 5.65..7.00 (2.354..2.917s): Wooden spoon enters offstage right & stirs crumbs!
          const stir = computeStirState(t, [{ start: beatSec(5.82), end: beatSec(6.98), ramp: 0.10 }], 5.8, 0.08);
          const spEnter = ease(beatSec(5.55), beatSec(5.84), t);
          spoonGroup.visible = true;
          const spAngle = stir.spinPhase;
          const sr = 0.22 * stir.activeSwirl;
          spoonGroup.position.set(
            lerp(2.35, Math.cos(spAngle) * sr, spEnter),
            lerp(1.15, 0.16, spEnter),
            lerp(0.10, Math.sin(spAngle) * sr, spEnter),
          );
          spoonGroup.rotation.set(0.24 * stir.activeSwirl, -spAngle * 0.4, -0.22 * stir.activeSwirl);
          // Crumb nuggets stay 100% STILL until spoon actually stirs!
          crumbSwirlGroup.rotation.y = stir.spinPhase * 0.65;
        } else {
          // Phase B (Beats 7..11 = 2.917..4.583s): Scoop crumbs & tamp flat on beats 8, 8.75, 9.5, 10.25!
          const scoopEnter = ease(beatSec(7.0), beatSec(7.32), t);
          const scoopExit = ease(beatSec(7.66), beatSec(7.96), t);
          const dumpFlip = Math.sin(clamp((t - beatSec(7.32)) / beatSec(0.34)) * Math.PI);
          scoopSpoon.visible = true;
          scoopSpoon.position.set(
            lerp(-2.35, TRAY_CUP_SLOTS[0][0], scoopEnter) - scoopExit * 2.15,
            lerp(1.05, 0.56, scoopEnter) + scoopExit * 0.48,
            lerp(0.1, TRAY_CUP_SLOTS[0][1], scoopEnter),
          );
          scoopSpoon.rotation.set(0.18, 0.2, dumpFlip * 0.85);
          scoopMound.visible = t < beatSec(7.52);

          const tp = computeCrustTamperPose(t);
          tamperGroup.visible = tp.visible;
          tamperGroup.position.set(tp.x, tp.y, tp.z);

          for (let i = 0; i < 4; i++) {
            const filled = ease(beatSec(7.02 + i * 0.14), beatSec(7.56 + i * 0.14), t);
            const packed = tp.packedLevels[i];
            const hScale = lerp(0.12, lerp(1.18, 0.72, packed), filled);
            cupCrumbBases[i].scale.set(lerp(0.85, 1.0, packed), hScale, lerp(0.85, 1.0, packed));
            cupCrumbBases[i].position.y = 0.025 + 0.042 * hScale;
          }
        }
      },
    };
  }

  // =========================================================================
  // STATION 2: WHIP CREAM CHEESE (7.00-10.50s, 180g cream cheese + 45g sugar)
  // =========================================================================
  function buildCreamCheeseStation(): StationController {
    const root = new THREE.Group();
    root.name = 'station_cream_cheese';
    scene.add(root);

    root.add(
      createKitchenClothMat(
        'cheese_gingham_mat',
        CHEESECAKE_COLORS.clothBeige,
        CHEESECAKE_COLORS.clothBrown,
        1.64,
        1.42,
        true,
      ),
    );

    const glassBowl = createGlassBowlAssembly('cheese_glass_bowl', 0.68, 0.36, 0.48);
    glassBowl.position.set(0, -0.04, 0);
    root.add(glassBowl);

    // Sculpted softened cream cheese mound transforming from textured matte to glossy whipped ribbon
    const cheeseMat = gateauPaint(CHEESECAKE_COLORS.creamCheese, 0.55, 0.18, CHEESECAKE_COLORS.creamWhisk);
    const cheeseMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.45, 0.35, 0.19, 24), cheeseMat);
    cheeseMesh.name = 'cream_cheese_mass';
    cheeseMesh.position.set(0, 0.11, 0);
    setOutlineGroup(cheeseMesh);
    root.add(cheeseMesh);

    const cheeseSwirlMat = batterEmulsionPaint();
    const cheeseTopSwirl = new THREE.Mesh(
      new THREE.CylinderGeometry(0.44, 0.44, 0.014, 22),
      cheeseSwirlMat,
    );
    cheeseTopSwirl.name = 'cream_cheese_swirl';
    cheeseTopSwirl.position.set(0, 0.214, 0);
    cheeseTopSwirl.layers.set(1);
    root.add(cheeseTopSwirl);

    // Ceramic sugar bowl pouring 45g sparkling white sugar crystals
    const sugarBowl = new THREE.Mesh(
      createCeramicPourCupGeometry(0.17, 0.22, 0.26),
      gateauPaint(CHEESECAKE_COLORS.paperWhite, 0.16, 0.42),
    );
    sugarBowl.name = 'sugar_ramekin';
    setOutlineGroup(sugarBowl);
    root.add(sugarBowl);

    const crystalCount = 26;
    const crystalInst = new THREE.InstancedMesh(
      new THREE.BoxGeometry(0.022, 0.022, 0.022),
      new THREE.MeshBasicMaterial({ color: CHEESECAKE_COLORS.creamWhisk }),
      crystalCount,
    );
    crystalInst.name = 'sugar_crystal_shower';
    crystalInst.layers.set(1);
    root.add(crystalInst);
    const cRand = rng(404);
    const crystalSeeds = Array.from({ length: crystalCount }, (_, i) => ({
      dx: (cRand() - 0.5) * 0.24,
      dz: (cRand() - 0.5) * 0.24,
      ph: (i / crystalCount) % 1,
    }));

    // Dark-cocoa silicone spatula (verified by Motion QA `contain` inside `cheese_glass_bowl`!)
    const spatulaGroup = new THREE.Group();
    spatulaGroup.name = 'cheese_silicone_spatula';
    const spatGeos = createSiliconeSpatulaGeos();
    const spatMat = gateauPaint(GATEAU_COLORS.cocoa, 0.28, 0.36);
    const spatBlade = new THREE.Mesh(spatGeos.bladeGeo, spatMat);
    spatBlade.name = 'cheesecake_spatula_blade';
    const spatHandle = new THREE.Mesh(spatGeos.handleGeo, spatMat);
    spatHandle.name = 'cheesecake_spatula_handle';
    // Collider tip proxy seated right at the leading edge of the silicone blade
    const spatTip = new THREE.Mesh(
      new THREE.SphereGeometry(0.05, 8, 6),
      spatMat,
    );
    spatTip.name = 'cheesecake_spatula_tip';
    spatTip.position.set(0, 0.06, 0);
    spatTip.layers.set(1);
    spatulaGroup.add(spatBlade, spatHandle, spatTip);
    setOutlineGroup(spatulaGroup);
    root.add(spatulaGroup);

    return {
      root,
      envelopePoints: [
        new THREE.Vector3(-0.95, -0.08, -0.82),
        new THREE.Vector3(0.95, 1.04, 0.82),
      ],
      pose(t: number) {
        // Beats 11.0..12.85 (4.583..5.354s): Pour 45g sugar cleanly over rim while cream cheese sits STILL!
        const sEnter = ease(beatSec(11.04), beatSec(11.42), t);
        const sTilt = ease(beatSec(11.38), beatSec(11.68), t) * (1 - ease(beatSec(12.36), beatSec(12.68), t));
        const sExit = ease(beatSec(12.50), beatSec(12.98), t);
        const sx = lerp(2.15, 0.60, sEnter) + sExit * 1.55;
        const sy = clampVesselAboveFloor(lerp(0.98, 0.78, sEnter) + sExit * 0.42, 0, sTilt * 1.02, 0.22, 0.14, 0.50);
        sugarBowl.visible = t < beatSec(13.02);
        sugarBowl.position.set(sx, sy, -0.04);
        sugarBowl.rotation.set(0, 0, sTilt * 1.02);

        const showerActive = t >= beatSec(11.44) && t <= beatSec(12.56);
        crystalInst.visible = showerActive;
        if (showerActive) {
          for (let i = 0; i < crystalCount; i++) {
            const sd = crystalSeeds[i];
            const p = ((t * 2.5 + sd.ph) % 1 + 1) % 1;
            _dummy.position.set(
              lerp(sx - 0.22, sd.dx, p),
              lerp(sy + 0.10, 0.215, p * p),
              lerp(-0.04, sd.dz, p),
            );
            _dummy.scale.setScalar(1.0 - p * 0.3);
            _dummy.updateMatrix();
            crystalInst.setMatrixAt(i, _dummy.matrix);
          }
          crystalInst.instanceMatrix.needsUpdate = true;
        }

        // Beats 12.85..16.00 (5.354..6.667s): Spatula enters & whips inside glassBowl (strictly still before!)
        const stir = computeStirState(t, [{ start: beatSec(13.05), end: beatSec(15.96), ramp: 0.14 }], 5.2, 0.10);
        const spEnter = ease(beatSec(12.68), beatSec(13.08), t);
        spatulaGroup.visible = t >= beatSec(12.66);
        const angle = stir.spinPhase;
        const orbitR = 0.25 * spEnter;
        const localX = lerp(2.10, Math.cos(angle) * orbitR, spEnter);
        const localZ = lerp(0.05, Math.sin(angle) * orbitR, spEnter);
        const localY = lerp(1.06, 0.14 + Math.sin(angle * 2) * 0.022, spEnter);
        spatulaGroup.position.set(localX, localY, localZ);
        spatulaGroup.rotation.set(0.18 * spEnter, -angle, -0.22 * spEnter);

        setGateauState(cheeseMat, { baked: stir.mixedProgress, gloss: 0.18 + stir.mixedProgress * 0.56 });
        cheeseTopSwirl.visible = stir.activeSwirl > 0.02 || stir.mixedProgress > 0.02;
        cheeseSwirlMat.uniforms.t.value = t;
        cheeseSwirlMat.uniforms.spinPhase.value = stir.spinPhase;
        cheeseSwirlMat.uniforms.mixProgress.value = 0.0;
        cheeseSwirlMat.uniforms.butterAmt.value = 0.06 * (1 - stir.mixedProgress);
        cheeseSwirlMat.uniforms.swirl.value = stir.activeSwirl * 0.85;
        cheeseSwirlMat.uniforms.alpha.value = stir.activeSwirl * 0.86;
      },
    };
  }

  // =========================================================================
  // STATION 3: MELT CHOCO + GELATIN (10.50-15.00s, double-boiler water bath!)
  // =========================================================================
  function buildGanacheBathStation(): StationController {
    const root = new THREE.Group();
    root.name = 'station_ganache_bath';
    scene.add(root);

    root.add(
      createKitchenClothMat(
        'bath_linen_mat',
        CHEESECAKE_COLORS.clothBeige,
        CHEESECAKE_COLORS.clothStripe,
        1.64,
        1.42,
        false,
      ),
    );

    // Cream ceramic double-boiler pot + warm water surface
    const bathPan = new THREE.Mesh(
      createWaterBathPanGeometry(0.72, 0.34),
      gateauPaint(CHEESECAKE_COLORS.creamCheese, 0.18, 0.38),
    );
    bathPan.name = 'water_bath_pan';
    bathPan.position.set(0, -0.04, 0);
    setOutlineGroup(bathPan);
    root.add(bathPan);

    const bathHandle = new THREE.Mesh(
      new THREE.CylinderGeometry(0.048, 0.056, 0.58, 12),
      gateauPaint(CHEESECAKE_COLORS.creamCheese, 0.18, 0.38),
    );
    bathHandle.rotation.z = -Math.PI * 0.44;
    bathHandle.position.set(0.95, 0.18, 0.08);
    setOutlineGroup(bathHandle);
    root.add(bathHandle);

    // Hollow annular warm water bath ring (inner r=0.495 > outer glass bowl radius) — ZERO overlap inside bowl!
    const waterRing = new THREE.Mesh(
      new THREE.RingGeometry(0.495, 0.665, 28),
      new THREE.MeshBasicMaterial({
        color: CHEESECAKE_COLORS.waterBlue,
        transparent: true,
        opacity: 0.72,
        side: THREE.DoubleSide,
      }),
    );
    waterRing.name = 'water_bath_surface';
    waterRing.rotation.x = -Math.PI / 2;
    waterRing.position.set(0, 0.21, 0);
    waterRing.layers.set(1);
    root.add(waterRing);

    // Nestled spouted glass bowl holding dark chocolate coins + melting ganache!
    const ganacheBowl = createGlassBowlAssembly('ganache_glass_bowl', 0.52, 0.30, 0.40);
    ganacheBowl.position.set(0, 0.06, 0);
    root.add(ganacheBowl);

    // 7 glossy dark chocolate coins clearly visible at the bottom of the glass bowl while cream pours!
    const coinMat = gateauPaint(CHEESECAKE_COLORS.shellDark, 0.22, 0.72);
    const coins: THREE.Mesh[] = [];
    const coinGeo = new THREE.CylinderGeometry(0.088, 0.092, 0.040, 14);
    for (let i = 0; i < 7; i++) {
      const a = (i / 6) * TAU;
      const r = i === 0 ? 0.02 : 0.165;
      const coin = new THREE.Mesh(coinGeo, coinMat);
      coin.name = `choco_coin_${i}`;
      coin.position.set(Math.cos(a) * r, 0.165 + (i % 2) * 0.024, Math.sin(a) * r);
      coin.rotation.set(0.08 * (i % 3 - 1), a, 0.06);
      coin.layers.set(1);
      root.add(coin);
      coins.push(coin);
    }

    // Dynamic cream -> glossy dark ganache liquid pool (sits strictly STILL until whisk enters!)
    const ganacheMat = batterEmulsionPaint();
    const ganachePool = new THREE.Mesh(new THREE.CylinderGeometry(0.40, 0.31, 0.13, 24), ganacheMat);
    ganachePool.name = 'ganache_emulsion_pool';
    ganachePool.position.set(0, 0.155, 0);
    ganachePool.layers.set(1);
    root.add(ganachePool);

    // Glass cream measuring beaker tilting cleanly over rim (10.70..12.00s)
    const creamBeaker = new THREE.Group();
    creamBeaker.name = 'cream_beaker';
    const beakerBody = new THREE.Mesh(
      createCeramicPourCupGeometry(0.18, 0.21, 0.34),
      glassPaint.clone(),
    );
    beakerBody.layers.set(1);
    const beakerRim = new THREE.Mesh(
      new THREE.TorusGeometry(0.21, 0.011, 6, 22),
      paint(GATEAU_COLORS.ice),
    );
    beakerRim.rotation.x = -Math.PI / 2;
    beakerRim.position.y = 0.34;
    setOutlineGroup(beakerRim);
    const beakerCream = new THREE.Mesh(
      new THREE.CylinderGeometry(0.175, 0.155, 0.20, 16),
      gateauPaint(CHEESECAKE_COLORS.creamWhisk, 0.12, 0.55),
    );
    beakerCream.position.y = 0.14;
    beakerCream.layers.set(1);
    creamBeaker.add(beakerBody, beakerRim, beakerCream);
    root.add(creamBeaker);

    const creamStream = createHighCrestStream('heavy_cream_pour', CHEESECAKE_COLORS.creamWhisk, 16, 0.032);
    root.add(creamStream.group);

    // Stainless mini balloon wire whisk (verified by Motion QA `contain` inside `ganache_glass_bowl`!)
    const whiskGroup = new THREE.Group();
    whiskGroup.name = 'ganache_mini_whisk';
    const whiskGeos = createMiniWhiskGeos();
    const steelMat = gateauPaint(GATEAU_COLORS.steel, 0.14, 0.90);
    whiskGroup.add(new THREE.Mesh(whiskGeos.handleGeo, steelMat));
    whiskGeos.wireGeos.forEach((wg, i) => {
      const wm = new THREE.Mesh(wg, steelMat);
      wm.name = `ganache_whisk_wire_${i}`;
      whiskGroup.add(wm);
    });
    const whiskTip = new THREE.Mesh(new THREE.SphereGeometry(0.045, 8, 6), steelMat);
    whiskTip.name = 'ganache_whisk_tip';
    whiskTip.position.set(0, 0.05, 0);
    whiskTip.layers.set(1);
    whiskGroup.add(whiskTip);
    setOutlineGroup(whiskGroup);
    root.add(whiskGroup);

    // Translucent golden gelatin sheet lowered into warm chocolate bath (13.55..14.30s)
    const gelatinSheet = new THREE.Mesh(
      new THREE.BoxGeometry(0.24, 0.016, 0.15),
      new THREE.MeshBasicMaterial({
        color: CHEESECAKE_COLORS.gelatinGold,
        transparent: true,
        opacity: 0.82,
      }),
    );
    gelatinSheet.name = 'gelatin_sheet_drop';
    gelatinSheet.layers.set(1);
    root.add(gelatinSheet);

    // Gentle rising warm water-bath steam wisps (Layer 1)
    const steamGroup = new THREE.Group();
    steamGroup.name = 'steam_bath_wisps';
    const steamMat = new THREE.MeshBasicMaterial({ color: '#faf6eb', transparent: true, opacity: 0.45 });
    const steamPuffs: THREE.Mesh[] = [];
    for (let i = 0; i < 6; i++) {
      const puff = new THREE.Mesh(new THREE.SphereGeometry(0.048, 8, 6), steamMat);
      puff.name = `steam_puff_bath_${i}`;
      puff.layers.set(1);
      steamGroup.add(puff);
      steamPuffs.push(puff);
    }
    root.add(steamGroup);

    return {
      root,
      envelopePoints: [
        new THREE.Vector3(-0.98, -0.08, -0.82),
        new THREE.Vector3(1.12, 1.06, 0.82),
      ],
      pose(t: number) {
        // Beats 16.0..18.9 (6.667..7.875s): Heavy cream pours over STILL dark chocolate coins!
        const bEnter = ease(beatSec(16.05), beatSec(16.52), t);
        const bTilt = ease(beatSec(16.45), beatSec(16.82), t) * (1 - ease(beatSec(18.25), beatSec(18.68), t));
        const bExit = ease(beatSec(18.45), beatSec(19.05), t);
        const bx = lerp(2.15, 0.62, bEnter) + bExit * 1.55;
        const by = clampVesselAboveFloor(lerp(1.02, 0.82, bEnter) + bExit * 0.42, 0, bTilt * 0.94, 0.21, 0.17, 0.56);
        creamBeaker.visible = t < beatSec(19.08);
        creamBeaker.position.set(bx, by, -0.02);
        creamBeaker.rotation.set(0, 0, bTilt * 0.94);

        const cFlow = ease(beatSec(16.58), beatSec(16.82), t) * (1 - ease(beatSec(18.12), beatSec(18.42), t));
        creamStream.update(
          [bx - 0.06, by + 0.18, -0.02],
          [bx - 0.22, by + 0.16, -0.02],
          [0.02, 0.20, 0.0],
          cFlow,
          t,
        );

        // Two distinct physical whisk windows: [19.3..21.6] and [23.2..24.0]; ZERO vortex while pouring or gelatin-dipping!
        const stir = computeStirState(
          t,
          [
            { start: beatSec(19.3), end: beatSec(21.6), ramp: 0.12 },
            { start: beatSec(23.2), end: beatSec(24.0), ramp: 0.10 },
          ],
          6.8,
          0.12,
        );

        const fillU = ease(beatSec(16.70), beatSec(18.40), t);
        const meltU = ease(beatSec(19.30), beatSec(21.55), t);
        ganachePool.visible = fillU > 0.03;
        ganachePool.scale.set(lerp(0.74, 1.0, fillU), Math.max(0.18, fillU), lerp(0.74, 1.0, fillU));
        ganachePool.position.y = lerp(0.11, 0.16, fillU);
        ganacheMat.uniforms.t.value = t;
        ganacheMat.uniforms.spinPhase.value = stir.spinPhase;
        // Stays pale calm cream while pouring over dark coins, then deepens to glossy dark ganache as whisk melts them!
        ganacheMat.uniforms.mixProgress.value = lerp(0.02, 1.0, meltU);
        ganacheMat.uniforms.swirl.value = stir.activeSwirl;
        ganacheMat.uniforms.butterAmt.value = 0;
        ganacheMat.uniforms.alpha.value = 0.96;

        // Dark chocolate coins remain visible & solid during cream pour, then melt smoothly while whisking
        for (let i = 0; i < coins.length; i++) {
          const s = Math.max(0.001, 1 - meltU * 1.15);
          coins[i].visible = s > 0.06;
          coins[i].scale.set(s, s, s);
        }

        // Beats 19.0..24.0: Mini wire whisk enters offstage right, stirs, lifts out cleanly for gelatin dip!
        const wEnter = ease(beatSec(18.88), beatSec(19.32), t);
        const wLiftForGelatin = ease(beatSec(21.55), beatSec(21.95), t) * (1 - ease(beatSec(22.92), beatSec(23.25), t));
        whiskGroup.visible = t >= beatSec(18.85);
        const wAngle = stir.spinPhase;
        const wr = 0.19 * wEnter * (1 - wLiftForGelatin * 0.65);
        whiskGroup.position.set(
          lerp(2.15, Math.cos(wAngle) * wr, wEnter) + wLiftForGelatin * 0.62,
          lerp(1.12, 0.19, wEnter) + wLiftForGelatin * 0.62,
          lerp(0.05, Math.sin(wAngle) * wr, wEnter),
        );
        whiskGroup.rotation.set(0.14 * wEnter, -wAngle * 0.5, -0.16 * wEnter);

        // Beats 21.85..23.10: Translucent golden gelatin sheet dips cleanly into calm warm ganache and dissolves
        const gelVis = t >= beatSec(21.80) && t <= beatSec(23.12);
        gelatinSheet.visible = gelVis;
        if (gelVis) {
          const dropU = ease(beatSec(21.85), beatSec(22.65), t);
          const dissolveU = ease(beatSec(22.58), beatSec(23.08), t);
          gelatinSheet.position.set(0, lerp(0.86, 0.21, dropU), 0);
          gelatinSheet.rotation.set(0.25 * (1 - dropU), dropU * 0.8, 0.15);
          const gs = Math.max(0.05, 1 - dissolveU);
          gelatinSheet.scale.set(gs, gs, gs);
        }

        // Periodic warm water-bath steam puffs around outer pan rim
        for (let i = 0; i < steamPuffs.length; i++) {
          const p = ((t * 0.55 + i / steamPuffs.length) % 1 + 1) % 1;
          const a = (i / steamPuffs.length) * TAU + t * 0.4;
          steamPuffs[i].position.set(Math.cos(a) * 0.58, lerp(0.24, 0.72, p), Math.sin(a) * 0.58);
          steamPuffs[i].scale.setScalar(Math.sin(p * Math.PI) * 0.85);
        }
      },
    };
  }

  // =========================================================================
  // STATION 4: FOLD & PIPE MOUSSE (15.00-20.00s, Phase A fold + Phase B piping bag!)
  // =========================================================================
  function buildPipeMousseStation(): StationController {
    const root = new THREE.Group();
    root.name = 'station_pipe_mousse';
    scene.add(root);

    // --- Phase A (15.00-17.30s): Ganache pours into cream cheese & whips silky cocoa mousse ---
    const phaseA = new THREE.Group();
    phaseA.name = 'mousse_phase_a_fold';
    root.add(phaseA);

    phaseA.add(
      createKitchenClothMat(
        'mousse_gingham_mat',
        CHEESECAKE_COLORS.clothBeige,
        CHEESECAKE_COLORS.clothBrown,
        1.64,
        1.42,
        true,
      ),
    );

    const mixBowl = createGlassBowlAssembly('mousse_mix_bowl', 0.68, 0.36, 0.48);
    mixBowl.position.set(0, -0.04, 0);
    phaseA.add(mixBowl);

    const mousseMat = batterEmulsionPaint();
    const moussePool = new THREE.Mesh(new THREE.CylinderGeometry(0.50, 0.37, 0.22, 24), mousseMat);
    moussePool.name = 'mousse_mix_emulsion';
    moussePool.position.set(0, 0.14, 0);
    moussePool.layers.set(1);
    phaseA.add(moussePool);

    const pourBowl = createGlassBowlAssembly('ganache_pour_bowl', 0.34, 0.20, 0.26);
    const pourBowlInner = new THREE.Mesh(
      new THREE.CylinderGeometry(0.28, 0.20, 0.13, 18),
      gateauPaint(CHEESECAKE_COLORS.shellDark, 0.2, 0.85),
    );
    pourBowlInner.position.y = 0.09;
    pourBowlInner.layers.set(1);
    pourBowl.add(pourBowlInner);
    phaseA.add(pourBowl);

    const ganacheStream = createHighCrestStream('ganache_fold_pour', CHEESECAKE_COLORS.shellGloss, 16, 0.036);
    phaseA.add(ganacheStream.group);

    // Wire whisk folding cream cheese + ganache into glossy milk-chocolate mousse
    const foldWhisk = new THREE.Group();
    foldWhisk.name = 'mousse_fold_whisk';
    const wGeos = createMiniWhiskGeos();
    const steelMat = gateauPaint(GATEAU_COLORS.steel, 0.14, 0.90);
    foldWhisk.add(new THREE.Mesh(wGeos.handleGeo, steelMat));
    wGeos.wireGeos.forEach((wg, i) => {
      const m = new THREE.Mesh(wg, steelMat);
      m.name = `mousse_whisk_wire_${i}`;
      foldWhisk.add(m);
    });
    setOutlineGroup(foldWhisk);
    phaseA.add(foldWhisk);

    // --- Phase B (17.30-20.00s): White tray of 4 fluted cups + conical chocolate piping bag! ---
    const phaseB = new THREE.Group();
    phaseB.name = 'mousse_phase_b_pipe';
    root.add(phaseB);

    const tray = createWhiteTrayAssembly('pipe_tray_base');
    tray.position.set(0, -0.04, 0);
    phaseB.add(tray);

    const paperMat = gateauPaint(CHEESECAKE_COLORS.paperWhite, 0.24, 0.12);
    const oreoMat = gateauPaint(CHEESECAKE_COLORS.oreo, 0.85, 0.06);
    const fillMousseMat = gateauPaint(CHEESECAKE_COLORS.mousse, 0.26, 0.44, CHEESECAKE_COLORS.mousseRich);
    const cupMousseFills: THREE.Mesh[] = [];

    for (let i = 0; i < 4; i++) {
      const [sx, sz] = TRAY_CUP_SLOTS[i];
      const cup = new THREE.Mesh(paperCupGeo, paperMat);
      cup.name = `pipe_paper_cup_${i}`;
      cup.position.set(sx, 0.002, sz);
      setOutlineGroup(cup);
      phaseB.add(cup);

      const crust = new THREE.Mesh(new THREE.CylinderGeometry(0.228, 0.215, 0.064, 18), oreoMat);
      crust.name = `cup_crumb_base_pipe_${i}`;
      crust.position.set(sx, 0.052, sz);
      crust.layers.set(1);
      phaseB.add(crust);

      const mousseFill = new THREE.Mesh(
        new THREE.CylinderGeometry(0.258, 0.228, 0.21, 20),
        fillMousseMat,
      );
      mousseFill.name = `cup_mousse_fill_${i}`;
      mousseFill.position.set(sx, 0.09, sz);
      mousseFill.layers.set(1);
      phaseB.add(mousseFill);
      cupMousseFills.push(mousseFill);
    }

    // Sculpted conical chocolate-filled piping bag (00:40-00:42!)
    const pipingBag = new THREE.Group();
    pipingBag.name = 'mousse_piping_bag';
    const pbGeos = createPipingBagGeos();
    const tipMesh = new THREE.Mesh(pbGeos.tipGeo, steelMat);
    const bagMesh = new THREE.Mesh(pbGeos.bagGeo, fillMousseMat);
    const cuffMesh = new THREE.Mesh(pbGeos.cuffGeo, paint(CHEESECAKE_COLORS.paperWhite));
    pipingBag.add(tipMesh, bagMesh, cuffMesh);
    setOutlineGroup(pipingBag);
    phaseB.add(pipingBag);

    const pipeRibbon = new THREE.Mesh(
      new THREE.CylinderGeometry(0.028, 0.036, 1.0, 12),
      fillMousseMat,
    );
    pipeRibbon.name = 'pour_stream_pipe_ribbon';
    pipeRibbon.layers.set(1);
    phaseB.add(pipeRibbon);

    return {
      root,
      envelopePoints: [
        new THREE.Vector3(-1.02, -0.08, -0.82),
        new THREE.Vector3(1.02, 1.08, 0.84),
      ],
      pose(t: number) {
        const cutT = beatSec(27); // 11.250s (Beat 27)
        const isPhaseB = t >= cutT;
        phaseA.visible = !isPhaseB;
        phaseB.visible = isPhaseB;

        if (!isPhaseB) {
          // Beats 24.0..25.6 (10.00..10.67s): Ganache pours cleanly high above rim into STILL cream cheese!
          const pEnter = ease(beatSec(24.02), beatSec(24.36), t);
          const pTilt = ease(beatSec(24.30), beatSec(24.60), t) * (1 - ease(beatSec(25.25), beatSec(25.56), t));
          const pExit = ease(beatSec(25.38), beatSec(25.85), t);
          const px = lerp(2.15, 0.68, pEnter) + pExit * 1.55;
          const py = clampVesselAboveFloor(lerp(1.04, 0.84, pEnter) + pExit * 0.42, 0, pTilt * 0.88, 0.34, 0.14, 0.56);
          pourBowl.visible = t < beatSec(25.88);
          pourBowl.position.set(px, py, -0.02);
          pourBowl.rotation.set(0, 0, pTilt * 0.88);

          const flow = ease(beatSec(24.38), beatSec(24.60), t) * (1 - ease(beatSec(25.18), beatSec(25.42), t));
          ganacheStream.update(
            [px - 0.10, py + 0.16, -0.02],
            [px - 0.32, py + 0.14, -0.02],
            [0.02, 0.25, 0.0],
            flow,
            t,
          );

          // Beats 25.6..27.0: Wire whisk enters offstage right & whips into silky cocoa mousse (STILL before!)
          const stir = computeStirState(t, [{ start: beatSec(25.75), end: beatSec(26.98), ramp: 0.10 }], 7.2, 0.08);
          const wEnter = ease(beatSec(25.45), beatSec(25.78), t);
          foldWhisk.visible = t >= beatSec(25.42);
          const wAngle = stir.spinPhase;
          const wr = 0.25 * wEnter;
          foldWhisk.position.set(
            lerp(2.15, Math.cos(wAngle) * wr, wEnter),
            lerp(1.12, 0.17, wEnter),
            lerp(0.04, Math.sin(wAngle) * wr, wEnter),
          );
          foldWhisk.rotation.set(0.16 * wEnter, -wAngle * 0.5, -0.18 * wEnter);

          const blendU = ease(beatSec(25.72), beatSec(26.92), t);
          mousseMat.uniforms.t.value = t;
          mousseMat.uniforms.spinPhase.value = stir.spinPhase;
          mousseMat.uniforms.mixProgress.value = lerp(0.02, 0.72, blendU);
          mousseMat.uniforms.swirl.value = stir.activeSwirl;
          mousseMat.uniforms.butterAmt.value = 0;
          mousseMat.uniforms.alpha.value = 0.98;
        } else {
          // Phase B (Beats 27..32 = 11.250..13.333s): Conical piping bag fills all 4 fluted paper cups cleanly!
          const pb = computePipingBagPose(t);
          pipingBag.position.set(pb.x, pb.y, pb.z);
          pipingBag.rotation.set(0.16, 0.12, -0.26);

          pipeRibbon.visible = pb.squeezing;
          if (pb.squeezing) {
            const h = Math.max(0.04, pb.y - pb.streamBottomY);
            pipeRibbon.position.set(pb.x, pb.streamBottomY + h * 0.5, pb.z);
            pipeRibbon.scale.set(1, h, 1);
          } else {
            pipeRibbon.position.set(0, -10, 0);
            pipeRibbon.scale.set(1, 1, 1);
          }

          for (let i = 0; i < 4; i++) {
            const f = pb.fillLevels[i];
            cupMousseFills[i].visible = f > 0.02;
            const sY = Math.max(0.08, f);
            cupMousseFills[i].scale.set(lerp(0.88, 1.0, f), sY, lerp(0.88, 1.0, f));
            cupMousseFills[i].position.y = 0.088 + 0.105 * sY;
          }
        }
      },
    };
  }

  // =========================================================================
  // STATION 5: CRUNCHY HAZELNUT CHOCOLATE SHELL (20.00-25.00s, Phase A + Phase B)
  // =========================================================================
  function buildCrunchGlazeStation(): StationController {
    const root = new THREE.Group();
    root.name = 'station_crunch_glaze';
    scene.add(root);

    // --- Phase A (20.00-22.30s): Melted dark chocolate + roasted hazelnuts drop & whisk ---
    const phaseA = new THREE.Group();
    phaseA.name = 'glaze_phase_a_nuts';
    root.add(phaseA);

    phaseA.add(
      createKitchenClothMat(
        'glaze_yellow_mat',
        CHEESECAKE_COLORS.clothYellow,
        CHEESECAKE_COLORS.paperWhite,
        1.64,
        1.42,
        true,
      ),
    );

    const glazeBowl = createGlassBowlAssembly('glaze_glass_bowl', 0.60, 0.34, 0.44);
    glazeBowl.position.set(0, -0.04, 0);
    phaseA.add(glazeBowl);

    const darkPoolMat = batterEmulsionPaint();
    const darkPool = new THREE.Mesh(new THREE.CylinderGeometry(0.45, 0.33, 0.17, 22), darkPoolMat);
    darkPool.name = 'glaze_chocolate_pool';
    darkPool.position.set(0, 0.11, 0);
    darkPool.layers.set(1);
    phaseA.add(darkPool);

    // Small white ceramic nut bowl tilting over rim (20.20..21.25s)
    const nutCup = new THREE.Mesh(
      createCeramicPourCupGeometry(0.16, 0.21, 0.24),
      gateauPaint(CHEESECAKE_COLORS.paperWhite, 0.16, 0.42),
    );
    nutCup.name = 'nut_ramekin';
    setOutlineGroup(nutCup);
    phaseA.add(nutCup);

    // 32 crunchy roasted hazelnut/peanut nuggets dropping into the melted dark chocolate & swirling!
    const nutSwirlGroup = new THREE.Group();
    nutSwirlGroup.name = 'nut_chunk_swirl_group';
    phaseA.add(nutSwirlGroup);
    const nutMatA = gateauPaint(CHEESECAKE_COLORS.nutGold, 0.35, 0.45);
    const nutMatB = gateauPaint(CHEESECAKE_COLORS.nutToast, 0.45, 0.35);
    const nRand = rng(517);
    const nutSpecs = Array.from({ length: 32 }, (_, i) => {
      const a = nRand() * TAU;
      const r = Math.sqrt(nRand()) * 0.37;
      const m = new THREE.Mesh(nutGeo, i % 2 === 0 ? nutMatA : nutMatB);
      m.name = `nut_chunk_glaze_${i}`;
      m.scale.setScalar(0.82 + nRand() * 0.42);
      m.rotation.set(nRand() * 3, nRand() * 3, nRand() * 3);
      m.layers.set(1);
      nutSwirlGroup.add(m);
      return {
        mesh: m,
        tx: Math.cos(a) * r,
        tz: Math.sin(a) * r,
        tDrop: beatSec(32.36) + (i / 32) * beatSec(0.95),
      };
    });

    // Mini wire whisk folding hazelnuts into chunky chocolate glaze (21.20..22.28s)
    const glazeWhisk = new THREE.Group();
    glazeWhisk.name = 'glaze_mini_whisk';
    const wGeos = createMiniWhiskGeos();
    const steelMat = gateauPaint(GATEAU_COLORS.steel, 0.14, 0.90);
    glazeWhisk.add(new THREE.Mesh(wGeos.handleGeo, steelMat));
    wGeos.wireGeos.forEach((wg, i) => {
      const wm = new THREE.Mesh(wg, steelMat);
      wm.name = `glaze_whisk_wire_${i}`;
      glazeWhisk.add(wm);
    });
    setOutlineGroup(glazeWhisk);
    phaseA.add(glazeWhisk);

    // --- Phase B (22.30-25.00s): Spouted bowl pours crunchy hazelnut shell onto all 4 cups! ---
    const phaseB = new THREE.Group();
    phaseB.name = 'glaze_phase_b_pour';
    root.add(phaseB);

    const tray = createWhiteTrayAssembly('glaze_tray_base');
    tray.position.set(0, -0.04, 0);
    phaseB.add(tray);

    const paperMat = gateauPaint(CHEESECAKE_COLORS.paperWhite, 0.24, 0.12);
    const mousseMat = gateauPaint(CHEESECAKE_COLORS.mousse, 0.35, 0.22);
    const shellMat = gateauPaint(CHEESECAKE_COLORS.shellDark, 0.24, 0.86, CHEESECAKE_COLORS.shellGloss);
    const cupGlazeCaps: THREE.Group[] = [];

    for (let i = 0; i < 4; i++) {
      const [sx, sz] = TRAY_CUP_SLOTS[i];
      const cup = new THREE.Mesh(paperCupGeo, paperMat);
      cup.name = `glaze_paper_cup_${i}`;
      cup.position.set(sx, 0.002, sz);
      setOutlineGroup(cup);
      phaseB.add(cup);

      // Chilled smooth cocoa mousse already set inside each cup
      const mousse = new THREE.Mesh(new THREE.CylinderGeometry(0.258, 0.225, 0.23, 20), mousseMat);
      mousse.name = `chilled_mousse_${i}`;
      mousse.position.set(sx, 0.145, sz);
      mousse.layers.set(1);
      phaseB.add(mousse);

      // Expanding glossy hazelnut chocolate cap seated cleanly ON TOP of chilled mousse (top 0.260)
      const capGroup = new THREE.Group();
      capGroup.name = `cup_glaze_cap_${i}`;
      capGroup.position.set(sx, 0.282, sz);
      const capDisk = new THREE.Mesh(new THREE.CylinderGeometry(0.264, 0.260, 0.042, 20), shellMat);
      capDisk.name = `cup_glaze_cap_disk_${i}`;
      capDisk.layers.set(1);
      capGroup.add(capDisk);

      const cRand = rng(800 + i * 31);
      for (let k = 0; k < 14; k++) {
        const a = cRand() * TAU;
        const r = Math.sqrt(cRand()) * 0.21;
        const nut = new THREE.Mesh(nutGeo, k % 2 === 0 ? nutMatA : nutMatB);
        nut.name = `nut_chunk_cap_${i}_${k}`;
        nut.position.set(Math.cos(a) * r, 0.022, Math.sin(a) * r);
        nut.scale.setScalar(0.68);
        nut.layers.set(1);
        capGroup.add(nut);
      }
      phaseB.add(capGroup);
      cupGlazeCaps.push(capGroup);
    }

    // Spouted glaze pouring bowl gliding over all 4 chilled cups
    const pourSpoutBowl = createGlassBowlAssembly('glaze_spout_pour_bowl', 0.30, 0.18, 0.22);
    const spoutInner = new THREE.Mesh(
      new THREE.CylinderGeometry(0.24, 0.17, 0.12, 16),
      shellMat,
    );
    spoutInner.position.y = 0.08;
    spoutInner.layers.set(1);
    pourSpoutBowl.add(spoutInner);
    phaseB.add(pourSpoutBowl);

    const glazeStream = createHighCrestStream('hazelnut_shell_pour', CHEESECAKE_COLORS.shellGloss, 14, 0.044);
    phaseB.add(glazeStream.group);

    return {
      root,
      envelopePoints: [
        new THREE.Vector3(-1.02, -0.08, -0.82),
        new THREE.Vector3(1.02, 1.06, 0.84),
      ],
      pose(t: number) {
        const cutT = beatSec(35); // 14.583s (Beat 35)
        const isPhaseB = t >= cutT;
        phaseA.visible = !isPhaseB;
        phaseB.visible = isPhaseB;

        if (!isPhaseB) {
          // Beats 32.0..33.65 (13.333..14.021s): Nut bowl tilts cleanly high above STILL melted dark chocolate!
          const nEnter = ease(beatSec(32.04), beatSec(32.36), t);
          const nTilt = ease(beatSec(32.30), beatSec(32.60), t) * (1 - ease(beatSec(33.24), beatSec(33.56), t));
          const nExit = ease(beatSec(33.36), beatSec(33.82), t);
          const nx = lerp(2.15, 0.60, nEnter) + nExit * 1.55;
          const ny = clampVesselAboveFloor(lerp(1.00, 0.78, nEnter) + nExit * 0.42, 0, nTilt * 1.00, 0.21, 0.13, 0.50);
          nutCup.visible = true;
          nutCup.position.set(nx, ny, -0.02);
          nutCup.rotation.set(0, 0, nTilt * 1.00);

          // Whisk folds hazelnuts into chocolate ONLY on beats 33.75..35.0; STILL before!
          const stir = computeStirState(t, [{ start: beatSec(33.75), end: beatSec(34.98), ramp: 0.10 }], 6.6, 0.08);

          // Falling & floating hazelnut nuggets (stay 100% STILL until whisk enters!)
          nutSwirlGroup.rotation.y = stir.spinPhase * 0.72;
          for (const ns of nutSpecs) {
            const dt = t - ns.tDrop;
            if (dt < 0) {
              ns.mesh.visible = false;
              ns.mesh.position.set(0, -10, 0);
            } else {
              ns.mesh.visible = true;
              const y = gravityDrop(dt, ny + 0.08, 0.205, { g: 16, restitution: 0.12 });
              const dropFrac = clamp(dt / 0.22);
              ns.mesh.position.set(
                lerp(nx - 0.18, ns.tx, dropFrac),
                y,
                lerp(-0.02, ns.tz, dropFrac),
              );
            }
          }

          const wEnter = ease(beatSec(33.48), beatSec(33.78), t);
          glazeWhisk.visible = true;
          const wAngle = stir.spinPhase;
          const wr = 0.22 * wEnter;
          glazeWhisk.position.set(
            lerp(2.35, Math.cos(wAngle) * wr, wEnter),
            lerp(1.18, 0.16, wEnter),
            lerp(0.04, Math.sin(wAngle) * wr, wEnter),
          );
          glazeWhisk.rotation.set(0.16 * wEnter, -wAngle * 0.5, -0.18 * wEnter);

          darkPoolMat.uniforms.t.value = t;
          darkPoolMat.uniforms.spinPhase.value = stir.spinPhase;
          darkPoolMat.uniforms.mixProgress.value = 1.0;
          darkPoolMat.uniforms.swirl.value = stir.activeSwirl;
          darkPoolMat.uniforms.butterAmt.value = 0;
          darkPoolMat.uniforms.alpha.value = 0.98;
        } else {
          // Phase B (Beats 35..39 = 14.583..16.250s): Pour crunchy hazelnut magic shell over all 4 chilled cups!
          const pStart = beatSec(35.25);
          const perCup = beatSec(0.88); // 4 cups across beats 35.25..38.77
          const elapsed = Math.max(0, t - pStart);
          const idx = Math.min(3, Math.floor(elapsed / perCup));
          const u = clamp((elapsed - idx * perCup) / perCup);
          const [cx, cz] = TRAY_CUP_SLOTS[idx];
          const [nx, nz] = TRAY_CUP_SLOTS[Math.min(3, idx + 1)];

          const moveU = smoothstep(0.72, 1.0, u);
          const targetX = idx < 3 ? lerp(cx, nx, moveU) : lerp(cx, 2.05, moveU);
          const targetZ = idx < 3 ? lerp(cz, nz, moveU) : cz;
          const enterU = ease(cutT, pStart, t);
          const bx = lerp(2.35, targetX + 0.38, enterU);
          const bz = lerp(0.0, targetZ, enterU);
          const tiltZ = u < 0.72 ? 0.82 * ease(0.04, 0.18, u) * (1 - ease(0.58, 0.72, u)) : 0.08;
          const by = clampVesselAboveFloor(0.80 + Math.sin(moveU * Math.PI) * 0.08, 0, tiltZ, 0.30, 0.12, 0.54);

          pourSpoutBowl.visible = true;
          pourSpoutBowl.position.set(bx, by, bz);
          pourSpoutBowl.rotation.set(0, 0, tiltZ);

          const flow = t >= pStart && u >= 0.04 && u <= 0.72 ? 1.0 : 0.0;
          glazeStream.update(
            [bx - 0.10, by + 0.12, bz],
            [bx - 0.28, by + 0.10, bz],
            [cx, 0.295, cz],
            flow,
            t,
          );

          for (let i = 0; i < 4; i++) {
            const c0 = pStart + i * perCup;
            const spread = ease(c0 + perCup * 0.14, c0 + perCup * 0.78, t);
            cupGlazeCaps[i].visible = spread > 0.03;
            const sXZ = lerp(0.18, 1.0, spread);
            cupGlazeCaps[i].scale.set(sXZ, lerp(0.45, 1.0, spread), sXZ);
          }
        }
      },
    };
  }

  // =========================================================================
  // STATION 6: CRACK & FORK BITE (25.00-29.50s, intact shell -> tap -> crack -> lift!)
  // =========================================================================
  function buildForkCrackStation(): StationController {
    const root = new THREE.Group();
    root.name = 'station_fork_crack';
    scene.add(root);

    // Fault occluder (hidden unless injectFault is ON; proves Motion QA detects wall watermark occlusion)
    const faultOccluder = new THREE.Mesh(
      new THREE.BoxGeometry(2.16, 1.32, 0.08),
      paint(palette.rust),
    );
    faultOccluder.name = 'fault_nameplate_blocker';
    faultOccluder.position.set(0, 1.08, kitchenSet.wallSurfaceZ + 0.14);
    faultOccluder.visible = false;
    root.add(faultOccluder);
    setOutlineGroup(faultOccluder);

    // Background tray of 4 whole unmolded crunchy chocolate cheesecake cups cleanly separated behind plate
    const bgTray = createWhiteTrayAssembly('crack_bg_cup_tray');
    bgTray.position.set(0.46, -0.055, -0.94);
    bgTray.rotation.y = -0.14;
    bgTray.scale.setScalar(0.72);
    for (let i = 0; i < 4; i++) {
      const [sx, sz] = TRAY_CUP_SLOTS[i];
      const cup = createCheesecakeCupAssembly(`crack_tray_cup_${i}`, {
        notched: false,
        nutSeed: 101 + i * 23,
        scale: 0.94,
      });
      cup.position.set(sx, 0.042, sz);
      bgTray.add(cup);
    }
    root.add(bgTray);

    const mat = createKitchenClothMat('crack_linen_mat', CHEESECAKE_COLORS.clothBeige, CHEESECAKE_COLORS.clothStripe, 1.56, 1.32, false);
    mat.position.set(-0.08, 0, 0.14);
    root.add(mat);

    // Ribbed white ceramic plate (Motion QA `rest` target + `dessert_fork_tines` pair clearance!)
    const plate = new THREE.Mesh(
      ribbedPlateGeo,
      gateauPaint(CHEESECAKE_COLORS.paperWhite, 0.14, 0.45),
    );
    plate.name = 'ribbed_plate';
    plate.position.set(-0.08, -0.04, 0.14);
    setOutlineGroup(plate);
    root.add(plate);

    // Resting cheesecake cup parent (bottom flush at world y = 0.00 === plate.y (-0.04) + topY (0.04)!)
    const restCupRoot = new THREE.Group();
    restCupRoot.name = 'cheesecake_rest_cup';
    restCupRoot.position.set(-0.08, 0.0, 0.14);
    root.add(restCupRoot);

    // 100% INTACT uncracked cheesecake cup (visible while fork approaches & taps, t < 26.80s!)
    const intactCup = createCheesecakeCupAssembly('cheesecake_cup_whole', {
      notched: false,
      nutSeed: 55,
      scale: 1.12,
    });
    restCupRoot.add(intactCup);

    // NOTCHED cheesecake cup (revealed at exact plunge contact t >= 26.80s!)
    const notchedCup = createCheesecakeCupAssembly('cheesecake_cup_notched', {
      notched: true,
      nutSeed: 55,
      scale: 1.12,
    });
    notchedCup.visible = false;
    restCupRoot.add(notchedCup);

    // Crisp dark crack fracture line across top cap at impact
    const crackLine = new THREE.Mesh(
      new THREE.BoxGeometry(0.024, 0.016, 0.34),
      paint(GATEAU_COLORS.ink),
    );
    crackLine.name = 'shell_crack_seam';
    crackLine.position.set(0, 0.382, 0.14);
    crackLine.layers.set(1);
    crackLine.visible = false;
    restCupRoot.add(crackLine);

    // Stainless steel 3-tine dessert fork + 3-layer bite (bite appears only once cracked!)
    const forkGroup = createDessertForkAssembly('crack_dessert_fork', 'dessert_fork_tines');
    const forkBite = createCheesecakeBiteAssembly('cheesecake_bite_lift', 1.12);
    forkBite.position.set(0, 0.02, 0.02);
    forkBite.visible = false;
    forkGroup.add(forkBite);
    root.add(forkGroup);

    return {
      root,
      envelopePoints: [
        new THREE.Vector3(-0.92, -0.08, -1.10),
        new THREE.Vector3(0.98, 1.06, 0.88),
      ],
      pose(t: number) {
        const fp = computeForkCrackBitePose(t, DURATION);
        intactCup.visible = !fp.cracked;
        notchedCup.visible = fp.cracked;
        crackLine.visible = fp.cracked && fp.biteLift < 0.25;
        forkBite.visible = fp.cracked;

        const faultWindow = injectFault && t >= beatSec(40.7) && t <= beatSec(42.0);
        faultOccluder.visible = faultWindow;

        // Place fork cleanly relative to plate center (-0.08, -0.04, 0.14)
        const forkWorldY = faultWindow ? -0.02 : fp.forkY - 0.04;
        forkGroup.position.set(-0.08 + fp.forkX, forkWorldY, 0.14 + fp.forkZ);
        forkGroup.rotation.set(fp.forkPitch, fp.forkYaw, fp.forkRoll);
      },
    };
  }

  const stations: Record<StationId, StationController> = {
    hero_bite: buildHeroBiteStation(),
    crust_press: buildCrustPressStation(),
    cream_cheese: buildCreamCheeseStation(),
    ganache_bath: buildGanacheBathStation(),
    pipe_mousse: buildPipeMousseStation(),
    crunch_glaze: buildCrunchGlazeStation(),
    fork_crack: buildForkCrackStation(),
  };

  function updateCamera(state: ReelState) {
    const active = stations[state.station];
    const camPose = computeCinematicCamera(state.station, state.t, state.localProgress, DURATION);
    const baseTarget = new THREE.Vector3(camPose.target[0], camPose.target[1], camPose.target[2]);

    fitCameraEnvelope(THREE, camera, {
      target: baseTarget,
      azDeg: camPose.azDeg,
      elDeg: camPose.elDeg,
      dist: camPose.dist,
      fov: camPose.fov,
      points: active.envelopePoints,
      desiredY: -0.13,
      maxWidthNDC: 1.74,
      maxHeightNDC: 1.44,
    });
  }

  function pose(frameIndex: number): ReelState {
    const s = stateAt(frameIndex);
    const active = stations[s.station];
    for (const key of Object.keys(stations) as StationId[]) {
      stations[key].root.visible = key === s.station;
    }
    for (const entry of plateHolders) {
      entry.holder.visible = showBranding;
    }
    active.pose(s.t);
    updateCamera(s);
    scene.updateMatrixWorld(true);
    for (const fn of inkUpdaters) fn(camera);
    return s;
  }

  function render(frameIndex: number): ReelState {
    const s = pose(frameIndex);
    raster.draw();
    outCtx!.drawImage(raster.canvas, 0, 0);
    if (showHud) {
      drawCompactHud(outCtx!, {
        stepLabel: s.stepLabel,
        title: s.title,
        sub: s.sub,
        stageIndex: s.stageIndex,
        totalStages: TOTAL_STAGES,
        palette,
        width: WIDTH,
      });
    }
    return s;
  }

  function setOptions(opts: Partial<ReelEngineOptions>) {
    if (opts.showHud !== undefined) showHud = opts.showHud;
    if (opts.showBranding !== undefined) showBranding = opts.showBranding;
    if (opts.injectFault !== undefined) injectFault = opts.injectFault;
    if (opts.palette) setPalette(opts.palette);
  }

  function setPalette(nextPalette: PixelPalette) {
    palette = { ...DEFAULT_PALETTE, ...nextPalette };
    (raster as { dispose?: () => void }).dispose?.();
    raster = createPixelRenderer(scene, camera, {
      width: WIDTH,
      height: HEIGHT,
      palette,
      backgroundShader: SUNLIT_PATISSERIE_BG_FRAGMENT,
    });
  }

  function exportFrameDataUrl(frameIndex: number): string {
    render(frameIndex);
    return outCanvas.toDataURL('image/png');
  }

  function exportContactSheetDataUrl(
    frames: number[] = [0, 125, 225, 340, 445, 725, 920, 1025],
  ): string {
    const cols = 4;
    const rows = Math.ceil(frames.length / cols);
    const pad = 8;
    const sheet = document.createElement('canvas');
    sheet.width = cols * WIDTH + (cols + 1) * pad;
    sheet.height = rows * HEIGHT + (rows + 1) * pad;
    const ctx = sheet.getContext('2d');
    if (!ctx) return '';
    ctx.imageSmoothingEnabled = false;
    ctx.fillStyle = '#0c0d14';
    ctx.fillRect(0, 0, sheet.width, sheet.height);

    frames.forEach((f, idx) => {
      render(f);
      const colIdx = idx % cols;
      const rowIdx = Math.floor(idx / cols);
      const x = pad + colIdx * (WIDTH + pad);
      const y = pad + rowIdx * (HEIGHT + pad);
      ctx.drawImage(outCanvas, x, y);
    });
    return sheet.toDataURL('image/png');
  }

  function shotAt(frameIndex: number): string {
    return stateAt(frameIndex).station;
  }

  function dispose() {
    (raster as { dispose?: () => void }).dispose?.();
    scene.traverse(obj => {
      const mesh = obj as THREE.Mesh;
      if (mesh.geometry) mesh.geometry.dispose();
      const mat = mesh.material;
      if (Array.isArray(mat)) {
        mat.forEach(m => m.dispose());
      } else if (mat) {
        mat.dispose();
      }
    });
  }

  // Expose canonical `globalThis.reel.qa` contract per SKILL.md & motion-qa.md!
  const globalReel = {
    fps: FPS,
    frames: FRAMES,
    duration: DURATION,
    render,
    qa: {
      scene,
      camera,
      fps: FPS,
      frames: FRAMES,
      pose,
      shotAt,
      outlineGroupOf,
    },
  };
  (globalThis as unknown as { reel?: typeof globalReel }).reel = globalReel;

  return {
    width: WIDTH,
    height: HEIGHT,
    canvas: outCanvas,
    glCanvas: raster.canvas,
    scene,
    camera,
    isSoftwareGl,
    pose,
    render,
    setPalette,
    setOptions,
    exportFrameDataUrl,
    exportContactSheetDataUrl,
    shotAt,
    outlineGroupOf,
    dispose,
  };
}

export { HERO_FORK_ANCHOR };
