import { DEFAULT_PALETTE } from './pixel-renderer.mjs';

const encodedGlyphs = {
  '@': '0E11171D17100F', ',': '00000000000408', '+': '0004041F040400',
  '-': '0000001F000000', '/': '01010204081010', ':': '00040400040400',
  '.': '00000000000004', '!': '04040404040004', '?': '0E110102040004',
  '=': '00001F001F0000', "'": '04040800000000', ' ': '00000000000000',
  A: '0E11111F111111', B: '1E11111E11111E', C: '0F10101010100F',
  D: '1E11111111111E', E: '1F10101E10101F', F: '1F10101E101010',
  G: '0F10101711110F', H: '1111111F111111', I: '1F04040404041F',
  J: '0702020212120C', K: '11121418141211', L: '1010101010101F',
  M: '111B1515111111', N: '11191915131311', O: '0E11111111110E',
  P: '1E11111E101010', Q: '0E11111115120D', R: '1E11111E141211',
  S: '0F10100E01011E', T: '1F040404040404', U: '1111111111110E',
  V: '11111111110A04', W: '11111115151B11', X: '11110A040A1111',
  Y: '11110A04040404', Z: '1F01020408101F',
  0: '0E11131519110E', 1: '040C040404040E', 2: '0E11010204081F',
  3: '1E01010601011E', 4: '02060A121F0202', 5: '1F10101E01011E',
  6: '0E10101E11110E', 7: '1F010204080808', 8: '0E11110E11110E',
  9: '0E11110F01010E',
};

const glyphs = Object.fromEntries(
  Object.entries(encodedGlyphs).map(([key, str]) => [
    key,
    str.match(/../g).map(byte => Number.parseInt(byte, 16)),
  ]),
);

export function rect(ctx, x, y, w, h, fill) {
  ctx.fillStyle = fill;
  ctx.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h));
}

export function textWidth(text, size = 1, gap = size) {
  return Math.max(0, text.length * (5 * size + gap) - gap);
}

export function drawText(ctx, text, x, y, {
  size = 1,
  gap = size,
  fill = DEFAULT_PALETTE.ink,
  bold = false,
  italic = false,
} = {}) {
  for (const [index, char] of Array.from(text).entries()) {
    const rows = glyphs[char] ?? glyphs[char.toUpperCase()] ?? glyphs['?'];
    for (let row = 0; row < 7; row++) {
      const italicShift = italic ? Math.floor(((6 - row) * size) / 2.3) : 0;
      for (let column = 0; column < 5; column++) {
        if (rows[row] & (16 >> column)) {
          const left = x + index * (5 * size + gap) + column * size + italicShift;
          rect(ctx, left, y + row * size, size + Number(bold), size, fill);
        }
      }
    }
  }
}

export function centered(ctx, text, x, y, options = {}) {
  const size = options.size ?? 1;
  drawText(ctx, text, x - Math.floor(textWidth(text, size, options.gap) / 2), y, options);
}

export function surround(ctx, x, y, w, h, face, edge, gleam = edge) {
  rect(ctx, x + 2, y + 3, w, h, DEFAULT_PALETTE.ink);
  rect(ctx, x, y + 1, w, h - 2, DEFAULT_PALETTE.ink);
  rect(ctx, x + 1, y, w - 2, h, DEFAULT_PALETTE.ink);
  rect(ctx, x + 1, y + 1, w - 2, h - 2, edge);
  rect(ctx, x + 2, y + 2, w - 4, h - 4, face);
  rect(ctx, x + 2, y + 1, w - 4, 1, gleam);
}

export function hazard(ctx, x, y, width, height, c = DEFAULT_PALETTE) {
  rect(ctx, x, y, width, height, c.ink);
  for (let row = 0; row < height; row++) {
    for (let col = 0; col < width; col++) {
      if ((col + row) % 8 < 3) rect(ctx, x + col, y + row, 1, 1, c.gold);
    }
  }
}

/**
 * Compact top HUD (~58px tall at 270x480) staying strictly under the 13% height ceiling.
 */
export function drawCompactHud(ctx, {
  stepLabel,
  title,
  sub = '',
  stageIndex = 0,
  totalStages = 8,
  palette = DEFAULT_PALETTE,
  width = 270,
}) {
  const stepBoxW = 68;
  const barLeft = 84;
  const barW = width - barLeft - 12;
  surround(ctx, 12, 8, stepBoxW, 14, palette.ink, palette.ink, palette.teal);
  centered(ctx, stepLabel, 12 + stepBoxW / 2, 11, { fill: palette.ivory });

  surround(ctx, barLeft, 8, barW, 14, palette.ink, palette.ink, palette.teal);
  const segStep = (barW - 14) / Math.max(1, totalStages);
  const segW = Math.max(4, Math.floor(segStep - 4));
  for (let i = 0; i < totalStages; i++) {
    rect(
      ctx,
      barLeft + 7 + i * segStep,
      i === stageIndex ? 12 : 13,
      segW,
      i === stageIndex ? 6 : 4,
      i === stageIndex ? palette.gold : i < stageIndex ? palette.teal : palette.slate,
    );
  }

  surround(ctx, 12, 24, width - 24, 20, palette.paper, palette.ink, palette.tan);
  hazard(ctx, 15, 27, 8, 14, palette);
  hazard(ctx, width - 23, 27, 8, 14, palette);
  centered(ctx, title, width / 2, 27, { size: 2, fill: palette.ink, bold: true });

  if (sub) {
    surround(ctx, 18, 45, width - 36, 13, palette.ink, palette.ink, palette.tan);
    centered(ctx, sub, width / 2, 48, { fill: palette.ivory });
  }
}

export function drawContactCaption(ctx, bar, seconds, x, y, fill = DEFAULT_PALETTE.lemon) {
  drawText(ctx, `BAR ${String(bar).padStart(2, '0')}  /  ${seconds.toFixed(2)} S`, x, y, { fill });
}
