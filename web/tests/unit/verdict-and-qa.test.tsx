import { describe, expect, it } from "vitest";
import { render, screen, within } from "@testing-library/react";

import { VerdictCard } from "@/components/verdict-card";
import type { InteractionRecord, QAResponse, StatsResponse } from "@/lib/types";
import { fixture, statsFixture } from "../fixtures";

/**
 * The reframed promise, checked against real captured responses: every pair
 * check carries a verdict, a confidence and its sources, and the card shows all
 * three; every Q&A answer is traceable to a stored record and its PMIDs.
 */

const CHECKS = [
  "check-garlic-warfarin",
  "check-no-documented",
  "check-licorice-warfarin",
  "check-giloy-insulin",
  "check-herb-herb",
  "check-kalonji-clopidogrel",
];

describe("every pair check carries a verdict block", () => {
  it.each(CHECKS)("%s", (name) => {
    const record = fixture<InteractionRecord>(name).response;
    expect(record.verdict).toBeDefined();
    const verdict = record.verdict!;
    expect(["confirmed", "not_documented", "uncertain"]).toContain(verdict.verdict);
    expect(verdict.confidence_label.length).toBeGreaterThan(0);
    if (verdict.verdict === "confirmed") {
      expect(verdict.citations.length).toBeGreaterThan(0);
      expect(verdict.not_a_safety_claim).toBe(false);
    } else {
      expect(verdict.not_a_safety_claim).toBe(true);
      expect(verdict.note).toMatch(/not a safety claim/);
    }
  });
});

describe("the verdict card", () => {
  it.each(CHECKS)("%s shows the verdict, the confidence and the sources", (name) => {
    const verdict = fixture<InteractionRecord>(name).response.verdict!;
    render(<VerdictCard verdict={verdict} />);
    const card = screen.getByTestId("verdict-card");
    expect(within(card).getByTestId("verdict-label").textContent).toBe(verdict.label);
    expect(within(card).getByTestId("confidence-badge").textContent).toContain(
      verdict.confidence_label,
    );
    const citations = within(card).getByTestId("verdict-citations");
    for (const pmid of verdict.citations) {
      expect(within(citations).getByText(`PMID ${pmid}`)).toBeTruthy();
    }
  });

  it("labels an AI-decided pair as AI-verified, never as human-verified", () => {
    const verdict = fixture<InteractionRecord>("check-kalonji-clopidogrel").response.verdict!;
    expect(verdict.confidence).toBe("ai_verified");
    expect(verdict.human_reviewed).toBe(false);
    render(<VerdictCard verdict={verdict} />);
    const card = screen.getByTestId("verdict-card");
    expect(card.getAttribute("data-reviewer")).toBe("ai");
    expect(within(card).getByTestId("confidence-badge").textContent).toMatch(
      /AI-verified \(Gemini\), not reviewed by a human/,
    );
    expect(within(card).getByTestId("ai-review-note").textContent).toMatch(/no human/);
    expect(card.textContent).not.toMatch(/Human-verified/);
  });

  it("never words a non-confirmed verdict as safe", () => {
    for (const name of CHECKS) {
      const verdict = fixture<InteractionRecord>(name).response.verdict!;
      if (verdict.verdict === "confirmed") continue;
      expect(verdict.label.toLowerCase()).not.toMatch(/\bsafe\b/);
    }
  });
});

describe("the Q&A layer is traceable", () => {
  const answered = ["qa-pair-question", "qa-medicine-question", "qa-not-documented"];

  it.each(answered)("%s: every answer names its record and its PMIDs", (name) => {
    const response = fixture<QAResponse>(name).response;
    expect(response.status).toBe("answered");
    expect(response.answers.length).toBeGreaterThan(0);
    for (const answer of response.answers) {
      if (answer.kind === "pair") {
        expect(answer.verdict).toBeDefined();
        if (answer.verdict.verdict === "confirmed") {
          expect(answer.record_id).toBeTruthy();
          expect(answer.citations.length).toBeGreaterThan(0);
        }
      } else {
        for (const entry of answer.documented) {
          expect(entry.record_id).toBeTruthy();
          expect(entry.citations.length).toBeGreaterThan(0);
        }
      }
    }
    expect(response.traceability_note).toMatch(/record/);
  });

  it("declines a recommendation request rather than answering it", () => {
    const response = fixture<QAResponse>("qa-out-of-scope").response;
    expect(response.declined_recommendation).toBe(true);
    expect(response.answers).toEqual([]);
  });

  it("declines a safety question but still states the record", () => {
    const response = fixture<QAResponse>("qa-not-documented").response;
    expect(response.declined_recommendation).toBe(true);
    for (const answer of response.answers) {
      expect(answer.statement).toMatch(/not a safety claim/);
    }
  });
});

describe("stats report precision and the benchmark", () => {
  const stats: StatsResponse = statsFixture();

  it("reports precision with recall explicitly unmeasured", () => {
    expect(stats.precision).not.toBeNull();
    expect(stats.precision!.recall_measured).toBe(false);
    const total = stats.precision!.by_trigger_group.reduce((sum, row) => sum + row.reviewed, 0);
    expect(total).toBe(stats.precision!.overall.reviewed);
  });

  it("summarises the benchmark", () => {
    expect(stats.benchmark).not.toBeNull();
    expect(stats.benchmark!.transformers.length).toBeGreaterThan(0);
  });
});
