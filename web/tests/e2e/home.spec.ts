import { expect, test } from "@playwright/test";

import {
  apiGet,
  expectNoForbiddenOutput,
  expectNoHorizontalScroll,
  setDarkTheme,
  setLightTheme,
} from "./helpers";
import type { StatsResponse } from "@/lib/types";

test.describe("the home page", () => {
  test("opens on the pair check, framed as a lookup tool", async ({ page }) => {
    await page.goto("/");
    await expect(
      page.getByRole("heading", {
        name: "Check a herb and a drug. See what the literature records.",
        level: 1,
      }),
    ).toBeVisible();
    await expect(page.getByTestId("hero-framing")).toContainText("citation-backed lookup tool");
    // The checker itself, in the hero: the first screen is the lookup, never a
    // free-text "describe your problem" box.
    const checker = page.getByTestId("home-checker");
    await expect(checker).toBeVisible();
    await expect(checker.getByRole("button", { name: "Check this pair" })).toBeVisible();
    await expect(page.getByTestId("problem-text")).toHaveCount(0);
    await expectNoForbiddenOutput(page);
  });

  test("answers a pair on the home page with its verdict, confidence and sources", async ({
    page,
  }) => {
    await page.goto("/");
    const checker = page.getByTestId("home-checker");
    await checker.getByTestId("example-pairs").getByRole("button").first().click();
    const card = checker.getByTestId("verdict-card");
    await expect(card).toBeVisible();
    await expect(card).toHaveAttribute("data-verdict", "confirmed");
    await expect(card.getByTestId("confidence-badge")).toContainText("curator");
    await expect(card.getByTestId("verdict-citations").getByRole("link").first()).toHaveAttribute(
      "href",
      /pubmed\.ncbi\.nlm\.nih\.gov/,
    );
    await expectNoForbiddenOutput(page);
  });

  test("states the measured precision and that recall is unmeasured", async ({ page }) => {
    const stats = await apiGet<StatsResponse>("/stats");
    await page.goto("/");
    const line = page.getByTestId("home-precision");
    await expect(line).toContainText(String(stats.precision!.overall.confirmed));
    await expect(line).toContainText("Recall has not been measured");
  });

  test("shows the pipeline counts the backend reports, not written-in ones", async ({
    page,
  }) => {
    const stats = await apiGet<StatsResponse>("/stats");
    await page.goto("/");

    const card = page.getByTestId("pipeline-card");
    await expect(card).toBeVisible();

    // The count-up ends on the real value, so waiting for it settles the test
    // and checks the animation does not leave a wrong number on screen.
    for (const value of [
      stats.literature.pairs_searched,
      stats.literature.abstracts_harvested,
      stats.literature.candidate_sentences,
      stats.literature.documented_pairs,
    ]) {
      expect(value).not.toBeNull();
      await expect(card).toContainText(value!.toLocaleString("en-IN"), {
        timeout: 10_000,
      });
    }
  });

  test("shows the scope from the backend", async ({ page }) => {
    const stats = await apiGet<StatsResponse>("/stats");
    await page.goto("/");
    const strip = page.getByTestId("scope-strip");
    await expect(strip).toContainText(String(stats.scope.herbs));
    await expect(strip).toContainText(String(stats.scope.drugs));
    await expect(strip).toContainText(String(stats.scope.conditions));
  });

  test("the footer carries the disclaimer, the scope and the how-it-works link", async ({
    page,
  }) => {
    const stats = await apiGet<StatsResponse>("/stats");
    await page.goto("/");
    const footer = page.locator("footer");
    await expect(footer).toContainText("Not medical advice");
    await expect(footer).toContainText(String(stats.scope.herbs));
    await expect(footer.getByRole("link", { name: "How it works" })).toBeVisible();
  });
});

test.describe("the theme", () => {
  test("switches, is remembered, and does not flash on the next page", async ({ page }) => {
    await page.goto("/");
    await expect(page.locator("html")).not.toHaveAttribute("data-theme", "dark");

    await setDarkTheme(page);
    const darkBackground = await page.evaluate(
      () => getComputedStyle(document.body).backgroundColor,
    );

    // Remembered across a navigation, and applied before the first paint: the
    // attribute is already on <html> when the new document's HTML is parsed.
    await page.goto("/medicines");
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    expect(
      await page.evaluate(() => getComputedStyle(document.body).backgroundColor),
    ).toBe(darkBackground);

    await setLightTheme(page);
    const lightBackground = await page.evaluate(
      () => getComputedStyle(document.body).backgroundColor,
    );
    expect(lightBackground).not.toBe(darkBackground);

    await page.reload();
    await expect(page.getByTestId("theme-toggle")).toHaveAttribute(
      "data-theme-state",
      "light",
    );
  });

  test("the inline script sets the theme before anything renders", async ({ page }) => {
    await page.goto("/");
    await setDarkTheme(page);

    // Block the page's own scripts: whatever theme survives was applied by the
    // blocking inline script in <head>, which is the thing that prevents a
    // flash of the light page.
    await page.route("**/_next/static/chunks/**", (route) => route.abort());
    await page.goto("/how-it-works");
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await page.unroute("**/_next/static/chunks/**");
  });
});

