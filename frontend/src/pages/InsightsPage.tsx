import { useQuery } from "@tanstack/react-query";
import { Bot, CircleAlert, Send, ShieldCheck, Sparkles, TrendingUp } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api";
import { InsightComparison } from "../components/charts/insight-comparison";
import { PageHeader } from "../components/shared/page-header";
import { MetricCard } from "../components/shared/metric-card";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/states";
import { Tabs, TabsList, TabsTrigger } from "../components/ui/tabs";
import { currentMonth, formatMoney, formatMonth } from "../lib/format";
import type { Insight, InsightsBundle, InsightSeverity } from "../types";

const SEVERITY_LABELS: Record<InsightSeverity, string> = {
  warning: "Needs attention",
  positive: "Positive",
  info: "Observation",
};

const SEVERITY_VARIANTS: Record<InsightSeverity, "warning" | "success" | "info"> = {
  warning: "warning",
  positive: "success",
  info: "info",
};

const EVIDENCE_LABELS: Record<string, string> = {
  income: "Income",
  expenses: "Expenses",
  net: "Net",
  savings_rate_percent: "Savings rate (%)",
  category: "Category",
  category_amount: "Category amount",
  total_expenses: "Total expenses",
  share_percent: "Share of spending (%)",
  limit: "Budget limit",
  spent: "Spent",
  percent_used: "Budget used (%)",
  current_amount: "This month",
  previous_amount: "Previous month",
  change_amount: "Change",
  current_net_worth: "Current net worth",
  previous_net_worth: "Previous net worth",
  change_percent: "Change (%)",
};

const PERCENT_EVIDENCE_KEYS = new Set([
  "savings_rate_percent",
  "share_percent",
  "percent_used",
  "change_percent",
]);

const MONEY_EVIDENCE_KEYS = /(?:income|expenses|amount|net|limit|spent|worth|balance)/;

function formatInsightPercent(value: number): string {
  return `${new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value)}%`;
}

function formatInsightValue(key: string, value: string): string {
  const raw = value.trim().replace(/%$/, "");
  const numeric = Number(raw.replace(/,/g, ""));
  if (!Number.isFinite(numeric)) return value;
  if (PERCENT_EVIDENCE_KEYS.has(key)) return formatInsightPercent(numeric);
  if (value.trim().endsWith("%")) return formatInsightPercent(numeric);
  if (MONEY_EVIDENCE_KEYS.test(key)) return formatMoney(numeric);
  if (raw.includes(".") && raw.split(".")[1].length >= 3) return formatMoney(numeric);
  if (raw.includes(".") && Math.abs(numeric) <= 100) return formatInsightPercent(numeric);
  return Math.abs(numeric) >= 1000
    ? new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(numeric)
    : value;
}

function formatInsightMessage(message: string): string {
  const dates = Array.from(message.matchAll(/\b\d{4}-\d{2}(?:-\d{2})?\b/g), (match) => ({
    start: match.index,
    end: match.index + match[0].length,
  }));
  return message.replace(/-?\d[\d,]*(?:\.\d+)?%?/g, (token, offset: number) => {
    if (dates.some((date) => offset >= date.start && offset < date.end)) return token;
    const raw = token.replace(/%$/, "");
    const numeric = Number(raw.replace(/,/g, ""));
    if (!Number.isFinite(numeric)) return token;
    if (token.endsWith("%")) return formatInsightPercent(numeric);
    if (raw.includes(".") && raw.split(".")[1].length >= 3) {
      const formatted = formatMoney(numeric);
      return message.slice(0, offset).endsWith("₹") ? formatted.replace(/^₹\s*/, "") : formatted;
    }

    const context = message.slice(Math.max(0, offset - 28), offset + token.length + 28);
    const percentContext =
      /%|percent|percentage|rate|share|growth|increase|decrease|change|used|utili[sz]ation/i.test(
        context,
      );
    if (percentContext || (raw.includes(".") && Math.abs(numeric) <= 100)) {
      return formatInsightPercent(numeric);
    }
    if (raw.includes(".")) {
      const formatted = formatMoney(numeric);
      return message.slice(0, offset).endsWith("₹") ? formatted.replace(/^₹\s*/, "") : formatted;
    }
    return Math.abs(numeric) >= 1000
      ? new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(numeric)
      : token;
  });
}

