import * as THREE from 'three';
import {
  glassPaint,
  paint,
  setOutlineGroup,
} from '../../templates/pixel-renderer.mjs';
import { createFacetedIceGeo } from './gateauGeometry';
import { TAU, clamp, lerp, rng } from './gateauPhysics';

export const GATEAU_COLORS = {
  ink: '#1a1c2e',
  dark: '#1d1c2e',
  panel: '#2d3147',
  slate: '#4a526e',
  steel: '#94a2ab',
  steelDark: '#5b6575',

  ivory: '#fbf2dc',
  paper: '#f5e8cc',
  cream: '#faf4e6',
  woodLight: '#cfa97b',
  woodMid: '#b48758',
  woodDark: '#875c3c',
  woodDeep: '#5b3c28',
  weave: '#d6a46d',

  tileA: '#68857d',
  tileB: '#7a988f',
  tileC: '#526f6c',
  teal: '#4b8679',

  ganache: '#3a1f1b',
  cocoa: '#522e24',
  choco: '#744231',
  chocoHi: '#965c42',
  butter: '#f6df86',
  gold: '#f7c132',
  lemon: '#fce078',
  peach: '#fda66a',
  red: '#d9453c',
  berry: '#c83e4d',
  leaf: '#5a9464',
  olive: '#475142',
  oliveHi: '#6b7762',
  ice: '#cbe7f0',
  latteDark: '#4f2c1d',
  latteMid: '#8a5233',
  latteFoam: '#efe2c6',
};

function rgbVec(hex: string): THREE.Vector3 {
  const clean = hex.replace('#', '');
  const n = Number.parseInt(clean, 16);
  return new THREE.Vector3(((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255);
}

/**
 * 3-band toon diffuse + 2-band crisp toon specular + procedural cocoa/crumb micro-grain
 * + dynamic state uniforms (melted, dusted, baked, gloss, warm shadow dim [0.68, 0.48, 0.34]).
 * Modeled directly after crabPaint() in reference models.mjs.
 */
export function gateauPaint(
  hex: string,
  texture = 0.52,
  gloss = 0.15,
  bakedHex = GATEAU_COLORS.cocoa,
): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    uniforms: {
      tint: { value: rgbVec(hex) },
      bakedTint: { value: rgbVec(bakedHex) },
      textureAmt: { value: texture },
      dusted: { value: 0 },
      baked: { value: 0 },
      melted: { value: 0 },
      gloss: { value: gloss },
      dim: { value: 0 },
    },
    vertexShader: `
      varying vec3 p;
      varying vec3 n;
      void main() {
        p = position;
        n = normalize((vec4(normalMatrix * normal, 0.0) * viewMatrix).xyz);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      varying vec3 p;
      varying vec3 n;
      uniform vec3 tint;
      uniform vec3 bakedTint;
      uniform float textureAmt;
      uniform float dusted;
      uniform float baked;
      uniform float melted;
      uniform float gloss;
      uniform float dim;

      float hash(vec3 q) {
        return fract(sin(dot(q, vec3(13.37, 47.19, 79.43))) * 49123.7);
      }

      void main() {
        vec3 normal = normalize(n);
        vec3 keyDir = normalize(vec3(-0.45, 0.88, 0.48));
        float light = max(0.0, dot(normal, keyDir));
        float band = floor(light * 3.8) / 3.0;

        float grit = hash(floor(p * 46.0));
        float crumb = hash(floor((p + 0.014 * sin(16.0 * p.yzx)) * 30.0));
        float speck = (crumb - 0.5) * 0.13 + (grit > 0.80 ? 0.06 : -0.02);

        vec3 base = mix(tint, bakedTint, baked);
        // Glossy rich melted ganache shift
        vec3 ganacheTone = mix(vec3(0.24, 0.13, 0.10), vec3(0.46, 0.25, 0.18), grit);
        base = mix(base, ganacheTone, melted * 0.72);

        // Powdered sugar snow dusting on top-facing surfaces
        float topMask = smoothstep(0.35, 0.82, normal.y);
        float snowNoise = smoothstep(0.28, 0.76, crumb + topMask * 0.35);
        base = mix(base, vec3(0.98, 0.96, 0.90), dusted * topMask * (0.68 + 0.28 * snowNoise));

        float effGloss = clamp(gloss + melted * 0.65 - dusted * 0.65, 0.0, 1.0);
        vec3 h = normalize(keyDir + vec3(0.0, 0.45, 0.85));
        float spec = pow(max(0.0, dot(normal, h)), 16.0);
        float specBand = step(0.68, spec) * 0.28 + step(0.88, spec) * 0.24;

        vec3 shade = base * (0.70 + band * 0.30 + speck * textureAmt * (0.55 + baked * 0.55))
          + vec3(1.0, 0.95, 0.84) * specBand * effGloss
          + vec3(0.028, 0.018, 0.032) * (1.0 - light);

        // Warm shadow dim tint from shot-spec guardrails [0.68, 0.48, 0.34]
        shade *= mix(vec3(1.0), vec3(0.68, 0.48, 0.34), dim);
        gl_FragColor = vec4(clamp(shade, 0.0, 1.0), 1.0);
      }
    `,
  });
}

