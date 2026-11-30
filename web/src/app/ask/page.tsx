import type { Metadata } from "next";
import Link from "next/link";

import { AskForm } from "@/components/ask-form";
import { ApiUnreachable } from "@/components/api-unreachable";
import { loadConditions } from "@/lib/server-data";

export const metadata: Metadata = {
  title: "Topic lookup",
  description:
    "Look up what this database records for a health topic, and the herb-drug pairs to watch. A convenience layer over the pair check; not a recommender.",
};

export default async function AskPage() {
  // Loaded here so the supported-condition chips are on the page before the
  // reader has typed anything, and so an unreachable backend is reported up
  // front rather than after they have written out their problem.
  const conditions = await loadConditions();

  return (
    <div className="page-shell py-12 lg:py-16">
      <h1 className="heading-rule max-w-[24ch]">Topic lookup</h1>
      <p className="mt-4 max-w-[70ch] text-[var(--color-ink-2)]">
        Type a health topic in your own words, in English or Hinglish, to see which herbs
        and drugs this database holds records for and which pairs among them to check.
      </p>
      <div
        role="note"
        data-testid="convenience-note"
        className="mt-6 max-w-[80ch] rounded-[var(--radius-tight)] border border-[var(--color-line)] bg-[var(--color-wash)] p-4 text-sm"
      >
        <p className="font-medium">A convenience layer, not a recommender.</p>
        <p className="mt-1 text-[var(--color-ink-2)]">
          This page lists what the reference tables record for a topic. It does not tell
          you what to take, stop, or how much, and it makes no claim that any herb works.
          For an answer you can rely on, check the specific pair: every pair check shows
          its verdict, who verified it and its PubMed sources.{" "}
          <Link href="/check" className="text-[var(--color-ink)] underline underline-offset-4">
            Check a pair
          </Link>
        </p>
      </div>

      {conditions.ok ? (
        <AskForm supportedConditions={conditions.data.results} note={conditions.data.note} />
      ) : (
        <div className="mt-8">
          <ApiUnreachable error={conditions.error} what="the supported conditions" />
        </div>
      )}
    </div>
  );
}
