import * as THREE from 'three';

const BAYER_GLSL = `
float threshold(vec2 pixel) {
  ivec2 grid = ivec2(mod(floor(pixel), 4.0));
  int v[16] = int[16](0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5);
  return (float(v[grid.y * 4 + grid.x]) + .5) / 16.0;
}
`;

function makeNearestTexture(
  width: number,
  height: number,
  drawFn: (ctx: CanvasRenderingContext2D, w: number, h: number) => void,
  repeatX = 1,
  repeatY = 1,
): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = width;
  c.height = height;
  const ctx = c.getContext('2d');
  if (ctx) {
    ctx.imageSmoothingEnabled = false;
    drawFn(ctx, width, height);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.minFilter = THREE.NearestFilter;
  tex.magFilter = THREE.NearestFilter;
  tex.generateMipmaps = false;
  if (repeatX !== 1 || repeatY !== 1) {
    tex.wrapS = THREE.RepeatWrapping;
    tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(repeatX, repeatY);
  }
  tex.needsUpdate = true;
  return tex;
}

/** Deterministic pseudo-random helper so pixel dither textures never shimmer or change between runs. */
function hash2d(x: number, y: number, seed = 17): number {
  const n = Math.sin(x * 127.1 + y * 311.7 + seed * 74.7) * 43758.5453;
  return n - Math.floor(n);
}

/**
 * 3-band Bayer cel-shaded material backed by a crisp NearestFilter pixel CanvasTexture.
 * Works seamlessly on Layer 0 solids so textured food gets both directional pixel shading and 1px ink outlines.
 */
export function texturedPaint(map: THREE.Texture, tintHex = '#ffffff'): THREE.ShaderMaterial {
  const v = Number.parseInt(tintHex.replace('#', ''), 16);
  const tint = new THREE.Vector3(((v >> 16) & 255) / 255, ((v >> 8) & 255) / 255, (v & 255) / 255);
  return new THREE.ShaderMaterial({
    uniforms: {
      map: { value: map },
      tint: { value: tint },
    },
    vertexShader: `
      varying vec3 worldNormal;
      varying vec2 vUv;
      void main() {
        vUv = uv;
        worldNormal = normalize((vec4(normalMatrix * normal, 0.) * viewMatrix).xyz);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
      }
    `,
    fragmentShader: `
      uniform sampler2D map;
      uniform vec3 tint;
      varying vec3 worldNormal;
      varying vec2 vUv;
      ${BAYER_GLSL}
      void main() {
        vec3 base = texture2D(map, vUv).rgb * tint;
        vec3 n = normalize(worldNormal);
        float light = max(0., dot(n, normalize(vec3(-.65, 1., .6))));
        float fill = max(0., dot(n, normalize(vec3(.8, .25, -.4))));
        float stepValue = clamp((light * .86 + fill * .23) * 3.45, 0., 3.);
        float band = floor(stepValue);
        float blend = clamp((fract(stepValue) - .40) * 3.65, 0., 1.);
        band += step(threshold(gl_FragCoord.xy), blend) * step(band, 2.);
        float brightness = .64 + .142 * band;
        vec3 lit = clamp(base * brightness + vec3(.02, .018, .032) * (1. - light), 0., 1.);
        gl_FragColor = vec4(lit, 1.);
      }
    `,
  });
}

/** Warm matte honey-tan maple kitchen countertop with subtle wood plank seams and pixel grain. */
export function makeCounterWoodTexture(): THREE.CanvasTexture {
  return makeNearestTexture(
    128,
    128,
    (ctx, w, h) => {
      ctx.fillStyle = '#c48d5d';
      ctx.fillRect(0, 0, w, h);
      // Subtle horizontal plank tone bands
      const bands = ['#c89161', '#be8656', '#cc9665', '#c18959'];
      for (let row = 0; row < 4; row++) {
        ctx.fillStyle = bands[row];
        ctx.fillRect(0, row * 32, w, 31);
        // Clean muted wood seam
        ctx.fillStyle = '#9a6640';
        ctx.fillRect(0, row * 32 + 31, w, 1);
      }
      // Subtle pixel wood grain flecks
      for (let y = 0; y < h; y += 2) {
        for (let x = 0; x < w; x += 4) {
          const r = hash2d(x, y, 3);
          if (r > 0.84) {
            ctx.fillStyle = '#d6a472';
            ctx.fillRect(x, y, 4, 1);
          } else if (r < 0.14) {
            ctx.fillStyle = '#ab7448';
            ctx.fillRect(x, y, 3, 1);
          }
        }
      }
    },
    5,
    4,
  );
}

