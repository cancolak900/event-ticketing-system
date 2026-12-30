// Renders posters.html to posters/*.jpg with the installed Chrome: node seed/render-posters.mjs
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
const { chromium } = createRequire(new URL("../web/package.json", import.meta.url))("playwright-core");
const here = fileURLToPath(new URL(".", import.meta.url));
const browser = await chromium.launch({ channel: "chrome" });
const page = await browser.newPage({ viewport: { width: 3840, height: 3600 } });
await page.goto("file://" + here + "posters.html", { waitUntil: "networkidle" });
await page.evaluate(() => document.fonts.ready);
for (const svg of await page.locator("svg").all())
  await svg.screenshot({ path: `${here}posters/${await svg.getAttribute("id")}.jpg`, type: "jpeg", quality: 88 });
if (process.argv[2]) await page.screenshot({ path: process.argv[2], scale: "css" });
await browser.close();
