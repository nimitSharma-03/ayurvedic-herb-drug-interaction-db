import { Suspense } from "react";
import Link from "next/link";
import { BookOpenCheck, Leaf, ScanSearch, ShieldOff, UserCheck } from "lucide-react";

import { ApiUnreachable } from "@/components/api-unreachable";
import { CheckPairForm } from "@/components/check-pair-form";
import { CountUp } from "@/components/count-up";
import { HeroArt } from "@/components/home/hero-art";
import { HeroParticles } from "@/components/home/hero-particles";
import { RepelHeadline } from "@/components/home/repel-headline";
import { SceneMotion } from "@/components/home/scene-motion";
import { VelocityBand } from "@/components/home/velocity-band";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { examplePairs, type ExamplePair } from "@/lib/examples";
import { loadDocumented, loadStats } from "@/lib/server-data";
import { FOOTER_DISCLAIMER, NOT_RECORDED, formatCount, percent } from "@/lib/text";
import type { StatsResponse } from "@/lib/types";

const SCENES_ID = "scenes";

/**
 * The home page opens on the pair check.
 *
 * This is a citation-backed lookup tool: pick a specific Ayurvedic herb and a
 * specific drug, and get the verdict a curator recorded, its confidence and its
 * PubMed sources. The checker is the first thing on the page, inside the hero,
 * so the first screen a reader (or a review panel) sees is the lookup, never a
 * free-text "describe your problem" box. The free-text layers -- the Q&A and
 * the topic lookup -- are reached from the navigation and from the end of the
 * page, as conveniences on top of the same records.
 *
 * 01 Check a pair             the hero, with the checker in it
 * 02 Search the literature    the live /stats figures
 * 03 Curated by hand          what a curator does, and the measured precision
 * 04 What this is, and is not the scope, stated plainly
 */
export default async function HomePage() {
  const [stats, documented] = await Promise.all([loadStats(), loadDocumented()]);
  const examples = documented.ok ? examplePairs(documented.data) : [];

  return (
    <div id={SCENES_ID} className="scenes night">
      <div className="scenes-rule" aria-hidden="true" />
      <SceneMotion rootId={SCENES_ID} />

      <Hero examples={examples} />
      <VelocityBand />

      {stats.ok ? (
        <Figures stats={stats.data} />
      ) : (
        <section className="bg-[var(--color-charred)] py-24">
          <div className="scene-inner">
            <ApiUnreachable error={stats.error} what="the pipeline counts" />
          </div>
        </section>
      )}

      <Curation stats={stats.ok ? stats.data : null} />
      <Scope />
    </div>
  );
}

/** "01 — Check a pair", with its mark on the chapter rule. */
function Chapter({ number, children }: { number: string; children: React.ReactNode }) {
  return (
    <p className="chapter-label flex items-center">
      <span className="chapter-mark" aria-hidden="true" />
      {number} — {children}
    </p>
  );
}

/* ------------------------------------------------------------------ 01 */

/**
 * The hero, with the checker in it. The headline and the one-sentence framing
 * sit above the form; the form is on an opaque card so the scene behind it
 * never competes with the answer.
 */