/** Crisp architectural slate-teal ceramic tile backsplash matching the Deconstructia kitchen benchmark. */
export function makeBacksplashTileTexture(): THREE.CanvasTexture {
  return makeNearestTexture(
    96,
    96,
    (ctx, w, h) => {
      // Crisp dark slate-indigo grout
      ctx.fillStyle = '#1b1f34';
      ctx.fillRect(0, 0, w, h);
      const cols = 4;
      const rows = 4;
      const tw = w / cols;
      const th = h / rows;
      const shades = ['#3c5b63', '#42646b', '#38545c', '#476c72'];
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          const idx = Math.floor(hash2d(c, r, 11) * shades.length);
          ctx.fillStyle = shades[idx];
          ctx.fillRect(c * tw + 1, r * th + 1, tw - 2, th - 2);
          // Subtle top glaze bevel
          ctx.fillStyle = '#537b80';
          ctx.fillRect(c * tw + 1, r * th + 1, tw - 2, 2);
          // Subtle bottom shadow inside tile
          ctx.fillStyle = '#2d454d';
          ctx.fillRect(c * tw + 1, (r + 1) * th - 2, tw - 2, 1);
        }
      }
    },
    4,
    2,
  );
}

/** Architectural slate-blue upper kitchen cabinet doors with recessed panel trim and steel pulls. */
export function makeCabinetDoorTexture(): THREE.CanvasTexture {
  return makeNearestTexture(
    128,
    64,
    (ctx, w, h) => {
      ctx.fillStyle = '#1b1d33';
      ctx.fillRect(0, 0, w, h);
      const doors = 3;
      const dw = Math.floor(w / doors);
      for (let i = 0; i < doors; i++) {
        const x = i * dw;
        // Cabinet door outer frame
        ctx.fillStyle = '#445869';
        ctx.fillRect(x + 2, 2, dw - 4, h - 4);
        // Subtle bevel highlight top/left
        ctx.fillStyle = '#587185';
        ctx.fillRect(x + 2, 2, dw - 4, 2);
        // Recessed shaker panel
        ctx.fillStyle = '#364857';
        ctx.fillRect(x + 6, 7, dw - 12, h - 14);
        // Bottom metallic pull handle
        ctx.fillStyle = '#8799b2';
        ctx.fillRect(x + Math.floor(dw * 0.5) - 6, h - 10, 12, 3);
      }
    },
    2,
    1,
  );
}

/** Rich speckled fudgy chocolate gateau crumb texture for cakes and slices. */
export function makeCakeCrumbTexture(): THREE.CanvasTexture {
  return makeNearestTexture(64, 64, (ctx, w, h) => {
    ctx.fillStyle = '#6c3b2c';
    ctx.fillRect(0, 0, w, h);
    for (let y = 0; y < h; y += 2) {
      for (let x = 0; x < w; x += 2) {
        const r = hash2d(x, y, 29);
        if (r < 0.24) {
          ctx.fillStyle = '#4c281f';
          ctx.fillRect(x, y, 2, 2);
        } else if (r > 0.78) {
          ctx.fillStyle = '#8d533c';
          ctx.fillRect(x, y, 2, 2);
        } else if (r > 0.68 && r <= 0.78) {
          ctx.fillStyle = '#5a3024';
          ctx.fillRect(x, y, 2, 2);
        }
      }
    }
  });
}

/** Authentic Japanese powdered-sugar snow dithered over rich dark chocolate crust. */
export function makeFrostedSugarTexture(): THREE.CanvasTexture {
  return makeNearestTexture(64, 64, (ctx, w, h) => {
    ctx.fillStyle = '#522e24';
    ctx.fillRect(0, 0, w, h);
    const cx = w * 0.5;
    const cy = h * 0.5;
    for (let y = 0; y < h; y += 2) {
      for (let x = 0; x < w; x += 2) {
        const d = Math.hypot(x - cx, y - cy) / (w * 0.5);
        const r = hash2d(x, y, 41);
        const snowChance = Math.max(0, 1.05 - d * 0.82);
        if (r < snowChance * 0.72) {
          ctx.fillStyle = '#faf4e6';
          ctx.fillRect(x, y, 2, 2);
        } else if (r < snowChance * 0.90) {
          ctx.fillStyle = '#e5d8c3';
          ctx.fillRect(x, y, 2, 2);
        } else if (r > 0.84) {
          ctx.fillStyle = '#744231';
          ctx.fillRect(x, y, 2, 2);
        }
      }
    }
  });
}