/**
 * The hero's drawn layers and its particle field.
 *
 * Decorative, so none of this is about what they look like. What is worth
 * testing is that they are kept out of the accessibility tree, that they never
 * sit between the reader and the hero's own buttons, that the hero is composed
 * by the server's markup alone, and that a reader who asked for less motion
 * gets a still hero with no WebGL at all.
 */
test.describe("the hero's drawn layers and particle field", () => {
  test("are hidden from assistive technology and do not swallow the CTAs", async ({
    page,
  }) => {
    await page.goto("/");

    const art = page.getByTestId("hero-art");
    await expect(art).toHaveAttribute("aria-hidden", "true");

    // The particle field loads once the browser is idle, if WebGL is there at
    // all. Whatever canvas it adds must be hidden and must not take clicks.
    await page.waitForTimeout(2500);
    const canvases = page.locator("canvas");
    for (let index = 0; index < (await canvases.count()); index += 1) {
      await expect(canvases.nth(index)).toHaveAttribute("aria-hidden", "true");
      expect(await canvases.nth(index).evaluate((node) => getComputedStyle(node).pointerEvents)).toBe(
        "none",
      );
    }

    await page
      .getByTestId("hero")
      .getByRole("button", { name: "Check this pair" })
      .waitFor();
    await page.getByTestId("example-pairs").getByRole("button").first().click();
    await expect(page.getByTestId("verdict-card")).toBeVisible();
  });

  test("still compose the hero with every script blocked", async ({ page }) => {
    // Whatever is on screen was sent by the server, the drawn layers included.
    await page.route("**/_next/static/chunks/**", (route) => route.abort());
    await page.goto("/");

    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByTestId("hero-art").locator("svg").first()).toBeVisible();
    await page.unroute("**/_next/static/chunks/**");
  });

  test.describe("for a reader who asked for less motion", () => {
    test.use({ reducedMotion: "reduce" });

    test("hold completely still, with no canvas", async ({ page }) => {
      await page.goto("/", { waitUntil: "networkidle" });
      const art = page.getByTestId("hero-art");
      await expect(art).toBeVisible();
      await expect(page.getByTestId("example-pairs")).toBeVisible();

      // The hero now holds the checker and is taller than the window, so an
      // element screenshot would scroll (and move the scroll-driven layers).
      // The visible screen is what has to hold still.
      const first = await page.screenshot();
      await page.waitForTimeout(2500);
      const second = await page.screenshot();
      expect(
        Buffer.compare(first, second),
        "a hero layer moved under prefers-reduced-motion",
      ).toBe(0);
      // Past the point the particle field would have loaded: none was added.
      await expect(page.locator("canvas")).toHaveCount(0);
    });
  });
});

/**
 * The hero is one screen.
 *
 * The headline, the framing line and the checker's pickers have to be on screen
 * before the reader scrolls, at the laptop sizes this is actually read on. Checked by asking the
 * browser where each element is, rather than by measuring the hero box, so a
 * change to the header height or to the type scale that pushes a button under
 * the fold fails here.
 */