export function setGateauState(
  mat: THREE.ShaderMaterial,
  state: { dusted?: number; baked?: number; melted?: number; gloss?: number; dim?: number },
): void {
  if (!mat.uniforms) return;
  if (state.dusted !== undefined && mat.uniforms.dusted) mat.uniforms.dusted.value = state.dusted;
  if (state.baked !== undefined && mat.uniforms.baked) mat.uniforms.baked.value = state.baked;
  if (state.melted !== undefined && mat.uniforms.melted) mat.uniforms.melted.value = state.melted;
  if (state.gloss !== undefined && mat.uniforms.gloss) mat.uniforms.gloss.value = state.gloss;
  if (state.dim !== undefined && mat.uniforms.dim) mat.uniforms.dim.value = state.dim;
}

/**
 * Interior AO shader for the dark non-stick rice cooker inner pot (modeled after wokPaint).
 * Gives crisp curved-wall depth separation and a bright metallic rim highlight.
 */
export function potInteriorPaint(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    vertexShader: `
      varying vec3 p;
      varying vec3 n;
      void main() {
        p = position;
        n = normalize((vec4(normalMatrix * normal, 0.0) * viewMatrix).xyz);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      varying vec3 p;
      varying vec3 n;
      void main() {
        float r = length(p.xz);
        vec3 normal = normalize(n);
        float light = max(0.0, dot(normal, normalize(vec3(-0.45, 0.88, 0.48))));
        float band = floor(light * 3.5) / 3.0;
        float ao = smoothstep(0.10, 0.68, r);
        vec3 darkCenter = vec3(0.09, 0.11, 0.17);
        vec3 wallTone = vec3(0.18, 0.21, 0.30);
        vec3 col = mix(darkCenter, wallTone, ao * 0.78 + band * 0.32);
        float rimGlow = smoothstep(0.58, 0.71, r) * 0.15 * light;
        gl_FragColor = vec4(clamp(col + vec3(rimGlow), 0.0, 1.0), 1.0);
      }
    `,
  });
}

/**
 * Vertex-displaced swirling liquid & glossy chocolate batter emulsion shader
 * (modeled after emulsionPaint in reference models.mjs).
 * mixProgress: 0 = creamy milk + butter swirl, 0.5 = marbled cocoa fold, 1.0 = satin-gloss ganache batter.
 */
