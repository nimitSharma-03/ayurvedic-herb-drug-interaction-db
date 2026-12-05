import type { Metadata } from "next";

import { ApiUnreachable } from "@/components/api-unreachable";
import { Badge } from "@/components/ui/badge";
import { loadStats } from "@/lib/server-data";
import { NOT_RECORDED, formatCount, humanizeToken, percent } from "@/lib/text";
import { sourceTypeLabel } from "@/lib/options";
import type {
  AIAgreement,
  BenchmarkSummary,
  ClassifierMetrics,
  PrecisionEntry,
  PrecisionReport,
  StatsResponse,
} from "@/lib/types";

export const metadata: Metadata = {
  title: "How it works",
  description:
    "The five stages behind this database, the counts at each one, the classifier's measured scores, and what still needs expert review.",
};

export default async function HowItWorksPage() {
  const stats = await loadStats();

  if (!stats.ok) {
    return (
      <div className="page-shell py-12 lg:py-16">
        <ApiUnreachable error={stats.error} what="the pipeline counts" />
      </div>
    );
  }

  const {
    literature,
    scope,
    knowledge,
    classifier,
    classifier_note,
    note,
    precision,
    precision_note,
    benchmark,
  } = stats.data;

  return (
    <div className="mx-auto w-full max-w-[64rem] px-4 py-12 sm:px-8 lg:py-16">
      <h1 className="heading-rule">How it works</h1>
      <p className="mt-4 max-w-[70ch] text-[var(--color-ink-2)]">{note}</p>

      <Pipeline stats={stats.data} />

      <section className="mt-12">
        <h2 className="heading-rule text-2xl sm:text-[2rem]">Where each answer comes from</h2>
        <dl className="ruled-list mt-4">
          <BasisRow
            label="abstracts screened, no interaction language"
            value={literature.no_finding_basis.abstracts_screened_nothing_found}
          />
          <BasisRow
            label="searches that returned no abstracts"
            value={literature.no_finding_basis.search_returned_no_abstracts}
          />
          <BasisRow
            label="candidates a curator rejected"
            value={literature.no_finding_basis.curator_rejected_the_candidates}
          />
          <BasisRow
            label="a curator marked unclear"
            value={literature.no_finding_basis.curator_marked_it_unclear}
          />
          {literature.no_finding_basis.ai_rejected_the_candidates ? (
            <BasisRow
              label="candidates the AI reviewer rejected (no human review)"
              value={literature.no_finding_basis.ai_rejected_the_candidates}
            />
          ) : null}
          {literature.no_finding_basis.ai_marked_it_unclear ? (
            <BasisRow
              label="the AI reviewer marked unclear (no human review)"
              value={literature.no_finding_basis.ai_marked_it_unclear}
            />
          ) : null}
        </dl>
        <p className="mt-6 max-w-[70ch] text-sm text-[var(--color-ink-2)]">
          None of those is a safety claim. "We looked and found nothing" is a different
          statement from "this combination is fine", and this database never collapses the
          two.
        </p>
      </section>

      <AIReview agreement={stats.data.ai_agreement ?? null} literature={literature} />

      <Precision report={precision} fallbackNote={precision_note} />

      <Benchmark summary={benchmark} />

      <Classifier metrics={classifier} fallbackNote={classifier_note} />

      <section className="mt-12">
        <h2 className="heading-rule text-2xl sm:text-[2rem]">Knowledge sources</h2>
        <SourceBar knowledge={knowledge} />
      </section>

      <section className="mt-12">
        <h2 className="heading-rule text-2xl sm:text-[2rem]">Nothing here has been reviewed</h2>
        <p className="mt-4 max-w-[70ch] text-[var(--color-ink-2)]">
          Of the {formatCount(knowledge.rows)} use rows,{" "}
          <strong className="font-medium text-[var(--color-ink)]">
            {formatCount(knowledge.reviewed_rows)}
          </strong>{" "}
          have been reviewed by a clinician. The schema will not accept a row that claims
          otherwise. The automated checks catch dosing, brand names and safety claims;
          they cannot catch a summary that is clinically misleading.
        </p>
      </section>

      <section className="mt-12">
        <h2 className="heading-rule text-2xl sm:text-[2rem]">Scope</h2>
        <dl className="ruled-list mt-4">
          <ScopeRow label="Ayurvedic herbs" value={scope.herbs} />
          <ScopeRow label="conventional drugs" value={scope.drugs} />
          <ScopeRow label="conditions" value={scope.conditions} />
        </dl>
        <ul className="mt-6 flex flex-wrap gap-2">
          {scope.drug_classes_detail.map((entry) => (
            <li key={entry.drug_class}>
              <Badge tone="drug">
                {entry.drug_class}: {entry.drugs}
              </Badge>
            </li>
          ))}
        </ul>
        <p className="mt-6 max-w-[70ch] text-sm text-[var(--color-ink-2)]">
          {formatCount(scope.aliases)} other names, {formatCount(scope.class_aliases)} lay
          group names and {formatCount(scope.condition_synonyms)} condition wordings
          resolve onto that set. Anything outside it returns nothing rather than a guess.
        </p>
      </section>

      <section className="panel mt-12 p-6 sm:p-8">
        <h2 className="text-2xl sm:text-[2rem]">The full disclaimer</h2>
        <p className="mt-4 max-w-[70ch]">
          This is information drawn from a research database, not medical advice. It is
          not a diagnosis and not a prescription. Nothing in it has been reviewed by a
          clinician, every use row reports itself as unreviewed, and the condition
          classifier was measured on text written inside this project rather than on
          anything a patient wrote.
        </p>
        <p className="mt-3 max-w-[70ch]">
          No dose appears anywhere, because this project has no sourced dose for anything.
          No brand name is printed, although brand names are matched so a reader can type
          what is on their strip. The absence of a documented interaction is never
          reported as safety.
        </p>
        <p className="mt-3 max-w-[70ch]">
          Talk to a doctor or a pharmacist before taking anything described here, and do
          not start or stop a prescribed medicine on the strength of what this database
          says.
        </p>
      </section>
    </div>
  );
}

