import * as T from 'three';
import { drawAvatar, drawHandle, HANDLE_WIDTH } from '../branding.mjs';
import { glassPaint, paint, setOutlineGroup } from '../pixel.mjs';
import { group, box, slab, mesh, ball, lathe, wire, ring, v, rng } from '../potato_bites/models.mjs';
import {
  createCarapaceGeo, createOpenBodyGeo, createGillClusterGeo,
  createClawArmGeo, createWalkingLegGeo, createSwimPaddleGeo,
  createCrabQuarterGeos, createCrabHalfGeos, createHeroFryClawGeo,
  createShearsBladeGeo, createCrackedClawHalfGeos, createMeatStrandGeo, createFacetedIceGeo,
} from './geometry.mjs';
import { TAU, clamp, lerp } from './timeline.mjs';

export { group, box, slab, mesh, ball, lathe, wire, ring, v, rng };

export const C = {
  ink: '#1a1c2e',
  dark: '#242734',
  slate: '#3a3f52',
  wokRim: '#5b6478',
  steel: '#94a2ab',
  steelDark: '#5b6575',
  wok: '#242834',
  grate: '#1f222d',
  flame: '#52b8f5',

  ivory: '#fbf2dc',
  paper: '#f5e8cc',
  cream: '#efe4c8',
  woodLight: '#cfa97b',
  woodMid: '#b48758',
  woodDark: '#875c3c',
  woodDeep: '#5b3c28',

  tileA: '#68857d',
  tileB: '#7a988f',
  tileC: '#526f6c',
  teal: '#4b8679',
  tealDeep: '#335d56',
  bamboo: '#ba8658',
  weave: '#d6a46d',

  crabSlate: '#4c656b',
  crabOlive: '#687966',
  crabBelly: '#d8ceb7',
  crabMeatRaw: '#ddd7c9',
  gillGrey: '#7a7b82',
  tieRed: '#c84b3c',

  // Saturated fiery crab-orange & golden salted-egg yolk appetite palette
  crabCoral: '#de4e1e',
  crabGold: '#f28b24',
  crabMeatWhite: '#f9f4e8',

  yolkDark: '#b84316',
  yolkMid: '#e68a1e',
  yolkGold: '#f5a623',
  yolkFoam: '#ffd866',

  cakeWhite: '#f3ecd8',
  scallionGreen: '#4f9448',
  scallionHi: '#7bb55d',

  citrus: '#f0ebc0',
  citrusGlow: '#fff9d8',
  citrusFoam: '#faf6e2',
  matchaDark: '#3d6b34',
  matchaMid: '#5e9642',
  matchaBright: '#82b852',
  matchaFoam: '#b8d88a',
  matchaMist: '#d8eab8',
  ice: '#cbe7f0',
  fishOrange: '#f07b22',
  hookBlue: '#4b7ec4',

  gold: '#f7c132',
  lemon: '#fce078',
  red: '#c84b3c',
  oil: '#c9801c',
};

function rgb(hex) {
  const n = Number.parseInt(hex.slice(1), 16);
  return v((n >> 16) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255);
}

const GEO = {
  carapace: createCarapaceGeo(),
  openBody: createOpenBodyGeo(),
  gill: createGillClusterGeo(),
  clawL: createClawArmGeo(-1),
  clawR: createClawArmGeo(1),
  legL0: createWalkingLegGeo(-1, 0.05),
  legL1: createWalkingLegGeo(-1, 0.28),
  legL2: createWalkingLegGeo(-1, 0.52),
  legR0: createWalkingLegGeo(1, 0.05),
  legR1: createWalkingLegGeo(1, 0.28),
  legR2: createWalkingLegGeo(1, 0.52),
  paddleL: createSwimPaddleGeo(-1),
  paddleR: createSwimPaddleGeo(1),
  qL_claw: createCrabQuarterGeos(-1, true),
  qR_claw: createCrabQuarterGeos(1, true),
  qL_leg: createCrabQuarterGeos(-1, false),
  qR_leg: createCrabQuarterGeos(1, false),
  halfL: createCrabHalfGeos(-1),
  halfR: createCrabHalfGeos(1),
  heroClaw: createHeroFryClawGeo(),
  blade: createShearsBladeGeo(),
  crackL: createCrackedClawHalfGeos(-1),
  crackR: createCrackedClawHalfGeos(1),
  strand: createMeatStrandGeo(),
  ice: createFacetedIceGeo(),
};

/**
 * 3-band toon diffuse + 2-band crisp toon specular + mottled raw shell / sandy yolk glaze.
 */
export function crabPaint(hex, texture = 0.55, gloss = 0.0) {
  return new T.ShaderMaterial({
    uniforms: {
      tint: { value: rgb(hex) },
      texture: { value: texture },
      starch: { value: 0 },
      cooked: { value: 0 },
      sauce: { value: 0 },
      gloss: { value: gloss },
      dim: { value: 0 },
      cookedTint: { value: rgb(C.crabCoral) },
    },
    vertexShader: `
      varying vec3 p, n;
      void main() {
        p = position;
        n = normalize((vec4(normalMatrix * normal, 0.) * viewMatrix).xyz);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
      }`,
    fragmentShader: `
      varying vec3 p, n;
      uniform vec3 tint, cookedTint;
      uniform float texture, starch, cooked, sauce, gloss, dim;
      float hash(vec3 q) {
        return fract(sin(dot(q, vec3(13.37, 47.19, 79.43))) * 49123.7);
      }
      void main() {
        vec3 normal = normalize(n);
        vec3 keyDir = normalize(vec3(-.45, .88, .48));
        float light = max(0., dot(normal, keyDir));
        float band = floor(light * 3.8) / 3.;
        float grit = hash(floor(p * 48.));
        float sandy = hash(floor((p + .012 * sin(14. * p.yzx)) * 28.));
        float mottle = smoothstep(.35, .75, sin(p.x * 16. + p.z * 11.) * cos(p.z * 19. - p.x * 9.) * .5 + .5);
        float speck = (sandy - .5) * .11 + (grit > .82 ? .05 : -.015);

        // Subtle mottled olive-slate tint on raw shells before cooking
        vec3 rawBase = mix(tint, tint * vec3(1.16, 1.12, .92), mottle * (1. - cooked) * .45);
        vec3 base = mix(rawBase, cookedTint, cooked);
        base = mix(base, vec3(.95, .93, .87), starch * .76);
        vec3 crust = mix(vec3(.88, .38, .12), vec3(.98, .66, .18), grit);
        base = mix(base, crust, sauce * (.84 + .12 * sandy));

        float effGloss = clamp(gloss + cooked * .45 + sauce * .55 - starch * .65, 0., 1.);
        vec3 h = normalize(keyDir + vec3(0., .45, .85));
        float spec = pow(max(0., dot(normal, h)), 16.);
        float specBand = step(.68, spec) * .28 + step(.88, spec) * .24;

        vec3 shade = base * (.70 + band * .30 + speck * texture * (.50 + sauce * .85))
          + vec3(1.0, .95, .80) * specBand * effGloss
          + vec3(.030, .018, .032) * (1. - light);
        shade *= mix(vec3(1.0), vec3(.68, .48, .34), dim);
        gl_FragColor = vec4(clamp(shade, 0., 1.), 1.);
      }`,
  });
}

