import type { Metadata } from "next";
import { Suspense } from "react";

import { CheckPairForm } from "@/components/check-pair-form";
import { Skeleton } from "@/components/ui/skeleton";
import { examplePairs } from "@/lib/examples";
import { loadDocumented } from "@/lib/server-data";

export const metadata: Metadata = {
  title: "Check a pair",
  description:
    "Check a specific Ayurvedic herb and a specific drug for a documented interaction. Every answer shows its verdict, who verified it and its PubMed sources.",
};

export default async function CheckPage() {
  const documented = await loadDocumented();
  const examples = documented.ok ? examplePairs(documented.data) : [];

  return (
    <div className="page-shell py-12 lg:py-16">
      <div className="mx-auto max-w-5xl">
        <h1 className="heading-rule">Check a pair</h1>
        <p className="mt-4 max-w-[70ch] text-[var(--color-ink-2)]">
          Pick a herb and a drug. You get a verdict, the confidence behind it and the PubMed
          sources it rests on. The answer is the same whichever order you put them in.
        </p>

        <Suspense fallback={<Skeleton className="mt-8 h-64 w-full" />}>
          <CheckPairForm examples={examples} />
        </Suspense>
      </div>
    </div>
  );
}
