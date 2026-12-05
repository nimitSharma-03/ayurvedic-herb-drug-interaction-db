"use client";

import * as React from "react";
import Link from "next/link";
import { Bot, ExternalLink, Loader2, ShieldCheck, TriangleAlert } from "lucide-react";

import { Disclaimer } from "@/components/disclaimer";
import { QAResult } from "@/components/qa-form";
import { Emergency } from "@/components/recommend-answer";
import { ResearchPaperCard } from "@/components/research-paper";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import type { ApiError } from "@/lib/api";
import { api, asApiError } from "@/lib/api";
import type { AIAnswerResponse, QAResponse, ResearchPaper } from "@/lib/types";

const MAX_LENGTH = 500;

/**
 * Inline text: **bold** and [PMID:n] citations. A citation becomes a numbered
 * link to the paper's PubMed record, numbered as in the sources list below.
 */
function Inline({ text, numbers, papers }: { text: string; numbers: Map<string, number>; papers: Map<string, ResearchPaper> }) {
  const nodes: React.ReactNode[] = [];
  const pieces = text.split(/(\*\*[^*]+\*\*|\[PMID:\d{4,9}\])/g);
  pieces.forEach((piece, index) => {
    if (!piece) return;
    const bold = /^\*\*([^*]+)\*\*$/.exec(piece);
    if (bold) {
      nodes.push(<strong key={index}>{bold[1]}</strong>);
      return;
    }
    const cite = /^\[PMID:(\d{4,9})\]$/.exec(piece);
    if (cite) {
      const pmid = cite[1]!;
      const paper = papers.get(pmid);
      nodes.push(
        <a
          key={index}
          href={paper?.pubmed_url ?? `https://pubmed.ncbi.nlm.nih.gov/${pmid}/`}
          target="_blank"
          rel="noreferrer noopener"
          title={paper ? `${paper.title} (PMID ${pmid})` : `PMID ${pmid}`}
          data-testid="ai-citation"
          className="mx-0.5 inline-flex -translate-y-1 items-center rounded-[var(--radius-pill)] border border-[var(--color-verified)]/40 bg-[var(--color-verified)]/8 px-1.5 text-[0.7rem] font-semibold leading-4 text-[var(--color-verified)] no-underline hover:border-[var(--color-verified)]"
        >
          {numbers.get(pmid) ?? "?"}
          <span className="sr-only"> (source: PMID {pmid}, opens PubMed)</span>
        </a>,
      );
      return;
    }
    nodes.push(<React.Fragment key={index}>{piece}</React.Fragment>);
  });
  return <>{nodes}</>;
}

/** The model's plain-text answer: paragraphs and "- " bullets, citations linked. */
function AnswerText({ text, sources }: { text: string; sources: ResearchPaper[] }) {
  const numbers = new Map(sources.map((paper, index) => [paper.pmid, index + 1]));
  const papers = new Map(sources.map((paper) => [paper.pmid, paper]));
  const blocks: React.ReactNode[] = [];
  let bullets: string[] = [];

  const flush = () => {
    if (!bullets.length) return;
    blocks.push(
      <ul key={`ul-${blocks.length}`} className="flex list-disc flex-col gap-2 pl-5">
        {bullets.map((line, i) => (
          <li key={i}>
            <Inline text={line} numbers={numbers} papers={papers} />
          </li>
        ))}
      </ul>,
    );
    bullets = [];
  };

  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) {
      flush();
      continue;
    }
    const bullet = /^[-*•]\s+(.*)$/.exec(line);
    if (bullet) {
      bullets.push(bullet[1]!);
      continue;
    }
    flush();
    blocks.push(
      <p key={`p-${blocks.length}`}>
        <Inline text={line} numbers={numbers} papers={papers} />
      </p>,
    );
  }
  flush();
  return <div className="flex flex-col gap-3 text-[1.05rem] leading-relaxed" data-testid="ai-answer-text">{blocks}</div>;
}

