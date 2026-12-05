"use client";

import * as React from "react";
import Link from "next/link";
import { Loader2, MessageSquareQuote, ShieldOff } from "lucide-react";

import { Disclaimer } from "@/components/disclaimer";
import { PmidLink } from "@/components/pmid-link";
import { Emergency } from "@/components/recommend-answer";
import { VerdictCard } from "@/components/verdict-card";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import type { ApiError } from "@/lib/api";
import { api, asApiError } from "@/lib/api";
import type { QAAnswer, QAResponse } from "@/lib/types";

const MAX_LENGTH = 300;

/**
 * The Q&A layer: a question in plain words, answered only from stored records.
 *
 * Every answer the API returns names the record it was built from and lists its
 * PMIDs, and this component shows both for every answer -- the verdict card for
 * a pair, the per-record citations for a medicine. When no record covers the
 * question the API says so, and that is what is shown: there is no fallback
 * text here to fill the gap.
 */
export function QAForm({ examples }: { examples: string[] }) {
  const [question, setQuestion] = React.useState("");
  const [pending, setPending] = React.useState(false);
  const [response, setResponse] = React.useState<QAResponse | null>(null);
  const [failure, setFailure] = React.useState<ApiError | null>(null);

  async function ask(text: string) {
    const trimmed = text.trim();
    if (!trimmed) return;
    setPending(true);
    setFailure(null);
    try {
      setResponse(await api.qa({ question: trimmed }));
    } catch (error) {
      setResponse(null);
      setFailure(asApiError(error));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="mt-8">
      <form
        className="flex flex-col gap-3 border-y border-[var(--color-line)] py-6"
        onSubmit={(event) => {
          event.preventDefault();
          void ask(question);
        }}
      >
        <Label htmlFor="qa-question">Your question</Label>
        <Textarea
          id="qa-question"
          data-testid="qa-question"
          value={question}
          maxLength={MAX_LENGTH}
          rows={2}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              void ask(question);
            }
          }}
          placeholder="Name a herb and a drug, or one of them"
        />
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" size="lg" disabled={pending || !question.trim()}>
            {pending ? (
              <>
                <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                Looking up
              </>
            ) : (
              "Ask"
            )}
          </Button>
          {examples.length ? (
            <div className="flex flex-wrap items-center gap-2 text-sm" data-testid="qa-examples">
              <span className="text-[var(--color-ink-2)]">Try:</span>
              {examples.map((example) => (
                <button
                  key={example}
                  type="button"
                  className="rounded-[var(--radius-pill)] border border-[var(--color-line)] px-3 py-1 hover:border-[var(--color-primary)]"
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

      <div aria-live="polite" className="mt-6">
        {pending ? (
          <div className="flex flex-col gap-3">
            <Skeleton className="h-6 w-1/3" />
            <Skeleton className="h-40 w-full" />
          </div>
        ) : null}

        {!pending && failure ? (
          <div role="alert" data-testid="qa-error" className="card-surface p-5 sm:p-6">
            <h2 className="text-2xl">
              {failure.isUnreachable ? "The database server is not responding" : "That question did not work"}
            </h2>
            <p className="mt-2 text-sm text-[var(--color-ink-2)]">{failure.message}</p>
          </div>
        ) : null}

        {!pending && response ? <QAResult response={response} /> : null}
      </div>
    </div>
  );
}

export function QAResult({ response }: { response: QAResponse }) {
  if (response.status === "emergency") {
    return <Emergency response={response} />;
  }

  return (
    <div className="animate-reveal flex flex-col gap-5" data-testid="qa-result" data-status={response.status}>
      {response.recognised.length ? (
        <p className="text-sm text-[var(--color-ink-2)]" data-testid="qa-recognised">
          Recognised:{" "}
          {response.recognised.map((medicine, index) => (
            <React.Fragment key={medicine.id}>
              {index ? ", " : ""}
              <Link
                href={`/medicines/${medicine.id}`}
                className="text-[var(--color-ink)] underline underline-offset-4"
              >
                {medicine.name}
              </Link>
              {medicine.matched_text.toLowerCase() !== medicine.name.toLowerCase()
                ? ` (from “${medicine.matched_text}”)`
                : ""}
            </React.Fragment>
          ))}
        </p>
      ) : null}

      {response.declined_recommendation && response.declined_note ? (
        <div
          role="note"
          data-testid="qa-declined"
          className="flex gap-3 rounded-[var(--radius-tight)] border border-[var(--color-line)] bg-[var(--color-wash)] p-4 text-sm"
        >
          <ShieldOff className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <p>{response.declined_note}</p>
        </div>
      ) : null}

      {response.status === "no_medicine_recognised" ? (
        <div className="card-surface p-5 sm:p-6" data-testid="qa-no-medicine">
          <h2 className="text-2xl">No herb or drug from this database was recognised</h2>
          <p className="mt-2 text-sm text-[var(--color-ink-2)]">{response.note}</p>
        </div>
      ) : null}

      {response.answers.map((answer, index) => (
        <AnswerBlock key={`${answer.kind}-${answer.record_id ?? index}`} answer={answer} />
      ))}

      <p className="flex gap-2 text-sm text-[var(--color-ink-2)]" data-testid="qa-traceability">
        <MessageSquareQuote className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
        {response.traceability_note}
      </p>
      <Disclaimer text={response.disclaimer} />
    </div>
  );
}

function AnswerBlock({ answer }: { answer: QAAnswer }) {
  if (answer.kind === "pair") {
    return (
      <article className="flex flex-col gap-3" data-testid="qa-answer" data-kind="pair">
        <h2 className="text-2xl">
          {answer.medicine_a.name} and {answer.medicine_b.name}
        </h2>
        <p>{answer.statement}</p>
        <VerdictCard verdict={answer.verdict} compact />
        {answer.quotes.length ? (
          <div className="flex flex-col gap-2">
            <p className="text-sm font-medium text-[var(--color-ink-2)]">
              {answer.verdict.ai_reviewed
                ? "In the sentences the AI reviewer (Gemini) confirmed:"
                : "In the curator-confirmed sentences:"}
            </p>
            {answer.quotes.map((quote) => (
              <blockquote
                key={quote.pmid}
                className="border-l-2 border-[var(--color-line)] pl-4 text-sm text-[var(--color-ink-2)]"
              >
                <p>{quote.sentence}</p>
                <footer className="mt-1">
                  <PmidLink pmid={quote.pmid} />
                </footer>
              </blockquote>
            ))}
          </div>
        ) : null}
        <p className="text-xs text-[var(--color-ink-2)]">
          Record: <code>{answer.record_id ?? "none (pair outside the searched corpus)"}</code>
          {" · "}
          <Link
            href={`/check?a=${encodeURIComponent(answer.medicine_a.name)}&b=${encodeURIComponent(answer.medicine_b.name)}`}
            className="underline underline-offset-4"
          >
            Open in the pair check
          </Link>
        </p>
      </article>
    );
  }

  return (
    <article className="flex flex-col gap-3" data-testid="qa-answer" data-kind="medicine">
      <h2 className="text-2xl">{answer.medicine.name}</h2>
      <p>{answer.statement}</p>
      {answer.documented.length ? (
        <ul className="flex flex-col divide-y divide-[var(--color-line)] border-y border-[var(--color-line)]">
          {answer.documented.map((entry) => (
            <li key={entry.record_id} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <Link
                  href={`/check?a=${encodeURIComponent(entry.other.name)}&b=${encodeURIComponent(answer.medicine.name)}`}
                  className="font-medium underline underline-offset-4"
                >
                  {entry.other.name}
                </Link>
                <span className="ml-2 text-sm text-[var(--color-ink-2)]">
                  {entry.verdict.label} · {entry.verdict.confidence_label}
                </span>
              </div>
              <ul className="flex flex-wrap gap-x-3 gap-y-1">
                {entry.citations.map((citation) => (
                  <li key={citation.pmid}>
                    <PmidLink pmid={citation.pmid} />
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      ) : null}
    </article>
  );
}