export function setCrabState(mat, { starch, cooked, sauce, gloss, dim } = {}) {
  if (!mat?.uniforms) return;
  if (starch !== undefined && mat.uniforms.starch) mat.uniforms.starch.value = starch;
  if (cooked !== undefined && mat.uniforms.cooked) mat.uniforms.cooked.value = cooked;
  if (sauce !== undefined && mat.uniforms.sauce) mat.uniforms.sauce.value = sauce;
  if (gloss !== undefined && mat.uniforms.gloss) mat.uniforms.gloss.value = gloss;
  if (dim !== undefined && mat.uniforms.dim) mat.uniforms.dim.value = dim;
}

/**
 * Interior wok AO shader so the dark wok shows depth & curved inner wall separation.
 */
export function wokPaint() {
  return new T.ShaderMaterial({
    vertexShader: `
      varying vec3 p, n;
      void main() {
        p = position;
        n = normalize((vec4(normalMatrix * normal, 0.) * viewMatrix).xyz);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
      }`,
    fragmentShader: `
      varying vec3 p, n;
      void main() {
        float r = length(p.xz);
        vec3 normal = normalize(n);
        float light = max(0., dot(normal, normalize(vec3(-.45, .88, .48))));
        float band = floor(light * 3.5) / 3.;
        float ao = smoothstep(.15, 1.55, r);
        vec3 darkCenter = vec3(.11, .12, .17);
        vec3 wallTone = vec3(.19, .22, .28);
        vec3 col = mix(darkCenter, wallTone, ao * .8 + band * .35);
        float rimGlow = smoothstep(1.38, 1.66, r) * .12 * light;
        gl_FragColor = vec4(clamp(col + vec3(rimGlow), 0., 1.), 1.);
      }`,
  });
}

/**
 * Vertex-displaced bubbling salted-egg yolk emulsion (rich salted-egg amber, no pale lemon wash).
 */
export function emulsionPaint() {
  return new T.ShaderMaterial({
    uniforms: {
      t: { value: 0 },
      bloom: { value: 0 },
      swirl: { value: 0 },
    },
    vertexShader: `
      varying vec3 p, n;
      uniform float t, bloom;
      void main() {
        p = position;
        float r = length(position.xz);
        float a = atan(position.z, position.x);
        float bubbleH = bloom * (.028 * sin(r * 24. - t * 9. + a * 3.) + .018 * cos(position.x * 28. + position.z * 26. + t * 11.));
        vec3 displaced = position + vec3(0., max(0., bubbleH) * smoothstep(.05, .25, r), 0.);
        n = normalize((vec4(normalMatrix * normal, 0.) * viewMatrix).xyz);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(displaced, 1.);
      }`,
    fragmentShader: `
      varying vec3 p, n;
      uniform float t, bloom, swirl;
      float hash(vec2 q) {
        return fract(sin(dot(q, vec2(17.13, 61.87))) * 41523.3);
      }
      void main() {
        vec2 q = p.xz;
        float r = length(q);
        float a = atan(q.y, q.x);
        float ringWave = sin(r * 20. - t * 7. + a * 2.) * .5 + .5;
        float grain = hash(floor(q * 40. + vec2(t * .45 * swirl, -t * .35 * swirl)));
        vec3 paste = vec3(.72, .26, .09);
        vec3 golden = vec3(.90, .58, .13);
        vec3 foam = vec3(.99, .84, .38);
        vec3 base = mix(paste, golden, bloom);
        float edgeFoam = smoothstep(.42, .94, r) * bloom;
        float bubbles = step(.80 - .16 * bloom, grain) * (.35 + .65 * bloom);
        base = mix(base, foam, clamp(edgeFoam * .62 + bubbles * .52 + ringWave * .18 * swirl, 0., 1.));
        float light = max(0., dot(normalize(n), normalize(vec3(-.42, .90, .45))));
        float band = floor(light * 3.5) / 3.;
        float glint = step(.84, ringWave * (1. - r * .4)) * (.22 + .18 * bloom);
        gl_FragColor = vec4(clamp(base * (.78 + .22 * band) + vec3(1., .95, .80) * glint, 0., 1.), 1.);
      }`,
  });
}

/**
 * Calm, smooth warm-amber boiling oil shader (no glaring checkerboard noise swallowing the crab).
 */
export function oilPaint() {
  return new T.ShaderMaterial({
    uniforms: {
      t: { value: 0 },
      agitation: { value: 0 },
    },
    vertexShader: `
      varying vec3 p, n;
      uniform float t, agitation;
      void main() {
        p = position;
        float r = length(position.xz);
        float wave = agitation * .014 * sin(r * 20. - t * 12.);
        n = normalize((vec4(normalMatrix * normal, 0.) * viewMatrix).xyz);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position + vec3(0., wave, 0.), 1.);
      }`,
    fragmentShader: `
      varying vec3 p, n;
      uniform float t, agitation;
      float hash(vec2 q) {
        return fract(sin(dot(q, vec2(23.17, 79.41))) * 37219.7);
      }
      void main() {
        vec2 q = p.xz;
        float r = length(q);
        float ripple = sin(r * 16. - t * 8.) * .5 + .5;
        float micro = hash(floor(q * 28. + vec2(t * 1.4, -t * 1.1)));
        vec3 edgeAmber = vec3(.62, .36, .08);
        vec3 warmOil = vec3(.83, .53, .13);
        vec3 col = mix(warmOil, edgeAmber, smoothstep(.20, 1.18, r) * .65);
        col += vec3(.08, .06, .02) * ripple;
        float subtleSpark = step(.93 - agitation * .06, micro) * agitation;
        col = mix(col, vec3(.98, .92, .74), subtleSpark * .55);
        gl_FragColor = vec4(clamp(col, 0., 1.), 1.);
      }`,
  });
}