function Hero({ examples }: { examples: ExamplePair[] }) {
  return (
    <section
      data-testid="hero"
      aria-labelledby="hero-heading"
      className="hero-scene relative -mt-[var(--nav-h)] flex flex-col overflow-hidden"
    >
      <HeroParticles />
      <HeroArt />

      <div className="scene-inner relative z-10 pt-8">
        <Chapter number="01">Check a pair</Chapter>
      </div>

      <div className="relative z-10 flex flex-col items-center px-[var(--scene-inset)] pt-[9svh] pb-10 text-center">
        <div className="relative">
          <div
            aria-hidden="true"
            className="parallax pointer-events-none absolute top-0 left-1/2"
            style={{ "--depth": 0.4 } as React.CSSProperties}
          >
            <div className="hero-disc -translate-x-1/2 -translate-y-[74%]" />
          </div>
          <RepelHeadline
            id="hero-heading"
            className="relative max-w-[24ch] text-balance"
            text="Check a herb and a drug. See what the literature records."
          />
        </div>

        <p className="mt-5 max-w-[62ch] text-[var(--color-ink-2)]" data-testid="hero-framing">
          A citation-backed lookup tool: check whether a specific Ayurvedic herb and a
          specific drug have a documented interaction, verified by a human curator, with
          the source always shown.
        </p>

        <ul className="mt-6 flex flex-wrap justify-center gap-2" aria-label="Every answer shows">
          <li>
            <Badge className="border-[var(--color-ink)]/40 bg-transparent text-[var(--color-ink)]">
              <BookOpenCheck aria-hidden="true" />
              A verdict
            </Badge>
          </li>
          <li>
            <Badge className="border-[var(--color-ink)]/40 bg-transparent text-[var(--color-ink)]">
              <UserCheck aria-hidden="true" />
              Who checked it
            </Badge>
          </li>
          <li>
            <Badge className="border-[var(--color-ink)]/40 bg-transparent text-[var(--color-ink)]">
              <ScanSearch aria-hidden="true" />
              Its PubMed sources
            </Badge>
          </li>
        </ul>
      </div>

      <div className="scene-inner relative z-10 pb-24">
        <div
          id="check"
          data-testid="home-checker"
          className="card-surface mx-auto max-w-5xl p-5 text-left sm:p-8"
        >
          <h2 className="text-2xl sm:text-[2rem]">Check a pair</h2>
          <p className="mt-2 text-[var(--color-ink-2)]">
            Pick a herb and a drug. The answer is the same in either order.
          </p>
          <Suspense fallback={<Skeleton className="mt-8 h-40 w-full" />}>
            <CheckPairForm examples={examples} headingLevel="h3" />
          </Suspense>
        </div>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ 02 */

/**
 * The figures, every one of them from /stats, which counts it from this
 * repository's own files; nothing here is written down. A count the backend
 * reports as absent shows as absent.
 *
 * Five in a row: the scope (herbs, drugs) and the pipeline (pairs searched,
 * abstracts read, documented interactions), each group with the figure that
 * did not earn a place in the row set under it.
 */
function Figures({ stats }: { stats: StatsResponse }) {
  const { literature, scope } = stats;

  return (
    <section className="relative bg-[var(--color-charred)] py-24 lg:py-32" aria-labelledby="search-heading">
      <div className="scene-inner">
        <div className="reveal">
          <Chapter number="02">Search the literature</Chapter>
          <h2 id="search-heading" className="scene-heading mt-6 max-w-[22ch]">
            One fixed PubMed search for every herb and drug pair.
          </h2>
        </div>

        <div className="reveal mt-14 flex flex-col gap-10 border-y border-[var(--color-line)] py-10 xl:flex-row xl:gap-0">
          <div data-testid="scope-strip" className="flex flex-col gap-4">
            <dl className="grid grid-cols-2 gap-6 md:flex md:gap-0">
              <Figure label="Ayurvedic herbs" value={scope.herbs} first />
              <Figure label="conventional drugs" value={scope.drugs} />
            </dl>
            <p className="text-[0.9375rem] text-[var(--color-ink-2)]">
              {scope.drug_classes} drug classes · {scope.conditions} conditions
            </p>
          </div>

          <div
            data-testid="pipeline-card"
            className="flex flex-col gap-4 xl:border-l xl:border-[var(--color-line)] xl:pl-8"
          >
            <dl className="grid grid-cols-2 gap-6 md:flex md:gap-0">
              <Figure label="pairs searched" value={literature.pairs_searched} first />
              <Figure label="abstracts read" value={literature.abstracts_harvested} />
              <Figure
                label="documented interactions"
                value={literature.documented_pairs}
                accent
              />
            </dl>
            <p className="text-[0.9375rem] text-[var(--color-ink-2)]">
              {formatCount(literature.candidate_sentences)} candidate sentences
            </p>
          </div>
        </div>

        {/* Kept: without it, the figures read as "the rest of the pairs are fine". */}
        <p className="reveal mt-8 max-w-[70ch] text-[0.9375rem] text-[var(--color-ink-2)]">
          Most searched pairs turned up nothing, which this database records as a search
          with no finding rather than as a result.{" "}
          <Link
            href="/how-it-works"
            className="text-[var(--color-ink)] underline decoration-[var(--color-ink-2)] underline-offset-4 hover:decoration-[var(--color-primary)]"
          >
            How it works
          </Link>
        </p>
      </div>
    </section>
  );
}

function Figure({
  label,
  value,
  first = false,
  accent = false,
}: {
  label: string;
  value: number | null;
  first?: boolean;
  accent?: boolean;
}) {
  return (
    <div
      className={
        first
          ? "flex flex-col-reverse md:pr-8"
          : "flex flex-col-reverse md:border-l md:border-[var(--color-line)] md:px-8"
      }
    >
      <dt className="mt-2 text-[0.9375rem] text-[var(--color-ink-2)]">{label}</dt>
      <dd
        className={
          accent
            ? "text-[clamp(2.25rem,3.6vw,3.25rem)] leading-none font-light text-[var(--color-primary)] tabular-nums"
            : "text-[clamp(2.25rem,3.6vw,3.25rem)] leading-none font-light tabular-nums"
        }
      >
        {value === null ? (
          <span className="text-base text-[var(--color-ink-2)]">{NOT_RECORDED}</span>
        ) : (
          <CountUp value={value} />
        )}
      </dd>
    </div>
  );
}

/* ------------------------------------------------------------------ 03 */

/**
 * What curation means here, with two placeholder rows, and the measured
 * precision of the extraction stage, read from /stats. The rows name no
 * medicine and no PMID on purpose: they show the two states a sentence can be
 * in, not a record from the database.
 */
function Curation({ stats }: { stats: StatsResponse | null }) {
  const precision = stats?.precision ?? null;
  return (
    <section
      className="relative bg-[var(--color-night)] py-24 lg:py-32"
      aria-labelledby="curation-heading"
    >
      <div className="scene-inner grid gap-14 lg:grid-cols-2 lg:gap-20">
        <div className="reveal">
          <Chapter number="03">Curated by hand</Chapter>
          <h2 id="curation-heading" className="scene-heading mt-6 max-w-[20ch]">
            NLP proposes sentences. A person decides.
          </h2>
          <p className="mt-6 text-[var(--color-ink-2)]">
            PubMed is an index of peer-reviewed papers, not a verdict. The pipeline only
            shortlists candidate sentences from it; nothing reaches this site as an
            interaction until a curator has recorded a verdict on it.
          </p>
          {precision ? (
            <p className="mt-6 text-[var(--color-ink-2)]" data-testid="home-precision">
              Of the {formatCount(precision.overall.reviewed)} candidate sentences the pipeline
              proposed, the curator confirmed {formatCount(precision.overall.confirmed)} (
              {precision.overall.precision === null ? NOT_RECORDED : percent(precision.overall.precision)}{" "}
              precision). Recall has not been measured.{" "}
              <Link
                href="/how-it-works#precision"
                className="text-[var(--color-ink)] underline decoration-[var(--color-ink-2)] underline-offset-4 hover:decoration-[var(--color-primary)]"
              >
                By trigger group
              </Link>
            </p>
          ) : null}
        </div>

        <ul aria-label="Example rows" className="reveal ruled-list self-end border-y border-[var(--color-line)]">
          <ExampleRow
            badge={
              <Badge className="border-[var(--color-ink)]/40 bg-transparent text-[var(--color-ink)]">
                <UserCheck aria-hidden="true" />
                Verified by a curator
              </Badge>
            }
          />
          <ExampleRow
            badge={
              <Badge className="border-dashed border-[var(--color-ink-2)] bg-transparent text-[var(--color-ink-2)]">
                <ScanSearch aria-hidden="true" />
                Auto-extracted, never shown as verified
              </Badge>
            }
          />
        </ul>
      </div>
    </section>
  );
}

function ExampleRow({ badge }: { badge: React.ReactNode }) {
  return (
    <li className="flex flex-col gap-3 py-6 sm:flex-row sm:items-center sm:justify-between sm:gap-6">
      <div>
        <p className="text-[var(--color-ink)]">[Herb name] with [Drug name]</p>
        <p className="mt-1 font-[family-name:var(--font-mono)] text-[0.9375rem] text-[var(--color-ink-2)]">
          PubMed [PMID]
        </p>
      </div>
      <div className="shrink-0">{badge}</div>
    </li>
  );
}

/* ------------------------------------------------------------------ 04 */

const SCOPE_POINTS = [
  {
    icon: ShieldOff,
    title: "A lookup tool, not a recommender",
    body: "It answers one question about one herb and one drug. It never tells anyone what to take, stop, or how much.",
  },
  {
    icon: Leaf,
    title: "No claim that Ayurveda works",
    body: "It maps documented pharmacological interactions, such as a herb compound affecting an enzyme that also clears a drug. That is a drug-safety question, and it stands whatever one thinks of Ayurvedic efficacy.",
  },
  {
    icon: UserCheck,
    title: "The model only triages",
    body: "Extraction proposes candidate sentences. Only a curator-recorded verdict, with its PMID, is ever shown as an interaction.",
  },
  {
    icon: ScanSearch,
    title: "No finding is not safety",
    body: "When nothing was found, the answer says what was searched and that it is not a safety claim.",
  },
];

function Scope() {
  return (
    <section
      className="relative bg-[linear-gradient(to_bottom,var(--color-night),var(--color-charred))] py-24 lg:py-36"
      aria-labelledby="scope-heading"
    >
      <div className="scene-inner">
        <div className="reveal">
          <Chapter number="04">What this is, and is not</Chapter>
          <h2 id="scope-heading" className="scene-heading mt-6 max-w-[24ch]">
            A safety lookup with its sources showing.
          </h2>
        </div>

        <ul className="reveal mt-14 grid gap-8 border-y border-[var(--color-line)] py-10 md:grid-cols-2">
          {SCOPE_POINTS.map(({ icon: Icon, title, body }) => (
            <li key={title} className="flex gap-4">
              <Icon aria-hidden="true" className="mt-1 size-5 shrink-0 text-[var(--color-primary)]" />
              <div>
                <h3 className="text-lg">{title}</h3>
                <p className="mt-2 text-[0.9375rem] text-[var(--color-ink-2)]">{body}</p>
              </div>
            </li>
          ))}
        </ul>

        <div className="reveal mt-12 flex flex-wrap items-center gap-3">
          <Button asChild size="lg">
            <Link href="#check">Check a pair</Link>
          </Button>
          <Button asChild size="lg" variant="secondary">
            <Link href="/qa">Ask a question</Link>
          </Button>
          <Button asChild size="lg" variant="secondary">
            <Link href="/how-it-works">How it works</Link>
          </Button>
        </div>
        <p className="mt-12 max-w-[60ch] text-[0.9375rem] text-[var(--color-ink-2)]">
          {FOOTER_DISCLAIMER}
        </p>
      </div>
    </section>
  );
}
