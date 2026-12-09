// meta-pipe logo: a random but rigid industrial pipework cube in true isometric, so the cube's
// outline is a hexagon. Every pipe rises out of the base and returns to it (no loose ends),
// long-radius 90-degree elbows with bolted flanges, valves and dial meters placed only where
// they stand clear of other pipes, a blue steel scaffold, and "meta" / "pipe" on the base.
// Built with the vendored anatomy kit (./kit, MIT, github.com/wheresryan22/anatomy).
//   node tooling/readme/logo/build_logo.mjs [--seed 413] [--sheet] [--debug]
//   -> docs/assets/readme/logo.svg and logo.png (transparent, 1200 px, pngquant)
//   --sheet also writes logo-candidates.html: 9 seeds in a 3x3 grid, to pick a new route.
//   --debug tints each pipe run its own colour (don't commit that render).
import { writeFileSync, mkdirSync, statSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { execSync, spawnSync } from "node:child_process";
import * as k from "./kit/iso-kit.mjs";
import * as G from "./kit/lathe.mjs";
import { tubePieces, tubeSvg } from "./kit/tube.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(HERE, "../../..");
const OUT = resolve(ROOT, "docs/assets/readme");
mkdirSync(OUT, { recursive: true });
const arg = (name, dflt) => { const i = process.argv.indexOf(name); return i > 0 ? process.argv[i + 1] : dflt; };
const SEED = Number(arg("--seed", 413));
const ISO_EL = Math.atan(1 / Math.SQRT2) * 180 / Math.PI;
const S = 120, B = 36;
const rng = (seed) => { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); };
const DIRS = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]];
const eq = (a, b) => a[0] === b[0] && a[1] === b[1] && a[2] === b[2];

// ---------------------------------------------------------------- routing on a lattice
function route(o) {
  // Every pipe rises from a floor node and returns to another floor node, so both ends visibly
  // plug into the base. Straight runs are at least two lattice steps, so no two elbows touch.
  const N = o.N, R = rng(o.seed);
  const occ = new Set();
  const K = (p) => p.join(",");
  const inside = (p) => p.every((v) => v >= 0 && v < N);
  const pipes = [];
  for (let n = 0; n < o.pipes * 30 && pipes.length < o.pipes; n++) {
    const start = [Math.floor(R() * N), Math.floor(R() * N), 0];
    if (occ.has(K(start))) continue;
    let ok = false, path;
    for (let attempt = 0; attempt < 200 && !ok; attempt++) {
      path = [start];
      const mine = new Set([K(start)]);
      const free = (q) => inside(q) && !occ.has(K(q)) && !mine.has(K(q));
      let dir = [0, 0, 1];
      const target = o.len[0] + Math.floor(R() * (o.len[1] - o.len[0]));
      let guard = 0;
      while (guard++ < 200) {
        const run = 2 + Math.floor(R() * o.run);
        let moved = 0;
        for (let s = 0; s < run; s++) {
          const nx = path[path.length - 1].map((v, d) => v + dir[d]);
          if (!free(nx) || nx[2] < 1) break;
          path.push(nx); mine.add(K(nx)); moved++;
        }
        if (moved < 2) break;
        const here = path[path.length - 1];
        // land: once long enough, drop straight down to a free floor node
        if (path.length >= target && dir[2] === 0 && here[2] >= 2) {
          const drop = [];
          for (let l = here[2] - 1; l >= 0; l--) drop.push([here[0], here[1], l]);
          if (drop.every(free)) { drop.forEach((q) => { path.push(q); mine.add(K(q)); }); ok = true; break; }
        }
        const opts = DIRS.filter((d) => !eq(d, dir) && !eq(d, dir.map((v) => -v)))
          .filter((d) => { const q = here.map((v, i) => v + d[i]); const q2 = q.map((v, i) => v + d[i]); return free(q) && free(q2) && q2[2] >= 1; })
          .filter((d) => !(d[2] === -1 && here[2] <= 2));
        if (!opts.length) break;
        const w = opts.map((d) => 1 + (d[2] === 1 ? 0.3 : 0));
        let t = R() * w.reduce((a, b) => a + b, 0), pick = 0;
        while ((t -= w[pick]) > 0) pick++;
        dir = opts[pick];
      }
    }
    if (ok) { path.forEach((p) => occ.add(K(p))); pipes.push(path); }
  }
  return { pipes, occ, K };
}