/**
 * Translucent glowing backlit ceremonial iced matcha shader so large ice blocks remain visible inside.
 */
export function matchaLiquidPaint() {
  return new T.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    uniforms: { t: { value: 0 } },
    vertexShader: `
      varying vec3 p, n;
      void main() {
        p = position;
        n = normalize((vec4(normalMatrix * normal, 0.) * viewMatrix).xyz);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
      }`,
    fragmentShader: `
      varying vec3 p, n;
      uniform float t;
      float hash(vec2 q) { return fract(sin(dot(q, vec2(41.1, 89.3))) * 19381.7); }
      void main() {
        float radial = length(p.xz) / .40;
        float core = 1. - smoothstep(0., .95, radial);
        float vertical = clamp(p.y, 0., 1.);
        float froth = step(.90, hash(floor(vec2(p.x * 26., p.y * 28. - t * 4.5))));
        vec3 outerDark = vec3(.24, .42, .20);
        vec3 midGreen = vec3(.37, .59, .26);
        vec3 brightCore = vec3(.51, .72, .32);
        vec3 base = mix(outerDark, midGreen, clamp(vertical * .55 + core * .45, 0., 1.));
        vec3 col = mix(base, brightCore, clamp(core * .55 + vertical * .45, 0., 1.));
        col = mix(col, vec3(.72, .85, .54), froth * .50);
        gl_FragColor = vec4(col, .76);
      }`,
  });
}

/**
 * Sunlit kitchen countertop, tiled backsplash, and seasoning jars.
 */
export function makeSet(scene) {
  slab(scene, C.woodDeep, 13, 9.5, .36, -.34, .28, null, .03);
  slab(scene, C.woodLight, 13, 9.5, .36, -.08, .08, null, .025);
  const grain = rng(409);
  for (let i = 0; i < 20; i++) {
    const x = (grain() - .5) * 10.2;
    const z = (grain() - .5) * 6.4;
    box(scene, i % 3 === 0 ? C.woodMid : C.weave, x, .003, z, .7 + grain() * 1.4, .003, .016 + grain() * .018, true);
  }
  const wall = group(scene, 0, 0, -3.35);
  box(wall, C.tileC, 0, 1.5, -.08, 14, 3.0, .21);
  for (let j = 0; j < 4; j++) {
    for (let i = 0; i < 21; i++) {
      box(
        wall,
        [C.tileA, C.tileB, C.teal, C.tileC][(i * 3 + j * 5) % 4],
        i * .69 - 7.0,
        .31 + j * .67,
        .046,
        .663,
        .643,
        .078,
      );
    }
  }
  box(wall, C.woodMid, 0, 2.04, .13, 14, .118, .28);
  const jars = group(scene, 2.15, .02, -2.18);
  for (let i = 0; i < 3; i++) {
    const x = (i - 1) * .45;
    const h = .44 + i * .11;
    const jar = lathe(
      jars,
      [[0, 0], [.14, 0], [.17, .04], [.17, h], [.13, h + .07], [0, h + .07]],
      [C.teal, C.woodMid, C.yolkMid][i],
      false,
      20,
    );
    jar.position.x = x;
    box(jars, C.ivory, x, .5 * h, .165, .22, .14, .03, true);
  }
  return {
    setPropsVisible(vis) {
      jars.visible = vis;
    },
  };
}

/**
 * Gas hob + AO-shaded black carbon-steel wok with bright curved metallic rim & wooden handle.
 */
export function makeHobAndWok(parent, branding) {
  const root = group(parent);
  const stove = group(root);
  slab(stove, C.slate, 3.80, 3.40, .18, .01, .20, null, .025);
  slab(stove, C.dark, 3.74, 3.34, .18, .18, .24, null, .03);
  slab(stove, C.grate, 3.58, 3.16, .16, .41, .08, null, .015);
  for (const r of [1.18, 1.34]) {
    ring(stove, C.steelDark, r, .026, 0, .505, 0);
  }
  for (let i = 0; i < 4; i++) {
    const a = (i * Math.PI) / 2 + Math.PI / 4;
    const spoke = box(stove, C.grate, Math.cos(a) * .95, .52, Math.sin(a) * .95, .72, .08, .11);
    spoke.rotation.y = -a;
  }
  for (let i = 0; i < 2; i++) {
    box(stove, C.wok, 1.05 + i * .42, .30, 1.72, .26, .15, .13);
    box(stove, C.gold, 1.05 + i * .42, .33, 1.79, .06, .025, .02, true);
  }
  if (branding) {
    const plate = branding.makePlate({ width: 1.15, surface: 'metal' });
    plate.position.set(-.18, .30, 1.735);
    stove.add(plate);
  }
  setOutlineGroup(stove);

  const flameRing = group(root, 0, .48, 0);
  const flames = [];
  for (let i = 0; i < 16; i++) {
    const a = (TAU * i) / 16;
    const f = ball(flameRing, C.flame, Math.cos(a) * .62, 0, Math.sin(a) * .62, .06, .095, .06);
    f.layers.set(1);
    flames.push(f);
  }

  const wok = group(root, 0, .54, 0);
  const wokProfile = [
    [0, 0], [.78, .01], [1.06, .08], [1.28, .22], [1.54, .48],
    [1.69, .76], [1.72, .79], [1.67, .83], [1.64, .80],
    [1.46, .51], [1.22, .28], [1.01, .15], [.78, .08], [0, .07],
  ];
  lathe(wok, wokProfile, wokPaint(), false, 44);
  // Crisp bright curved metallic rim highlight so wok separates cleanly from dark backdrop
  lathe(wok, [[1.63, .80], [1.68, .835], [1.73, .795], [1.69, .75]], C.wokRim, true, 44);
  ring(wok, C.steel, 1.675, .014, 0, .818, 0).layers.set(1);

  const handle = group(wok, 0, .66, 0);
  handle.rotation.y = .72;
  box(handle, C.steelDark, 1.70, .02, 0, .38, .09, .18).rotation.z = .18;
  box(handle, C.woodDark, 2.12, .11, 0, .64, .16, .24).rotation.z = .12;
  box(handle, C.woodLight, 2.12, .18, 0, .52, .03, .17, true).rotation.z = .12;
  setOutlineGroup(wok);

  return {
    root,
    stove,
    wok,
    flameRing,
    setFlame(intensity = 0, t = 0) {
      flameRing.visible = intensity > 0.02;
      if (!flameRing.visible) return;
      for (let i = 0; i < flames.length; i++) {
        const pulse = 0.78 + 0.25 * Math.sin(t * 22 + i * 1.3);
        flames[i].scale.set(.055 * intensity, .088 * intensity * pulse, .055 * intensity);
      }
    },
  };
}

