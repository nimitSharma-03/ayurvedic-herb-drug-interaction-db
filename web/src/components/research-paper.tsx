import { BookOpen, ExternalLink, FileText } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { ResearchPaper } from "@/lib/types";

/** Study designs worth naming, strongest first; "Journal Article" says nothing. */
const DESIGN_ORDER = [
  "Meta-Analysis",
  "Systematic Review",
  "Randomized Controlled Trial",
  "Clinical Trial, Phase IV",
  "Clinical Trial, Phase III",
  "Clinical Trial, Phase II",
  "Clinical Trial, Phase I",
  "Clinical Trial",
  "Controlled Clinical Trial",
  "Multicenter Study",
  "Observational Study",
  "Comparative Study",
  "Review",
  "Case Reports",
  "Letter",
  "Editorial",
];

export function studyDesigns(paper: ResearchPaper): string[] {
  const types = new Set(paper.publication_types);
  return DESIGN_ORDER.filter((design) => types.has(design)).slice(0, 3);
}

/** "Yin J, Mei Z, Shi S, et al." -- the citation style PubMed itself uses. */
export function authorLine(authors: string[]): string {
  if (authors.length === 0) return "No authors listed";
  if (authors.length <= 3) return authors.join(", ");
  return `${authors.slice(0, 3).join(", ")}, et al.`;
}

/** "Arch Gynecol Obstet. 2022;306(6):1891-1900." */
export function sourceLine(paper: ResearchPaper): string {
  const journal = paper.journal_abbrev || paper.journal;
  let line = journal ? `${journal}.` : "";
  if (paper.year) line += ` ${paper.year}`;
  if (paper.volume) line += `;${paper.volume}`;
  if (paper.issue) line += `(${paper.issue})`;
  if (paper.pages) line += `:${paper.pages}`;
  return `${line.trim()}.`;
}

/**
 * One research paper as PubMed records it: title, authors, journal, year,
 * identifiers, and the abstract's own conclusion, quoted rather than
 * summarised. Every link goes to the paper's real record.
 */
export function ResearchPaperCard({
  paper,
  index,
  compact = false,
}: {
  paper: ResearchPaper;
  index?: number;
  compact?: boolean;
}) {
  const designs = studyDesigns(paper);
  return (
    <article className="flex flex-col gap-2" data-testid="research-paper" data-pmid={paper.pmid}>
      <div className="flex flex-wrap items-center gap-2">
        {index !== undefined ? (
          <span className="font-[family-name:var(--font-mono)] text-sm text-[var(--color-ink-2)]">
            [{index}]
          </span>
        ) : null}
        {designs.map((design) => (
          <Badge key={design} tone={design.includes("Meta") || design.includes("Systematic") ? "verified" : design.includes("Trial") ? "drug" : "neutral"}>
            {design}
          </Badge>
        ))}
      </div>
      <h4 data-verbatim-source="pubmed-title" className={compact ? "text-base font-medium leading-snug" : "text-lg font-medium leading-snug"}>
        <a
          href={paper.pubmed_url}
          target="_blank"
          rel="noreferrer noopener"
          className="underline decoration-[var(--color-line)] underline-offset-4 hover:decoration-[var(--color-primary)]"
        >
          {paper.title}
        </a>
      </h4>
      <p className="text-sm text-[var(--color-ink-2)]">
        {authorLine(paper.authors)} <span className="italic">{sourceLine(paper)}</span>
      </p>
      {!compact && paper.conclusion ? (
        <blockquote data-verbatim-source="pubmed-abstract" className="border-l-2 border-[var(--color-line)] pl-4 text-sm">
          <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-[var(--color-ink-2)]">
            {paper.conclusion_kind === "conclusion"
              ? "Authors' conclusion (from the abstract)"
              : "End of the abstract"}
          </p>
          <p>{paper.conclusion}</p>
        </blockquote>
      ) : null}
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
        <li>
          <a
            href={paper.pubmed_url}
            target="_blank"
            rel="noreferrer noopener"
            className="inline-flex items-center gap-1 font-[family-name:var(--font-mono)] underline decoration-[var(--color-line)] underline-offset-3 hover:decoration-[var(--color-primary)]"
          >
            PMID {paper.pmid}
            <ExternalLink className="size-3" aria-hidden="true" />
            <span className="sr-only"> on PubMed, opens in a new tab</span>
          </a>
        </li>
        {paper.doi_url ? (
          <li>
            <a
              href={paper.doi_url}
              target="_blank"
              rel="noreferrer noopener"
              className="inline-flex items-center gap-1 underline decoration-[var(--color-line)] underline-offset-3 hover:decoration-[var(--color-primary)]"
            >
              <FileText className="size-3.5" aria-hidden="true" />
              DOI {paper.doi}
            </a>
          </li>
        ) : null}
        {paper.pmc_url ? (
          <li>
            <a
              href={paper.pmc_url}
              target="_blank"
              rel="noreferrer noopener"
              className="inline-flex items-center gap-1 underline decoration-[var(--color-line)] underline-offset-3 hover:decoration-[var(--color-primary)]"
            >
              <BookOpen className="size-3.5" aria-hidden="true" />
              Free full text ({paper.pmcid})
            </a>
          </li>
        ) : null}
      </ul>
    </article>
  );
}