// ---------------------------------------------------------------- scene
function scene(o) {
  const W = 520, H = 520;
  const P = k.fitProjection(k.boxCorners({ x: 0, y: 0, w: S, d: S }, 0, S), W, H, { pad: 46, azimuth: 45, elevation: ISO_EL });
  const at = (p) => k.iso(p, P), dep = (p) => k.depthOf(p, P);
  const items = [];
  const add = (kk, svg) => items.push({ key: kk, svg });
  const Sd = (paths, cls = "", style = {}) => `<g class="${cls}">${k.solidSvg(paths, { crease: "faint", ...style })}</g>`;
  const L = (d, style) => k.lineSvg(d, style);
  const D = (pts, style) => k.dotsSvg(pts, style);
  const Fz = (x, y, z) => G.frameOf([x, y, z], [0, 0, 1], [1, 0, 0], [0, 1, 0]);
  const N = o.N, m0 = 13;
  const sp = (S - 2 * m0) / (N - 1), z0 = B + 13, spz = (S - m0 - z0) / (N - 1);
  const X = (i) => m0 + i * sp, Z = (l) => z0 + l * spz;
  const w = ([i, j, l]) => [X(i), X(j), Z(l)];
  const r = Math.min(sp, spz) * o.rk;
  const m = 2.8; // steel member size
  const { pipes, occ, K } = route(o);

  // ---------- base block
  add(-3e6, `<path class="iso-halo" d="${k.haloOf({ x: 0, y: 0, w: S, d: S, r: 0 }, 0, B, P)}"/>`);
  add(-3e6 + 1, Sd(k.slabOf({ x: 0, y: 0, w: S, d: S, r: 0 }, 0, B, P, 2, 0.8), "base", { tone: "hi", inner: L([k.lineOnTop([0, S - 5], [S, S - 5], B, P), k.lineOnTop([S - 5, 0], [S - 5, S], B, P)].join(""), { tone: "faint" }) }));
  const grate = [];
  for (let v = 10; v < S - 5; v += 10) grate.push(k.lineOnTop([v, 5], [v, S - 5], B, P), k.lineOnTop([5, v], [S - 5, v], B, P));
  add(-3e6 + 2, L(grate.join(""), { tone: "faint" }));

  // ---------- scaffold
  function member(a, b, bias = 0) {
    const axis = a[0] !== b[0] ? 0 : a[1] !== b[1] ? 1 : 2;
    const lo = Math.min(a[axis], b[axis]), hi = Math.max(a[axis], b[axis]);
    const step = 8;
    for (let s = lo; s < hi - 0.01; s += step) {
      const e = Math.min(hi, s + step), c = [...a]; c[axis] = (s + e) / 2;
      let plan, zz, h;
      if (axis === 2) { plan = { x: a[0] - m / 2, y: a[1] - m / 2, w: m, d: m, r: 0 }; zz = s; h = e - s; }
      else if (axis === 0) { plan = { x: s, y: a[1] - m / 2, w: e - s, d: m, r: 0 }; zz = a[2] - m / 2; h = m; }
      else { plan = { x: a[0] - m / 2, y: s, w: m, d: e - s, r: 0 }; zz = a[2] - m / 2; h = m; }
      add(dep(c) + bias, Sd(k.slabOf(plan, zz, h, P, 2, 0.3), "steel", { tone: "hi", crease: "none" }));
    }
  }
  const e = m / 2, f = S - m / 2, top = S - m / 2;
  for (const [x, y] of [[e, e], [f, e], [e, f], [f, f]]) {
    member([x, y, B], [x, y, S]);
    add(dep([x, y, B]) - 1, Sd(k.slabOf({ x: x - m * 1.1, y: y - m * 1.1, w: m * 2.2, d: m * 2.2, r: 0 }, B, 1, P, 2), "steel", { tone: "hi" }) +
      D(k.corners({ x: x - m * 1.1, y: y - m * 1.1, w: m * 2.2, d: m * 2.2 }, 0.9).map(([a, b]) => at([a, b, B + 1])), { size: 0.45, tone: "hi" }));
  }
  member([e, e, top], [f, e, top]); member([e, e, top], [e, f, top]); member([f, e, top], [f, f, top]); member([e, f, top], [f, f, top]);
  // internal pipe-rack beams on half-lattice lines (never meet a pipe)
  const Rb = rng(o.seed * 7 + 3);
  const half = (v) => m0 + (v + 0.5) * sp, halfZ = (v) => z0 + (v + 0.5) * spz;
  for (let b = 0; b < o.beams; b++) {
    const along = b % 2, y = half(Math.floor(Rb() * (N - 1))), z = halfZ(Math.floor(Rb() * (N - 1)));
    if (along === 0) { member([e, y, z], [f, y, z]); member([f, y, B], [f, y, z]); member([e, y, B], [e, y, z]); }
    else { member([y, e, z], [y, f, z]); member([y, f, B], [y, f, z]); member([y, e, B], [y, e, z]); }
  }
  // gusset bolts
  const gus = [];
  for (const [x, y] of [[f, f], [f, e], [e, f]]) for (const z of [B + 3, S - 3]) gus.push(at([x + (x > 60 ? m / 2 : -m / 2), y + (y > 60 ? m / 2 : -m / 2), z]));

  // ---------- pipes
  // pass 1: geometry of every pipe, so fittings can be checked against all of them
  const rb = r * 2, fl = Math.max(1.4, r * 0.24), reach = r * 2.7;
  const geo = pipes.map((path) => {
    const pts = path.map(w);
    const foot = (p) => [p[0], p[1], B + 14];
    const routePts = [foot(pts[0]), ...pts.slice(1, -1), foot(pts[pts.length - 1])];
    // drop collinear points so fillet only bends at real corners
    const poly = [routePts[0]];
    for (let q = 1; q < routePts.length - 1; q++) {
      const a = poly[poly.length - 1], b = routePts[q], c = routePts[q + 1];
      if (G.dot3(G.unit3(G.sub3(b, a)), G.unit3(G.sub3(c, b))) < 0.999) poly.push(b);
    }
    poly.push(routePts[routePts.length - 1]);
    const fr = G.fillet(poly, rb, 8);
    const cum = [0]; for (let q = 1; q < fr.length; q++) cum.push(cum[q - 1] + G.len3(G.sub3(fr[q], fr[q - 1])));
    // arc length of the closest point on the polyline (projected onto segments, not snapped to vertices)
    const arcAt = (pt) => {
      let best = 1e9, at = 0;
      for (let q = 0; q < fr.length - 1; q++) {
        const d = G.sub3(fr[q + 1], fr[q]), L = G.len3(d);
        const t = Math.max(0, Math.min(L, G.dot3(G.sub3(pt, fr[q]), d) / (L || 1)));
        const e = G.len3(G.sub3(pt, G.add3(fr[q], G.mul3(d, t / (L || 1)))));
        if (e < best) { best = e; at = cum[q] + t; }
      }
      return at;
    };
    const samples = [];
    for (let s = 0; s <= cum[cum.length - 1]; s += 1.5) samples.push({ s, p: G.pointAlong(fr, s) });
    return { pts, poly, fr, cum, total: cum[cum.length - 1], samples, arcAt };
  });
  // a fitting is kept only where its handwheel / dial stays clear of every pipe and fitting
  const placed = [];
  const PXU = Math.hypot(...at([0, 0, 0]).map((v, i) => v - at([1, 0, 0])[i])) / Math.sqrt(2 / 3); // screen px per world unit
  const clear = (n, s0, c0, dn) => {
    const cloud = [];
    for (let t = r * 1.2; t <= reach + 0.8; t += 1) cloud.push(G.add3(c0, G.mul3(dn, t)));
    const Fn = G.frameAlong(G.add3(c0, G.mul3(dn, reach)), dn);
    for (let a = 0; a < 12; a++) cloud.push(G.pointOf(Fn, 0, r * 1.45, (a / 12) * Math.PI * 2));
    const inBox = cloud.every((q) => q[0] > 4 && q[1] > 4 && q[0] < S + 10 && q[1] < S + 10 && q[2] > B + 4 && q[2] < S + 2);
    if (!inBox) return false;
    for (const [m, g] of geo.entries()) for (const { s, p } of g.samples) {
      if (m === n && Math.abs(s - s0) < r * 2.2) continue;
      if (cloud.some((q) => G.len3(G.sub3(q, p)) < r * 1.4)) return false;
    }
    // and it must read on its own on screen: no other pipe crosses (in front or behind) the
    // silhouette of its body or wheel / dial, and nothing of its own pipe passes in front of them
    const near = [c0, G.add3(c0, G.mul3(dn, reach * 0.55)), G.add3(c0, G.mul3(dn, reach))];
    for (const [m, g] of geo.entries()) for (const { s, p } of g.samples) {
      const own = m === n;
      if (own && Math.abs(s - s0) < r * 2.2) continue;
      const sp2 = at(p);
      for (const [k2, D] of near.entries()) {
        const sd = at(D);
        if ((!own || (k2 === 2 && dep(p) > dep(D))) && Math.hypot(sp2[0] - sd[0], sp2[1] - sd[1]) < r * 2.4 * PXU) return false;
      }
    }
    return placed.every((f) => cloud.every((q) => f.cloud.every((u) => G.len3(G.sub3(q, u)) > r * 1.2)) && G.len3(G.sub3(f.c0, c0)) > r * 4) && (placed.push({ c0, cloud }), true);
  };
  // pass 2: draw
  geo.forEach(({ pts, poly, fr, total, arcAt }, n) => {
    const flanges = [], gaps = [[0, fl], [total - fl, total]];
    const pushFl = (s) => { if (s < fl || s > total - fl) return; flanges.push(s); gaps.push([s - fl / 2, s + fl / 2]); };
    // elbow flanges at both tangent points of every bend
    for (let q = 1; q < poly.length - 1; q++) {
      const a = poly[q - 1], b = poly[q], c = poly[q + 1];
      const ta = G.sub3(b, G.mul3(G.unit3(G.sub3(b, a)), rb)), tc = G.add3(b, G.mul3(G.unit3(G.sub3(c, b)), rb));
      pushFl(arcAt(ta) - fl / 2 - 0.2); pushFl(arcAt(tc) + fl / 2 + 0.2);
    }
    // valves / meters centred on the longest straight runs, facing the viewer
    const fits = [];
    const segs = [];
    for (let q = 0; q < poly.length - 1; q++) {
      const a = poly[q], b = poly[q + 1], L = G.len3(G.sub3(b, a));
      const trimA = q === 0 ? 16 : rb + fl, trimB = q === poly.length - 2 ? 16 : rb + fl;
      if (L - trimA - trimB >= r * 3.8) segs.push({ q, a, b, L, mid: G.add3(a, G.mul3(G.unit3(G.sub3(b, a)), trimA + (L - trimA - trimB) / 2)) });
    }
    segs.sort((x, y) => y.L - x.L);
    for (const sg of segs) {
      if (fits.length >= o.fitsPer) break;
      const ax = G.unit3(G.sub3(sg.b, sg.a)).map(Math.round);
      const c0 = sg.mid, s0 = arcAt(c0);
      const cand = [[0, 0, 1], [1, 0, 0], [0, 1, 0]].filter((d) => G.dot3(d, ax) === 0);
      const start = (n + sg.q) % cand.length;
      const dn = [...cand.slice(start), ...cand.slice(0, start)].find((d) => clear(n, s0, c0, d));
      if (!dn) continue;
      fits.push({ c0, axis: ax, dn, kind: placed.length % 2 ? "valve" : "meter" });
      gaps.push([s0 - r * 1.7, s0 + r * 1.7]);
    }
    gaps.sort((x, y) => x[0] - y[0]);
    const pieces = tubePieces(fr, r, P, { maxLength: Math.max(2.5, r * 0.8), gaps, rings: o.welds ? { pitch: o.welds, tone: "lo", fade: [0.1, 0.6] } : undefined });
    for (const p of pieces) add(dep(p.mid), `<g class="pp d${n}">${tubeSvg(p, { tone: "hi" })}</g>`);
    for (const s of flanges) {
      const q = G.pointAlong(fr, s), F = G.frameAlong(q, G.tangentAlong(fr, s));
      add(dep(q) + 0.3, Sd(G.ringBand(-fl / 2, fl / 2, r * 0.9, r * 1.38, F, P), "fl", { tone: "hi" }) +
        D([...G.dotsOf(F, fl / 2, r * 1.18, 8, P, { all: true }), ...G.dotsOf(F, -fl / 2, r * 1.18, 8, P, { all: true })], { size: 0.42, tone: "hi" }));
    }
    // floor flange + flared bell at both feet
    for (const p of [pts[0], pts[pts.length - 1]]) {
      const Fb = Fz(p[0], p[1], 0);
      add(dep([p[0], p[1], B]), Sd(G.solidOf([[B, r * 1.8], [B + 2, r * 1.8], [B + 2, r * 1.3], [B + 7, r * 1.3], [B + 11, r * 1.04, 1], [B + 14, r, 1]], Fb, P), "pp", { tone: "hi" }) +
        D(G.dotsOf(Fb, B + 2, r * 1.55, 12, P, { all: true }), { size: 0.5, tone: "hi" }) + L(G.arcOf(Fb, B + 7, r * 1.3, P), { tone: "lo" }));
    }
    // fittings: each part is its own depth item, so pipes sort correctly around them
    for (const { c0, axis, dn, kind } of fits) {
      const Fa = G.frameAlong(c0, axis), Fn = G.frameAlong(c0, dn);
      const along = (t) => dep(G.add3(c0, G.mul3(axis, t)));
      const out = (t) => dep(G.add3(c0, G.mul3(dn, t)));
      add(along(-r * 1.5) + 0.4, Sd(G.ringBand(-r * 1.7, -r * 1.25, r * 0.9, r * 1.7, Fa, P), "fl", { tone: "hi" }) + D(G.dotsOf(Fa, -r * 1.25, r * 1.42, 8, P, { all: true }), { size: 0.42, tone: "hi" }));
      add(along(r * 1.5) + 0.4, Sd(G.ringBand(r * 1.25, r * 1.7, r * 0.9, r * 1.7, Fa, P), "fl", { tone: "hi" }) + D(G.dotsOf(Fa, r * 1.25, r * 1.42, 8, P, { all: true }), { size: 0.42, tone: "hi" }));
      const v = [];
      if (kind === "valve") {
        add(dep(c0) + 0.4, Sd(G.solidOf([[-r * 1.25, r * 1.15], [-r * 0.5, r * 1.5, 1], [r * 0.5, r * 1.5, 1], [r * 1.25, r * 1.15]], Fa, P), "valve", { tone: "hi" }));
        v.push(Sd(G.solidOf([[r * 1.05, r], [r * 1.35, r], [r * 1.35, r * 0.72], [reach * 0.7, r * 0.42, 1], [reach * 0.75, r * 0.24]], Fn, P), "valve", { tone: "hi" }));
        v.push(D(G.dotsOf(Fn, r * 1.35, r * 0.86, 6, P, { all: true }), { size: 0.38, tone: "hi" }));
        v.push(Sd(G.disc(reach * 0.72, reach, r * 0.13, Fn, P), "steel"));
        v.push(Sd(G.ringBand(reach - 0.4, reach + 0.7, r * 1.15, r * 1.42, Fn, P), "wheel", { tone: "hi" }));
        v.push(L(G.spokesOf(Fn, reach + 0.15, r * 0.26, r * 1.15, 5, P, { phase: c0[0] * 0.13 }), { tone: "hi" }));
        v.push(Sd(G.disc(reach - 0.5, reach + 0.8, r * 0.3, Fn, P), "wheel"));
      } else {
        add(dep(c0) + 0.4, Sd(G.solidOf([[-r * 1.25, r * 1.12], [r * 1.25, r * 1.12]], Fa, P), "valve", { tone: "hi" }));
        v.push(Sd(G.disc(r * 1.05, reach * 0.6, r * 0.2, Fn, P), "steel"));
        v.push(Sd(G.solidOf([[reach * 0.58, r * 0.4], [reach * 0.64, r * 0.4], [reach * 0.68, r * 1.4], [reach, r * 1.4]], Fn, P), "fl", { tone: "hi" }));
        v.push(D(G.dotsOf(Fn, reach, r * 1.25, 8, P, { all: true }), { size: 0.38, tone: "hi" }));
        v.push(Sd(G.disc(reach - 0.3, reach + 0.1, r * 1.12, Fn, P), "dial", { tone: "mid" }));
        v.push(L(G.spokesOf(Fn, reach + 0.15, r * 0.82, r * 1.04, 17, P, { from: -2.3, to: 2.3 }), { tone: "lo" }));
        v.push(L(G.spokesOf(Fn, reach + 0.15, r * 0.68, r * 1.04, 5, P, { from: -2.3, to: 2.3 }), { tone: "hi" }));
        const na = -2.3 + 4.6 * (0.25 + ((c0[0] * 3 + c0[2]) % 10) / 16);
        v.push(`<path class="needle" d="M${at(G.pointOf(Fn, reach + 0.2, r * 0.22, na + Math.PI)).join(" ")}L${at(G.pointOf(Fn, reach + 0.2, r * 0.92, na)).join(" ")}"/>`);
        v.push(D([at(G.pointOf(Fn, reach + 0.25, 0, 0))], { size: 0.8, tone: "hi" }));
      }
      add(out(reach * 0.6) + 0.5, v.join(""));
    }
  });

  items.sort((a, b) => a.key - b.key);
  let body = items.map((i) => i.svg).join("");
  // front scaffold edges drawn last
  const front = [];
  const box = (a, b) => {
    const axis = a[0] !== b[0] ? 0 : a[1] !== b[1] ? 1 : 2;
    const lo = Math.min(a[axis], b[axis]) - m / 2, hi = Math.max(a[axis], b[axis]) + m / 2;
    let plan, zz, h;
    if (axis === 2) { plan = { x: a[0] - m / 2, y: a[1] - m / 2, w: m, d: m, r: 0 }; zz = lo; h = hi - lo; }
    else if (axis === 0) { plan = { x: lo, y: a[1] - m / 2, w: hi - lo, d: m, r: 0 }; zz = a[2] - m / 2; h = m; }
    else { plan = { x: a[0] - m / 2, y: lo, w: m, d: hi - lo, r: 0 }; zz = a[2] - m / 2; h = m; }
    front.push(Sd(k.slabOf(plan, zz, h, P, 2, 0.3), "steel", { tone: "hi", crease: "none" }));
  };
  box([f, f, B + m / 2], [f, f, top]); box([f, e, top], [f, f, top]); box([e, f, top], [f, f, top]);
  body += front.join("") + D(gus, { size: 0.5, tone: "hi" });
  // stencils on the base
  // Both words share one size and one baseline. Inter Display Black ink, in em: the tallest
  // glyph ("i" dot) rises 0.74, the "p" descender drops 0.21. Size and baseline centre that
  // 0.95 em band on the base face with `pad` to spare above and below, so nothing overhangs.
  const ASC = 0.74, DESC = 0.21, pad = 3;
  const size = (B - 2 * pad) / (ASC + DESC), base = pad + DESC * size;
  const sten = (txt, face, pt) => `<text class="sten" transform="${k.sideMatrix(pt, base, P, face)}" text-anchor="middle" font-size="${size.toFixed(2)}">${txt}</text>`;
  body += sten("meta", "left", [S / 2, S]) + sten(o.word2, "right", [S, S / 2]);
  const anchors = []; for (let v = 8; v < S; v += 14) anchors.push(at([v, S, B * 0.12]), at([S, v, B * 0.12]));
  body += D(anchors, { size: 0.6, tone: "mid" });
  const hex = [[0, 0, 1], [1, 0, 1], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 1, 1]].map((q) => at(q.map((v) => v * S)));
  return { body, W, H, hex, count: pipes.length, fits: placed.length };
}

