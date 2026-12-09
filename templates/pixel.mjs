import * as THREE from 'three';

export const WIDTH = 270;
export const HEIGHT = 480;
export const SCALE = 4;
const outlineGroups = new WeakMap();

/** Share an outline across a mesh or subtree. Ungrouped instances each get their own ID. */
export function setOutlineGroup(object, group = object) {
  outlineGroups.set(object, group);
}

/** Return the inherited outline group for an object, or undefined if ungrouped. */
export function outlineGroupOf(object) {
  for (let node = object; node; node = node.parent) {
    if (outlineGroups.has(node)) return outlineGroups.get(node);
  }
  return undefined;
}

/** Return triangle geometry with marked edges, using vertex-index pairs from the input. */
export function withOutlineCreases(geometry, edges) {
  const vertexCount = geometry.getAttribute('position').count;
  const index = geometry.getIndex();
  const cornerCount = index?.count ?? vertexCount;
  if (cornerCount % 3 !== 0) throw new RangeError('Outline creases require triangle geometry.');

  const key = (a, b) => a < b ? `${a}:${b}` : `${b}:${a}`;
  const pending = new Set();
  for (const [a, b] of edges) {
    if (a === b || ![a, b].every(i => Number.isInteger(i) && i >= 0 && i < vertexCount)) {
      throw new RangeError('Outline crease edges require two distinct vertex indices.');
    }
    pending.add(key(a, b));
  }
  const marked = new Set(pending);
  const mask = new Uint8Array(cornerCount * 3).fill(255);
  for (let first = 0; first < cornerCount; first += 3) {
    const vertices = [0, 1, 2].map(i => index ? index.getX(first + i) : first + i);
    for (let opposite = 0; opposite < 3; opposite++) {
      const j = (opposite + 1) % 3, k = (opposite + 2) % 3;
      const edge = key(vertices[j], vertices[k]);
      if (!marked.has(edge)) continue;
      mask[(first + j) * 3 + opposite] = 0;
      mask[(first + k) * 3 + opposite] = 0;
      pending.delete(edge);
    }
  }
  if (pending.size) throw new RangeError('Each outline crease must be an edge of a triangle.');

  const result = index ? geometry.toNonIndexed() : geometry.clone();
  result.name = geometry.name;
  result.setDrawRange(geometry.drawRange.start, geometry.drawRange.count);
  result.setAttribute('outlineCrease', new THREE.Uint8BufferAttribute(mask, 3, true));
  return result;
}

export const color = {
  flash: '#ffffff',
  ink: '#0c0b22', navy: '#09112d', plum: '#110f29', dark: '#1b1a33',
  panel: '#2b2a3f', slate: '#4a4c6b', steel: '#697194', blueSteel: '#636e91',
  sky: '#90a6d1', denim: '#3f496a', gold: '#fcc121', lemon: '#fcdb61',
  ivory: '#fef5dd', paper: '#fbf4e1', red: '#c45244', peach: '#fda66a',
  tan: '#db9c68', blue: '#5688b3', ice: '#c0d7dc', mint: '#8ff0c9',
  rust: '#9a5738', umber: '#5f3932', honey: '#bc804c', sand: '#eed0a0',
  burgundy: '#77354e', rose: '#e47b93', blush: '#f3a9b5', lilac: '#ad92d8',
  purple: '#7254a7', pine: '#386c66', leaf: '#62a77b', LCD: '#22574d',
};

const bayer = `
float threshold(vec2 pixel) {
  ivec2 grid = ivec2(mod(floor(pixel), 4.0));
  int v[16] = int[16](0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5);
  return (float(v[grid.y * 4 + grid.x]) + .5) / 16.0;
}
`;

const objectVertex = `
varying vec3 worldNormal;
void main() {
  worldNormal = normalize((vec4(normalMatrix * normal, 0.) * viewMatrix).xyz);
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
}
`;

function rgb(hex) {
  const value = Number.parseInt(hex.replace('#', ''), 16);
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}

