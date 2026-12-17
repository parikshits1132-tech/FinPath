import { ArrowUpRight, CircleAlert, Lightbulb, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { cn } from "../../lib/cn";
import type { Insight } from "../../types";
import { FOCUS_RING, insightStat } from "./helpers";

interface InsightsCardProps {
  insights: Insight[];
  loading: boolean;
  error: boolean;
  onRetry: () => void;
  periodLabel: string;
}

export function InsightsCard({ insights, loading, error, onRetry, periodLabel }: InsightsCardProps) {
  const [activeIndex, setActiveIndex] = useState(0);

  useEffect(() => {
    setActiveIndex(0);
  }, [insights]);

  const slides = insights.slice(0, 3);
  const safeIndex =
    slides.length > 0 && activeIndex < slides.length ? activeIndex : 0;
  const active = slides[safeIndex] ?? null;

  return (
    <article
      className="card-fade-rise md:col-span-4 lg:col-span-4 relative overflow-hidden rounded-xl border border-light-outline-variant dark:border-dark-outline-variant p-card-pad shadow-[0_12px_40px_rgba(16,24,40,0.12)] transition-transform duration-card-hover ease-card-hover hover:-translate-y-0.5 flex flex-col justify-between min-h-[280px]"
      style={{ animationDelay: "300ms" }}
    >
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-[radial-gradient(circle_at_86%_12%,rgba(255,255,255,0.34),transparent_23%),linear-gradient(145deg,#2749a8,#0d6d73)]"
      />

      <div className="relative z-10 flex items-center justify-between gap-gutter-sm">
        <span className="inline-flex items-center gap-gutter-xs px-gutter-md py-gutter-xs rounded-full bg-light-surface-container-lowest/20 text-light-on-primary border border-light-surface-container-lowest/35 font-label text-label-sm backdrop-blur-sm">
          <Lightbulb size={15} aria-hidden="true" />
          <span>Insights</span>
        </span>
        <Link
          to="/insights"
          aria-label="Open AI insights"
          className={cn(
            "inline-flex items-center justify-center w-target-min h-target-min rounded-full bg-light-surface-container-lowest/15 border border-light-surface-container-lowest/25 text-light-on-primary hover:bg-light-surface-container-lowest/25 transition-colors duration-control-tap",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-light-on-primary focus-visible:ring-offset-2 focus-visible:ring-offset-light-scrim",
          )}
        >
          <ArrowUpRight size={18} aria-hidden="true" />
        </Link>
      </div>

      {loading ? (
        <div
          className="relative z-10 flex flex-col gap-gutter-sm mt-auto pt-gutter-xl"
          role="status"
          aria-label="Loading insights"
        >
          <div className="h-12 w-36 rounded-sm bg-light-on-primary/20 animate-pulse" />
          <div className="h-4 w-4/5 rounded-full bg-light-on-primary/20 animate-pulse" />
          <div className="h-4 w-full rounded-full bg-light-on-primary/15 animate-pulse" />
        </div>
      ) : error ? (
        <div className="relative z-10 flex flex-col items-start gap-gutter-sm mt-auto pt-gutter-xl">
          <CircleAlert size={28} aria-hidden="true" className="text-light-on-primary" />
          <p className="font-title text-title-md text-light-on-primary">Observations unavailable</p>
          <p className="font-body text-body-md text-light-on-primary/90">
            Grounded insights could not be loaded for {periodLabel}.
          </p>
          <button
            type="button"
            onClick={onRetry}
            className={cn(
              "inline-flex items-center gap-gutter-xs min-h-target-min px-gutter-lg py-gutter-xs rounded-full bg-light-surface-container-lowest/20 border border-light-surface-container-lowest/35 text-light-on-primary font-label text-label-sm hover:bg-light-surface-container-lowest/30 backdrop-blur-sm",
              FOCUS_RING,
            )}
          >
            <RefreshCw size={14} aria-hidden="true" /> Retry
          </button>
        </div>
      ) : !active ? (
        <div className="relative z-10 flex flex-col items-start gap-gutter-sm mt-auto pt-gutter-xl">
          <span className="font-display text-display-xl-mobile md:text-display-xl text-light-on-primary tabular-nums">
            —
          </span>
          <p className="font-title text-title-md text-light-on-primary text-balance">
            No observations yet for {periodLabel}.
          </p>
          <p className="font-body text-body-md text-light-on-primary/90 text-pretty">
            Add transactions or set budgets to generate deterministic, evidence-backed observations.
          </p>
          <Link
            to="/insights"
            className="inline-flex items-center min-h-target-min px-gutter-lg py-gutter-xs rounded-full bg-light-surface-container-lowest/20 border border-light-surface-container-lowest/35 text-light-on-primary font-label text-label-sm hover:bg-light-surface-container-lowest/30 backdrop-blur-sm"
          >
            Open insights
          </Link>
        </div>
      ) : (
        <div className="relative z-10 flex flex-col gap-gutter-md mt-auto pt-gutter-xl">
          <span className="font-display text-display-xl-mobile md:text-display-xl text-light-on-primary tabular-nums">
            {insightStat(active)}
          </span>
          <p className="font-title text-title-md text-light-on-primary text-balance">
            {active.title}
          </p>
          <p className="font-body text-body-md text-light-on-primary/90 text-pretty">
            {active.message}
          </p>
          {slides.length > 1 && (
            <div
              className="grid grid-cols-3 gap-gutter-sm pt-gutter-sm -mb-gutter-md"
              role="tablist"
              aria-label="Insight slides"
            >
              {slides.map((slide, index) => (
                <button
                  key={slide.key}
                  type="button"
                  role="tab"
                  aria-selected={index === safeIndex}
                  aria-label={`Insight ${index + 1}: ${slide.title}`}
                  onClick={() => setActiveIndex(index)}
                  className={cn(
                    "insight-dot group inline-flex items-center min-h-target-min rounded-sm",
                    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-light-on-primary",
                  )}
                >
                  <span
                    className={cn(
                      "h-1 w-full rounded-full transition-colors duration-control-tap",
                      index === safeIndex
                        ? "bg-light-on-primary"
                        : "bg-light-on-primary/40 group-hover:bg-light-on-primary/70",
                    )}
                  />
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </article>
  );
}