// ---------------------------------------------------------------- palettes
const ramp = (s0, s1, s2, s3, top, paper) => `--anatomy-shade-0:${s0};--anatomy-shade-1:${s1};--anatomy-shade-2:${s2};--anatomy-shade-3:${s3};--anatomy-top:${top};--anatomy-paper:${paper || top};--anatomy-face:${top};--anatomy-lit-top:${top};--anatomy-lit-shade:${s3};`;
const WHITE = ramp("#d3d3d0", "#dfdfdc", "#eaeae8", "#f3f3f1", "#ffffff", "#fafaf9");
const BLACK = ramp("#1b1b1d", "#252527", "#303033", "#3c3c40", "#505055", "#1e1e20");
const BLUE = ramp("#123fae", "#1a4fd0", "#2462ee", "#3a77ff", "#6f9bff");
const LIGHTS = `--anatomy-hi:#141414;--anatomy-mid:#6b6b6b;--anatomy-lo:#a6a6a6;--anatomy-faint:#d4d4d1;--anatomy-dot:#141414;--anatomy-lit:#000;--anatomy-halo:#000;--anatomy-halo-opacity:.16;`;
const BASEL = ramp("#cfcfcb", "#d9d9d5", "#e3e3df", "#ececea", "#f4f4f2");
const PAL = {
  mono: { bg: "#f6f6f3", grid: "#0000000d", ink: "#141414", vars: LIGHTS, pp: WHITE, fl: WHITE, base: BASEL, steel: BLACK, valve: BLACK, wheel: BLACK, accent: BLUE, dial: ramp("#ececea", "#f2f2f0", "#f6f6f4", "#fafaf8", "#ffffff"), needle: "#2462ee" },
  blue: { bg: "#f6f6f3", grid: "#0000000d", ink: "#141414", vars: LIGHTS, pp: WHITE, fl: WHITE, base: BASEL, steel: BLUE, valve: BLUE, wheel: BLUE, accent: BLUE, dial: ramp("#ececea", "#f2f2f0", "#f6f6f4", "#fafaf8", "#ffffff"), needle: "#2462ee" },
  sky: { bg: "#f6f6f3", grid: "#0000000d", ink: "#141414", vars: LIGHTS, pp: ramp("#6e9fd0", "#80b0de", "#93c0ea", "#a8d0f4", "#c8e4ff"), fl: ramp("#5d8fc2", "#6e9fd0", "#80b0de", "#93c0ea", "#b4d6f6"), base: BASEL, steel: BLACK, valve: ramp("#2d5f99", "#3a70ab", "#4a82bd", "#5e96cf", "#7fb2e6"), wheel: ramp("#2d5f99", "#3a70ab", "#4a82bd", "#5e96cf", "#7fb2e6"), accent: BLUE, dial: ramp("#ececea", "#f2f2f0", "#f6f6f4", "#fafaf8", "#ffffff"), needle: "#123fae" },
  ink: { bg: "#0c0c0d", grid: "#ffffff0b", ink: "#f2f2f2", vars: `--anatomy-hi:#ededed;--anatomy-mid:#8a8a8a;--anatomy-lo:#505050;--anatomy-faint:#2c2c2e;--anatomy-dot:#f2f2f2;--anatomy-lit:#fff;--anatomy-halo:#000;--anatomy-halo-opacity:.9;`,
    pp: ramp("#101011", "#151516", "#1b1b1d", "#222224", "#2e2e31", "#131314"), fl: ramp("#101011", "#151516", "#1b1b1d", "#222224", "#2e2e31"), base: ramp("#141415", "#19191a", "#1f1f21", "#262628", "#303033"),
    steel: ramp("#8a8a88", "#a2a2a0", "#b8b8b6", "#cdcdcb", "#ececea"), valve: ramp("#8a8a88", "#a2a2a0", "#b8b8b6", "#cdcdcb", "#ececea"), wheel: ramp("#8a8a88", "#a2a2a0", "#b8b8b6", "#cdcdcb", "#ececea"), accent: ramp("#0f3aa8", "#1747c8", "#2058e8", "#3a72ff", "#7aa2ff"), dial: ramp("#05070d", "#070a12", "#0a0e18", "#0d121f", "#101628"), needle: "#3a77ff" },
  blueprint: { bg: "#123b8e", grid: "#ffffff14", ink: "#eef4ff", vars: `--anatomy-hi:#f2f6ff;--anatomy-mid:#9fb8ec;--anatomy-lo:#7193d8;--anatomy-faint:#4a6fbf;--anatomy-dot:#ffffff;--anatomy-lit:#fff;--anatomy-halo:#04163f;--anatomy-halo-opacity:.55;`,
    pp: ramp("#0f3480", "#133a8a", "#174196", "#1c49a3", "#2453b3", "#123b8e"), fl: ramp("#0f3480", "#133a8a", "#174196", "#1c49a3", "#2453b3"), base: ramp("#0e3178", "#113683", "#143c8e", "#184399", "#1d4ca8"),
    steel: ramp("#c9d8f6", "#d8e4fa", "#e6eefc", "#f1f6fe", "#ffffff"), valve: ramp("#c9d8f6", "#d8e4fa", "#e6eefc", "#f1f6fe", "#ffffff"), wheel: ramp("#c9d8f6", "#d8e4fa", "#e6eefc", "#f1f6fe", "#ffffff"), accent: ramp("#d9e6ff", "#e6efff", "#f0f5ff", "#f7faff", "#ffffff"), dial: ramp("#05163f", "#071b4a", "#092056", "#0b2662", "#0e2c70"), needle: "#ffffff" },
};