const paints = new Map();
export function paint(hex) {
  if (!paints.has(hex)) {
    const tint = new THREE.Vector3(...rgb(hex).map(value => value / 255));
    const material = new THREE.ShaderMaterial({
      uniforms: { tint: { value: tint } },
      vertexShader: objectVertex,
      fragmentShader: `
        uniform vec3 tint;
        varying vec3 worldNormal;
        ${bayer}
        void main() {
          vec3 n = normalize(worldNormal);
          float light = max(0., dot(n, normalize(vec3(-.65, 1., .6))));
          float fill = max(0., dot(n, normalize(vec3(.8,.25,-.4))));
          float stepValue = clamp((light * .86 + fill * .23) * 3.45, 0., 3.);
          float band = floor(stepValue);
          float blend = clamp((fract(stepValue) - .40) * 3.65, 0., 1.);
          band += step(threshold(gl_FragCoord.xy), blend) * step(band, 2.);
          float brightness = .59 + .152 * band;
          vec3 lit = clamp(tint * brightness + vec3(.025,.022,.040) * (1. - light), 0., 1.);
          gl_FragColor = vec4(lit, 1.);
        }`,
    });
    paints.set(hex, material);
  }
  return paints.get(hex);
}

export const glassPaint = new THREE.ShaderMaterial({
  uniforms: { coverage: { value: .21 } },
  vertexShader: `
    varying vec3 localPosition;
    void main() {
      localPosition = position;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
    }`,
  fragmentShader: `
    uniform float coverage;
    varying vec3 localPosition;
    ${bayer}
    void main() {
      float stripe = fract((localPosition.x + localPosition.y * 1.55 + localPosition.z) * .81);
      float glint = step(.94, stripe) * .12;
      if (threshold(gl_FragCoord.xy) >= coverage + glint) discard;
      gl_FragColor = vec4(mix(vec3(.40,.58,.78), vec3(.72,.82,.90), glint * 3.), .24);
    }`,
  side: THREE.DoubleSide,
  depthWrite: false,
  transparent: true,
});

const screenVertex = `
varying vec2 screenUV;
void main() {
  screenUV = position.xy * .5 + .5;
  gl_Position = vec4(position.xy, 0., 1.);
}`;

const backgroundFragment = `
varying vec2 screenUV;
float noise(vec2 p) {
  return fract(sin(dot(p, vec2(19.101, 53.79))) * 7331.123);
}
void main() {
  vec2 pixel = floor(gl_FragCoord.xy);
  vec2 p = screenUV - vec2(.49, .48);
  p.x *= .84;
  float distanceToLamp = length(p);
  vec3 bg = mix(vec3(.037,.052,.12), vec3(.12,.112,.207), 1. - smoothstep(.00,.57,distanceToLamp));
  float ring = mod(floor(distanceToLamp * 36.), 2.);
  bg += ring * .009 * (1. - smoothstep(.20,.57,distanceToLamp));
  // The lower part of the room falls into the cabinet's shadow.
  bg *= mix(.81, 1., smoothstep(.08,.30, screenUV.y));
  vec2 cell = floor(pixel / 19.);
  vec2 speck = floor(vec2(noise(cell), noise(cell.yx + 7.)) * 17.);
  if (all(equal(mod(pixel, 19.), speck)) && noise(cell + 4.) > .55) {
    bg += (.070 + noise(cell + 12.) * .20) * vec3(1., .93, .80);
  }
  // A low-contrast workshop pegboard hangs beyond the edge of the cabinet.
  float panelLeft = 220. + (pixel.y - 210.) * .10;
  if (pixel.x > panelLeft && pixel.y > 139. && pixel.y < 392.) {
    vec2 board = vec2(floor(pixel.x - panelLeft), pixel.y - 139.);
    float edge = float(board.x < 2. || board.y < 2. || board.y > 250.);
    bg = mix(bg, vec3(.12,.105,.151), .48);
    bg += edge * vec3(.026,.024,.014);
    if (all(lessThan(mod(board - vec2(5., 7.), 11.), vec2(1.0)))) bg *= .76;
  }
  gl_FragColor = vec4(bg, 1.);
}`;

function flatPass(fragmentShader, uniforms = {}) {
  const scene = new THREE.Scene();
  scene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
    vertexShader: screenVertex,
    fragmentShader,
    uniforms,
    depthTest: false,
    depthWrite: false,
  })));
  return scene;
}

function texture(data, width, height) {
  const lookup = new THREE.DataTexture(data, width, height);
  lookup.minFilter = THREE.NearestFilter;
  lookup.magFilter = THREE.NearestFilter;
  lookup.generateMipmaps = false;
  lookup.needsUpdate = true;
  return lookup;
}

