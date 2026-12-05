import { expect, test } from "@playwright/test";

import { apiGet, expectNoForbiddenOutput } from "./helpers";
import type { DocumentedInteractionsResponse, InteractionRecord } from "@/lib/types";

/**
 * The reframed promise, end to end against the real API: every answer on
 * screen carries its verdict, its confidence badge and its sources, and the Q&A
 * layer only ever shows what a stored record says.
 */

async function documentedPair() {
  const data = await apiGet<DocumentedInteractionsResponse>(
    "/interactions/documented?pair_kind=ayurvedic_allopathic",
  );
  const record = data.results[0]!;
  const herb = record.medicine_a.medicine_type === "herb" ? record.medicine_a : record.medicine_b;
  const drug = herb === record.medicine_a ? record.medicine_b : record.medicine_a;
  return { herb: herb.name, drug: drug.name, record };
}

test.describe("the verdict card on /check", () => {
  test("a documented pair shows verdict, curator badge and every cited PMID", async ({ page }) => {
    const { herb, drug } = await documentedPair();
    const check = await apiGet<InteractionRecord>(
      `/interactions/check?medicine_a=${encodeURIComponent(herb)}&medicine_b=${encodeURIComponent(drug)}`,
    );
    await page.goto(`/check?a=${encodeURIComponent(herb)}&b=${encodeURIComponent(drug)}`);
    await page.getByRole("button", { name: "Check this pair" }).click();

    const card = page.getByTestId("verdict-card");
    await expect(card).toHaveAttribute("data-verdict", "confirmed");
    await expect(card.getByTestId("verdict-label")).toHaveText(check.verdict!.label);
    await expect(card.getByTestId("confidence-badge")).toContainText(
      check.verdict!.confidence_label,
    );
    for (const pmid of check.verdict!.citations) {
      await expect(card.getByTestId("verdict-citations")).toContainText(`PMID ${pmid}`);
    }
    await expectNoForbiddenOutput(page);
  });

  test("a pair with no finding says so, and says it is not a safety claim", async ({ page }) => {
    const data = await apiGet<{ results: InteractionRecord[] }>(
      "/medicines/herb-ashwagandha/interactions?category=allopathic&status=no_documented_interaction",
    );
    const other = data.results[0]!.medicine_b;
    await page.goto(`/check?a=Ashwagandha&b=${encodeURIComponent(other.name)}`);
    await page.getByRole("button", { name: "Check this pair" }).click();

    const card = page.getByTestId("verdict-card");
    await expect(card).toHaveAttribute("data-verdict", "not_documented");
    await expect(card.getByTestId("verdict-note")).toContainText("not a safety claim");
    await expect(card.getByTestId("verdict-screened")).toBeVisible();
  });
});

test.describe("the Q&A page", () => {
  test("shows the stored record beside the AI answer, with its sources", async ({ page }) => {
    test.setTimeout(150_000);
    const { herb, drug } = await documentedPair();
    await page.goto("/qa");
    await page.getByTestId("ai-question").fill(`Does ${herb} interact with ${drug}?`);
    await page.getByRole("button", { name: "Ask" }).click();

    // The AI answer needs GEMINI_API_KEY on the backend; with or without it,
    // the curator-verified record is shown once the AI request has settled.
    await expect(page.getByTestId("ai-result").or(page.getByTestId("ai-error"))).toBeVisible({
      timeout: 120_000,
    });
    const result = page.getByTestId("qa-records").getByTestId("qa-result");
    await expect(result).toHaveAttribute("data-status", "answered");
    const answer = result.getByTestId("qa-answer").first();
    await expect(answer.getByTestId("verdict-card")).toHaveAttribute("data-verdict", "confirmed");
    await expect(answer).toContainText("Record:");
    await expect(result.getByTestId("qa-traceability")).toBeVisible();
    await expectNoForbiddenOutput(page);
  });

  test("an emergency is answered with the emergency panel, not an AI answer", async ({ page }) => {
    await page.goto("/qa");
    await page.getByTestId("ai-question").fill("I have crushing chest pain and cannot breathe");
    await page.getByRole("button", { name: "Ask" }).click();
    await expect(page.getByTestId("emergency")).toBeVisible({ timeout: 60_000 });
    await expect(page.getByTestId("ai-answer-text")).toHaveCount(0);
  });

  test("the topic lookup says it is a convenience layer, not a recommender", async ({ page }) => {
    await page.goto("/ask");
    await expect(page.getByTestId("convenience-note")).toContainText("not a recommender");
  });
});

test.describe("research on a medicine page", () => {
  test("lists studied conditions and real PubMed papers with links", async ({ page }) => {
    const { herb } = await documentedPair();
    await page.goto(`/medicines/herb-${herb.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`);
    await expect(page.locator("#research")).toBeVisible();
    const paper = page.locator("#research").getByTestId("research-paper").first();
    await expect(paper).toBeVisible();
    const pmid = await paper.getAttribute("data-pmid");
    await expect(paper.getByRole("link", { name: new RegExp(`PMID ${pmid}`) })).toHaveAttribute(
      "href",
      `https://pubmed.ncbi.nlm.nih.gov/${pmid}/`,
    );
    await expect(page.getByTestId("pubmed-search-link")).toHaveAttribute("href", /pubmed\.ncbi\.nlm\.nih\.gov/);
  });
});
