import { ExternalLink, FlaskConical, Info, Microscope, Stethoscope } from "lucide-react";

import { EmptySection } from "@/components/empty-field";
import { ResearchPaperCard } from "@/components/research-paper";
import { Badge } from "@/components/ui/badge";
import type { MedicineResearch, ResearchPaper, StudiedCondition } from "@/lib/types";

const numberFormat = new Intl.NumberFormat("en-IN");

function designSummary(condition: StudiedCondition): string {
  const parts: string[] = [];
  const d = condition.by_design;
  if (d.meta_analysis) parts.push(`${d.meta_analysis} systematic review${d.meta_analysis > 1 ? "s" : ""}/meta-analys${d.meta_analysis > 1 ? "es" : "is"}`);
  if (d.rct) parts.push(`${d.rct} randomised trial${d.rct > 1 ? "s" : ""}`);
  if (d.clinical_trial) parts.push(`${d.clinical_trial} other clinical trial${d.clinical_trial > 1 ? "s" : ""}`);
  if (d.other) parts.push(`${d.other} other stud${d.other > 1 ? "ies" : "y"}`);
  return parts.join(" · ");
}

const FIRST_SHOWN = 10;

function ConditionList({
  conditions,
  testId,
  tone,
}: {
  conditions: StudiedCondition[];
  testId: string;
  tone: "verified" | "mechanism";
}) {
  const first = conditions.slice(0, FIRST_SHOWN);
  const rest = conditions.slice(FIRST_SHOWN);
  return (
    <div data-testid={testId}>
      <ConditionItems conditions={first} tone={tone} />
      {rest.length ? (
        <details className="mt-3">
          <summary className="cursor-pointer text-sm font-medium underline underline-offset-4">
            Show {rest.length} more condition{rest.length > 1 ? "s" : ""}
          </summary>
          <ConditionItems conditions={rest} tone={tone} />
        </details>
      ) : null}
    </div>
  );
}

function ConditionItems({
  conditions,
  tone,
}: {
  conditions: StudiedCondition[];
  tone: "verified" | "mechanism";
}) {
  return (
    <ul className="mt-5 grid gap-3">
      {conditions.map((condition) => (
        <li key={condition.mesh_ui} className="card-surface" data-testid="studied-condition">
          <details className="group">
            <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-3 gap-y-2 p-5">
              <span className="mr-auto text-lg font-medium">{condition.name}</span>
              <Badge tone={tone}>
                {condition.paper_count} paper{condition.paper_count > 1 ? "s" : ""}
              </Badge>
              <span className="w-full text-sm text-[var(--color-ink-2)]">
                {designSummary(condition)}
                <span className="ml-2 text-[var(--color-ink)] underline underline-offset-4 group-open:hidden">
                  Show papers
                </span>
                <span className="ml-2 hidden text-[var(--color-ink)] underline underline-offset-4 group-open:inline">
                  Hide papers
                </span>
              </span>
            </summary>
            <div className="flex flex-col gap-5 border-t border-[var(--color-line)] p-5">
              {condition.papers.map((paper) => (
                <ResearchPaperCard key={paper.pmid} paper={paper} />
              ))}
              <a
                href={condition.mesh_url}
                target="_blank"
                rel="noreferrer noopener"
                className="inline-flex w-fit items-center gap-1 text-sm text-[var(--color-ink-2)] underline underline-offset-4"
              >
                What &ldquo;{condition.name}&rdquo; means in MeSH (NLM)
                <ExternalLink className="size-3" aria-hidden="true" />
              </a>
            </div>
          </details>
        </li>
      ))}
    </ul>
  );
}

function PaperList({ papers, testId }: { papers: ResearchPaper[]; testId: string }) {
  return (
    <ol className="mt-5 grid gap-4" data-testid={testId}>
      {papers.map((paper) => (
        <li key={paper.pmid} className="card-surface p-5 sm:p-6">
          <ResearchPaperCard paper={paper} />
        </li>
      ))}
    </ol>
  );
}

/**
 * Real research for one medicine: the conditions it has been studied for, and
 * the strongest and newest papers about it, each a PubMed record with a link.
 *
 * Nothing here is written by this app or by a model. The conditions are MeSH
 * disease headings NLM's indexers put on clinical papers about the medicine;
 * the papers' titles, authors, journals and conclusions are PubMed's own.
 */
