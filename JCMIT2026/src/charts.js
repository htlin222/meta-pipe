// Charts for the reproduction study (JCMIT 2026 #54), shared by slides.html and poster.html.
// <div data-chart="recall|effect" data-scale="1"></div>; SVG scales to the container width,
// data-scale enlarges type and marks (use ~1.6 on the poster, where a chart is half a column wide).
(function () {
  const B = "#1F4FD8", NAV = "#0B2E8A", INK = "#111", MUT = "#5f6368", LINE = "#d9dce3";
  function wilson(x, n) { const z = 1.959964, p = x / n, d = 1 + z * z / n, c = (p + z * z / (2 * n)) / d,
    h = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d; return [Math.max(0, c - h), Math.min(1, c + h)]; }
  const svg = (w, h, body) => `<svg viewBox="0 0 ${w} ${h}" width="100%" style="display:block;font-family:Inter,sans-serif">${body}</svg>`;
  const T = k => (x, y, s, o = {}) => `<text x="${x}" y="${y}" font-size="${(o.fs || 26) * k}" fill="${o.c || INK}" font-weight="${o.w || 500}" text-anchor="${o.a || "start"}" dominant-baseline="middle">${s}</text>`;

  function recall(el) {
    const k = +(el.dataset.scale || 1), t = T(k);
    // all gold-standard trials (filled) vs trials with a PubMed record before the cutoff (open)
    const R = [["B1", "ICI · pCR", 6, 9, 6, 6], ["B2", "ICI · EFS", 3, 4, 3, 4],
               ["B3", "G-CSF · FN", 22, 23, 22, 22], ["Pooled", "B1–B3", 31, 36, 31, 32]];
    const W = 1200, L = 150 + 110 * k, Rr = 1150, top = 30 * k, rh = 92 * k, H = top + R.length * rh + 70 * k;
    const X = v => L + (Rr - L) * v;
    let s = "";
    [0, .25, .5, .75, 1].forEach(v => { s += `<line x1="${X(v)}" x2="${X(v)}" y1="${top - 10}" y2="${top + R.length * rh}" stroke="${LINE}" stroke-width="${2 * k}"/>` + t(X(v), top + R.length * rh + 22 * k, v === 0 || v === 1 ? v.toFixed(0) : v.toFixed(2), { a: "middle", c: MUT, fs: 21 }); });
    s += t((L + Rr) / 2, H - 14 * k, "Trial-level recall (Wilson 95% CI)", { a: "middle", c: MUT, fs: 21 });
    R.forEach(([id, lab, x, n, xp, np], i) => {
      const y = top + i * rh + 28 * k, y2 = y + 30 * k, [lo, hi] = wilson(x, n), [lo2, hi2] = wilson(xp, np), pooled = i === 3;
      if (pooled) s += `<line x1="10" x2="${Rr}" y1="${y - 26 * k}" y2="${y - 26 * k}" stroke="${INK}" stroke-width="${2 * k}"/>`;
      s += t(10, y, id, { w: 800, fs: 25 }) + t(10, y + 30 * k, lab, { fs: 20, c: MUT });
      s += `<line x1="${X(lo)}" x2="${X(hi)}" y1="${y}" y2="${y}" stroke="${NAV}" stroke-width="${5 * k}"/><circle cx="${X(x / n)}" cy="${y}" r="${11 * k}" fill="${NAV}"/>`;
      s += t(X(lo) - 14 * k, y, `${x}/${n}`, { fs: 21, w: 800, a: "end" });
      s += `<line x1="${X(lo2)}" x2="${X(hi2)}" y1="${y2}" y2="${y2}" stroke="${B}" stroke-width="${3 * k}" stroke-dasharray="${7 * k} ${5 * k}"/><circle cx="${X(xp / np)}" cy="${y2}" r="${9 * k}" fill="#fff" stroke="${B}" stroke-width="${4 * k}"/>`;
      s += t(X(lo2) - 14 * k, y2, `${xp}/${np}`, { fs: 21, c: B, w: 700, a: "end" });
    });
    el.innerHTML = svg(W, H, s);
  }

  function effect(el) {
    const k = +(el.dataset.scale || 1), t = T(k);
    const D = [["B1", "OR", "TNBC pCR", 1.661, 1.157, 2.383, 1.64, 1.19, 2.25, .013],
               ["B2", "HR", "EFS", .608, .192, 1.931, .64, .51, .79, .051],
               ["B3", "RR", "Febrile neutropenia", .403, .223, .730, .51, .41, .62, .235],
               ["B4", "RR", "pCR, Cochrane", 1.206, 1.041, 1.397, 1.47, 1.15, 1.86, .198],
               ["BCG", "RR", "S5 only", .489, .330, .726, .49, .34, .70, .001]];
    const W = 1200, L = 150 + 150 * k, Rr = 1200 - 90 * k - 40, top = 34 * k, rh = 96 * k, H = top + D.length * rh + 66 * k;
    const lo = Math.log(.15), hi = Math.log(3), X = v => L + (Rr - L) * (Math.log(v) - lo) / (hi - lo);
    let s = "";
    [.2, .5, 1, 2].forEach(v => { s += `<line x1="${X(v)}" x2="${X(v)}" y1="${top - 10}" y2="${top + D.length * rh}" stroke="${v === 1 ? INK : LINE}" stroke-width="${(v === 1 ? 2.5 : 2) * k}"/>` + t(X(v), top + D.length * rh + 22 * k, v, { a: "middle", c: MUT, fs: 21 }); });
    s += t((L + Rr) / 2, H - 14 * k, "Pooled ratio (log scale)", { a: "middle", c: MUT, fs: 21 });
    s += t(Rr + 30, top - 8 * k, "Δ", { w: 800, fs: 23, c: MUT });
    D.forEach(([id, m, lab, pe, pl, ph, be, bl, bh, d], i) => {
      const y = top + i * rh + 24 * k, y2 = y + 32 * k;
      s += t(10, y, `<tspan font-weight="800">${id}</tspan> · ${m}`, { fs: 25 }) + t(10, y + 32 * k, lab, { fs: 20, c: MUT });
      s += `<line x1="${X(pl)}" x2="${X(Math.min(ph, 3))}" y1="${y}" y2="${y}" stroke="${B}" stroke-width="${5 * k}"/><rect x="${X(pe) - 10 * k}" y="${y - 10 * k}" width="${20 * k}" height="${20 * k}" fill="${B}"/>`;
      s += `<line x1="${X(bl)}" x2="${X(bh)}" y1="${y2}" y2="${y2}" stroke="#777" stroke-width="${5 * k}"/><path d="M${X(be)} ${y2 - 12 * k} L${X(be) + 12 * k} ${y2} L${X(be)} ${y2 + 12 * k} L${X(be) - 12 * k} ${y2} Z" fill="#fff" stroke="#555" stroke-width="${4 * k}"/>`;
      s += t(Rr + 30, y + 16 * k, d.toFixed(3), { fs: 22, w: d > .1 ? 800 : 500, c: d > .1 ? INK : MUT });
    });
    el.innerHTML = svg(W, H, s);
  }
  document.querySelectorAll("[data-chart=recall]").forEach(recall);
  document.querySelectorAll("[data-chart=effect]").forEach(effect);
})();