function AIResult({ response }: { response: AIAnswerResponse }) {
  if (response.status === "emergency") {
    return <Emergency response={response} />;
  }

  const cited = response.sources ?? [];
  const others = response.other_sources ?? [];

  return (
    <article className="animate-reveal card-surface flex flex-col gap-5 p-5 sm:p-7" data-testid="ai-result" data-status={response.status}>
      <div className="flex flex-wrap items-center gap-2">
        <Bot className="size-5" aria-hidden="true" />
        <h2 className="mr-auto text-2xl">AI answer from research papers</h2>
        {response.language ? <Badge tone="neutral">{response.language}</Badge> : null}
        {cited.length ? (
          <Badge tone="verified">
            <ShieldCheck aria-hidden="true" />
            {cited.length} PubMed paper{cited.length > 1 ? "s" : ""} cited, all checked
          </Badge>
        ) : null}
      </div>

      {response.answer ? (
        <AnswerText text={response.answer} sources={cited} />
      ) : (
        <p data-testid="ai-no-answer">{response.message}</p>
      )}

      {response.status === "answered_without_citation" && response.answer ? (
        <p className="flex gap-2 rounded-[var(--radius-tight)] border border-[var(--color-mechanism)]/40 bg-[var(--color-mechanism)]/8 p-3 text-sm">
          <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          This answer cites no paper, so nothing in it is backed by the sources found. Treat it as
          a pointer to search further, not as a finding.
        </p>
      ) : null}

      {response.removed_citations?.length ? (
        <p className="text-sm text-[var(--color-ink-2)]" data-testid="ai-removed">
          {response.removed_citations.length} citation(s) the model gave were not among the papers
          it was shown, so they were removed: {response.removed_citations.join(", ")}.
        </p>
      ) : null}

      {cited.length ? (
        <section aria-labelledby="ai-sources-heading" className="border-t border-[var(--color-line)] pt-5">
          <h3 id="ai-sources-heading" className="text-xl">
            Sources (research papers this answer is based on)
          </h3>
          <ol className="mt-4 flex flex-col gap-6" data-testid="ai-sources">
            {cited.map((paper, index) => (
              <li key={paper.pmid}>
                <ResearchPaperCard paper={paper} index={index + 1} />
                <p className="mt-1 text-xs text-[var(--color-ink-2)]">
                  {paper.origin === "verified_interaction"
                    ? "Behind this database's curator-verified interaction record."
                    : paper.origin === "stored_research"
                      ? "From this database's research list for the medicine."
                      : "Found by a live PubMed search for this question."}
                </p>
              </li>
            ))}
          </ol>
        </section>
      ) : null}

      {others.length ? (
        <details className="border-t border-[var(--color-line)] pt-4">
          <summary className="cursor-pointer text-sm font-medium">
            {others.length} more paper{others.length > 1 ? "s" : ""} the AI was shown but did not cite
          </summary>
          <ol className="mt-4 flex flex-col gap-4">
            {others.map((paper) => (
              <li key={paper.pmid}>
                <ResearchPaperCard paper={paper} compact />
              </li>
            ))}
          </ol>
        </details>
      ) : null}

      <div className="flex flex-col gap-1 text-xs text-[var(--color-ink-2)]">
        {response.pubmed_query && response.pubmed_search_url ? (
          <p>
            PubMed search run for this question:{" "}
            <a href={response.pubmed_search_url} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1 underline underline-offset-4">
              <code>{response.pubmed_query}</code>
              <ExternalLink className="size-3" aria-hidden="true" />
            </a>
          </p>
        ) : null}
        {response.model ? <p>Written by {response.model} (Google Gemini).</p> : null}
        {response.notes?.map((note) => <p key={note}>{note}</p>)}
      </div>

      <Disclaimer text={response.disclaimer} />
    </article>
  );
}

/**
 * Ask anything, in English or Hindi: a Gemini answer built only from PubMed
 * papers, with every citation checked by the server, and -- when the question
 * names medicines this database holds -- the curator-verified records beside it.
 */
