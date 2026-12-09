import * as THREE from 'three';

export const HANDLE = '@deconstructia';
const AVATAR = '/refs/watermark/Avatar.png';

// Compact lowercase lettering stays distinct at the reel's internal resolution.
const GLYPHS = {
  '@':['01110','10001','10111','10101','10111','10000','01110'],
  d:['001','001','111','101','101','111','000'],
  e:['000','000','111','101','110','111','000'],
  c:['000','000','111','100','100','111','000'],
  o:['000','000','111','101','101','111','000'],
  n:['000','000','110','101','101','101','000'],
  s:['000','000','111','100','011','111','000'],
  t:['010','010','111','010','010','011','000'],
  r:['000','000','111','101','100','100','000'],
  u:['000','000','101','101','101','111','000'],
  i:['010','000','110','010','010','111','000'],
  a:['000','000','111','001','111','111','000'],
};
export const HANDLE_WIDTH = [...HANDLE].reduce((width, letter) => width + GLYPHS[letter][0].length + 1, -1);
const TREATMENTS = {
  metal: {ink:'#fef5dd', body:'#1b1a33', edge:'#db9c68', light:'#fcdb61'},
  wall: {ink:'#fef5dd', shadow:'#1b1a33', edge:'#db9c68', light:'#fcdb61'},
  concrete: {ink:'#25283c'},
  rug: {ink:'#eed0a0'},
  red: {ink:'#fef5dd', body:'#683747', edge:'#c45244', light:'#fda66a'},
};

export function drawHandle(ctx, x, y, fill, scale = 1) {
  ctx.fillStyle = fill;
  for (const letter of HANDLE) {
    const rows = GLYPHS[letter];
    rows.forEach((row, dy) => {
      for (let dx = 0; dx < row.length; dx++) {
        if (row[dx] === '1') ctx.fillRect(x + dx * scale, y + dy * scale, scale, scale);
      }
    });
    x += (rows[0].length + 1) * scale;
  }
}

export function drawAvatar(ctx, image, x, y, size) {
  // The helmet and face are the identifying part of the supplied square avatar.
  const side = Math.min(image.naturalWidth, image.naturalHeight);
  const crop = Math.round(side * .53);
  ctx.drawImage(image, Math.round(side * .255), Math.round(side * .115), crop, crop, x, y, size, size);
}

