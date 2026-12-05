import type { Metadata } from "next";

import { AIQAForm } from "@/components/ai-qa-form";
import { examplePairs } from "@/lib/examples";
import { loadDocumented } from "@/lib/server-data";

export const metadata: Metadata = {
  title: "Ask a question",
  description:
    "Ask about a herb, a drug or a disease in English or Hindi. An AI answer written only from real PubMed research papers, with every paper cited and linked.",
};

interface PageProps {
  searchParams: Promise<{ q?: string | string[] }>;
}

export default async function QAPage({ searchParams }: PageProps) {
  const params = await searchParams;
  const initial = Array.isArray(params.q) ? params.q[0] : params.q;
  const documented = await loadDocumented();
  const pairs = documented.ok ? examplePairs(documented.data, 2) : [];
  // Example questions are built from names the API returned, so the page
  // itself names no medicine.
  const examples = [
    ...pairs.slice(0, 1).map((pair) => `Does ${pair.a.toLowerCase()} interact with ${pair.b.toLowerCase()}?`),
    ...pairs.slice(0, 1).map((pair) => `${pair.a} के बारे में शोध क्या कहता है?`),
    ...pairs.slice(1, 2).map((pair) => `${pair.a} और ${pair.b} को साथ लेने से क्या होता है?`),
    ...pairs.slice(1, 2).map((pair) => `What has ${pair.a.toLowerCase()} been studied for?`),
  ];

  return (
    <div className="page-shell py-12 lg:py-16">
      <div className="mx-auto max-w-5xl">
        <h1 className="heading-rule">Ask a question</h1>
        <p className="mt-4 max-w-[70ch] text-[var(--color-ink-2)]">
          Ask about a herb, a medicine, a disease, or how two of them interact, in English or
          Hindi (हिंदी). The server searches PubMed for real research papers and an AI model
          (Google Gemini) writes the answer from those papers only. Every claim cites its
          paper, every citation is checked against the papers actually found, and each one
          links to its PubMed record so you can read it yourself.
        </p>
        <p className="mt-3 max-w-[70ch] text-sm text-[var(--color-ink-2)]">
          When the question names herbs or drugs this database holds, the curator-verified
          records (not written by AI) are shown below the answer.
        </p>
        <AIQAForm examples={examples} initialQuestion={initial?.slice(0, 500)} />
      </div>
    </div>
  );
}
