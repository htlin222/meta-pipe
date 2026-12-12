// meta-pipe swim-lane flowchart, shared by slides.html and poster.html.
// Usage: <div class="flow" data-flow></div>; size everything by the element's font-size.
(function () {
  const S = [
    ["00", "Topic", "Competitor scan · feasibility"],
    ["01", "Protocol", "pico.yaml methods contract"],
    ["02", "Search", "Index + comparator rounds"],
    ["03", "Screen", "Dual AI reviewers A ∥ B"],
    ["04", "Full text", "NMA node definition"],
    ["05", "Extract", "Dual extraction + source"],
    ["06", "Analyse", "R: pairwise MA or NMA"],
    ["07", "Write", "Quarto · PRISMA-NMA"],
    ["08", "Certainty", "CINeMA · GRADE"],
    ["09", "QA", "Figure loop · claim audit"],
    ["10", "Submit", "Hash-sealed · dated reviews"],
  ];
  // human decision points: column index -> text
  const H = {
    1: "PICO · reference · MID",
    3: "Resolve conflicts · confirm NMA",
    4: "Eligibility edge cases",
    7: "Approve outline · interpret",
    8: "Certainty judgement",
  };
  // stages evaluated in the JCMIT 2026 #54 reproduction study (data-flow="eval")
  const E = { 1: "S1", 2: "S1", 3: "S2", 4: "S3", 5: "S4", 6: "S5" };
  // gates: [id, text, kind]  kind: a = stage assertion, m = methods gate, q = QA loop, g = final gate
  const G = [
    ["fail-closed", "GO / HOLD / UNKNOWN", "a"],
    ["M01", "Methods contract complete", "m"],
    ["A02", "Search audit · dedupe", "a"],
    ["A03", "κ ≥ 0.60 · every record ×2", "a"],
    ["A04", "Full-text reconciliation", "a"],
    ["A05", "Plausible numbers · source", "a"],
    ["M06", "Evidence profile · R̂ ≤ 1.05", "m"],
    ["M07", "Wording ≤ certainty · length", "m"],
    ["A08 · M08", "RoB · indirectness", "a"],
    ["A09", "PRISMA flow · figure review", "q"],
    ["Stage 10", "PASS / BLOCKED", "g"],
  ];

  const css = `
  .flow{--b:#1F4FD8;--h:#444444;--g:#1F4FD8;--r:#111111;--ink:#111;--mut:#5f6368;--lt:#EEF2FC;
        display:grid;grid-template-columns:5.6em repeat(11,minmax(0,1fr));grid-template-rows:auto 1.1em auto 1.1em auto 2.6em;
        column-gap:.5em;font-family:"Inter","Noto Sans","Segoe UI",Arial,sans-serif;color:var(--ink);position:relative}
  .flow .lane{grid-column:1;display:flex;flex-direction:column;justify-content:center;font-weight:900;font-size:.95em;line-height:1.2;padding-right:.4em}
  .flow .lane span{display:block;font-size:.72em;font-weight:700;color:var(--mut)}
  .flow .lane.h{color:var(--h)} .flow .lane.a{color:var(--b)} .flow .lane.g{color:var(--g)}
  .flow .hum{border:.16em solid var(--h);border-radius:.5em;background:#F2F2F2;padding:.45em .4em;font-size:.78em;font-weight:700;
        text-align:center;line-height:1.25;align-self:end;color:#333333}
  .flow .vc{justify-self:center;width:0;border-left:.14em dashed #888}
  .flow .vc.gg{border-left-color:#999}
  .flow .st{background:var(--b);color:#fff;border-radius:.5em;padding:.5em .45em .55em;position:relative;min-height:5.2em}
  .flow .st .k{font-size:.72em;font-weight:900;opacity:.75;letter-spacing:.04em}
  .flow .st .t{font-size:.98em;font-weight:900;line-height:1.15;letter-spacing:-.01em}
  .flow .st .s{font-size:.7em;line-height:1.25;margin-top:.2em;opacity:.95}
  .flow .st.off{background:#B9BEC7;color:#222}
  .flow .st .ev{position:absolute;top:.35em;right:.4em;background:#fff;color:#0B2E8A;font-weight:900;font-size:.68em;border-radius:.3em;padding:0 .3em}
  .flow .st:not(.last)::after{content:"";position:absolute;right:-.5em;top:50%;width:.5em;height:.14em;background:var(--ink);transform:translateY(-50%)}
  .flow .st:not(.last)::before{content:"";position:absolute;right:-.57em;top:50%;transform:translateY(-50%);
        border-left:.42em solid var(--ink);border-top:.3em solid transparent;border-bottom:.3em solid transparent;z-index:2}
  .flow .gt{border-radius:.5em;padding:.4em .4em .45em;font-size:.74em;line-height:1.25;background:#EEF2FC;border:.14em solid var(--g);align-self:start}
  .flow .gt b{display:block;font-size:1.02em;color:var(--g)}
  .flow .gt.m{background:#fff;border-color:#0B2E8A;border-style:dashed} .flow .gt.m b{color:#0B2E8A}
  .flow .gt.q{background:#EDEDED;border-color:#0B2E8A} .flow .gt.q b{color:#555555}
  .flow .gt.g{background:var(--ink);border-color:var(--ink);color:#fff} .flow .gt.g b{color:#fff}
  .flow .loop{grid-column:2 / span 11;grid-row:6;align-self:end;border:.16em solid var(--r);border-top:none;border-radius:0 0 .7em .7em;
        height:1.9em;position:relative;display:flex;align-items:flex-end;justify-content:center}
  .flow .loop span{background:#fff;color:var(--r);font-weight:900;font-size:.78em;padding:0 .7em;transform:translateY(.62em)}
  .flow .loop::before{content:"";position:absolute;left:-.42em;top:-.5em;border-bottom:.55em solid var(--r);border-left:.32em solid transparent;border-right:.32em solid transparent;transform:translateX(0)}
  `;
  function build(el) {
    if (!document.getElementById("flowcss")) {
      const st = document.createElement("style"); st.id = "flowcss"; st.textContent = css; document.head.appendChild(st);
    }
    const add = (cls, html, col, row, extra) => {
      const d = document.createElement("div"); d.className = cls; d.innerHTML = html;
      d.style.gridColumn = col; d.style.gridRow = row; if (extra) Object.assign(d.style, extra); el.appendChild(d); return d;
    };
    add("lane h", "Human<span>decides</span>", 1, 1);
    add("lane a", "AI agent<span>+ scripts run</span>", 1, 3);
    add("lane g", "Harness<span>assertions · gates</span>", 1, 5);
    S.forEach(([k, t, s], i) => {
      const c = i + 2;
      if (H[i]) { add("hum", H[i], c, 1); add("vc", "", c, 2); }
      const ev = el.dataset.flow === "eval" ? E[i] : null;
      add("st" + (el.dataset.flow === "eval" && !ev ? " off" : "") + (i === S.length - 1 ? " last" : ""), `${ev ? `<span class="ev">${ev}</span>` : ""}<div class="k">${k}</div><div class="t">${t}</div><div class="s">${s}</div>`, c, 3);
      add("vc gg", "", c, 4);
      const [id, tx, kind] = G[i];
      add("gt " + kind, `<b>${id}</b>${tx}`, c, 5);
    });
    add("loop", "<span>Any gate FAILs → the Stop hook blocks the agent → fix that stage and re-run</span>", "2 / span 11", 6);
  }
  document.querySelectorAll("[data-flow]").forEach(build);
})();