/**
 * Sculpted swimming crab with prominent 1.6x articulated claws & jointed legs.
 */
export function makeWholeCrab(parent, {
  cooked = false,
  tied = true,
  detachable = false,
  scale = 1,
} = {}) {
  const root = group(parent);
  root.scale.setScalar(scale);

  const shellMat = crabPaint(cooked ? C.crabCoral : C.crabSlate, 0.55, cooked ? 0.85 : 0.25);
  const oliveMat = crabPaint(cooked ? C.crabGold : C.crabOlive, 0.52, cooked ? 0.85 : 0.20);
  const bodyMat = crabPaint(cooked ? C.crabGold : C.crabBelly, 0.45, cooked ? 0.75 : 0.05);
  const tomalleyMat = crabPaint(C.yolkGold, 0.45, 0.30);
  if (cooked) {
    setCrabState(shellMat, { cooked: 1, sauce: 0.78 });
    setCrabState(oliveMat, { cooked: 1, sauce: 0.78 });
    setCrabState(bodyMat, { cooked: 1, sauce: 0.78 });
  }

  const body = group(root);
  mesh(body, GEO.openBody, bodyMat, 0, .072, 0);
  if (detachable) {
    // Rich central tomalley & septum chamber lines (no symmetrical face-like dots)
    ball(body, C.yolkDark, 0, .090, -.02, .15, .022, .10).layers.set(1);
    ball(body, tomalleyMat, .02, .096, -.03, .085, .020, .06).layers.set(1);
  }
  setOutlineGroup(body);

  const carapace = group(root, 0, .105, 0);
  mesh(carapace, GEO.carapace, shellMat, 0, 0, 0);
  ball(carapace, oliveMat, 0, .055, -.03, .22, .048, .15).layers.set(1);
  for (const s of [-1, 1]) {
    ball(carapace, C.ink, s * .10, .045, .28, .018, .018, .018).layers.set(1);
  }
  if (!detachable) {
    setOutlineGroup(carapace, body);
  } else {
    setOutlineGroup(carapace);
  }

  // Prominent feathery gill strips along left/right outer flanks
  const gills = [];
  let mouth = null;
  if (detachable) {
    for (const s of [-1, 1]) {
      const g = group(body, s * .28, .112, .01);
      mesh(g, GEO.gill, C.gillGrey, 0, 0, 0);
      setOutlineGroup(g);
      gills.push(g);
    }
    mouth = group(body, 0, .100, .23);
    ball(mouth, C.gillGrey, -.03, 0, 0, .042, .024, .034);
    ball(mouth, C.gillGrey, .03, 0, 0, .042, .024, .034);
    setOutlineGroup(mouth);
  }

  for (const s of [-1, 1]) {
    const claw = group(body, s * .20, .062, .11);
    mesh(claw, s < 0 ? GEO.clawL : GEO.clawR, oliveMat, 0, 0, 0);
    if (tied) {
      const tie = ball(claw, C.tieRed, s * .11, .032, .34, .040, .052, .040);
      tie.layers.set(1);
    }
    setOutlineGroup(claw, body);

    const legGeos = s < 0
      ? [GEO.legL0, GEO.legL1, GEO.legL2]
      : [GEO.legR0, GEO.legR1, GEO.legR2];
    for (let k = 0; k < 3; k++) {
      const leg = group(body, s * (.31 - k * .04), .055, .04 - k * .085);
      mesh(leg, legGeos[k], shellMat, 0, 0, 0);
      setOutlineGroup(leg, body);
    }
    const paddle = group(body, s * .10, .058, -.10);
    mesh(paddle, s < 0 ? GEO.paddleL : GEO.paddleR, oliveMat, 0, 0, 0);
    setOutlineGroup(paddle, body);
  }

  return { root, body, carapace, gills, mouth, shellMat, oliveMat, bodyMat };
}

/**
 * Distinct sculpted crab quarter chunk with ribbed cut-meat chambers + prominent claw/legs.
 */
export function makeCrabQuarter(parent, { isClaw = true, side = 1 } = {}) {
  const root = group(parent);
  const shellMat = crabPaint(C.crabSlate, 0.55, 0.22);
  const meatMat = crabPaint(C.crabMeatRaw, 0.45, 0.0);

  const geos = side < 0
    ? (isClaw ? GEO.qL_claw : GEO.qL_leg)
    : (isClaw ? GEO.qR_claw : GEO.qR_leg);
  mesh(root, geos.shellGeo, shellMat, 0, 0, 0);
  mesh(root, geos.meatGeo, meatMat, 0, 0, 0);

  setOutlineGroup(root);
  return {
    root,
    shellMat,
    meatMat,
    setState(opts) {
      setCrabState(shellMat, opts);
      setCrabState(meatMat, { ...opts, gloss: 0 });
    },
  };
}

/**
 * Distinct bisected crab half (for genuine 1 -> 2 -> 4 two-stage cutting).
 */
export function makeCrabHalf(parent, side = 1) {
  const root = group(parent);
  const shellMat = crabPaint(C.crabSlate, 0.55, 0.22);
  const meatMat = crabPaint(C.crabMeatRaw, 0.45, 0.0);
  const geos = side < 0 ? GEO.halfL : GEO.halfR;
  mesh(root, geos.shellGeo, shellMat, 0, 0, 0);
  mesh(root, geos.meatGeo, meatMat, 0, 0, 0);
  setOutlineGroup(root);
  return { root, shellMat, meatMat };
}

