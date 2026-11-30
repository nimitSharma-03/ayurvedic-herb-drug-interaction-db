// Capture the screenshots the deck uses, from a running web app.
//   node docs/presentation/capture_screens.js http://localhost:3000
// Writes docs/presentation/img/checker-verdict.png and qa-answer.png.
const path = require("node:path");
const { chromium } = require("playwright");

const base = (process.argv[2] || "http://localhost:3000").replace(/\/+$/, "");
const out = path.join(__dirname, "img");

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({
    viewport: { width: 1280, height: 860 },
    deviceScaleFactor: 2,
    reducedMotion: "reduce",
  });
  const page = await context.newPage();

  await page.goto(`${base}/`, { waitUntil: "networkidle" });
  await page.getByTestId("example-pairs").getByRole("button").first().click();
  const card = page.getByTestId("verdict-card");
  await card.waitFor();
  await page.evaluate(() => {
    const el = document.querySelector('[data-testid="home-checker"]');
    window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 70);
  });
  await page.waitForTimeout(600);
  await page.screenshot({ path: path.join(out, "checker-verdict.png") });

  await page.goto(`${base}/qa`, { waitUntil: "networkidle" });
  await page.getByTestId("qa-examples").getByRole("button").first().click();
  await page.getByTestId("qa-result").waitFor();
  await page.waitForTimeout(800);
  await page.evaluate(() => window.scrollTo(0, 260));
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(out, "qa-answer.png") });

  await browser.close();
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
