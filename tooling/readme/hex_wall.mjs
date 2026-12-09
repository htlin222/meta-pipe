// Composes the README hex wall from the OFFICIAL logos of the packages meta-pipe uses.
// Logos are downloaded from their upstream sources and placed unmodified; packages without
// an official hex sticker (R, pandas, Biopython, uv) get their official mark on a plain hex tile.
//   node tooling/readme/hex_wall.mjs   -> docs/assets/readme/hex-wall.png (transparent, 1800 px, pngquant)
import { createRequire } from 'node:module';
import { writeFileSync, statSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { execSync, spawnSync } from 'node:child_process';

// playwright is installed globally in many environments; resolve it from there if needed
const req = createRequire(import.meta.url);
let pw;
try { pw = req('playwright'); } catch { pw = req(resolve(execSync('npm root -g').toString().trim(), 'playwright')); }

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const OUT = resolve(ROOT, 'docs/assets/readme/hex-wall.png');

const RS = (p) => `https://raw.githubusercontent.com/rstudio/hex-stickers/main/PNG/${p}.png`;
// key: [source URL, tile?]  tile = { bg, scale } for marks that are not hex stickers
const LOGOS = {
  quarto: [RS('quarto')],
  rmarkdown: [RS('rmarkdown')],
  R: ['https://www.r-project.org/logo/Rlogo.svg', { bg: '#ffffff', border: '#d0d7e2', scale: 0.56 }],
  knitr: [RS('knitr')],
  renv: [RS('renv')],
  readr: [RS('readr')],
  tidyr: [RS('tidyr')],
  dplyr: [RS('dplyr')],
  ggplot2: [RS('ggplot2')],
  patchwork: ['https://patchwork.data-imaginist.com/logo.svg'],
  ggrepel: ['https://ggrepel.slowkow.com/logo.svg'],
  stringr: [RS('stringr')],
  scales: [RS('scales')],
  gt: [RS('gt')],
  tidyverse: [RS('tidyverse')],
  gtsummary: ['https://www.danieldsjoberg.com/gtsummary/logo.png'],
  flextable: ['https://davidgohel.github.io/flextable/logo.png'],
  openxlsx: ['https://raw.githubusercontent.com/ycphs/openxlsx/master/man/figures/logo.png'],
  writexl: ['https://docs.ropensci.org/writexl/logo.png'],
  optparse: ['https://raw.githubusercontent.com/trevorld/r-optparse/master/man/figures/logo.png'],
  multinma: ['https://dmphillippo.github.io/multinma/logo.svg'],
  pandas: ['https://pandas.pydata.org/static/img/pandas_mark.svg', { bg: '#ffffff', border: '#d0d7e2', scale: 0.42 }],
  biopython: ['https://biopython.org/assets/images/biopython_logo_white.png', { bg: '#1f3b57', border: '#3d5a78', scale: 0.78 }],
  uv: ['https://astral.sh/static/SVG/UV.svg', { bg: '#261230', border: '#4a2a5a', scale: 0.8 }],
};

// 5 / 6 / 7 / 6 honeycomb
const ROWS = [
  ['quarto', 'rmarkdown', 'R', 'knitr', 'renv'],
  ['readr', 'tidyr', 'dplyr', 'ggplot2', 'patchwork', 'ggrepel'],
  ['stringr', 'scales', 'gt', 'tidyverse', 'gtsummary', 'flextable', 'openxlsx'],
  ['writexl', 'optparse', 'multinma', 'pandas', 'biopython', 'uv'],
];

// OUT_W: the README shows the wall at width="900", so 1800 px (2x for retina) is all it needs.
const W = 180, H = W * 2 / Math.sqrt(3), GAP = 10, PAD = 24, OUT_W = 1800;
const colStep = W + GAP, rowStep = (H + GAP * 1.1547) * 0.75;
const width = Math.round(7 * colStep - GAP + PAD * 2);
const height = Math.round(H + 3 * rowStep + PAD * 2);
const SCALE = OUT_W / width;

const slots = [];
ROWS.forEach((row, r) => {
  const x0 = width / 2 - ((row.length - 1) * colStep) / 2;
  row.forEach((key, k) => slots.push({ key, cx: x0 + k * colStep, cy: PAD + H / 2 + r * rowStep }));
});

// download as data URLs (keeps the canvas untainted)
const data = {};
for (const [key, [url]] of Object.entries(LOGOS)) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${key}: HTTP ${res.status} ${url}`);
  let buf = Buffer.from(await res.arrayBuffer());
  const isSvg = url.endsWith('.svg');
  if (isSvg) {
    // give the SVG a fixed pixel size (from its viewBox) so it rasterises sharply
    let s = buf.toString('utf8');
    const vb = s.match(/viewBox=['"]\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)/);
    if (vb) {
      const k = 1200 / Math.max(+vb[1], +vb[2]);
      s = s.replace(/<svg\b([^>]*)>/, (m, attrs) => {
        attrs = attrs.replace(/\s(width|height)=(['"])[^'"]*\2/g, '');
        return `<svg${attrs} width="${(+vb[1] * k).toFixed(0)}" height="${(+vb[2] * k).toFixed(0)}">`;
      });
    }
    buf = Buffer.from(s);
  }
  data[key] = `data:${isSvg ? 'image/svg+xml' : 'image/png'};base64,${buf.toString('base64')}`;
}

const browser = await pw.chromium.launch();
const page = await browser.newPage();
const png = await page.evaluate(async ({ slots, data, tiles, W, H, width, height, SCALE }) => {
  const load = (src) => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = src; });
  // bounding box of non-transparent pixels, so square PNGs with empty margins fill the slot
  const bbox = (img) => {
    const w = img.naturalWidth || 1000, h = img.naturalHeight || 1000;
    const c = new OffscreenCanvas(w, h), x = c.getContext('2d');
    x.drawImage(img, 0, 0, w, h);
    const a = x.getImageData(0, 0, w, h).data;
    let x0 = w, y0 = h, x1 = 0, y1 = 0;
    for (let y = 0; y < h; y++) for (let i = 0; i < w; i++) if (a[(y * w + i) * 4 + 3] > 8) {
      if (i < x0) x0 = i; if (i > x1) x1 = i; if (y < y0) y0 = y; if (y > y1) y1 = y;
    }
    return { w, h, sx: x0, sy: y0, sw: x1 - x0 + 1, sh: y1 - y0 + 1 };
  };
  const hex = (ctx, cx, cy, w, h) => {
    ctx.beginPath();
    [[0, -h / 2], [w / 2, -h / 4], [w / 2, h / 4], [0, h / 2], [-w / 2, h / 4], [-w / 2, -h / 4]]
      .forEach(([x, y], i) => (i ? ctx.lineTo(cx + x, cy + y) : ctx.moveTo(cx + x, cy + y)));
    ctx.closePath();
  };
  const cv = document.createElement('canvas');
  cv.width = width * SCALE; cv.height = height * SCALE;
  const ctx = cv.getContext('2d');
  ctx.scale(SCALE, SCALE);
  ctx.imageSmoothingQuality = 'high';
  for (const { key, cx, cy } of slots) {
    const img = await load(data[key]);
    const tile = tiles[key];
    ctx.save();
    ctx.shadowColor = 'rgba(0,0,0,.30)'; ctx.shadowBlur = 10; ctx.shadowOffsetY = 4;
    if (tile) {
      hex(ctx, cx, cy, W, H); ctx.fillStyle = tile.border; ctx.fill();
      ctx.shadowColor = 'transparent';
      hex(ctx, cx, cy, W - 9, H - 10.4); ctx.fillStyle = tile.bg; ctx.fill(); ctx.clip();
      const b = bbox(img), s = (W * tile.scale) / Math.max(b.sw, b.sh * 0.9);
      const dw = b.sw * s, dh = b.sh * s;
      ctx.drawImage(img, b.sx, b.sy, b.sw, b.sh, cx - dw / 2, cy - dh / 2, dw, dh);
    } else {
      const b = bbox(img);
      ctx.drawImage(img, b.sx, b.sy, b.sw, b.sh, cx - W / 2, cy - H / 2, W, H);
    }
    ctx.restore();
  }
  return cv.toDataURL('image/png');
}, { slots, data, tiles: Object.fromEntries(Object.entries(LOGOS).map(([k, v]) => [k, v[1] || null])), W, H, width, height, SCALE });
await browser.close();

writeFileSync(OUT, Buffer.from(png.split(',')[1], 'base64'));
// Palette-compress (keeps transparency): ~1 MB -> ~300 KB. Without pngquant the file is still valid, just big.
const q = spawnSync('pngquant', ['--quality=70-90', '--strip', '--force', '--output', OUT, OUT], { stdio: 'inherit' });
if (q.error || q.status !== 0) console.warn('pngquant missing or failed: install it and re-run, the uncompressed PNG is too big for the README');
console.log(`wrote ${OUT} (${Math.round(width * SCALE)}x${Math.round(height * SCALE)}, ${(statSync(OUT).size / 1024).toFixed(0)} KB)`);