/**
 * Upright red-and-white macro crab claw for the 13.30-14.05s sizzling oil close-up.
 */
export function makeHeroFryClaw(parent) {
  const root = group(parent);
  const shellMat = crabPaint(C.crabCoral, 0.55, 0.90);
  const meatMat = crabPaint(C.crabMeatWhite, 0.45, 0.15);
  setCrabState(shellMat, { cooked: 1, sauce: 0.22 });
  mesh(root, GEO.heroClaw.shellGeo, shellMat, 0, 0, 0);
  mesh(root, GEO.heroClaw.meatGeo, meatMat, 0, 0, 0);
  setOutlineGroup(root);
  return { root, shellMat, meatMat };
}

/**
 * 16 stacked glossy burnt-orange paste dollops coiling vertically during yolk paste pour.
 */
export function makePasteDollops(parent) {
  const root = group(parent);
  const mat = crabPaint(C.yolkGold, 0.18, 0.92);
  setCrabState(mat, { cooked: 0.30, sauce: 0.48 });
  const dollops = Array.from({ length: 18 }, (_, i) => {
    const u = i / 17;
    const isEarlyCore = i < 4;
    const a = i * 2.35;
    const r = isEarlyCore ? (i * 0.024) : (0.08 + ((i - 4) / 13) * 0.14 * (1 - u * 0.35));
    const sy = isEarlyCore ? 0.045 + i * 0.025 : 0.055 + u * 0.185;
    const sx = 0.18 - u * 0.02;
    const d = ball(root, mat, Math.cos(a) * r, sy, Math.sin(a) * r, sx, 0.078, sx * 0.94);
    d.layers.set(1);
    d.visible = false;
    return {
      mesh: d,
      basePos: [Math.cos(a) * r, sy, Math.sin(a) * r],
      baseScale: [sx, 0.078, sx * 0.94],
      appearAt: 17.36 + u * 0.86,
    };
  });
  return {
    root,
    pose(t, melt = 0) {
      for (const d of dollops) {
        const vis = t >= d.appearAt && melt < 0.96;
        d.mesh.visible = vis;
        if (!vis) continue;
        const pop = clamp((t - d.appearAt) / 0.12);
        const flat = 1 - melt * 0.85;
        const spread = 1 + melt * 1.45;
        d.mesh.position.set(d.basePos[0] * spread, d.basePos[1] * flat + 0.015, d.basePos[2] * spread);
        d.mesh.scale.set(d.baseScale[0] * pop * spread, d.baseScale[1] * pop * flat, d.baseScale[2] * pop * spread);
      }
    },
  };
}

/**
 * Asymmetric curved tapering pincer claw halves + fibrous snow-white meat strands bridging fracture.
 */
export function makeSplitCrabPair(parent) {
  const left = group(parent);
  const right = group(parent);

  const crustMatL = crabPaint(C.crabGold, 0.65, 0.90);
  const crustMatR = crabPaint(C.crabGold, 0.65, 0.90);
  setCrabState(crustMatL, { cooked: 1, sauce: 0.95 });
  setCrabState(crustMatR, { cooked: 1, sauce: 0.95 });

  const meatMatL = crabPaint(C.crabMeatWhite, 0.50, 0.0);
  const meatMatR = crabPaint(C.crabMeatWhite, 0.50, 0.0);

  mesh(left, GEO.crackL.shellGeo, crustMatL, 0, 0, 0);
  mesh(left, GEO.crackL.meatGeo, meatMatL, 0, 0, 0);
  setOutlineGroup(left);

  mesh(right, GEO.crackR.shellGeo, crustMatR, 0, 0, 0);
  mesh(right, GEO.crackR.meatGeo, meatMatR, 0, 0, 0);
  setOutlineGroup(right);

  const strands = Array.from({ length: 4 }, () => {
    const s = mesh(parent, GEO.strand, meatMatL, 0, 0, 0);
    s.layers.set(1);
    return s;
  });

  return { left, right, strands };
}

/**
 * Rounded cylindrical rice cake stick (niangao).
 */
export function makeRiceCake(parent, mat = null) {
  const m = mat ?? crabPaint(C.cakeWhite, 0.35, 0.15);
  const g = group(parent);
  const body = lathe(
    g,
    [[0, -.15], [.042, -.145], [.048, -.11], [.048, .11], [.042, .145], [0, .15]],
    m,
    false,
    12,
  );
  body.rotation.z = Math.PI / 2;
  setOutlineGroup(g);
  return { root: g, mat: m };
}

/**
 * Scallion stalk (whole curved stalk for Scene 1, or diagonal baton for Scene 7 & plating).
 */
export function makeScallion(parent, whole = false) {
  const g = group(parent);
  if (whole) {
    wire(g, C.paper, [[-.65, 0, .12], [-.42, .01, .07]], .044);
    wire(g, C.scallionGreen, [[-.44, .01, .07], [0, .02, -.02], [.52, .03, -.14]], .036);
    wire(g, C.scallionHi, [[.20, .025, -.07], [.68, .04, -.19]], .024);
  } else {
    wire(g, C.scallionGreen, [[-.14, 0, 0], [.14, 0, 0]], .026);
    ball(g, C.scallionHi, .12, 0, 0, .022, .022, .022).layers.set(1);
  }
  setOutlineGroup(g);
  return g;
}

/**
 * Rigid single-pivot floating kitchen shears with beveled tapered stainless blades
 * and thicker molded dark handle loops connected via a pivot screw.
 */
export function makeShears(parent) {
  const root = group(parent);
  const bladeA = group(root);
  const bladeB = group(root);

  mesh(bladeA, GEO.blade, C.steel, 0, 0, .012);
  box(bladeA, C.dark, -.20, .085, .052, .38, .030, .050).rotation.z = -.38;
  const ringA = ring(bladeA, C.dark, .092, .028, -.41, .17, .086);
  ringA.rotation.y = -.38;
  setOutlineGroup(bladeA);

  mesh(bladeB, GEO.blade, C.steel, 0, .016, -.012);
  box(bladeB, C.dark, -.20, .101, -.052, .38, .030, .050).rotation.z = -.38;
  const ringB = ring(bladeB, C.dark, .092, .028, -.41, .186, -.086);
  ringB.rotation.y = -.38;
  setOutlineGroup(bladeB);

  ball(root, C.steelDark, 0, .01, 0, .034, .038, .034).layers.set(1);

  return {
    root,
    setAngle(rad) {
      bladeA.rotation.y = rad;
      bladeB.rotation.y = -rad;
    },
  };
}

