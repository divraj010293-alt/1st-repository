// render only the scene graphics (no captions, lower third, end card)
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const [dir, out] = process.argv.slice(2);
const tl = JSON.parse(fs.readFileSync(path.join(dir, 'timeline.json')));
fs.mkdirSync(out, { recursive: true });
(async () => {
  const b = await chromium.launch({ args: ['--allow-file-access-from-files'] });
  let next = 0; const n = Math.round(tl.srcDuration * 30);
  await Promise.all([0,1,2,3].map(async () => {
    const p = await b.newPage({ viewport: { width: 1080, height: 1920 } });
    await p.goto('file://' + path.join(dir, 'graphics.html'));
    await p.evaluate(t => { init(t); window.captions = window.lowerThird = window.outro = () => {}; }, tl);
    while (next < n) {
      const i = next++;
      const d = await p.evaluate(t => { draw(t); return document.getElementById('c').toDataURL(); }, i / 30);
      fs.writeFileSync(path.join(out, `f_${String(i).padStart(5,'0')}.png`), Buffer.from(d.split(',')[1], 'base64'));
    }
  }));
  await b.close();
})();
