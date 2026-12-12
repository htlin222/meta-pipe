// Render poster.html to an A0 PDF (841 x 1189 mm) and a PNG preview.
// Run from this folder: node build_poster.js
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 3179, height: 4494 } }); // 841x1189 mm at 96 dpi
  await p.goto('file://' + path.resolve(__dirname, 'poster.html'));
  await p.evaluate(() => document.fonts.ready);
  const over = await p.evaluate(() => {
    const f = document.querySelector('footer').getBoundingClientRect().top;
    const cols = [...document.querySelectorAll('main > div')].map(d => d.getBoundingClientRect().bottom);
    return { footerTop: f, colBottoms: cols };
  });
  console.log(JSON.stringify(over));
  await p.pdf({ path: path.resolve(__dirname, '../JCMIT2026_54_poster_A0.pdf'), width: '841mm', height: '1189mm', printBackground: true });
  await p.screenshot({ path: path.resolve(__dirname, '../JCMIT2026_54_poster_preview.png'), scale: 'css', type: 'png' });
  await b.close();
})();