export function AIQAForm({ examples, initialQuestion }: { examples: string[]; initialQuestion?: string }) {
  const [question, setQuestion] = React.useState(initialQuestion ?? "");
  const [pending, setPending] = React.useState(false);
  const [response, setResponse] = React.useState<AIAnswerResponse | null>(null);
  const [records, setRecords] = React.useState<QAResponse | null>(null);
  const [failure, setFailure] = React.useState<ApiError | null>(null);
  const asked = React.useRef(false);

  const ask = React.useCallback(async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed) return;
    setPending(true);
    setFailure(null);
    setResponse(null);
    setRecords(null);
    const stored = api.qa({ question: trimmed.slice(0, 300) }).catch(() => null);
    try {
      setResponse(await api.qaAi({ question: trimmed }));
    } catch (error) {
      setFailure(asApiError(error));
    }
    setRecords(await stored);
    setPending(false);
  }, []);

  React.useEffect(() => {
    if (initialQuestion && !asked.current) {
      asked.current = true;
      void ask(initialQuestion);
    }
  }, [initialQuestion, ask]);

  return (
    <div className="mt-8">
      <form
        className="flex flex-col gap-3 border-y border-[var(--color-line)] py-6"
        onSubmit={(event) => {
          event.preventDefault();
          void ask(question);
        }}
      >
        <Label htmlFor="ai-question">Your question (English या हिंदी)</Label>
        <Textarea
          id="ai-question"
          data-testid="ai-question"
          value={question}
          maxLength={MAX_LENGTH}
          rows={3}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              void ask(question);
            }
          }}
          placeholder="Ask about a herb, a medicine, a disease, or how two of them interact. आप हिंदी में भी पूछ सकते हैं।"
        />
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" size="lg" disabled={pending || !question.trim()}>
            {pending ? (
              <>
                <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                Searching PubMed and writing the answer
              </>
            ) : (
              "Ask"
            )}
          </Button>
          {examples.length ? (
            <div className="flex flex-wrap items-center gap-2 text-sm" data-testid="ai-examples">
              <span className="text-[var(--color-ink-2)]">Try:</span>
              {examples.map((example) => (
                <button
                  key={example}
                  type="button"
                  className="rounded-[var(--radius-pill)] border border-[var(--color-line)] px-3 py-1 text-left hover:border-[var(--color-primary)]"
                  onClick={() => {
                    setQuestion(example);
                    void ask(example);
                  }}
                >
                  {example}
                </button>
              ))}
            </div>
          ) : null}
        </div>
      </form>

      <div aria-live="polite" className="mt-6 flex flex-col gap-8">
        {pending ? (
          <div className="flex flex-col gap-3" data-testid="ai-pending">
            <p className="text-sm text-[var(--color-ink-2)]">
              Searching PubMed, reading the abstracts and writing an answer from them. This
              usually takes 10 to 30 seconds (longer if the server was asleep).
            </p>
            <Skeleton className="h-6 w-1/3" />
            <Skeleton className="h-40 w-full" />
          </div>
        ) : null}

        {!pending && failure ? (
          <div role="alert" data-testid="ai-error" className="card-surface p-5 sm:p-6">
            <h2 className="text-2xl">
              {failure.isUnreachable ? "The server is not responding" : "That question did not work"}
            </h2>
            <p className="mt-2 text-sm text-[var(--color-ink-2)]">{failure.message}</p>
          </div>
        ) : null}

        {!pending && response ? <AIResult response={response} /> : null}

        {!pending && records && records.status === "answered" && records.answers.length ? (
          <section aria-labelledby="records-heading" data-testid="qa-records">
            <h2 id="records-heading" className="heading-rule text-2xl">
              From this database&rsquo;s curator-verified records
            </h2>
            <p className="mt-2 mb-4 text-sm text-[var(--color-ink-2)]">
              Not written by AI: filled in from stored records a human curator checked.{" "}
              <Link href="/check" className="underline underline-offset-4">
                Check a pair
              </Link>
            </p>
            <QAResult response={records} />
          </section>
        ) : null}
      </div>
    </div>
  );
}