export function ResearchSection({ research }: { research: MedicineResearch }) {
  const { counts } = research;
  const harvested = research.generated_at.slice(0, 10);

  return (
    <>
      <section className="mt-12" id="conditions" aria-labelledby="conditions-heading">
        <h2 id="conditions-heading" className="heading-rule text-2xl sm:text-[2rem]">
          Conditions it has been studied for
        </h2>
        <div
          role="note"
          className="mt-4 flex max-w-[80ch] gap-3 rounded-[var(--radius-tight)] border border-[var(--color-line)] bg-[var(--color-wash)] p-4 text-sm"
        >
          <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <p>{research.note}</p>
        </div>

        <h3 className="mt-8 flex items-center gap-2 text-xl">
          <Stethoscope className="size-5" aria-hidden="true" />
          In human clinical research
        </h3>
        <p className="mt-2 max-w-[75ch] text-sm text-[var(--color-ink-2)]">
          From the {numberFormat.format(counts.clinical_pool_examined)} most relevant of{" "}
          {numberFormat.format(counts.human_clinical_pool)} human clinical papers about{" "}
          {research.name} on PubMed. Open a condition to see the papers behind it.
        </p>
        {research.conditions_studied.length ? (
          <ConditionList conditions={research.conditions_studied} testId="conditions-clinical" tone="verified" />
        ) : (
          <div className="mt-4">
            <EmptySection>
              No human clinical paper about {research.name} on PubMed is indexed as studying it
              for a specific condition. That means the human evidence is thin, not that it has
              been ruled out.
            </EmptySection>
          </div>
        )}

        {research.conditions_preclinical.length ? (
          <>
            <h3 className="mt-10 flex items-center gap-2 text-xl">
              <Microscope className="size-5" aria-hidden="true" />
              In lab and animal studies only
            </h3>
            <p className="mt-2 max-w-[75ch] text-sm text-[var(--color-ink-2)]">
              Tested in animals, not in people. Results in animals often do not hold in
              humans, so treat these as leads for research, not as uses. From{" "}
              {numberFormat.format(counts.preclinical_pool_examined ?? 0)} animal studies.
            </p>
            <ConditionList
              conditions={research.conditions_preclinical}
              testId="conditions-preclinical"
              tone="mechanism"
            />
          </>
        ) : null}
      </section>

      <section className="mt-12" id="research" aria-labelledby="research-heading">
        <h2 id="research-heading" className="heading-rule text-2xl sm:text-[2rem]">
          Research papers
        </h2>
        <p className="mt-4 max-w-[75ch] text-[var(--color-ink-2)]">
          PubMed holds {numberFormat.format(counts.focused)} papers about {research.name} (
          {numberFormat.format(counts.systematic_reviews_and_meta_analyses)} systematic reviews
          or meta-analyses, {numberFormat.format(counts.clinical_trials)} clinical trials). The
          most relevant are below; every title links to its PubMed record.
        </p>
        <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
          <a
            href={research.pubmed_url}
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex items-center gap-1 underline underline-offset-4"
            data-testid="pubmed-search-link"
          >
            See all {numberFormat.format(counts.focused)} on PubMed
            <ExternalLink className="size-3" aria-hidden="true" />
          </a>
          <span className="text-[var(--color-ink-2)]">
            Search used: <code className="text-xs">{research.pubmed_query}</code>
          </span>
        </p>

        <h3 className="mt-8 flex items-center gap-2 text-xl">
          <FlaskConical className="size-5" aria-hidden="true" />
          Systematic reviews and meta-analyses
        </h3>
        {research.meta_analyses.length ? (
          <PaperList papers={research.meta_analyses} testId="papers-meta" />
        ) : (
          <div className="mt-4">
            <EmptySection>No systematic review or meta-analysis about {research.name} is on PubMed yet.</EmptySection>
          </div>
        )}

        <h3 className="mt-10 text-xl">Clinical trials</h3>
        {research.clinical_trials.length ? (
          <PaperList papers={research.clinical_trials} testId="papers-trials" />
        ) : (
          <div className="mt-4">
            <EmptySection>No clinical trial about {research.name} is on PubMed yet.</EmptySection>
          </div>
        )}

        <h3 className="mt-10 text-xl">Most recent papers</h3>
        {research.recent.length ? (
          <PaperList papers={research.recent} testId="papers-recent" />
        ) : null}

        <p className="mt-6 text-xs text-[var(--color-ink-2)]">
          {research.source} Harvested {harvested}.
        </p>
      </section>
    </>
  );
}