function paletteLookup(theme) {
  const palette = Object.entries(theme).filter(([name]) => name !== 'flash').map(([, value]) => rgb(value));
  const swatches = new Uint8Array(palette.flatMap(c => [...c, 255]));
  const size = 32;
  const entries = new Uint8Array(size ** 3 * 4);
  const weights = [0.31, 0.50, 0.19];
  for (let r = 0; r < size; r++) {
    for (let g = 0; g < size; g++) {
      for (let b = 0; b < size; b++) {
        const sample = [r, g, b].map(value => value * 255 / (size - 1));
        let closest = 0;
        let next = 0;
        let minDistance = Infinity;
        let nextDistance = Infinity;
        for (let i = 0; i < palette.length; i++) {
          const distance = palette[i].reduce((sum, c, channel) =>
            sum + (sample[channel] - c) ** 2 * weights[channel], 0);
          if (distance < minDistance) {
            next = closest;
            nextDistance = minDistance;
            closest = i;
            minDistance = distance;
          } else if (distance < nextDistance) {
            next = i;
            nextDistance = distance;
          }
        }
        const from = palette[closest];
        const axis = palette[next].map((c, channel) => c - from[channel]);
        const dot = axis.reduce((sum, v, channel) => sum + v * (sample[channel] - from[channel]) * weights[channel], 0);
        const norm = axis.reduce((sum, v, channel) => sum + v * v * weights[channel], 0);
        const coverage = Math.max(0, Math.min(.50, dot / norm));
        entries.set([closest, next, Math.round(coverage * 255), 255], ((b * size + g) * size + r) * 4);
      }
    }
  }
  return {
    swatches: { value: texture(swatches, palette.length, 1) },
    lookup: { value: texture(entries, size, size * size) },
  };
}

const stylizeFragment = `
  uniform sampler2D sceneColor;
  uniform sampler2D colorDepth;
  uniform sampler2D sceneNormal;
  uniform sampler2D outlineData;
  uniform sampler2D sceneDepth;
  uniform sampler2D swatches;
  uniform sampler2D lookup;
  uniform vec2 dimensions;
  uniform float nearPlane;
  uniform float farPlane;
  uniform vec3 outlineColor;
  uniform bool orthographic;
  uniform vec2 texelScale;
  ${bayer}

  float viewDepth(float d) {
    if (orthographic) return mix(nearPlane, farPlane, d);
    return (nearPlane * farPlane) / (farPlane - d * (farPlane - nearPlane));
  }
  int outlineId(vec4 normal, vec4 data) {
    return int(round(normal.a * 255.0)) |
      (int(round(data.g * 255.0)) << 8) |
      (int(round(data.b * 255.0)) << 16);
  }

  bool visibleGeometry(float drawnDepth, float geometryDepth) {
    return drawnDepth < 1.0 && abs(drawnDepth - geometryDepth) <= 2.0 / 16777215.0;
  }

  void main() {
    ivec2 xy = ivec2(gl_FragCoord.xy);
    ivec2 limit = ivec2(dimensions) - 1;
    float drawn = texelFetch(colorDepth, xy, 0).r;
    float rawDepth = texelFetch(sceneDepth, xy, 0).r;
    bool edge = false;
    if (visibleGeometry(drawn, rawDepth)) {
      vec4 surface = texelFetch(sceneNormal, xy, 0);
      vec4 data = texelFetch(outlineData, xy, 0);
      vec3 n = normalize(surface.rgb * 2. - 1.);
      int id = outlineId(surface, data);
      edge = data.r > .5;
      float depth = viewDepth(rawDepth);
      ivec2 steps[4] = ivec2[4](ivec2(1,0), ivec2(-1,0), ivec2(0,1), ivec2(0,-1));
      for (int i = 0; i < 4 && !edge; i++) {
        ivec2 neighbor = clamp(xy + steps[i], ivec2(0), limit);
        float drawnNeighbor = texelFetch(colorDepth, neighbor, 0).r;
        if (drawnNeighbor >= 1.0) {
          edge = true;
          break;
        }
        float rawNeighbor = texelFetch(sceneDepth, neighbor, 0).r;
        if (!visibleGeometry(drawnNeighbor, rawNeighbor)) continue;
        vec4 otherSurface = texelFetch(sceneNormal, neighbor, 0);
        vec4 otherData = texelFetch(outlineData, neighbor, 0);
        int otherId = outlineId(otherSurface, otherData);
        float neighborDepth = viewDepth(rawNeighbor);
        float delta = neighborDepth - depth;
        vec2 direction = vec2(steps[i]);
        float pixelWidth = dot(abs(direction), texelScale) * (orthographic ? 1.0 : min(depth, neighborDepth));
        if (id != otherId) {
          edge = abs(delta) > pixelWidth ? delta > 0.0 : id > otherId;
        } else if (data.a < .5) {
          vec3 nearby = normalize(otherSurface.rgb * 2. - 1.);
          float slope = abs(dot(n.xy, direction)) / max(abs(n.z), .15);
          float jump = pixelWidth * (2.0 + slope);
          bool fold = abs(delta) <= jump && dot(n, nearby) < .63
            && dot(n - nearby, vec3(.38, -.67, .49)) > .10;
          edge = delta > jump || fold;
        }
      }
    }
    if (edge) {
      gl_FragColor = vec4(outlineColor, 1.);
      return;
    }
    vec3 c = texelFetch(sceneColor, xy, 0).rgb;
    ivec3 cell = ivec3(round(clamp(c, 0., 1.) * 31.));
    vec3 entry = texelFetch(lookup, ivec2(cell.r, cell.g + cell.b * 32), 0).rgb;
    float swatch = mix(entry.r, entry.g, step(threshold(gl_FragCoord.xy), entry.b));
    gl_FragColor = texelFetch(swatches, ivec2(int(round(swatch * 255.)), 0), 0);
  }
`;