export function batterEmulsionPaint(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    uniforms: {
      t: { value: 0 },
      spinPhase: { value: 0 },
      mixProgress: { value: 0 },
      swirl: { value: 0 },
      alpha: { value: 1.0 },
      butterAmt: { value: 0.0 },
    },
    vertexShader: `
      varying vec3 p;
      varying vec3 n;
      uniform float spinPhase;
      uniform float swirl;
      void main() {
        p = position;
        float r = length(position.xz);
        float a = atan(position.z, position.x);
        float wave = swirl * (0.015 * sin(r * 20.0 - spinPhase * 1.4 + a * 2.0) + 0.009 * cos(position.x * 22.0 + position.z * 18.0 + spinPhase * 1.6));
        vec3 displaced = position + vec3(0.0, wave * smoothstep(0.04, 0.22, r), 0.0);
        n = normalize((vec4(normalMatrix * normal, 0.0) * viewMatrix).xyz);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(displaced, 1.0);
      }
    `,
    fragmentShader: `
      varying vec3 p;
      varying vec3 n;
      uniform float t;
      uniform float spinPhase;
      uniform float mixProgress;
      uniform float swirl;
      uniform float alpha;
      uniform float butterAmt;

      float hash(vec2 q) {
        return fract(sin(dot(q, vec2(17.13, 61.87))) * 41523.3);
      }

      void main() {
        vec2 q = p.xz;
        float r = length(q);
        float a = atan(q.y, q.x);
        // Only spiral & rotate when stirring has actually occurred (spinPhase stays strictly constant when still!)
        float rawSpiral = sin(a * 3.0 + r * 14.0 - spinPhase) * 0.5 + 0.5;
        float stirMask = clamp(swirl, 0.0, 1.0);
        float spiral = mix(0.5, rawSpiral, stirMask);
        float grain = hash(floor(q * 36.0 + vec2(spinPhase * 0.12, -spinPhase * 0.09)));

        vec3 creamMilk = vec3(0.97, 0.94, 0.86);
        vec3 butterGold = vec3(0.97, 0.86, 0.46);
        vec3 butterAmber = vec3(0.89, 0.70, 0.24);
        vec3 milkChoco = vec3(0.56, 0.33, 0.22);
        vec3 darkGanache = vec3(0.30, 0.16, 0.12);

        // Pure glossy melted golden butter pool
        vec3 meltedButterCol = mix(butterAmber, butterGold, 0.52 + (spiral - 0.5) * 0.64);
        // Calm cream or butter-marbled cream (flat & still when swirl == 0)
        vec3 earlyCol = mix(creamMilk, butterGold, (spiral - 0.5) * 0.45 * stirMask + 0.04);
        // Mid stage: cocoa ribbons swirling into cream when stirred, or smooth blended cocoa when settled
        vec3 midCol = mix(milkChoco, earlyCol, smoothstep(0.32, 0.72, spiral) * 0.55 * stirMask + 0.18 * (1.0 - stirMask));
        // Final stage: glossy satin dark chocolate ganache
        vec3 finalCol = mix(darkGanache, milkChoco, 0.26 + (spiral - 0.5) * 0.42 * stirMask);

        vec3 base = mix(earlyCol, midCol, smoothstep(0.0, 0.52, mixProgress));
        base = mix(base, finalCol, smoothstep(0.42, 1.0, mixProgress));
        base = mix(base, meltedButterCol, clamp(butterAmt, 0.0, 1.0));

        float light = max(0.0, dot(normalize(n), normalize(vec3(-0.42, 0.90, 0.45))));
        float band = floor(light * 3.5) / 3.0;
        // Soft meniscus sheen when still, dynamic spiral glint only while actively stirring
        float stillSheen = step(0.18, 1.0 - r * 1.45) * 0.10 * (1.0 - stirMask);
        float stirGlint = step(0.76, rawSpiral * (1.0 - r * 0.32)) * (0.20 + 0.24 * max(mixProgress, butterAmt)) * stirMask;
        float microBubble = step(0.88, grain) * 0.09 * stirMask;

        vec3 col = base * (0.82 + 0.18 * band) + vec3(1.0, 0.96, 0.84) * (stillSheen + stirGlint + microBubble);
        gl_FragColor = vec4(clamp(col, 0.0, 1.0), alpha);
      }
    `,
  });
}

/**
 * Translucent glowing backlit iced café latte shader so chunky faceted ice blocks remain visible inside.
 * Modeled directly after matchaLiquidPaint() in reference models.mjs.
 */
