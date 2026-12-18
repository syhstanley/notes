// Render the first <svg> of an HTML file to a 2x PNG.
// usage: node tools/render-diagram.cjs <in.html> <out.png>
const path = require('path');
const { chromium } = require('playwright');

(async () => {
  const [inp, out] = process.argv.slice(2);
  if (!inp || !out) { console.error('usage: render-diagram.cjs <in.html> <out.png>'); process.exit(1); }
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 2400, height: 2400 }, deviceScaleFactor: 2 });
  await page.goto('file://' + path.resolve(inp));
  await page.evaluate(() => document.fonts.ready);
  await page.locator('svg').first().screenshot({ path: out });
  await browser.close();
  console.log(`wrote ${out}`);
})();
