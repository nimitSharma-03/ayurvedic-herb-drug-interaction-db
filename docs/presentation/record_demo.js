// Record the fallback demo video from a running web app, following the demo
// script in README.md. Writes docs/presentation/demo-walkthrough.webm.
//
//   node docs/presentation/record_demo.js https://<web-service>.onrender.com
//
// Wake a sleeping free-plan deployment first (open it once), or the recording
// starts on the host's loading page.
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const base = (process.argv[2] || "http://localhost:3000").replace(/\/+$/, "");
const target = path.join(__dirname, "demo-walkthrough.webm");
const size = { width: 1280, height: 800 };

const pause = (page, ms) => page.waitForTimeout(ms);

async function smoothScrollTo(page, selector, offset = 80) {
  await page.evaluate(
    ({ selector, offset }) => {
      const el = document.querySelector(selector);
      if (!el) return;
      window.scrollTo({ top: el.getBoundingClientRect().top + window.scrollY - offset, behavior: "smooth" });
    },
    { selector, offset },
  );
  await pause(page, 1500);
}

async function typeSlowly(locator, text) {
  await locator.click();
  await locator.pressSequentially(text, { delay: 45 });
}

(async () => {
  const dir = fs.mkdtempSync(path.join(require("node:os").tmpdir(), "demo-"));
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: size, recordVideo: { dir, size } });
  const page = await context.newPage();
  page.setDefaultTimeout(60_000);

  // 1. The first screen is the pair checker.
  await page.goto(`${base}/`, { waitUntil: "networkidle" });
  await page.getByTestId("example-pairs").waitFor();
  await pause(page, 3500);

  // 2. A documented pair: verdict, curator badge, PMIDs.
  await page.getByTestId("example-pairs").getByRole("button").first().click();
  await page.getByTestId("verdict-card").waitFor();
  await smoothScrollTo(page, '[data-testid="verdict-card"]', 140);
  await pause(page, 4000);

  // 3. A pair with no finding: "not a safety claim".
  await page.goto(`${base}/check`, { waitUntil: "networkidle" });
  for (const [id, name] of [["pick-a", "Ashwagandha"], ["pick-b", "Aspirin"]]) {
    await page.getByTestId(id).click();
    await page.getByPlaceholder("Search herbs and medicines").pressSequentially(name, { delay: 45 });
    const option = page.getByTestId("combobox-option").filter({ hasText: name }).first();
    await option.waitFor();
    await pause(page, 600);
    await option.click();
    await pause(page, 400);
  }
  await page.getByRole("button", { name: "Check this pair" }).click();
  await page.getByTestId("verdict-card").waitFor();
  await smoothScrollTo(page, '[data-testid="verdict-card"]', 140);
  await pause(page, 3500);

  // 4. Swap: same answer either order.
  await page.getByTestId("swap").click();
  await page.getByTestId("same-either-order").waitFor().catch(() => {});
  await pause(page, 2500);

  // 5. The Q&A layer: a traceable answer, then a declined recommendation.
  await page.goto(`${base}/qa`, { waitUntil: "networkidle" });
  await pause(page, 1200);
  await page.getByTestId("qa-examples").getByRole("button").first().click();
  await page.getByTestId("qa-result").waitFor();
  await pause(page, 1500);
  await smoothScrollTo(page, '[data-testid="qa-answer"]', 100);
  await pause(page, 3500);
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "smooth" }));
  await pause(page, 1000);
  const box = page.getByTestId("qa-question");
  await box.fill("");
  await typeSlowly(box, "What should I take for a headache?");
  await page.getByRole("button", { name: "Ask" }).click();
  await page.getByTestId("qa-declined").waitFor();
  await pause(page, 3500);

  // 6. How it works: precision by trigger group, then the benchmark.
  await page.goto(`${base}/how-it-works`, { waitUntil: "networkidle" });
  await smoothScrollTo(page, "#precision", 80);
  await pause(page, 4500);
  await smoothScrollTo(page, "#benchmark", 80);
  await pause(page, 4500);

  const video = page.video();
  await context.close();
  await browser.close();
  fs.copyFileSync(await video.path(), target);
  console.log(`Wrote ${target}`);
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