export function latteLiquidPaint(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    uniforms: { t: { value: 0 } },
    vertexShader: `
      varying vec3 p;
      varying vec3 n;
      void main() {
        p = position;
        n = normalize((vec4(normalMatrix * normal, 0.0) * viewMatrix).xyz);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      varying vec3 p;
      varying vec3 n;
      uniform float t;

      float hash(vec2 q) {
        return fract(sin(dot(q, vec2(41.1, 89.3))) * 19381.7);
      }

      void main() {
        float radial = length(p.xz) / 0.24;
        float core = 1.0 - smoothstep(0.0, 0.95, radial);
        float vertical = clamp(p.y, 0.0, 1.0);
        float swirl = sin(p.y * 12.0 + atan(p.z, p.x) * 2.0 - t * 1.4) * 0.5 + 0.5;
        float crema = step(0.89, hash(floor(vec2(p.x * 28.0, p.y * 28.0 - t * 3.5))));

        vec3 espressoDark = vec3(0.32, 0.18, 0.11);
        vec3 caramelLatte = vec3(0.64, 0.40, 0.24);
        vec3 milkCloud = vec3(0.92, 0.85, 0.72);

        vec3 base = mix(espressoDark, caramelLatte, clamp(vertical * 0.5 + core * 0.45 + swirl * 0.2, 0.0, 1.0));
        vec3 col = mix(base, milkCloud, clamp(smoothstep(0.55, 0.95, vertical) * 0.58 + core * 0.25, 0.0, 1.0));
        col = mix(col, vec3(0.98, 0.94, 0.84), crema * 0.45);
        gl_FragColor = vec4(col, 0.78);
      }
    `,
  });
}

export interface KitchenSetController {
  root: THREE.Group;
  wall: THREE.Group;
  wallSurfaceZ: number;
  setPropsVisible: (vis: boolean) => void;
}

/**
 * Sunlit 3D patisserie kitchen countertop, 3D tiled ceramic backsplash, oak shelf, and ceramic canisters.
 * Modeled directly after makeSet(scene) in reference models.mjs, grounded cleanly below y = -0.082
 * so every station board/slab sits flush without Z-fighting.
 */
export function makeKitchenSet(scene: THREE.Scene): KitchenSetController {
  const root = new THREE.Group();
  root.name = 'kitchen_set_root';
  scene.add(root);

  // Thick warm wood countertop beneath all stations (top flush at y = -0.084)
  const counterGroup = new THREE.Group();
  counterGroup.name = 'kitchen_countertop';
  const counterUnder = new THREE.Mesh(
    new THREE.BoxGeometry(9.6, 0.34, 6.2),
    paint(GATEAU_COLORS.woodDeep),
  );
  counterUnder.position.set(0, -0.34, -0.35);
  counterGroup.add(counterUnder);

  const counterTop = new THREE.Mesh(
    new THREE.BoxGeometry(9.6, 0.16, 6.2),
    paint(GATEAU_COLORS.woodLight),
  );
  counterTop.position.set(0, -0.164, -0.35);
  counterGroup.add(counterTop);
  setOutlineGroup(counterGroup);
  root.add(counterGroup);

  // Procedural surface wood grain strips (Layer 1 so they add tactile richness without outline clutter)
  const grainRand = rng(409);
  const grainMidMat = paint(GATEAU_COLORS.woodMid);
  const grainWeaveMat = paint(GATEAU_COLORS.weave);
  for (let i = 0; i < 18; i++) {
    const gx = (grainRand() - 0.5) * 7.8;
    const gz = (grainRand() - 0.5) * 4.2 - 0.2;
    const strip = new THREE.Mesh(
      new THREE.BoxGeometry(0.65 + grainRand() * 1.25, 0.004, 0.02 + grainRand() * 0.022),
      i % 3 === 0 ? grainMidMat : grainWeaveMat,
    );
    strip.name = `kitchen_grain_${i}`;
    strip.position.set(gx, -0.081, gz);
    strip.layers.set(1);
    root.add(strip);
  }

  // 3D Tiled Ceramic Backsplash Wall (cozy patisserie backdrop at z = -1.85; front tile surface at z = -1.774)
  const wallZ = -1.85;
  const wall = new THREE.Group();
  wall.name = 'kitchen_backsplash_wall';
  wall.position.set(0, -0.08, wallZ);

  const wallBack = new THREE.Mesh(
    new THREE.BoxGeometry(10.4, 3.8, 0.18),
    paint(GATEAU_COLORS.tileC),
  );
  wallBack.position.set(0, 1.82, -0.08);
  wall.add(wallBack);

  const tileMats = [
    paint(GATEAU_COLORS.tileA),
    paint(GATEAU_COLORS.tileB),
    paint(GATEAU_COLORS.teal),
    paint(GATEAU_COLORS.tileC),
  ];
  const tileGeo = new THREE.BoxGeometry(0.64, 0.58, 0.068);
  for (let j = 0; j < 5; j++) {
    for (let i = 0; i < 14; i++) {
      const tile = new THREE.Mesh(tileGeo, tileMats[(i * 3 + j * 5) % 4]);
      tile.name = `kitchen_tile_${j}_${i}`;
      tile.position.set((i - 6.5) * 0.67, 0.30 + j * 0.61, 0.042);
      wall.add(tile);
    }
  }

  // Floating oak patisserie shelf ledge above the tiled backsplash
  const shelf = new THREE.Mesh(
    new THREE.BoxGeometry(10.4, 0.11, 0.28),
    paint(GATEAU_COLORS.woodMid),
  );
  shelf.name = 'kitchen_oak_shelf';
  shelf.position.set(0, 2.52, 0.12);
  wall.add(shelf);
  setOutlineGroup(wall);
  root.add(wall);

  // Three ceramic patisserie pantry canisters on back-right counter (cocoa, rice flour, vanilla sugar)
  const jars = new THREE.Group();
  jars.name = 'kitchen_pantry_jars';
  jars.position.set(1.72, -0.08, -1.36);
  const jarColors = [GATEAU_COLORS.teal, GATEAU_COLORS.woodMid, GATEAU_COLORS.chocoHi];
  for (let i = 0; i < 3; i++) {
    const jx = (i - 1) * 0.38;
    const h = 0.36 + i * 0.09;
    const jarPts = [
      new THREE.Vector2(0.002, 0),
      new THREE.Vector2(0.12, 0),
      new THREE.Vector2(0.145, 0.035),
      new THREE.Vector2(0.145, h),
      new THREE.Vector2(0.11, h + 0.06),
      new THREE.Vector2(0.002, h + 0.06),
    ];
    const jarMesh = new THREE.Mesh(new THREE.LatheGeometry(jarPts, 18), paint(jarColors[i]));
    jarMesh.name = `kitchen_jar_${i}`;
    jarMesh.position.set(jx, 0, 0);
    setOutlineGroup(jarMesh);
    jars.add(jarMesh);

    const label = new THREE.Mesh(
      new THREE.BoxGeometry(0.18, 0.11, 0.025),
      paint(GATEAU_COLORS.ivory),
    );
    label.name = `kitchen_jar_label_${i}`;
    label.position.set(jx, h * 0.5, 0.14);
    label.layers.set(1);
    jars.add(label);
  }
  root.add(jars);

  return {
    root,
    wall,
    wallSurfaceZ: wallZ + 0.042 + 0.034,
    setPropsVisible(vis: boolean) {
      jars.visible = vis;
    },
  };
}

