import type { Metadata } from "next";

import { QAForm } from "@/components/qa-form";
import { examplePairs } from "@/lib/examples";
import { loadDocumented } from "@/lib/server-data";

export const metadata: Metadata = {
  title: "Ask a question",
  description:
    "Ask about a specific herb and drug in plain words. Every answer is built from a stored, curator-verified record and lists its PubMed sources.",
};

export default async function QAPage() {
  const documented = await loadDocumented();
  const pairs = documented.ok ? examplePairs(documented.data, 2) : [];
  // Example questions are built from names the API returned, so the page
  // itself names no medicine.
  const examples = [
    ...pairs.map((pair) => `Does ${pair.a.toLowerCase()} interact with ${pair.b.toLowerCase()}?`),
    ...pairs.slice(0, 1).map((pair) => `What interacts with ${pair.b.toLowerCase()}?`),
  ];

  return (
    <div className="page-shell py-12 lg:py-16">
      <div className="mx-auto max-w-5xl">
        <h1 className="heading-rule">Ask a question</h1>
        <p className="mt-4 max-w-[70ch] text-[var(--color-ink-2)]">
          Ask about a herb and a drug in your own words. Answers are filled in from the
          stored, curator-verified records and always list the PubMed sources. No
          generative model writes them, and a question no record covers is declined rather
          than guessed.
        </p>
        <QAForm examples={examples} />
      </div>
    </div>
  );
}