let STATS;
const BASE = { N: 4, rk: 0.33, pipes: 4, len: [6, 10], run: 2, beams: 2, fitsPer: 1, welds: 0, word2: "pipe", font: ["Inter Display", 900] };
function logo(v, i) {
  const p = PAL[v.pal];
  const m = scene(v); if (!i) STATS = m;
  const { W, H } = m;
  const cx = m.hex.reduce((s, q) => s + q[0], 0) / 6, cy = m.hex.reduce((s, q) => s + q[1], 0) / 6;
  const grow = (pts, d) => pts.map(([x, y]) => { const dx = x - cx, dy = y - cy, L = Math.hypot(dx, dy); return [x + (dx / L) * d, y + (dy / L) * d]; });
  const poly = (pts) => pts.map((q) => q.map((n) => n.toFixed(1)).join(",")).join(" ");
  const bp = v.pal === "blueprint";
  const grid = (() => { let s = ""; for (let x = 0; x <= W; x += 13) s += `M${x} 0V${H}`; for (let y = 0; y <= H; y += 13) s += `M0 ${y}H${W}`; return s; })();
  const ticks = grow(m.hex, 12).map(([x, y]) => `<path d="M${x - 5} ${y}H${x + 5}M${x} ${y - 5}V${y + 5}" stroke="${p.ink}" stroke-width=".9" opacity=".5"/>`).join("");
  const mats = ["pp", "fl", "base", "steel", "valve", "wheel", "dial"].map((n) => `#v${i} .${n}{${p[n]}}`).join("\n");
  return `<svg id="v${i}" class="iso" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">
<style>
${k.ISO_CSS}
#v${i}{${p.vars}--anatomy-weight:.65px}
${mats}
#v${i} .acc{${p.accent}}
#v${i} .needle{stroke:${p.needle};stroke-width:1;stroke-linecap:round}
#v${i} .sten{font-family:'${v.font[0]}';font-weight:${v.font[1]};fill:${p.ink};letter-spacing:${v.font[0].includes("Mono") ? 0.5 : -0.4}px}
</style>
<defs><clipPath id="hc${i}"><polygon points="${poly(grow(m.hex, 21))}"/></clipPath></defs>
<polygon points="${poly(grow(m.hex, 30))}" fill="${p.ink}" stroke="${p.ink}" stroke-width="6" stroke-linejoin="round"/>
<polygon points="${poly(grow(m.hex, 22))}" fill="${p.bg}" stroke="${p.bg}" stroke-width="2" stroke-linejoin="round"/>
<g clip-path="url(#hc${i})">
  <path d="${grid}" stroke="${p.grid}" stroke-width="1" fill="none"/>
  ${bp ? `<path d="${grid.split("M").filter((q, n) => n % 5 === 1).map((q) => "M" + q).join("")}" stroke="#ffffff22" stroke-width="1" fill="none"/>` : ""}
  ${ticks}
  ${m.body}
</g>
</svg>`;
}