function formatInsightCategory(category: string): string {
  const normalized = category.replace(/_/g, " ").trim().toLowerCase();
  return normalized ? `${normalized[0].toUpperCase()}${normalized.slice(1)}` : "Other";
}

const SUGGESTED_QUESTIONS = [
  "Where did most of my money go this month?",
  "How is my savings rate trending?",
  "Which budgets are close to their limit?",
  "What changed in my net worth?",
];

type InsightFilter = "all" | "warning" | "positive";

export default function InsightsPage() {
  const [month, setMonth] = useState(currentMonth());
  const [filter, setFilter] = useState<InsightFilter>("all");
  const [category, setCategory] = useState("all");

  const insightsQuery = useQuery({
    queryKey: ["insights", month],
    queryFn: () => api.get<InsightsBundle>(`/insights?month=${month}-01`),
  });

  const bundle = insightsQuery.data;
  const insights = bundle?.insights ?? [];
  const visible = insights.filter((item) =>
    (filter === "all" || item.severity === filter) &&
    (category === "all" || item.category === category),
  );
  const warningCount = insights.filter((item) => item.severity === "warning").length;
  const categories = Array.from(new Set(insights.map((item) => item.category))).sort();

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Plan & grow"
        title="What stands out"
        description="Every observation is computed from your own ledger, budgets and snapshots. Evidence is shown so each number can be verified."
        actions={
          <input
            type="month"
            className="ui-input ui-month-input"
            value={month}
            onChange={(event) => setMonth(event.target.value)}
            aria-label="Insight month"
          />
        }
      />

      {insightsQuery.isError ? (
        <ErrorState
          message={
            insightsQuery.error instanceof Error
              ? insightsQuery.error.message
              : "Could not load insights"
          }
          onRetry={() => void insightsQuery.refetch()}
        />
      ) : insightsQuery.isLoading ? (
        <LoadingState label="Computing insights" rows={3} />
      ) : (
        <>
          <section className="ui-metric-grid" aria-label="Insight summary">
            <MetricCard
              label="Total insights"
              value={String(insights.length)}
              hint={`${bundle?.provider ?? "finpath-deterministic"} · ${bundle ? formatMonth(bundle.period_month) : formatMonth(`${month}-01`)}`}
              icon={Sparkles}
              tone="ai"
            />
            <MetricCard
              label="Warnings"
              value={String(warningCount)}
              hint="Observations needing attention"
              icon={CircleAlert}
              tone={warningCount > 0 ? "warning" : "default"}
            />
            <MetricCard
              label="Positive observations"
              value={String(insights.filter((item) => item.severity === "positive").length)}
              hint="Evidence-backed progress"
              icon={TrendingUp}
              tone="positive"
            />
            <MetricCard
              label="Data sources"
              value={String((bundle?.data_sources ?? []).length)}
              hint={(bundle?.data_sources ?? []).join(", ") || "No source listed"}
              icon={ShieldCheck}
            />
          </section>

          <div className="ui-dashboard-grid">
            <Card className="ui-span-8">
              <CardHeader className="ui-observations-header">
                <div>
                  <CardTitle>Observations</CardTitle>
                  <p className="ui-card-description">
                    Rule-based analysis. No language model writes these numbers.
                  </p>
                </div>
                <div className="ui-inline-filters">
                  <Tabs value={filter} onValueChange={(value) => setFilter(value as InsightFilter)}>
                    <TabsList aria-label="Filter insights">
                      <TabsTrigger value="all">All</TabsTrigger>
                      <TabsTrigger value="warning">Warnings</TabsTrigger>
                      <TabsTrigger value="positive">Positive</TabsTrigger>
                    </TabsList>
                  </Tabs>
                  <select
                    className="ui-input ui-category-filter"
                    value={category}
                    onChange={(event) => setCategory(event.target.value)}
                    aria-label="Filter insight category"
                  >
                    <option value="all">All categories</option>
                    {categories.map((item) => (
                      <option key={item} value={item}>
                        {formatInsightCategory(item)}
                      </option>
                    ))}
                  </select>
                </div>
              </CardHeader>
              <CardContent>
                {visible.length === 0 ? (
                  <EmptyState
                    icon={<Sparkles size={22} />}
                    title={insights.length === 0 ? "No observations yet" : "Nothing in this filter"}
                    description={
                      insights.length === 0
                        ? "Import transactions and set budgets to generate grounded insights."
                        : "Switch the filter to see the other observations."
                    }
                    action={
                      insights.length === 0 ? (
                        <Button asChild size="sm">
                          <Link to="/imports">Import a statement</Link>
                        </Button>
                      ) : undefined
                    }
                  />
                ) : (
                  <div className="ui-insight-cards">
                    {visible.map((insight: Insight) => (
                      <article
                        className={`ui-insight-card ui-insight-card-${insight.severity}`}
                        key={insight.key}
                      >
                        <div className="ui-insight-card-head">
                          <Badge variant={SEVERITY_VARIANTS[insight.severity]}>
                            {SEVERITY_LABELS[insight.severity]}
                          </Badge>
                          <span className="insight-category">
                            {formatInsightCategory(insight.category)}
                          </span>
                        </div>
                        <h3>{insight.title}</h3>
                        <p title={formatInsightMessage(insight.message)}>
                          {formatInsightMessage(insight.message)}
                        </p>
                        <InsightComparison
                          evidence={insight.evidence}
                          formatValue={formatInsightValue}
                        />
                        {Object.keys(insight.evidence).length > 0 && (
                          <dl className="evidence">
                            {Object.entries(insight.evidence).map(([key, value]) => (
                              <div key={key} className="evidence-row">
                                <dt>{EVIDENCE_LABELS[key] ?? key.replace(/_/g, " ")}</dt>
                                <dd>{formatInsightValue(key, value)}</dd>
                              </div>
                            ))}
                          </dl>
                        )}
                      </article>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            <div className="ui-span-4 ui-stack">
              <Card className="ui-card-ai">
                <CardHeader>
                  <div>
                    <div className="ui-inline-icon">
                      <CardTitle>Ask FinPath</CardTitle>
                      <Badge variant="ai">AI</Badge>
                    </div>
                    <p className="ui-card-description">Grounded natural-language answers</p>
                  </div>
                  <Bot size={18} aria-hidden="true" className="ui-muted-icon" />
                </CardHeader>
                <CardContent>
                  <div className="ui-ask-box">
                    <input
                      className="ui-input"
                      placeholder="Ask about your money…"
                      disabled
                      aria-label="Ask FinPath (not yet enabled)"
                    />
                    <Button variant="secondary" size="icon" disabled aria-label="Send question">
                      <Send size={15} aria-hidden="true" />
                    </Button>
                  </div>
                  <p className="ui-muted">
                    Conversational answers are not enabled yet. FinPath will only enable them after
                    the evidence contract and response validation can guarantee that no figure is
                    invented and no other user's data can be reached.
                  </p>
                  <div className="ui-question-list">
                    {SUGGESTED_QUESTIONS.map((question) => (
                      <button
                        key={question}
                        type="button"
                        className="ui-question"
                        disabled
                        title="Natural-language answers are not enabled yet"
                      >
                        {question}
                      </button>
                    ))}
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <div>
                    <CardTitle>Guardrails</CardTitle>
                    <p className="ui-card-description">Why these insights are trustworthy</p>
                  </div>
                  <ShieldCheck size={18} aria-hidden="true" className="ui-muted-icon" />
                </CardHeader>
                <CardContent>
                  <ul className="ui-feature-list">
                    <li>
                      <ShieldCheck size={16} aria-hidden="true" />
                      Deterministic calculations are the source of truth; narration, when enabled,
                      may only quote verified metrics.
                    </li>
                    <li>
                      <ShieldCheck size={16} aria-hidden="true" />
                      Row-level security isolates every query to your own workspace.
                    </li>
                    <li>
                      <ShieldCheck size={16} aria-hidden="true" />
                      When data is missing, FinPath says so instead of estimating a balance or return.
                    </li>
                  </ul>
                </CardContent>
              </Card>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