function outlineIds() {
  const ranges = new WeakMap();
  const anonymousGroups = new WeakMap();
  const namedGroups = new Map();
  let nextId = 1;

  function reserve(count) {
    const start = nextId;
    if (start + count > 0x1000000) throw new RangeError('Outline IDs exceeded the 24-bit geometry buffer.');
    nextId = start + count;
    return start;
  }

  function groupOf(object) {
    for (let node = object; node; node = node.parent) {
      if (outlineGroups.has(node)) return outlineGroups.get(node);
    }
  }

  function idFor(object, group) {
    if (group !== undefined) {
      const groups = group !== null && (typeof group === 'object' || typeof group === 'function')
        ? anonymousGroups : namedGroups;
      if (!groups.has(group)) groups.set(group, reserve(1));
      return groups.get(group);
    }
    const count = Math.max(1, object.instanceMatrix?.count ?? 1);
    let range = ranges.get(object);
    if (!range || range.count < count) {
      range = { start: reserve(count), count };
      ranges.set(object, range);
    }
    return range.start;
  }

  return { groupOf, idFor };
}

function outlineMaterial(colorDepth, ids) {
  const { vertexShader, fragmentShader } = THREE.ShaderLib.normal;
  const material = new THREE.ShaderMaterial({
    glslVersion: THREE.GLSL3,
    vertexShader: `
      uniform highp int baseId;
      uniform bool shared;
      in vec3 outlineCrease;
      out vec3 creaseDistance;
      flat out highp int objectId;
      ${vertexShader.replace('void main() {', `void main() {
        creaseDistance = outlineCrease;
        objectId = baseId;
        #ifdef USE_INSTANCING
          if (!shared) objectId += gl_InstanceID;
        #endif
      `)}
    `,
    fragmentShader: `
      uniform bool shared;
      in vec3 creaseDistance;
      uniform int sourceSide;
      uniform bool sourceWritesDepth;
      uniform bool depthOffset;
      uniform sampler2D drawnDepth;
      flat in highp int objectId;
      layout(location = 0) out vec4 normalAndId;
      layout(location = 1) out vec4 outlineData;
      ${fragmentShader.replace(/gl_FragColor = [^]*?(?=\}\s*$)/, `
        if (!sourceWritesDepth || (sourceSide == ${THREE.FrontSide} && !gl_FrontFacing)
            || (sourceSide == ${THREE.BackSide} && gl_FrontFacing)) discard;
        float visibleDepth = texelFetch(drawnDepth, ivec2(gl_FragCoord.xy), 0).r;
        if (!depthOffset && abs(visibleDepth - gl_FragCoord.z) > 2.0 / 16777215.0) discard;
        vec3 dx = dFdx(creaseDistance);
        vec3 dy = dFdy(creaseDistance);
        vec3 pixelDistance = creaseDistance / max(sqrt(dx * dx + dy * dy), vec3(.00001));
        vec3 inward = mix(dy, dx, step(vec3(.00001), abs(dx)));
        vec3 limit = vec3(.499) + .002 * step(vec3(.00001), inward);
        float crease = float(any(lessThan(pixelDistance, limit)));
        normalAndId = vec4(normalize(normal) * .5 + .5, float(objectId & 255) / 255.0);
        outlineData = vec4(crease, float((objectId >> 8) & 255) / 255.0,
          float(objectId >> 16) / 255.0, shared ? 1.0 : 0.0);
      `)}
    `,
    uniforms: {
      baseId: { value: 0 }, shared: { value: false },
      sourceSide: { value: THREE.FrontSide }, sourceWritesDepth: { value: true },
      drawnDepth: { value: colorDepth }, depthOffset: { value: false },
    },
    side: THREE.DoubleSide,
    blending: THREE.NoBlending,
  });
  material.defaultAttributeValues.outlineCrease = [1, 1, 1];
  material.onBeforeRender = (_renderer, _scene, _camera, _geometry, object, group) => {
    const outlineGroup = ids.groupOf(object);
    material.uniforms.baseId.value = ids.idFor(object, outlineGroup);
    material.uniforms.shared.value = outlineGroup !== undefined;
    const source = Array.isArray(object.material) ? object.material[group?.materialIndex] : object.material;
    material.uniforms.sourceSide.value = source.side;
    material.uniforms.sourceWritesDepth.value = source.depthWrite;
    material.uniforms.depthOffset.value = source.polygonOffset;
    material.polygonOffset = source.polygonOffset;
    material.polygonOffsetFactor = source.polygonOffsetFactor;
    material.polygonOffsetUnits = source.polygonOffsetUnits;
    material.uniformsNeedUpdate = true;
  };
  return material;
}

/** Layer 1 draws color-only detail. Its depth-writing surfaces still mask outlines. */
export function createPixelRenderer(scene, camera, {
  palette = color, backgroundShader = backgroundFragment, backgroundUniforms = {},
} = {}) {
  const renderer = new THREE.WebGLRenderer({
    antialias: false,
    alpha: false,
    preserveDrawingBuffer: true,
    powerPreference: 'high-performance',
  });
  renderer.setSize(WIDTH, HEIGHT, false);
  renderer.autoClear = false;
  const gl = renderer.getContext();
  gl.disable(gl.DITHER);
  const targetOptions = {
    minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter,
    generateMipmaps: false, samples: 0, format: THREE.RGBAFormat,
    type: THREE.UnsignedByteType, colorSpace: THREE.NoColorSpace,
  };
  const sceneColor = new THREE.WebGLRenderTarget(WIDTH, HEIGHT, targetOptions);
  const geometry = new THREE.WebGLRenderTarget(WIDTH, HEIGHT, { ...targetOptions, count: 2 });
  for (const target of [sceneColor, geometry]) {
    target.depthTexture = new THREE.DepthTexture(WIDTH, HEIGHT, THREE.UnsignedIntType,
      undefined, undefined, undefined, THREE.NearestFilter, THREE.NearestFilter);
  }
  const ids = outlineIds();
  const normals = outlineMaterial(sceneColor.depthTexture, ids);
  const screenCamera = new THREE.Camera();

  const background = flatPass(backgroundShader, backgroundUniforms);
  const uniforms = {
    sceneColor: { value: sceneColor.texture },
    colorDepth: { value: sceneColor.depthTexture },
    sceneNormal: { value: geometry.texture },
    outlineData: { value: geometry.textures[1] },
    sceneDepth: { value: geometry.depthTexture },
    dimensions: { value: new THREE.Vector2(WIDTH, HEIGHT) },
    nearPlane: { value: camera.near },
    farPlane: { value: camera.far },
    outlineColor: { value: new THREE.Vector3(...rgb(palette.ink).map(value => value / 255)) },
    orthographic: { value: camera.isOrthographicCamera === true },
    texelScale: { value: new THREE.Vector2() },
    ...paletteLookup(palette),
  };
  const stylize = flatPass(stylizeFragment, uniforms);

  function draw() {
    const layers = camera.layers.mask, override = scene.overrideMaterial;
    // Use scene order for coplanar tie breaks, even when frames are sampled out of order.
    scene.traverse(object => {
      if (object.geometry && object.layers.test(camera.layers)) ids.idFor(object, ids.groupOf(object));
    });
    try {
      renderer.setRenderTarget(sceneColor);
      renderer.clear();
      renderer.render(background, screenCamera);
      camera.layers.enable(1);
      renderer.render(scene, camera);

      camera.layers.disable(1);
      renderer.setRenderTarget(geometry);
      renderer.clear();
      scene.overrideMaterial = normals;
      renderer.render(scene, camera);
    } finally {
      scene.overrideMaterial = override;
      camera.layers.mask = layers;
      renderer.setRenderTarget(null);
    }
    uniforms.nearPlane.value = camera.near;
    uniforms.farPlane.value = camera.far;
    uniforms.texelScale.value.set(2 / (WIDTH * camera.projectionMatrix.elements[0]),
      2 / (HEIGHT * camera.projectionMatrix.elements[5]));
    renderer.render(stylize, screenCamera);
  }
  return { draw, canvas: renderer.domElement };
}