/**
 * Wooden wok spatula.
 */
export function makeSpatula(parent) {
  const root = group(parent);
  box(root, C.woodLight, 0, 0, 0, .42, .032, .32);
  box(root, C.woodMid, -.68, .09, 0, 1.05, .048, .11).rotation.z = -.18;
  box(root, C.woodDark, -1.24, .21, 0, .34, .075, .14).rotation.z = -.18;
  setOutlineGroup(root);
  return root;
}

/**
 * Slim paired chopsticks with visible tip separation.
 */
export function makeChopsticks(parent, mat = C.steel) {
  const root = group(parent);
  const top = group(root);
  const bot = group(root);
  wire(top, mat, [[0, .018, .032], [1.40, .09, .072]], .018);
  wire(bot, mat, [[0, -.018, -.032], [1.40, -.04, -.072]], .018);
  setOutlineGroup(top);
  setOutlineGroup(bot);
  return {
    root,
    setPinch(gap = 0.04) {
      top.position.y = gap * .5;
      bot.position.y = -gap * .5;
    },
  };
}

/**
 * Smooth hemispherical fine-mesh wire spider strainer (many perforated holes, zero pointy apex).
 */
export function makeSpider(parent) {
  const root = group(parent);
  const basket = group(root);
  ring(basket, C.steel, .62, .034, 0, 0, 0);
  const meshGeo = new T.SphereGeometry(.612, 24, 12, 0, TAU, Math.PI * .56, Math.PI * .44);
  meshGeo.scale(1, .42, 1);
  const wireMeshMat = new T.ShaderMaterial({
    side: T.DoubleSide,
    vertexShader: `
      varying vec3 p, n;
      void main() {
        p = position;
        n = normalize((vec4(normalMatrix * normal, 0.) * viewMatrix).xyz);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
      }`,
    fragmentShader: `
      varying vec3 p, n;
      void main() {
        float r = length(p.xz);
        float gx = abs(fract(p.x * 13.5) - .5);
        float gz = abs(fract(p.z * 13.5) - .5);
        float ringMask = step(abs(r - .20), .020) + step(abs(r - .40), .020) + step(abs(r - .57), .022);
        float wire = max(max(step(gx, .15), step(gz, .15)), clamp(ringMask, 0., 1.));
        if (wire < .5) discard;
        float light = max(0., dot(normalize(n), normalize(vec3(-.45, .88, .48))));
        vec3 wireCol = mix(vec3(.40, .45, .52), vec3(.66, .72, .77), floor(light * 3.) / 2.);
        gl_FragColor = vec4(wireCol, 1.);
      }`,
  });
  const meshDome = mesh(basket, meshGeo, wireMeshMat, 0, 0, 0);
  meshDome.layers.set(1);
  box(basket, C.steel, 1.02, .14, 0, .86, .038, .055).rotation.z = .32;
  box(basket, C.woodMid, 1.56, .32, 0, .48, .075, .10).rotation.z = .32;
  setOutlineGroup(root);
  return root;
}

/**
 * Curved plate rim @deconstructia + avatar branding on the black serving plate.
 */
export function makeCurvedPlateBrand(plateGroup, branding) {
  function decal(variant, lo, hi, inner, outer, v0, v1) {
    const m = branding.makePlate({ width: 1.50, variant, surface: 'metal' });
    const ps = [], uv = [], ids = [], cols = 42, rows = 5;
    const height = r => r < 1.34
      ? .148 + (r - 1.10) * (.195 - .148) / .24
      : .195 + (Math.min(r, 1.66) - 1.34) * (.325 - .195) / .32;
    for (let j = 0; j <= cols; j++) {
      const u = j / cols;
      const a = lo + (hi - lo) * u;
      for (let k = 0; k <= rows; k++) {
        const f = k / rows;
        const rad = outer - (outer - inner) * f;
        ps.push(rad * Math.sin(a), height(rad) + .018, rad * Math.cos(a));
        uv.push(u, v0 + (v1 - v0) * f);
        if (j < cols && k < rows) {
          const q = j * (rows + 1) + k;
          ids.push(q, q + 1, q + rows + 1, q + 1, q + rows + 2, q + rows + 1);
        }
      }
    }
    const g = new T.BufferGeometry();
    g.setAttribute('position', new T.Float32BufferAttribute(ps, 3));
    g.setAttribute('uv', new T.Float32BufferAttribute(uv, 2));
    g.setIndex(ids);
    m.geometry.dispose();
    m.geometry = g;
    m.material = m.material.clone();
    m.material.side = T.DoubleSide;
    m.material.polygonOffset = true;
    m.material.polygonOffsetFactor = -4;
    plateGroup.add(m);
  }
  decal('avatar', -.50, -.24, 1.34, 1.65, .10, .90);
  decal('handle', -.22, .62, 1.28, 1.64, .20, .80);
}

/**
 * Glowing backlit iced matcha rocks glass with 18 chunky faceted ice cubes, ceremonial matcha liquid + froth cap,
 * and stacked @deconstructia watermark decal (avatar above, handle under).
 */