/**
 * The five stages, each with the count it produced.
 *
 * Numbered and strung on one hairline, so the order reads as a pipeline rather
 * than as five unrelated cards. The rule is trimmed to start at the first digit
 * and stop at the last.
 */
function Pipeline({ stats }: { stats: StatsResponse }) {
  const { literature } = stats;
  const stages = [
    {
      step: "Search",
      count: literature.pairs_searched,
      unit: "herb and drug pairs",
      body: "The whole grid, not the pairs that returned something.",
    },
    {
      step: "Harvest",
      count: literature.abstracts_harvested,
      unit: "abstracts retrieved",
      body: `Across ${formatCount(literature.distinct_pmids_harvested)} distinct papers. Empty searches are recorded against the pair.`,
    },
    {
      step: "Extract",
      count: literature.candidate_sentences,
      unit: "candidate sentences",
      body: "Each tagged with the trigger phrase that matched, and whether it was negated.",
    },
    {
      step: "Curate",
      count: literature.verdicts.confirmed,
      unit: "sentences confirmed by a curator",
      body: `${formatCount(literature.verdicts.rejected)} rejected, ${formatCount(literature.verdicts.unclear)} unclear. All kept.`,
    },
    ...(literature.ai_verdicts
      ? [
          {
            step: "AI review",
            count: literature.ai_verdicts.confirmed,
            unit: "sentences confirmed by the AI reviewer",
            body: `Candidates from the herbs and drugs added after the human review, judged by Google Gemini under the same rules: ${formatCount(literature.ai_verdicts.rejected)} rejected, ${formatCount(literature.ai_verdicts.unclear)} unclear. Labelled AI-verified everywhere; no human has reviewed them.`,
          },
        ]
      : []),
    {
      step: "Serve",
      count: literature.documented_pairs,
      unit: "pairs with a documented interaction",
      body: `Citing ${formatCount(literature.distinct_pmids_cited)} distinct papers.`,
    },
  ];

  return (
    <section className="mt-12">
      <h2 className="heading-rule text-2xl sm:text-[2rem]">From papers to answers</h2>
      <ol className="relative mt-4">
        <span
          aria-hidden="true"
          className="absolute top-8 bottom-8 left-[0.9375rem] w-px bg-[var(--color-line)]"
        />
        {stages.map((stage, index) => (
          <li
            key={stage.step}
            className="relative flex gap-5 border-t border-[var(--color-line)] py-5 first:border-t-0"
            data-testid="pipeline-stage"
          >
            <span className="relative z-10 mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-full border border-[var(--color-line)] bg-[var(--color-paper)] font-[family-name:var(--font-mono)] text-sm text-[var(--color-ink-2)]">
              {String(index + 1).padStart(2, "0")}
            </span>
            <div className="min-w-0 flex-1">
              <h3 className="text-lg">{stage.step}</h3>
              <p className="mt-1 text-sm text-[var(--color-ink-2)]">{stage.body}</p>
            </div>
            <div className="shrink-0 text-right">
              <p className="text-2xl font-semibold tabular-nums">
                {formatCount(stage.count)}
              </p>
              <p className="text-sm text-[var(--color-ink-2)]">{stage.unit}</p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

/**
 * The AI reviewer, measured rather than trusted: Gemini was given the rows the
 * human curator had already judged, without the human verdicts, and the two
 * sets of verdicts are compared here (hdi/ai_curate.py agreement).
 */
function AIReview({
  agreement,
  literature,
}: {
  agreement: AIAgreement | null;
  literature: StatsResponse["literature"];
}) {
  if (!agreement || !literature.ai_verdicts) return null;
  const labels = ["confirmed", "rejected", "unclear"];
  return (
    <section className="mt-12" data-testid="ai-review">
      <h2 className="heading-rule text-2xl sm:text-[2rem]">
        AI review, measured against the human curator
      </h2>
      <p className="mt-4 max-w-[70ch] text-[var(--color-ink-2)]">
        The {formatCount(literature.documented_pairs_ai_verified ?? 0)} documented pairs added
        after the human review rest on verdicts from an AI model (Google Gemini), not a
        person. They are labelled <strong className="font-medium text-[var(--color-ink)]">AI-verified, not reviewed by a human</strong>{" "}
        wherever they appear. To see how far that label can be trusted, the same model was
        given the {formatCount(agreement.rows)} candidate sentences the human curator had
        already judged, without the human verdicts.
      </p>
      <dl className="ruled-list mt-4">
        <PercentRow label="agreement with the human curator" value={agreement.agreement} />
        <div className="flex items-baseline justify-between gap-4 py-3">
          <dt className="text-sm text-[var(--color-ink-2)]">
            Cohen&apos;s kappa (agreement beyond chance)
          </dt>
          <dd className="text-xl font-semibold tabular-nums">
            {agreement.cohen_kappa === null ? NOT_RECORDED : agreement.cohen_kappa.toFixed(2)}
          </dd>
        </div>
        <PercentRow
          label="of the AI's “confirmed”, share the human also confirmed"
          value={agreement.confirmed_precision}
        />
        <PercentRow
          label="of the human's “confirmed”, share the AI also confirmed"
          value={agreement.confirmed_recall}
        />
      </dl>
      <div className="mt-6 overflow-x-auto">
        <table className="w-full max-w-[40rem] text-sm" data-testid="ai-confusion-matrix">
          <caption className="mb-2 text-left text-[var(--color-ink-2)]">
            Rows: the human verdict. Columns: the AI verdict.
          </caption>
          <thead>
            <tr className="border-b border-[var(--color-line)] text-left">
              <th className="py-2 pr-4 font-medium">Human / AI</th>
              {labels.map((label) => (
                <th key={label} className="py-2 pr-4 font-medium">
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {labels.map((human) => (
              <tr key={human} className="border-b border-[var(--color-line)]">
                <th className="py-2 pr-4 text-left font-medium">{human}</th>
                {labels.map((ai) => (
                  <td key={ai} className="py-2 pr-4 tabular-nums">
                    {formatCount(agreement.confusion_matrix_human_by_ai[human]?.[ai] ?? 0)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-4 max-w-[70ch] text-sm text-[var(--color-ink-2)]">
        {agreement.method} The AI is more cautious than the curator: where they disagree it
        mostly rejects a sentence the curator confirmed, so an AI-verified pair is a
        reasonable lead, not a substitute for human review.
      </p>
    </section>
  );
}

function PercentRow({ label, value }: { label: string; value: number | null }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-3">
      <dt className="text-sm text-[var(--color-ink-2)]">{label}</dt>
      <dd className="text-xl font-semibold tabular-nums">
        {value === null ? NOT_RECORDED : percent(value)}
      </dd>
    </div>
  );
}

function Classifier({
  metrics,
  fallbackNote,
}: {
  metrics: ClassifierMetrics | null;
  fallbackNote: string | null;
}) {
  if (!metrics) {
    return (
      <section className="mt-12">
        <h2 className="heading-rule text-2xl sm:text-[2rem]">The condition classifier</h2>
        <p className="mt-4 text-[var(--color-insufficient)]">
          {fallbackNote ?? NOT_RECORDED}
        </p>
      </section>
    );
  }

  const best = Math.max(...metrics.per_class.map((row) => row.f1), 1);

  return (
    <section className="mt-12" data-testid="classifier-section">
      <h2 className="heading-rule text-2xl sm:text-[2rem]">The condition classifier</h2>
      <p className="mt-4 max-w-[70ch] text-[var(--color-ink-2)]">
        {metrics.model}. A condition is reported at or above {metrics.threshold}; below
        that the answer says it could not be matched.
      </p>

      <dl className="ruled-list mt-4">
        <ScoreRow label="macro-F1, test set" value={metrics.macro_f1_test} />
        <ScoreRow label="macro-F1, validation split" value={metrics.macro_f1_validation} />
        <ScopeRow label="rows scored" value={metrics.rows_scored} />
      </dl>

      <h3 className="mt-8 text-lg">F1 by condition</h3>
      <ul className="ruled-list mt-3">
        {metrics.per_class.map((row) => (
          <li key={row.class} className="py-3" data-testid="per-class-bar">
            <div className="flex flex-wrap items-baseline gap-x-3 text-sm">
              <span className="mr-auto font-medium">{humanizeToken(row.class)}</span>
              <span className="text-[var(--color-ink-2)]">
                precision {row.precision.toFixed(3)} · recall {row.recall.toFixed(3)} ·{" "}
                {row.support} rows
              </span>
              <span className="font-semibold tabular-nums">{row.f1.toFixed(3)}</span>
            </div>
            <div
              className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-[var(--color-wash)]"
              role="img"
              aria-label={`F1 ${row.f1.toFixed(3)} for ${humanizeToken(row.class)}`}
            >
              <div
                className="h-full rounded-full bg-[var(--color-herb)]"
                style={{ width: `${(row.f1 / best) * 100}%` }}
              />
            </div>
          </li>
        ))}
      </ul>

      <p
        className="mt-6 max-w-[70ch] border-l-2 border-[var(--color-mechanism)] pl-4 text-sm"
        data-testid="synthetic-note"
      >
        {metrics.test_set_caveat}
      </p>

      <p className="mt-4 max-w-[70ch] text-sm text-[var(--color-ink-2)]">
        Of {metrics.multi_condition_rows.total} rows describing two conditions at once,
        both were found in {metrics.multi_condition_rows.exact_set}, one of the two in{" "}
        {metrics.multi_condition_rows.partial}, and neither in{" "}
        {metrics.multi_condition_rows.none_correct}.
      </p>
    </section>
  );
}

/** The use rows by source type, as one stacked bar. */
function SourceBar({ knowledge }: { knowledge: StatsResponse["knowledge"] }) {
  const total = knowledge.by_source_type.reduce((sum, row) => sum + row.rows, 0);
  if (total === 0) {
    return <p className="mt-4 text-[var(--color-insufficient)]">{NOT_RECORDED}</p>;
  }

  const colours = ["var(--color-herb)", "var(--color-drug)", "var(--color-insufficient)"];

  return (
    <div className="mt-4" data-testid="source-bar">
      <div className="flex h-2 w-full overflow-hidden rounded-full">
        {knowledge.by_source_type.map((row, index) => (
          <div
            key={row.source_type}
            style={{
              width: `${(row.rows / total) * 100}%`,
              backgroundColor: colours[index % colours.length],
            }}
            role="img"
            aria-label={`${row.rows} of ${total} rows: ${sourceTypeLabel(row.source_type)}`}
          />
        ))}
      </div>
      <ul className="ruled-list mt-4">
        {knowledge.by_source_type.map((row, index) => (
          <li key={row.source_type} className="flex items-center gap-3 py-3 text-sm">
            <span
              aria-hidden="true"
              className="size-2.5 shrink-0 rounded-full"
              style={{ backgroundColor: colours[index % colours.length] }}
            />
            <span className="mr-auto">{sourceTypeLabel(row.source_type)}</span>
            <span className="font-semibold tabular-nums">{row.rows}</span>
          </li>
        ))}
      </ul>
      <p className="mt-6 max-w-[70ch] text-sm text-[var(--color-ink-2)]">
        {knowledge.combination_rules} tag-pair rules over {knowledge.tags} pharmacological
        tags produce the mechanism-based cautions. A rule is reasoning about what two
        substances do, never a published finding, and it is labelled that way every time
        it fires.
      </p>
    </div>
  );
}

function ScopeRow({ label, value }: { label: string; value: number | null }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-3">
      <dt className="text-sm text-[var(--color-ink-2)]">{label}</dt>
      <dd className="text-xl font-semibold tabular-nums">{formatCount(value)}</dd>
    </div>
  );
}

function ScoreRow({ label, value }: { label: string; value: number | null }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-3">
      <dt className="text-sm text-[var(--color-ink-2)]">{label}</dt>
      <dd className="text-xl font-semibold tabular-nums">
        {value === null ? NOT_RECORDED : value.toFixed(4)}
      </dd>
    </div>
  );
}

function BasisRow({ label, value }: { label: string; value: number }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-3">
      <dt className="text-sm text-[var(--color-ink-2)]">{label}</dt>
      <dd className="text-xl font-semibold tabular-nums">{formatCount(value)}</dd>
    </div>
  );
}

/* ------------------------------------------------------------ precision */

function rate(value: number | null): string {
  return value === null ? NOT_RECORDED : percent(value);
}

function interval(pair: [number | null, number | null]): string {
  const [low, high] = pair;
  return low === null || high === null ? NOT_RECORDED : `${percent(low)}–${percent(high)}`;
}

/**
 * Precision of the extraction stage by trigger group, from /stats, which reads
 * the file hdi.precision writes from the curator's verdicts. Recall is stated
 * as unmeasured in the API's own words.
 */
function Precision({
  report,
  fallbackNote,
}: {
  report: PrecisionReport | null;
  fallbackNote: string | null;
}) {
  return (
    <section className="mt-12" id="precision" aria-labelledby="precision-heading">
      <h2 id="precision-heading" className="heading-rule text-2xl sm:text-[2rem]">
        How often the pipeline is right
      </h2>
      {report ? (
        <>
          <p className="mt-4 max-w-[70ch] text-[var(--color-ink-2)]" data-testid="precision-headline">
            The curator confirmed {formatCount(report.overall.confirmed)} of the{" "}
            {formatCount(report.overall.reviewed)} candidate sentences the pipeline proposed:
            a precision of{" "}
            <strong className="font-medium text-[var(--color-ink)]">
              {rate(report.overall.precision)}
            </strong>{" "}
            (95% interval {interval(report.overall.precision_ci95)}). That is why nothing
            reaches this site without a curator&apos;s verdict.
          </p>
          <div className="mt-6 overflow-x-auto">
            <table className="w-full min-w-[36rem] text-left text-sm" data-testid="precision-table">
              <thead>
                <tr className="border-b border-[var(--color-line)] text-[var(--color-ink-2)]">
                  <th className="py-2 pr-4 font-medium">Trigger group</th>
                  <th className="py-2 pr-4 text-right font-medium">Reviewed</th>
                  <th className="py-2 pr-4 text-right font-medium">Confirmed</th>
                  <th className="py-2 pr-4 text-right font-medium">Precision</th>
                  <th className="py-2 text-right font-medium">95% interval</th>
                </tr>
              </thead>
              <tbody>
                {report.by_trigger_group.map((entry) => (
                  <PrecisionRow key={entry.trigger_group} label={humanizeToken(entry.trigger_group)} entry={entry} />
                ))}
                <PrecisionRow label="All groups" entry={report.overall} strong />
              </tbody>
            </table>
          </div>
          <p
            className="mt-4 max-w-[70ch] rounded-[var(--radius-tight)] border border-[var(--color-line)] bg-[var(--color-wash)] p-4 text-sm"
            data-testid="recall-note"
          >
            {report.recall_note}
          </p>
          <p className="mt-3 max-w-[70ch] text-sm text-[var(--color-ink-2)]">
            {report.definition_note}
          </p>
        </>
      ) : (
        <p className="mt-4 text-[var(--color-ink-2)]">{fallbackNote ?? NOT_RECORDED}</p>
      )}
    </section>
  );
}

function PrecisionRow({
  label,
  entry,
  strong = false,
}: {
  label: string;
  entry: PrecisionEntry;
  strong?: boolean;
}) {
  return (
    <tr className={`border-b border-[var(--color-line)] ${strong ? "font-medium" : ""}`}>
      <td className="py-2 pr-4">{label}</td>
      <td className="py-2 pr-4 text-right tabular-nums">{formatCount(entry.reviewed)}</td>
      <td className="py-2 pr-4 text-right tabular-nums">{formatCount(entry.confirmed)}</td>
      <td className="py-2 pr-4 text-right tabular-nums">{entry.reviewed ? rate(entry.precision) : "never fired"}</td>
      <td className="py-2 text-right tabular-nums">{entry.reviewed ? interval(entry.precision_ci95) : "—"}</td>
    </tr>
  );
}

/* ------------------------------------------------------------ benchmark */

/**
 * The lexicon pipeline against pretrained biomedical transformers, from the
 * summary /stats builds out of benchmark/results/results.json.
 */
function Benchmark({ summary }: { summary: BenchmarkSummary | null }) {
  if (!summary) return null;
  return (
    <section className="mt-12" id="benchmark" aria-labelledby="benchmark-heading">
      <h2 id="benchmark-heading" className="heading-rule text-2xl sm:text-[2rem]">
        Why not a pretrained transformer?
      </h2>
      <p className="mt-4 max-w-[70ch] text-[var(--color-ink-2)]">
        We ran two pretrained biomedical transformers fine-tuned for interaction extraction
        over the same {formatCount(summary.sample_size)} abstracts, and scored them against
        the curator&apos;s verdicts on the {formatCount(summary.curated_rows)} candidates in
        that sample.
      </p>
      <div className="mt-6 overflow-x-auto">
        <table className="w-full min-w-[40rem] text-left text-sm" data-testid="benchmark-table">
          <thead>
            <tr className="border-b border-[var(--color-line)] text-[var(--color-ink-2)]">
              <th className="py-2 pr-4 font-medium">Pipeline</th>
              <th className="py-2 pr-4 text-right font-medium">Candidates</th>
              <th className="py-2 pr-4 text-right font-medium">Found that the lexicon missed</th>
              <th className="py-2 pr-4 text-right font-medium">Precision as a filter</th>
              <th className="py-2 text-right font-medium">Curator-confirmed kept</th>
            </tr>
          </thead>
          <tbody>
            <tr className="border-b border-[var(--color-line)]">
              <td className="py-2 pr-4">Lexicon (production)</td>
              <td className="py-2 pr-4 text-right tabular-nums">{formatCount(summary.lexicon.candidates)}</td>
              <td className="py-2 pr-4 text-right">—</td>
              <td className="py-2 pr-4 text-right">—</td>
              <td className="py-2 text-right">all</td>
            </tr>
            {summary.transformers.map((model) => (
              <tr key={model.key} className="border-b border-[var(--color-line)]">
                <td className="py-2 pr-4">
                  <code className="text-xs">{model.model_id}</code>
                </td>
                <td className="py-2 pr-4 text-right tabular-nums">{formatCount(model.candidates)}</td>
                <td className="py-2 pr-4 text-right tabular-nums">{formatCount(model.abstracts_only_this_model)}</td>
                <td className="py-2 pr-4 text-right tabular-nums">{rate(model.precision_as_filter)}</td>
                <td className="py-2 text-right tabular-nums">{rate(model.confirmed_retained)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-4 max-w-[70ch] text-[var(--color-ink-2)]" data-testid="benchmark-conclusion">
        {summary.conclusion}
      </p>
      <p className="mt-2 text-sm text-[var(--color-ink-2)]">
        Full write-up: <code>{summary.source}</code> in the repository.
      </p>
    </section>
  );
}
