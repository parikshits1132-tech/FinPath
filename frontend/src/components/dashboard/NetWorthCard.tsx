import { ArrowDown, ArrowUp, ArrowUpRight, CircleAlert, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";

import { formatMoney, formatMonth, formatPercent } from "../../lib/format";
import { cn } from "../../lib/cn";
import type { NetWorthSnapshot } from "../../types";
import { CARD_BASE, CARD_HOVER, FOCUS_RING, ICON_LINK, formatBigMoney } from "./helpers";

interface NetWorthCardProps {
  loading: boolean;
  error: boolean;
  onRetry: () => void;
  latest: NetWorthSnapshot | null;
  changePercent: number | null;
}

interface BreakdownBar {
  key: string;
  label: string;
  value: string;
  percent: number;
  hatched: string;
}

function ratioPercent(numerator: number, denominator: number): number {
  if (numerator <= 0) return 0;
  if (denominator <= 0) return 100;
  return Math.min(100, Math.max(4, (numerator / denominator) * 100));
}

export function NetWorthCard({ loading, error, onRetry, latest, changePercent }: NetWorthCardProps) {
  const assets = Number(latest?.total_assets ?? 0);
  const liabilities = Number(latest?.total_liabilities ?? 0);
  const cardDebt = Number(latest?.accounts_debt_total ?? 0);

  const bars: BreakdownBar[] = latest
    ? [
        {
          key: "assets",
          label: "Assets",
          value: formatBigMoney(latest.total_assets),
          percent: 100,
          hatched: "hatched-green",
        },
        {
          key: "liabilities",
          label: "Liabilities",
          value: formatBigMoney(latest.total_liabilities),
          percent: ratioPercent(liabilities, assets),
          hatched: "hatched-blue",
        },
        {
          key: "cards",
          label: "Credit cards",
          value: formatBigMoney(latest.accounts_debt_total),
          percent: ratioPercent(cardDebt, assets),
          hatched: "hatched-pink",
        },
      ]
    : [];

  const positive = (changePercent ?? 0) >= 0;

  return (
    <article
      className={cn(CARD_BASE, CARD_HOVER, "card-fade-rise md:col-span-4 lg:col-span-4 flex flex-col gap-gutter-lg")}
      style={{ animationDelay: "60ms" }}
    >
      <header className="flex items-center justify-between gap-gutter-md">
        <h2 className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface">
          Net worth
        </h2>
        <Link to="/net-worth" aria-label="Open net worth" className={cn(ICON_LINK, FOCUS_RING)}>
          <ArrowUpRight size={18} aria-hidden="true" />
        </Link>
      </header>

      {loading ? (
        <div className="flex flex-col gap-gutter-lg" role="status" aria-label="Loading net worth">
          <div className="h-14 w-48 rounded-sm skeleton-shimmer" />
          <div className="flex flex-col gap-gutter-md">
            {[0, 1, 2].map((i) => (
              <div key={i} className="h-4 w-full rounded-full skeleton-shimmer" />
            ))}
          </div>
        </div>
      ) : error ? (
        <div className="flex flex-col items-center justify-center text-center gap-gutter-sm py-shell-pad flex-1">
          <CircleAlert size={28} aria-hidden="true" className="text-light-error dark:text-dark-error" />
          <p className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface">
            Net worth unavailable
          </p>
          <button
            type="button"
            onClick={onRetry}
            className={cn(
              "inline-flex items-center gap-gutter-xs min-h-target-min px-gutter-lg py-gutter-xs rounded-full bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-on-surface font-label text-label-sm",
              FOCUS_RING,
            )}
          >
            <RefreshCw size={14} aria-hidden="true" /> Retry
          </button>
        </div>
      ) : !latest ? (
        <div className="flex flex-col items-center justify-center text-center gap-gutter-sm py-shell-pad flex-1">
          <p className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface">
            No snapshot yet
          </p>
          <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Record a monthly snapshot to track assets, liabilities and net worth.
          </p>
          <Link
            to="/net-worth"
            className={cn(
              "inline-flex items-center min-h-target-min px-gutter-lg py-gutter-xs rounded-full bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-on-surface font-label text-label-sm",
              FOCUS_RING,
            )}
          >
            Record snapshot
          </Link>
        </div>
      ) : (
        <div className="flex flex-col justify-between gap-gutter-xl flex-1">
          <div className="flex flex-wrap items-center gap-gutter-md">
            <span
              className="font-display text-display-xl-mobile md:text-display-xl text-light-on-surface dark:text-dark-on-surface tabular-nums"
              title={formatMoney(latest.net_worth)}
            >
              {formatBigMoney(latest.net_worth)}
            </span>
            <span className="sr-only">Net worth {formatMoney(latest.net_worth)}</span>
            {changePercent !== null && (
              <span
                className={cn(
                  "inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded-full font-label text-label-sm tabular-nums",
                  positive
                    ? "bg-success-container text-on-success-container"
                    : "bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container",
                )}
              >
                {positive ? (
                  <ArrowUp size={14} aria-hidden="true" />
                ) : (
                  <ArrowDown size={14} aria-hidden="true" />
                )}
                <span>{formatPercent(changePercent, true)}</span>
              </span>
            )}
          </div>

          <div className="flex flex-col gap-gutter-lg">
            {bars.map((bar) => (
              <div key={bar.key} className="flex flex-col gap-gutter-sm">
                <div className="flex items-center justify-between gap-gutter-sm">
                  <span className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    {bar.label}
                  </span>
                  <span className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface tabular-nums">
                    {bar.value}
                  </span>
                </div>
                <div className="w-full h-2.5 rounded-full bg-light-surface-container dark:bg-dark-surface-container overflow-hidden">
                  <div
                    className={cn("h-full rounded-full", bar.hatched)}
                    style={{ width: `${bar.percent}%` }}
                  />
                </div>
              </div>
            ))}
          </div>

          <p className="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Snapshot · {formatMonth(latest.snapshot_month)}
          </p>
        </div>
      )}
    </article>
  );
}
