---
name: readme-hex-wall
description: Build or update the README hex-sticker wall (docs/assets/readme/hex-wall.png) from the OFFICIAL logos of the packages meta-pipe uses. Use when the user asks for a hex wall, package-logo banner, sticker grid or "built with" image for the README, or wants to add/remove a package from it.
---

# README hex wall

`docs/assets/readme/hex-wall.png` is a landscape, transparent-background honeycomb of the logos of the
packages the pipeline is built on. `tooling/readme/hex_wall.mjs` downloads every logo and composes it.

## Rules (non-negotiable)

1. **Official logos only. Never draw, redraw, recolour or "recreate" a logo yourself.** Download the file
   from the project's own source and place it unmodified (scaling and trimming empty margins are fine).
2. **Sources, in order of preference**
   - Posit hex stickers: `https://raw.githubusercontent.com/rstudio/hex-stickers/main/PNG/<pkg>.png`
   - The package's pkgdown site: `https://<site>/logo.svg` or `/logo.png`
   - The package repo: `man/figures/logo.svg` / `logo.png` (via `raw.githubusercontent.com`)
   - The project's own website for non-R tools (e.g. `r-project.org/logo`, `pandas.pydata.org/static/img`)
   Prefer SVG, then the largest PNG. Verify with `file` that you got an image, not a 404 page.
3. **No official hex sticker? Do not invent one.** Either leave the package out, or put its official mark
   (unmodified) centred on a plain hex tile in a neutral/brand colour (`tile: { bg, border, scale }` in
   `LOGOS`). Say in your report which packages have no logo and were left out.
4. **Only pointy-top hexagons (height/width ≈ 1.155) go in as stickers.** A flat-top logo (e.g. igraph)
   breaks the honeycomb; leave it out rather than rotate it.
5. **Pick packages the project actually uses**: `tooling/setup/r-packages.txt`,
   `tooling/python/pyproject.toml`, and `grep -rhoE 'library\([A-Za-z0-9.]+' --include=*.R .`.
6. **Layout**: alternating row counts (5/6/7/6, 7/6/7/6, ...) so the honeycomb interlocks; landscape;
   transparent background (check a corner pixel has alpha 0); 2× scale for retina.

## Workflow

```bash
# edit LOGOS (key -> [url, optional tile]) and ROWS (honeycomb layout) in the script, then:
node tooling/readme/hex_wall.mjs
```

The script fails loudly on any HTTP error, so a dead URL cannot slip in silently.

**Keep it web-sized.** The README shows the wall at `width="900"`, so the script renders 1800 px wide (2× for
retina) and palette-compresses with `pngquant` (install it first: `apt-get install pngquant` / `brew install
pngquant`). The result should be ~200 KB; if it is over 500 KB, pngquant did not run, so do not commit it.

Then check the result on both GitHub themes before committing:

```bash
convert docs/assets/readme/hex-wall.png -resize 50% \( +clone -background white -flatten \) \
  \( -clone 0 -background '#0d1117' -flatten \) -delete 0 -append /tmp/hex-preview.png
```

Look at the preview: every slot filled, no logo spilling outside its hexagon, nothing blurry beyond the
source resolution. `*.png` is git-ignored, so commit the image with `git add -f`.

## README snippet

```html
<p align="center">
  <img src="docs/assets/readme/hex-wall.png" width="900" alt="meta-pipe is built on ...">
</p>
```
