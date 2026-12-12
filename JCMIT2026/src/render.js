// Render slides.html -> PDF + one PNG per slide + notes.json; poster.html -> A0 PDF + preview PNG.
// Run from this folder: node render.js
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const out = (f) => path.resolve(__dirname, '..', f);
(async () => {
  const b = await chromium.launch();
  // slides
  let p = await b.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  await p.goto('file://' + path.resolve(__dirname, 'slides.html'));
  await p.evaluate(() => document.fonts.ready);
  const over = await p.evaluate(() => [...document.querySelectorAll('.slide')].map((s, i) => {
    const r = s.getBoundingClientRect(); let worst = 0;
    s.querySelectorAll('*').forEach(e => { if (e.closest('.notes')) return; const q = e.getBoundingClientRect();
      if (q.width && (q.bottom > r.bottom - 60 && !e.closest('.foot'))) worst = Math.max(worst, q.bottom - (r.bottom - 60));
      if (q.right > r.right - 40) worst = Math.max(worst, q.right - (r.right - 40)); });
    return [i + 1, Math.round(worst)]; }));
  console.log('slide overflow px (0 = fits):', JSON.stringify(over));
  const notes = await p.evaluate(() => [...document.querySelectorAll('.slide')].map(s => (s.querySelector('.notes') || {}).textContent || ''));
  fs.mkdirSync(path.resolve(__dirname, 'build'), { recursive: true });
  fs.writeFileSync(path.resolve(__dirname, 'build/notes.json'), JSON.stringify(notes, null, 1));
  await p.addStyleTag({ content: 'body{background:#fff}.slide{margin:0}' });
  await p.pdf({ path: out('JCMIT2026_54_slides.pdf'), width: '1920px', height: '1080px', printBackground: true });
  const hi = await b.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 2 });
  await hi.goto('file://' + path.resolve(__dirname, 'slides.html'));
  await hi.evaluate(() => document.fonts.ready);
  await hi.addStyleTag({ content: 'body{background:#fff}.slide{margin:0}' });
  const els = await hi.$$('.slide');
  for (let i = 0; i < els.length; i++) await els[i].screenshot({ path: path.resolve(__dirname, `build/slide_${String(i + 1).padStart(2, '0')}.png`) });
  // poster
  if (fs.existsSync(path.resolve(__dirname, 'poster.html'))) {
    p = await b.newPage({ viewport: { width: 3179, height: 4494 } });
    await p.goto('file://' + path.resolve(__dirname, 'poster.html'));
    await p.evaluate(() => document.fonts.ready);
    const fit = await p.evaluate(() => ({ footerTop: document.querySelector('footer').getBoundingClientRect().top,
      cols: [...document.querySelectorAll('main > .col')].map(d => Math.round([...d.children].reduce((m, c) => Math.max(m, c.getBoundingClientRect().bottom), 0))) }));
    console.log('poster fit:', JSON.stringify(fit));
    await p.pdf({ path: out('JCMIT2026_54_poster_A0.pdf'), width: '841mm', height: '1189mm', printBackground: true });
    await p.screenshot({ path: out('JCMIT2026_54_poster_preview.png') });
  }
  await b.close();
})();
