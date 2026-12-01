// GTM-137 and GTM-261: the download rows of a home in Chromium, with a Windows, Mac, Linux, iPhone or Android agent.
// node download-os-layout.js <site dir> <path> <width> <mac|windows|linux|iphone|android>   (LAYOUT_CLICK=store|mac|linux clicks that header button)
//   → prints JSON {rows (the band), others, hero: [[text, top, height]], heroCentres, heroWidths, starShown, starAfterLines, overflow}
const http = require('http'), fs = require('fs'), path = require('path');
const { chromium } = require('playwright');
const [root, page_, width, os] = process.argv.slice(2);
const types = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png', '.svg': 'image/svg+xml', '.json': 'application/json', '.jpg': 'image/jpeg' };
const AGENTS = {
  mac: ['Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15', 'macOS', 'MacIntel'],
  windows: ['Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36', 'Windows', 'Win32'],
  linux: ['Mozilla/5.0 (X11; Linux x86_64; rv:132.0) Gecko/20100101 Firefox/132.0', 'Linux', 'Linux x86_64'],
  iphone: ['Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1', '', 'iPhone'],
  android: ['Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Mobile Safari/537.36', 'Android', 'Linux armv81'],
};
const srv = http.createServer((req, res) => {
  let p = decodeURIComponent(req.url.split('?')[0]);
  if (p.endsWith('/')) p += 'index.html';
  const f = path.join(root, path.normalize(p));
  if (!f.startsWith(path.resolve(root)) || !fs.existsSync(f)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': types[path.extname(f)] || 'application/octet-stream' });
  fs.createReadStream(f).pipe(res);
});
srv.listen(0, '127.0.0.1', async () => {
  const b = await chromium.launch();
  try {
    const [ua, uaPlatform, platform] = AGENTS[os || 'mac'];
    const ctx = await b.newContext({ viewport: { width: Number(width), height: 800 }, userAgent: ua });
    await ctx.addInitScript(([u, p]) => {
      Object.defineProperty(navigator, 'userAgentData', { get: () => ({ platform: u }) });
      Object.defineProperty(navigator, 'platform', { get: () => p });
      Object.defineProperty(navigator, 'maxTouchPoints', { get: () => 0 });
    }, [uaPlatform, platform]);
    const pg = await ctx.newPage();
    await pg.route('**/wp-json/**', r => r.abort());
    await pg.route('**/assets/visits/**', r => r.abort());
    await pg.goto(`http://127.0.0.1:${srv.address().port}${page_}`, { waitUntil: 'load' });
    // LAYOUT_FONT: measure with one font instead of the machine's system-ui (whose width differs between Linux
    // distributions), e.g. "Liberation Sans", which has Arial's metrics, as a stand-in for Windows.
    if (process.env.LAYOUT_FONT) await pg.addStyleTag({ content: `*{font-family:"${process.env.LAYOUT_FONT}",Arial,sans-serif !important}` });
    await pg.waitForTimeout(200);
    if (process.env.LAYOUT_CLICK) {
      await ctx.route('**/descargar**', r => r.abort()); await ctx.route('**/download**', r => r.abort()); await ctx.route('**/descarregar**', r => r.abort());
      await ctx.route('**/macos/**', r => r.abort()); await ctx.route('**/linux/**', r => r.abort());
      const sel = { store: '.hero .sbadge', mac: '.hero .hos[href$="/macos/"]', linux: '.hero .hos[href$="/linux/"]' }[process.env.LAYOUT_CLICK];
      // the click is the user's; stop the navigation so the page can be read after it
      await pg.evaluate(s => { document.addEventListener('click', e => e.preventDefault()); document.querySelector(s).click(); }, sel);
      await pg.waitForTimeout(200);
    }
    console.log(JSON.stringify(await pg.evaluate(() => {
      const vis = e => getComputedStyle(e).display !== 'none' && !e.hidden;
      const rows = [...document.querySelectorAll('.dlrow')].filter(d => !d.closest('.hero')).map(d => [...d.children].filter(vis).map(a => {
        const r = a.getBoundingClientRect();
        return [a.textContent || (a.querySelector('img') || {}).alt || '', Math.round(r.top + scrollY), Math.round(r.height)];
      }));
      // GTM-254: the repository line takes the legend's style (.gh) but is not the legend; test_github_line checks it.
      const others = [...document.querySelectorAll('.gh:not([data-gh-line])')].filter(o => !o.closest('.hero')).map(o => [...o.querySelectorAll('a')].filter(vis).map(a => a.textContent));
      const heroItems = [...document.querySelectorAll('.hero .dlrow > a')];
      const hero = heroItems.map(a => { const r = a.getBoundingClientRect(); return [a.textContent.trim(), Math.round(r.top), Math.round(r.height)]; });
      const heroCentres = heroItems.map(a => { const r = a.getBoundingClientRect(); return r.left + r.width / 2; });
      const heroWidths = heroItems.map(a => Math.round(a.getBoundingClientRect().width));
      const card = document.getElementById('star-card'), lines = document.querySelectorAll('.hero .get > .gh');
      const last = lines[lines.length - 1];
      return { rows, others, hero, heroCentres, heroWidths,
        starShown: !card.hidden, starAfterLines: !!(last && (last.compareDocumentPosition(card) & Node.DOCUMENT_POSITION_FOLLOWING)),
        overflow: document.documentElement.scrollWidth > innerWidth };
    })));
  } finally { await b.close(); srv.close(); }
});