test.describe("the hero fits one screen", () => {
  const laptops = [
    { width: 1366, height: 768 },
    { width: 1440, height: 900 },
    { width: 1536, height: 864 },
  ];

  for (const viewport of laptops) {
    test(`at ${viewport.width}x${viewport.height}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await page.goto("/");

      const hero = page.getByTestId("hero");
      const targets = [
        hero.getByRole("heading", { level: 1 }),
        hero.getByTestId("hero-framing"),
        hero.getByTestId("pick-a"),
      ];

      expect(await page.evaluate(() => window.scrollY)).toBe(0);
      for (const target of targets) {
        const box = await target.boundingBox();
        expect(box, "the element is not laid out at all").not.toBeNull();
        expect(
          box!.y + box!.height,
          `${viewport.width}x${viewport.height}: the hero does not fit one screen`,
        ).toBeLessThanOrEqual(viewport.height);
      }
    });
  }
});

test.describe("narrow screens", () => {
  test.use({ viewport: { width: 360, height: 760 } });

  const paths = [
    "/",
    "/ask",
    "/check",
    "/qa",
    "/medicines",
    "/how-it-works",
    "/medicines/herb-turmeric",
  ];

  for (const path of paths) {
    test(`${path} renders at 360px with no sideways scroll`, async ({ page }) => {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expectNoHorizontalScroll(page);
    });
  }
});

/**
 * The velocity band between the hero and the figures. Decorative: hidden from
 * assistive technology, moving on its own, and still under reduced motion.
 */
test.describe("the velocity band", () => {
  test("is aria-hidden and drifts sideways", async ({ page }) => {
    await page.goto("/");
    const band = page.getByTestId("velocity-band");
    await expect(band).toHaveAttribute("aria-hidden", "true");
    await band.scrollIntoViewIfNeeded();

    const track = page.getByTestId("velocity-track");
    const before = await track.evaluate((node) => getComputedStyle(node).transform);
    await page.waitForTimeout(800);
    const after = await track.evaluate((node) => getComputedStyle(node).transform);
    expect(after).not.toBe(before);
    await expectNoHorizontalScroll(page);
  });

  test.describe("for a reader who asked for less motion", () => {
    test.use({ reducedMotion: "reduce" });

    test("holds still", async ({ page }) => {
      await page.goto("/");
      const track = page.getByTestId("velocity-track");
      await track.scrollIntoViewIfNeeded();
      await page.mouse.wheel(0, 400);
      await page.waitForTimeout(800);
      expect(await track.evaluate((node) => getComputedStyle(node).transform)).toBe("none");
    });
  });
});

/**
 * The hero headline's letters move away from the cursor. The heading is still
 * read as one sentence, and nothing moves under reduced motion.
 */
test.describe("the hero headline", () => {
  const HEADLINE = "Check a herb and a drug. See what the literature records.";

  test("is one accessible sentence whose letters drift from the cursor", async ({ page }) => {
    await page.goto("/");
    const heading = page.getByRole("heading", { name: HEADLINE, level: 1 });
    await expect(heading).toHaveAttribute("aria-label", HEADLINE);
    await expect(heading.locator("[data-letter]").first()).toBeVisible();
    for (const word of await heading.locator(":scope > span").all()) {
      await expect(word).toHaveAttribute("aria-hidden", "true");
    }

    const letter = heading.locator("[data-letter]").nth(3);
    const box = (await letter.boundingBox())!;
    await page.mouse.move(box.x + box.width / 2 + 6, box.y + box.height / 2);
    await page.mouse.move(box.x + box.width / 2 + 4, box.y + box.height / 2, { steps: 4 });
    await expect
      .poll(() => letter.evaluate((node) => (node as HTMLElement).style.transform))
      .not.toBe("");
  });

  test.describe("for a reader who asked for less motion", () => {
    test.use({ reducedMotion: "reduce" });

    test("holds still", async ({ page }) => {
      await page.goto("/");
      const letter = page.getByRole("heading", { level: 1 }).locator("[data-letter]").nth(3);
      const box = (await letter.boundingBox())!;
      await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 4 });
      await page.waitForTimeout(400);
      expect(await letter.evaluate((node) => (node as HTMLElement).style.transform)).toBe("");
    });
  });
});

/** The 404's eyes follow the cursor, and hold still under reduced motion. */
test.describe("the 404 eyes", () => {
  test("are aria-hidden and look toward the cursor", async ({ page }) => {
    await page.goto("/nowhere-at-all");
    const eyes = page.getByTestId("watching-eyes");
    await expect(eyes).toHaveAttribute("aria-hidden", "true");
    await expect(page.getByRole("link", { name: "Back to home" })).toHaveAttribute("href", "/");

    await page.mouse.move(5, 5);
    await page.mouse.move(10, 10, { steps: 3 });
    const iris = eyes.locator("svg").first().locator("g");
    await expect.poll(() => iris.getAttribute("transform")).not.toBeNull();
  });

  test.describe("for a reader who asked for less motion", () => {
    test.use({ reducedMotion: "reduce" });

    test("hold still", async ({ page }) => {
      await page.goto("/nowhere-at-all");
      await page.mouse.move(5, 5);
      await page.mouse.move(10, 10, { steps: 3 });
      await page.waitForTimeout(400);
      const iris = page.getByTestId("watching-eyes").locator("svg").first().locator("g");
      expect(await iris.getAttribute("transform")).toBeNull();
    });
  });
});