function rasterize(image, variant, treatment) {
  if (variant === 'stacked') {
    const textScale = 3;
    const textWidth = HANDLE_WIDTH * textScale;
    const textHeight = 7 * textScale;
    const iconSize = 72;
    const padX = 8;
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(textWidth, iconSize + 12) + padX * 2;
    canvas.height = iconSize + textHeight + 19;
    const iconX = Math.floor((canvas.width - iconSize) / 2);
    const iconY = 4;
    const textX = Math.floor((canvas.width - textWidth) / 2);
    const textY = iconY + iconSize + 9;
    const ctx = canvas.getContext('2d');
    ctx.imageSmoothingEnabled = false;

    if (treatment.body) {
      ctx.fillStyle = treatment.edge;
      ctx.fillRect(0, 2, canvas.width, canvas.height - 4);
      ctx.fillRect(2, 0, canvas.width - 4, canvas.height);
      ctx.fillStyle = treatment.body;
      ctx.fillRect(4, 4, canvas.width - 8, canvas.height - 8);
      ctx.fillStyle = treatment.light;
      ctx.fillRect(4, 2, canvas.width - 8, 2);
    } else if (treatment.shadow) {
      // Bold wall-sized framed avatar above + crisp dark ink backing strip behind 3x pixel-art handle below
      ctx.fillStyle = treatment.shadow;
      ctx.fillRect(iconX - 4, iconY - 4, iconSize + 8, iconSize + 8);
      ctx.fillStyle = treatment.edge;
      ctx.fillRect(iconX - 2, iconY - 2, iconSize + 4, iconSize + 4);
      ctx.fillStyle = treatment.light;
      ctx.fillRect(iconX - 2, iconY - 2, iconSize + 4, 2);
      ctx.fillStyle = treatment.shadow;
      ctx.fillRect(textX - 6, textY - 3, textWidth + 12, textHeight + 6);
    }

    drawAvatar(ctx, image, iconX, iconY, iconSize);
    if (treatment.shadow) {
      drawHandle(ctx, textX + 2, textY + 2, treatment.shadow, textScale);
    }
    drawHandle(ctx, textX, textY, treatment.ink, textScale);
    return {
      canvas,
      handleAnchor: new THREE.Vector2(
        0,
        (canvas.height / 2 - (textY + textHeight * 0.5)) / canvas.width,
      ),
    };
  }

  const icon = variant !== 'handle';
  const text = variant !== 'avatar';
  const textWidth = HANDLE_WIDTH;
  const iconWidth = 14;
  const canvas = document.createElement('canvas');
  canvas.width = (icon ? iconWidth + (text ? 4 : 0) : 0) + (text ? textWidth : 0) + 6;
  canvas.height = icon ? 20 : 13;
  const textX = icon ? iconWidth + 7 : 3;
  const textY = Math.floor((canvas.height - 7) / 2);
  const ctx = canvas.getContext('2d');
  ctx.imageSmoothingEnabled = false;

  if (treatment.body) {
    ctx.fillStyle = treatment.edge;
    ctx.fillRect(0, 1, canvas.width, canvas.height - 2);
    ctx.fillRect(1, 0, canvas.width - 2, canvas.height);
    ctx.fillStyle = treatment.body;
    ctx.fillRect(2, 2, canvas.width - 4, canvas.height - 4);
    ctx.fillStyle = treatment.light;
    ctx.fillRect(2, 1, canvas.width - 4, 1);
  }
  if (icon) drawAvatar(ctx, image, 3, 3, iconWidth);
  if (text) drawHandle(ctx, textX, textY, treatment.ink);
  return {
    canvas,
    handleAnchor:text ? new THREE.Vector2(
      (textX + HANDLE_WIDTH / 2 - canvas.width / 2) / canvas.width,
      (canvas.height / 2 - Math.max(2, textY - 4)) / canvas.width) : null,
  };
}

function makeMaterial(canvas) {
  const texture = new THREE.CanvasTexture(canvas);
  texture.minFilter = THREE.NearestFilter;
  texture.magFilter = THREE.NearestFilter;
  texture.generateMipmaps = false;
  // The scene pass and its palette lookup both use authored RGB values.
  return new THREE.ShaderMaterial({
    uniforms: { artwork: {value:texture} },
    vertexShader: `
      varying vec2 artworkUv;
      void main() {
        artworkUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: `
      uniform sampler2D artwork;
      varying vec2 artworkUv;
      void main() {
        vec4 pixel = texture2D(artwork, artworkUv);
        if (pixel.a < 0.5) discard;
        gl_FragColor = vec4(pixel.rgb, 1.0);
      }`,
  });
}

export async function loadVideoBranding(path = AVATAR) {
  const image = new Image();
  image.src = path;
  try {
    await image.decode();
  } catch (error) {
    throw new Error(`Could not load the Deconstructia avatar at ${path}.`, {cause:error});
  }

  const graphics = new Map();
  return {
    image,
    makePlate({width, variant = 'full', surface = 'metal'}) {
      if (!Number.isFinite(width) || width <= 0) throw new RangeError('A positive brand plate width is required.');
      if (!['full','handle','avatar','stacked'].includes(variant) || !Object.hasOwn(TREATMENTS,surface)) {
        throw new RangeError(`Unsupported watermark treatment: ${variant}/${surface}.`);
      }
      const key = `${variant}/${surface}`;
      if (!graphics.has(key)) {
        const {canvas, handleAnchor} = rasterize(image, variant, TREATMENTS[surface]);
        graphics.set(key, {
          heightRatio:canvas.height / canvas.width,
          handleAnchor,
          material:makeMaterial(canvas),
        });
      }
      const graphic = graphics.get(key);
      const mesh = new THREE.Mesh(new THREE.PlaneGeometry(width, width * graphic.heightRatio), graphic.material);
      mesh.name = `Deconstructia ${variant} ${surface}`;
      mesh.layers.set(1);
      if (graphic.handleAnchor) {
        mesh.userData.handleAnchor = new THREE.Vector3(
          graphic.handleAnchor.x * width, graphic.handleAnchor.y * width, .003);
      }
      return mesh;
    },
  };
}
