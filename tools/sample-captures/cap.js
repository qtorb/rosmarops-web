// Sample report captures for the homes and the sample report pages (GTM-45).
// Block 538: since 0.24 the report opens on its map; both captures run from the top to the end of the map block
// (#map: the map and its side list), at 1280 and 390 px. (Before, GTM-88: to the end of «Findings» / «Result».)
// Usage: node tools/sample-captures/cap.js <folder with sample-report.en.html and .es.html> <output folder>
// Serves the input folder with «python3 -m http.server 8777» and writes the eight PNG to the output folder.
const { spawn } = require('child_process');
const net = require('net');
const path = require('path');
const { chromium } = require('playwright');

const [inDir, outDir] = process.argv.slice(2);
if (!inDir || !outDir) {
  console.error('usage: node cap.js <input folder> <output folder>');
  process.exit(2);
}

function waitForPort(port, ms) {
  const end = Date.now() + ms;
  return new Promise((resolve, reject) => {
    const tryOnce = () => {
      const s = net.connect(port, '127.0.0.1');
      s.on('connect', () => { s.end(); resolve(); });
      s.on('error', () => (Date.now() > end ? reject(new Error('server did not start')) : setTimeout(tryOnce, 100)));
    };
    tryOnce();
  });
}

(async () => {
  const server = spawn('python3', ['-m', 'http.server', '8777', '--bind', '127.0.0.1'], { cwd: path.resolve(inDir), stdio: 'ignore' });
  let code = 0;
  try {
    await waitForPort(8777, 10000);
    const b = await chromium.launch();
    try {
      for (const l of ['en', 'es']) {
        for (const [kind, w] of [['desktop', 1280], ['mobile', 390]]) {
          for (const dsf of [1, 2]) {
            const ctx = await b.newContext({ viewport: { width: w, height: 900 }, deviceScaleFactor: dsf });
            const p = await ctx.newPage();
            await p.goto(`http://127.0.0.1:8777/sample-report.${l}.html`, { waitUntil: 'load' });
            // Since 0.24 the report opens on its map (block 538): capture that view as a person first sees it, down to
            // the end of the map block, which holds the map and its side list («All / N urgent…»). Never press «List».
            // Wait until the map is laid out; if it never is, stop instead of writing an almost empty capture.
            try {
              await p.waitForFunction(() => {
                const m = document.querySelector('#map');
                const svg = m && m.querySelector('.rmap-grid svg');
                return m && m.getBoundingClientRect().height > 0 && svg && svg.getBoundingClientRect().height > 0;
              }, null, { timeout: 10000 });
            } catch (e) {
              throw new Error(`the map (#map) has no height in sample-report.${l}.html`);
            }
            // The end of the map block plus a 24 px margin, never reaching into what comes after it.
            const h = await p.evaluate(() => {
              const m = document.querySelector('#map');
              const bottom = m.getBoundingClientRect().bottom + scrollY;
              let next = m.nextElementSibling;
              while (next && next.getBoundingClientRect().height === 0) next = next.nextElementSibling;
              const limit = next ? next.getBoundingClientRect().top + scrollY - 1 : Infinity;
              return Math.floor(Math.min(bottom + 24, Math.max(bottom, limit)));
            });
            const file = path.join(outDir, `sample-${kind}.${l}${dsf === 2 ? '@2x' : ''}.png`);
            await p.screenshot({ path: file, clip: { x: 0, y: 0, width: w, height: h }, fullPage: true });
            console.log(`${file} ${w}x${h} css px, scale ${dsf}`);
            await ctx.close();
          }
        }
      }
    } finally {
      await b.close();
    }
  } catch (e) {
    console.error(e.message);
    code = 1;
  } finally {
    server.kill();
  }
  process.exit(code);
})();