export function makeMatchaGlass(parent, branding = null) {
  const root = group(parent);

  const glassMat = glassPaint.clone();
  glassMat.uniforms.coverage.value = 0.24;
  const glass = lathe(
    root,
    [[0, 0], [.40, 0], [.43, .04], [.44, 1.00], [.41, 1.01], [.40, .07], [0, .07]],
    glassMat,
    false,
    28,
  );
  glass.layers.set(1);

  // Crisp outlined glass rim + vertical cylinder edge walls so top rim & clear glass walls stay prominent
  const rim = new T.Mesh(new T.TorusGeometry(.428, .016, 6, 32), paint(C.ice));
  rim.rotation.x = -Math.PI / 2;
  rim.position.y = 1.00;
  setOutlineGroup(rim);
  root.add(rim);
  const baseRim = new T.Mesh(new T.TorusGeometry(.418, .014, 6, 32), paint(C.ice));
  baseRim.rotation.x = -Math.PI / 2;
  baseRim.position.y = .04;
  setOutlineGroup(baseRim);
  root.add(baseRim);
  for (const s of [-1, 1]) {
    const edgeStrip = box(root, C.ice, s * .426, .52, 0, .022, .94, .022);
    setOutlineGroup(edgeStrip);
  }

  // 18 big chunky wall-to-wall ice blocks grounded on glass floor (y = 0.07 -> 0.80, r <= 0.255)
  const iceRoot = group(root);
  const rand = rng(907);
  const iceCubes = [];
  const iceMatA = crabPaint(C.ice, 0.18, 0.90);
  const iceMatB = crabPaint(C.ivory, 0.15, 0.95);
  const pts = [];
  for (let i = 0; i < 18; i++) {
    const layer = Math.floor(i / 5);
    const slot = i % 5;
    const isCenter = slot === 0 && layer % 2 === 0;
    const a = (slot / 4) * TAU + layer * 0.65 + (rand() - .5) * 0.25;
    const rad = isCenter ? 0.04 : 0.18 + rand() * 0.075;
    pts.push({
      x: Math.cos(a) * rad,
      y: 0.155 + layer * 0.175 + (rand() - .5) * 0.015,
      z: Math.sin(a) * rad,
      layer,
    });
  }
  for (let it = 0; it < 4; it++) {
    for (let i = 0; i < pts.length; i++) {
      for (let j = i + 1; j < pts.length; j++) {
        const dx = pts[j].x - pts[i].x, dy = pts[j].y - pts[i].y, dz = pts[j].z - pts[i].z;
        const d2 = dx * dx + dy * dy + dz * dz;
        if (d2 < 0.0256) {
          const d = Math.sqrt(d2) || 0.001;
          const push = (0.16 - d) * 0.45;
          pts[i].x -= (dx / d) * push; pts[i].z -= (dz / d) * push;
          pts[j].x += (dx / d) * push; pts[j].z += (dz / d) * push;
        }
      }
      const r = Math.hypot(pts[i].x, pts[i].z);
      if (r > 0.255) { pts[i].x *= 0.255 / r; pts[i].z *= 0.255 / r; }
    }
  }
  for (let i = 0; i < pts.length; i++) {
    const pt = pts[i];
    const cube = mesh(iceRoot, GEO.ice, i % 3 === 0 ? iceMatB : iceMatA, pt.x, pt.y, pt.z);
    cube.scale.setScalar(.86 + rand() * .24);
    cube.rotation.set(rand() * 1.1, rand() * 2.4, rand() * 1.1);
    cube.renderOrder = 1;
    setOutlineGroup(cube);
    iceCubes.push({ cube, baseY: pt.y, isTopLayer: i >= 12, phase: rand() * TAU });
  }

  // Translucent backlit ceremonial iced matcha liquid (layer 1, renderOrder 2) so big ice blocks glow through it
  const liquidMat = matchaLiquidPaint();
  const liquidGroup = group(root, 0, .075, 0);
  const liquidMesh = lathe(liquidGroup, [[0, 0], [.395, 0], [.395, 1], [0, 1]], liquidMat, true, 24);
  liquidMesh.layers.set(1);
  liquidMesh.renderOrder = 2;
  const foamCap = lathe(liquidGroup, [[0, 0], [.398, 0], [.398, .052], [0, .052]], C.matchaFoam, true, 24);
  foamCap.layers.set(1);
  foamCap.renderOrder = 2;
  const cremaTop = lathe(liquidGroup, [[0, 0], [.33, 0], [.33, .014], [0, .014]], C.matchaMist, true, 24);
  cremaTop.layers.set(1);
  cremaTop.renderOrder = 2;
  liquidGroup.visible = false;

  // Stacked @deconstructia watermark decal (avatar above, handle under) on +Z glass face
  const decalCanvas = document.createElement('canvas');
  decalCanvas.width = 75;
  decalCanvas.height = 60;
  const dctx = decalCanvas.getContext('2d');
  dctx.imageSmoothingEnabled = false;

  // Avatar badge (top center)
  dctx.fillStyle = '#db9c68';
  dctx.fillRect(19, 3, 36, 34);
  dctx.fillRect(20, 2, 34, 36);
  dctx.fillStyle = '#1b1a33';
  dctx.fillRect(21, 4, 32, 32);
  dctx.fillStyle = '#fcdb61';
  dctx.fillRect(21, 3, 32, 1);
  if (branding?.image) {
    drawAvatar(dctx, branding.image, 22, 5, 30);
  }

  // Handle badge (bottom center)
  dctx.fillStyle = '#db9c68';
  dctx.fillRect(4, 43, 67, 13);
  dctx.fillRect(5, 42, 65, 15);
  dctx.fillStyle = '#1b1a33';
  dctx.fillRect(6, 44, 63, 11);
  dctx.fillStyle = '#fcdb61';
  dctx.fillRect(6, 43, 63, 1);
  drawHandle(dctx, Math.floor((75 - HANDLE_WIDTH) / 2), 46, '#fef5dd');

  const decalTex = new T.CanvasTexture(decalCanvas);
  decalTex.minFilter = T.NearestFilter;
  decalTex.magFilter = T.NearestFilter;
  decalTex.generateMipmaps = false;
  const decalMat = new T.ShaderMaterial({
    uniforms: { map: { value: decalTex } },
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
      }`,
    fragmentShader: `
      uniform sampler2D map;
      varying vec2 vUv;
      void main() {
        vec4 px = texture2D(map, vUv);
        if (px.a < .5) discard;
        gl_FragColor = vec4(px.rgb, 1.);
      }`,
    side: T.DoubleSide,
  });

  const decalGeo = new T.CylinderGeometry(.448, .448, .56, 24, 1, true, -0.71, 1.56);
  const decalMesh = new T.Mesh(decalGeo, decalMat);
  decalMesh.position.y = .50;
  decalMesh.layers.set(1);
  decalMesh.renderOrder = 3;
  root.add(decalMesh);

  return {
    root,
    setFill(level = 0, t = 0) {
      const f = clamp(level);
      liquidMat.uniforms.t.value = t;
      liquidGroup.visible = f > 0.01;
      if (liquidGroup.visible) {
        const h = lerp(0.06, 0.72, f);
        liquidMesh.scale.y = h;
        foamCap.position.y = h - 0.02;
        foamCap.scale.y = 1.0;
        cremaTop.position.y = foamCap.position.y + 0.042;
        cremaTop.scale.y = 1.0;
      }
      for (let i = 0; i < iceCubes.length; i++) {
        const ic = iceCubes[i];
        const buoy = ic.isTopLayer
          ? Math.max(0, f - 0.35) * 0.22
          : Math.max(0, f - Math.max(0, ic.baseY - 0.14)) * 0.14;
        ic.cube.position.y = Math.min(.84, ic.baseY + buoy + (f > 0.2 ? 0.012 * Math.sin(t * 4 + ic.phase) : 0));
      }
    },
  };
}

/**
 * Tilted glass citrus bottle neck for clear drink pour.
 */
export function makeBottleSpout(parent) {
  const root = group(parent);
  lathe(root, [[0, -.35], [.22, -.35], [.22, .32], [.10, .48], [.085, .66], [.10, .68], [.07, .68], [.07, .48], [0, .48]], C.ivory, false, 20);
  const mouthDisc = new T.Mesh(new T.CircleGeometry(.068, 16), paint(C.matchaDark));
  mouthDisc.rotation.x = -Math.PI / 2;
  mouthDisc.position.y = .665;
  mouthDisc.layers.set(1);
  root.add(mouthDisc);
  setOutlineGroup(root);
  return root;
}

/**
 * Wide, flat, tapered glossy spline ribbon for viscous yolk-paste flow over tilted bowl rim.
 */
export function makeFlatRibbon(parent, mat, width = 0.28, thickness = 0.075) {
  const geometry = new T.BufferGeometry();
  const length = 24, rings = 8;
  const pos = new Float32Array((length + 1) * rings * 3);
  const idx = [];
  for (let j = 0; j < length; j++) {
    for (let i = 0; i < rings; i++) {
      const a = j * rings + i;
      const b = j * rings + ((i + 1) % rings);
      const c = a + rings;
      const d = b + rings;
      idx.push(a, b, c, b, d, c);
    }
  }
  geometry.setAttribute('position', new T.BufferAttribute(pos, 3));
  geometry.setIndex(idx);
  const item = mesh(parent, geometry, mat);
  item.frustumCulled = false;
  return {
    item,
    poseCurve(points, tap = 0.35, topCut = 0, botCut = 1) {
      const curve = new T.CatmullRomCurve3(points);
      for (let j = 0; j <= length; j++) {
        const u = lerp(topCut, botCut, j / length);
        const taper = 1 - tap * u;
        const flare = 1 + 0.24 * Math.pow(u, 3);
        const pinch = j === 0 && topCut > 0.04 ? 0.18 : 1.0;
        const p = curve.getPoint(u);
        const dir = curve.getTangent(u).normalize();
        const ref = Math.abs(dir.z) > 0.9 ? v(0, 1, 0) : v(0, 0, 1);
        const side = ref.clone().cross(dir).normalize();
        const depth = dir.clone().cross(side).normalize();
        const hw = width * 0.5 * taper * flare * pinch;
        const ht = thickness * 0.5 * (1 - tap * 0.30 * u) * flare * pinch;
        for (let i = 0; i < rings; i++) {
          const th = (TAU * i) / rings;
          const q = p.clone().addScaledVector(side, hw * Math.cos(th)).addScaledVector(depth, ht * Math.sin(th));
          q.toArray(pos, (j * rings + i) * 3);
        }
      }
      geometry.attributes.position.needsUpdate = true;
      geometry.computeVertexNormals();
    },
  };
}

/**
 * Dynamic gravity-curved pour ribbon supporting top-down pinch-off and radial taper.
 */
export function makeRibbon(parent, tint, radius = 0.06) {
  const geometry = new T.BufferGeometry();
  const length = 24, rings = 8;
  const pos = new Float32Array((length + 1) * rings * 3);
  const idx = [];
  for (let j = 0; j < length; j++) {
    for (let i = 0; i < rings; i++) {
      const a = j * rings + i;
      const b = j * rings + ((i + 1) % rings);
      const c = a + rings;
      const d = b + rings;
      idx.push(a, b, c, b, d, c);
    }
  }
  geometry.setAttribute('position', new T.BufferAttribute(pos, 3));
  geometry.setIndex(idx);
  const item = mesh(parent, geometry, tint);
  item.frustumCulled = false;
  function writeTube(pointFn, dirFn, tap, topCut, botCut) {
    for (let j = 0; j <= length; j++) {
      const u = lerp(topCut, botCut, j / length);
      const taper = 1 - tap * u;
      const pinch = j === 0 && topCut > 0.05 ? 0.15 : 1.0;
      const r = radius * taper * pinch;
      const p = pointFn(u);
      const dir = dirFn(u).normalize();
      const up = Math.abs(dir.y) > 0.92 ? v(1, 0, 0) : v(0, 1, 0);
      const w = up.clone().cross(dir).normalize();
      const h = dir.clone().cross(w).normalize();
      for (let i = 0; i < rings; i++) {
        const th = (TAU * i) / rings;
        const q = p.clone().addScaledVector(w, r * Math.cos(th)).addScaledVector(h, r * Math.sin(th));
        q.toArray(pos, (j * rings + i) * 3);
      }
    }
    geometry.attributes.position.needsUpdate = true;
    geometry.computeVertexNormals();
  }
  return {
    item,
    pose(a, b, sag = 0.08, tap = 0.45, topCut = 0, botCut = 1) {
      const dir = b.clone().sub(a);
      if (dir.lengthSq() < 1e-6) return;
      writeTube(
        u => { const p = a.clone().lerp(b, u); p.y -= sag * Math.sin(Math.PI * u); return p; },
        () => dir,
        tap, topCut, botCut,
      );
    },
    poseCurve(points, tap = 0.35, topCut = 0, botCut = 1) {
      const curve = new T.CatmullRomCurve3(points);
      writeTube(u => curve.getPoint(u), u => curve.getTangent(u), tap, topCut, botCut);
    },
  };
}