export interface CafeLatteGlassController {
  root: THREE.Group;
  setFill: (level: number, t: number) => void;
}

/**
 * Sunlit backlit iced café latte rocks glass with chunky faceted ice cubes,
 * glowing espresso-milk swirl liquid, and creamy foam cap.
 * Modeled directly after makeMatchaGlass() in reference models.mjs.
 */
export function makeCafeLatteGlass(parent: THREE.Object3D): CafeLatteGlassController {
  const root = new THREE.Group();
  root.name = 'cafe_latte_glass_group';
  parent.add(root);

  const glassMat = glassPaint.clone();
  glassMat.uniforms.coverage.value = 0.24;
  const glassPts = [
    new THREE.Vector2(0.002, 0),
    new THREE.Vector2(0.24, 0),
    new THREE.Vector2(0.26, 0.03),
    new THREE.Vector2(0.27, 0.62),
    new THREE.Vector2(0.25, 0.625),
    new THREE.Vector2(0.24, 0.05),
    new THREE.Vector2(0.002, 0.05),
  ];
  const glassBody = new THREE.Mesh(new THREE.LatheGeometry(glassPts, 24), glassMat);
  glassBody.name = 'cafe_latte_glass_body';
  glassBody.layers.set(1);
  root.add(glassBody);

  // Crisp outlined glass rim + base rim + vertical silhouette walls
  const rim = new THREE.Mesh(new THREE.TorusGeometry(0.26, 0.012, 6, 28), paint(GATEAU_COLORS.ice));
  rim.rotation.x = -Math.PI / 2;
  rim.position.y = 0.62;
  setOutlineGroup(rim);
  root.add(rim);

  const baseRim = new THREE.Mesh(new THREE.TorusGeometry(0.25, 0.011, 6, 28), paint(GATEAU_COLORS.ice));
  baseRim.rotation.x = -Math.PI / 2;
  baseRim.position.y = 0.03;
  setOutlineGroup(baseRim);
  root.add(baseRim);

  for (const s of [-1, 1]) {
    const strip = new THREE.Mesh(
      new THREE.BoxGeometry(0.014, 0.58, 0.014),
      paint(GATEAU_COLORS.ice),
    );
    strip.position.set(s * 0.26, 0.325, 0);
    setOutlineGroup(strip);
    root.add(strip);
  }

  // 10 chunky faceted ice cubes grounded cleanly inside the rocks glass
  const iceGeo = createFacetedIceGeo();
  const iceMatA = gateauPaint(GATEAU_COLORS.ice, 0.16, 0.92);
  const iceMatB = gateauPaint(GATEAU_COLORS.ivory, 0.14, 0.95);
  const rand = rng(907);
  const iceCubes: Array<{ cube: THREE.Mesh; baseY: number; phase: number; isTop: boolean }> = [];
  for (let i = 0; i < 10; i++) {
    const layer = Math.floor(i / 4);
    const slot = i % 4;
    const a = (slot / 4) * TAU + layer * 0.72 + (rand() - 0.5) * 0.2;
    const rad = slot === 0 && layer === 2 ? 0.03 : 0.11 + rand() * 0.035;
    const baseY = 0.11 + layer * 0.13 + (rand() - 0.5) * 0.012;
    const cube = new THREE.Mesh(iceGeo, i % 3 === 0 ? iceMatB : iceMatA);
    cube.name = `steam_latte_ice_${i}`;
    cube.position.set(Math.cos(a) * rad, baseY, Math.sin(a) * rad);
    cube.scale.setScalar(0.56 + rand() * 0.14);
    cube.rotation.set(rand() * 1.1, rand() * 2.2, rand() * 1.1);
    cube.renderOrder = 1;
    setOutlineGroup(cube);
    root.add(cube);
    iceCubes.push({ cube, baseY, phase: rand() * TAU, isTop: i >= 6 });
  }

  // Translucent backlit iced latte liquid + foam cap (Layer 1)
  const liquidMat = latteLiquidPaint();
  const liquidGroup = new THREE.Group();
  liquidGroup.name = 'milk_stream_latte_group';
  liquidGroup.position.set(0, 0.055, 0);
  root.add(liquidGroup);

  const liquidMesh = new THREE.Mesh(
    new THREE.CylinderGeometry(0.242, 0.236, 1.0, 22),
    liquidMat,
  );
  liquidMesh.geometry.translate(0, 0.5, 0);
  liquidMesh.layers.set(1);
  liquidMesh.renderOrder = 2;
  liquidGroup.add(liquidMesh);

  const foamCap = new THREE.Mesh(
    new THREE.CylinderGeometry(0.244, 0.242, 0.042, 22),
    paint(GATEAU_COLORS.latteFoam),
  );
  foamCap.layers.set(1);
  foamCap.renderOrder = 2;
  liquidGroup.add(foamCap);

  const cremaTop = new THREE.Mesh(
    new THREE.CylinderGeometry(0.19, 0.19, 0.014, 20),
    paint(GATEAU_COLORS.ivory),
  );
  cremaTop.layers.set(1);
  cremaTop.renderOrder = 2;
  liquidGroup.add(cremaTop);

  return {
    root,
    setFill(level = 0, t = 0) {
      const f = clamp(level);
      const periodicPhase = ((t % 32) / 32) * TAU * 18;
      liquidMat.uniforms.t.value = (periodicPhase / TAU) * 2.0;
      liquidGroup.visible = f > 0.01;
      if (liquidGroup.visible) {
        const h = lerp(0.05, 0.45, f);
        liquidMesh.scale.y = h;
        foamCap.position.y = h - 0.012;
        cremaTop.position.y = foamCap.position.y + 0.026;
      }
      for (const ic of iceCubes) {
        const buoy = ic.isTop ? Math.max(0, f - 0.35) * 0.09 : Math.max(0, f - 0.15) * 0.04;
        ic.cube.position.y = Math.min(
          0.52,
          ic.baseY + buoy + (f > 0.2 ? 0.008 * Math.sin(periodicPhase + ic.phase) : 0),
        );
      }
    },
  };
}