const v = { ...BASE, pal: "blue", seed: SEED };
// --debug tints each pipe run its own colour, to check by eye that every run is continuous
const TINT = ["#d33", "#2a2", "#d90", "#a3a", "#0aa", "#963"].map((c) => ramp(c, c, c, c, c));
const svg = logo(v, 0).replace("</style>", (process.argv.includes("--debug") ? TINT.map((t, n) => `#v0 .d${n}{${t}}`).join("\n") + "\n" : "") + "</style>");
writeFileSync(`${OUT}/logo.svg`, svg);

if (process.argv.includes("--sheet")) {
  const seeds = [SEED, ...Array.from({ length: 8 }, (_, n) => SEED + 37 * (n + 1))];
  const cells = seeds.map((s, n) => `<div style="position:relative;background:#fff;border-radius:16px;padding:8px"><b style="position:absolute;top:10px;left:14px;font:700 20px Inter">${s}</b>${logo({ ...BASE, pal: "blue", seed: s }, n + 1)}</div>`);
  writeFileSync(`${OUT}/logo-candidates.html`, `<!doctype html><body style="margin:0;background:#e8e8e6"><div style="display:grid;grid-template-columns:repeat(3,540px);gap:20px;padding:24px">${cells.join("")}</div>`);
  console.log("wrote logo-candidates.html (open it, pick a seed, re-run with --seed N; don't commit it)");
}

// rasterise with a transparent background
const req = createRequire(import.meta.url);
let pw;
try { pw = req("playwright"); } catch { pw = req(resolve(execSync("npm root -g").toString().trim(), "playwright")); }
const PX = 1200, png = `${OUT}/logo.png`;
const browser = await pw.chromium.launch();
const page = await browser.newPage({ viewport: { width: PX, height: PX } });
await page.setContent(`<!doctype html><body style="margin:0;background:transparent">${svg.replace(/width="\d+" height="\d+"/, `width="${PX}" height="${PX}"`)}</body>`);
await page.evaluate(() => document.fonts.ready);
await page.locator("svg").screenshot({ path: png, omitBackground: true });
await browser.close();
const q = spawnSync("pngquant", ["--quality=70-90", "--strip", "--force", "--output", png, png], { stdio: "inherit" });
if (q.error || q.status !== 0) console.warn("pngquant missing or failed: the PNG is valid but large");
console.log(`logo.svg + logo.png (seed ${SEED}, ${STATS.count} pipes, ${STATS.fits} fittings, ${(statSync(png).size / 1024).toFixed(0)} KB)`);