/**
 * Multi-arm swirling chocolate ganache + cream + butter vortex (modeled directly on the
 * signature swirling yolk-sauce wok frames at 00:19-00:20 of the reference reel!).
 */
export function makeGanacheSwirlTexture(): THREE.CanvasTexture {
  return makeNearestTexture(96, 96, (ctx, w, h) => {
    const cx = w * 0.5;
    const cy = h * 0.5;
    const maxR = w * 0.49;

    ctx.fillStyle = '#623526';
    ctx.fillRect(0, 0, w, h);

    for (let y = 0; y < h; y += 2) {
      for (let x = 0; x < w; x += 2) {
        const dx = x - cx;
        const dy = y - cy;
        const dist = Math.hypot(dx, dy);
        if (dist > maxR) continue;
        const normR = dist / maxR;
        const ang = Math.atan2(dy, dx);
        const spiral = Math.sin(ang * 3 + normR * 12.5);
        const spiralThin = Math.sin(ang * 2 + normR * 9.5 + 1.2);
        const n = hash2d(x, y, 57);

        let col = '#6d3b2b';
        if (normR > 0.85) {
          // Outer rich dark cocoa sheen ring
          col = n > 0.55 ? '#8a5039' : '#4a261d';
        } else if (spiralThin > 0.82 && normR > 0.10 && normR < 0.78) {
          // Crisp bright cream-gold swirl ribbon (like the white swirl arc in 00:19!)
          col = '#f8e9be';
        } else if (spiral > 0.42) {
          col = n > 0.72 ? '#b4744c' : '#965c42';
        } else if (spiral < -0.45) {
          col = '#4c271e';
        } else if (n > 0.86) {
          // Glossy butter/sugar foam flecks
          col = '#f2d382';
        }
        ctx.fillStyle = col;
        ctx.fillRect(x, y, 2, 2);
      }
    }
  });
}

/** Glossy melted golden-butter + rich cocoa bubbling surface texture for Step 01 melt. */
export function makeBubblingMeltTexture(): THREE.CanvasTexture {
  return makeNearestTexture(96, 96, (ctx, w, h) => {
    const cx = w * 0.5;
    const cy = h * 0.5;
    const maxR = w * 0.49;
    ctx.fillStyle = '#e6c368';
    ctx.fillRect(0, 0, w, h);

    for (let y = 0; y < h; y += 2) {
      for (let x = 0; x < w; x += 2) {
        const dx = x - cx;
        const dy = y - cy;
        const dist = Math.hypot(dx, dy);
        if (dist > maxR) continue;
        const normR = dist / maxR;
        const ang = Math.atan2(dy, dx);
        const wave = Math.sin(ang * 4 + normR * 8);
        const n = hash2d(x, y, 73);
        let col = '#eccb70';
        if (normR < 0.52 && wave > 0.15) {
          col = '#9d6242';
        } else if (n > 0.84) {
          col = '#fef5dd';
        } else if (n < 0.22) {
          col = '#d19b47';
        }
        ctx.fillStyle = col;
        ctx.fillRect(x, y, 2, 2);
      }
    }
  });
}

/** Warm maple cutting board top grain texture with subtle vertical/horizontal butcher-block strips. */
export function makeCuttingBoardTexture(): THREE.CanvasTexture {
  return makeNearestTexture(96, 64, (ctx, w, h) => {
    const strips = ['#dba26a', '#cf935c', '#e2ac75', '#d59960', '#ca8d57'];
    const stripH = Math.ceil(h / strips.length);
    for (let i = 0; i < strips.length; i++) {
      ctx.fillStyle = strips[i];
      ctx.fillRect(0, i * stripH, w, stripH);
      ctx.fillStyle = '#b47746';
      ctx.fillRect(0, (i + 1) * stripH - 1, w, 1);
    }
    for (let y = 0; y < h; y += 2) {
      for (let x = 0; x < w; x += 3) {
        const r = hash2d(x, y, 91);
        if (r > 0.86) {
          ctx.fillStyle = '#ebc08c';
          ctx.fillRect(x, y, 4, 1);
        } else if (r < 0.14) {
          ctx.fillStyle = '#ba7c49';
          ctx.fillRect(x, y, 3, 1);
        }
      }
    }
  });
}
