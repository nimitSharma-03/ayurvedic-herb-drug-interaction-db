import {
  BookOpenCheck,
  Bot,
  CircleHelp,
  ScanSearch,
  SearchX,
  UserCheck,
} from "lucide-react";

import { PmidLink } from "@/components/pmid-link";
import { Badge } from "@/components/ui/badge";
import { evidenceLabel } from "@/lib/text";
import { cn } from "@/lib/utils";
import type { VerdictBlock, VerdictValue } from "@/lib/types";

const TONE: Record<VerdictValue, "verified" | "insufficient"> = {
  confirmed: "verified",
  not_documented: "insufficient",
  uncertain: "insufficient",
};

const ICON = {
  confirmed: BookOpenCheck,
  not_documented: SearchX,
  uncertain: CircleHelp,
} as const;

const RULE: Record<VerdictValue, string> = {
  confirmed: "border-l-[var(--color-verified)]",
  not_documented: "border-l-[var(--color-insufficient)]",
  uncertain: "border-l-[var(--color-insufficient)]",
};

/**
 * The answer to a pair check, in one block that cannot be missed.
 *
 * Three things are always on screen together, because the project's claim is
 * that nothing is shown without them:
 *
 *   1. the verdict, in the backend's own wording (confirmed, no documented
 *      interaction, uncertain);
 *   2. the confidence badge: who stands behind the verdict -- a human curator,
 *      or nobody, when the search simply found nothing; and
 *   3. the sources: the PMIDs the verdict rests on, each linked to PubMed, and
 *      how many abstracts were searched for the pair.
 *
 * Everything shown is read from the response's `verdict` block; the card
 * derives nothing medical of its own.
 */
export function VerdictCard({
  verdict,
  compact = false,
}: {
  verdict: VerdictBlock;
  compact?: boolean;
}) {
  const Icon = ICON[verdict.verdict];
  const byAI = verdict.ai_reviewed === true;
  const ConfidenceIcon = byAI ? Bot : verdict.human_reviewed ? UserCheck : ScanSearch;
  const sourcesHeading = {
    curator_confirmed: "Sources a curator confirmed",
    curator_reviewed: "Sources a curator reviewed",
    ai_confirmed: "Sources the AI reviewer (Gemini) confirmed",
    ai_reviewed: "Sources the AI reviewer (Gemini) judged",
  }[verdict.citations_role];

  return (
    <section
      data-testid="verdict-card"
      data-verdict={verdict.verdict}
      data-reviewer={byAI ? "ai" : verdict.human_reviewed ? "human" : "none"}
      aria-label={`Verdict: ${verdict.label}`}
      className={cn(
        "card-surface border-l-4",
        RULE[verdict.verdict],
        compact ? "p-4" : "p-5 sm:p-6",
      )}
    >
      <p className="text-xs font-semibold tracking-[0.14em] text-[var(--color-ink-2)] uppercase">
        Verdict
      </p>
      <div className="mt-2 flex items-start gap-3">
        <Icon
          aria-hidden="true"
          className={cn(
            "mt-1 size-6 shrink-0",
            verdict.verdict === "confirmed"
              ? "text-[var(--color-verified)]"
              : "text-[var(--color-insufficient)]",
          )}
        />
        <h3
          className={compact ? "text-xl" : "text-2xl sm:text-[1.75rem]"}
          data-testid="verdict-label"
        >
          {verdict.label}
        </h3>
      </div>

      <div
        className="mt-4 flex flex-wrap gap-2"
        data-testid="confidence-badges"
      >
        <Badge tone={TONE[verdict.verdict]} data-testid="confidence-badge">
          <ConfidenceIcon aria-hidden="true" />
          {verdict.confidence_label}
        </Badge>
        <Badge tone="neutral">
          Evidence: {evidenceLabel(verdict.evidence_level)}
        </Badge>
      </div>

      {byAI ? (
        <p className="mt-3 text-sm text-[var(--color-ink-2)]" data-testid="ai-review-note">
          This pair was added after the human review. Its evidence sentences were judged by
          an AI model (Google Gemini) under the same curation rules, and no human has
          checked them yet. See How it works for how often the AI agrees with the human
          curator.
        </p>
      ) : null}

      {verdict.note ? (
        <p className="mt-3 text-sm font-medium" data-testid="verdict-note">
          {verdict.note}
        </p>
      ) : null}

      <div className="mt-4 border-t border-[var(--color-line)] pt-4">
        <div data-testid="verdict-citations">
          <p className="text-sm font-medium text-[var(--color-ink-2)]">
            {sourcesHeading}
          </p>
          {verdict.citations.length > 0 ? (
            <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1.5">
              {verdict.citations.map((pmid) => (
                <li key={pmid}>
                  <PmidLink pmid={pmid} />
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-1 text-sm text-[var(--color-ink-2)]">
              No abstract for this pair has a reviewed verdict.
            </p>
          )}
        </div>

        <p
          className="mt-3 text-sm text-[var(--color-ink-2)]"
          data-testid="verdict-screened"
        >
          {verdict.screened_count > 0
            ? `PubMed abstracts searched for this pair: ${verdict.screened_count}.`
            : "No PubMed abstracts were harvested for this pair."}
        </p>
        {!compact && verdict.screened_pmids.length > 0 ? (
          <details className="mt-2">
            <summary className="cursor-pointer text-sm">
              Show the searched abstracts
            </summary>
            <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1.5">
              {verdict.screened_pmids.map((pmid) => (
                <li key={pmid}>
                  <PmidLink pmid={pmid} />
                </li>
              ))}
            </ul>
            {verdict.screened_count > verdict.screened_pmids.length ? (
              <p className="mt-2 text-sm text-[var(--color-ink-2)]">
                The first {verdict.screened_pmids.length} of{" "}
                {verdict.screened_count} are listed.
              </p>
            ) : null}
          </details>
        ) : null}
      </div>
    </section>
  );
}
