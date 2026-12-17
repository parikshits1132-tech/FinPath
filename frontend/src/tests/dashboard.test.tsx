import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MotionConfig } from "framer-motion";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { api } from "../api";
import { TooltipProvider } from "../components/ui/tooltip";
import DashboardPage from "../pages/DashboardPage";

const nowMonth = new Date().toISOString().slice(0, 7);

vi.mock("../api", () => ({
  api: {
    get: vi.fn((path: string) => {
      if (path.startsWith("/dashboard/cash-flow")) {
        return Promise.resolve({
          start_month: `${nowMonth}-01`,
          end_month: `${nowMonth}-01`,
          points: [
            {
              month: `${nowMonth}-01`,
              income: "150000.0000",
              expenses: "45000.0000",
              net: "105000.0000",
              savings_rate: 70,
              transfers_excluded: "10000.0000",
              income_change_percent: 12.5,
              expenses_change_percent: 4.2,
              savings_rate_change: 2.1,
            },
          ],
          total_income: "150000.0000",
          total_expenses: "45000.0000",
          total_net: "105000.0000",
          savings_rate: 70,
        });
      }
      if (path.startsWith("/dashboard/net-worth")) {
        const snapshot = {
          id: "s1",
          snapshot_month: `${nowMonth}-01`,
          currency: "INR",
          accounts_cash_total: "250000.0000",
          accounts_debt_total: "0.0000",
          assets_total: "500000.0000",
          liabilities_total: "100000.0000",
          total_assets: "750000.0000",
          total_liabilities: "100000.0000",
          net_worth: "650000.0000",
          breakdown: {},
          is_estimated: false,
          is_incremental: true,
          computed_at: "2026-12-01T00:00:00Z",
        };
        return Promise.resolve({
          snapshots: [snapshot],
          latest: snapshot,
          trend: {
            start_month: `${nowMonth}-01`,
            end_month: `${nowMonth}-01`,
            start_net_worth: "650000.0000",
            end_net_worth: "650000.0000",
            change_amount: "0.0000",
            change_percent: 0,
            months: 1,
            is_growth: true,
          },
        });
      }
      if (path.startsWith("/dashboard/budgets")) {
        return Promise.resolve({
          month: `${nowMonth}-01`,
          total_limit: "40000.0000",
          total_spent: "36000.0000",
          total_remaining: "4000.0000",
          utilisation_percent: 90,
          over_budget_count: 0,
          budgets: [
            {
              id: "b1",
              category_id: "cat-food",
              category_name: "Dining",
              period_month: `${nowMonth}-01`,
              limit_amount: "20000.0000",
              spent_amount: "18000.0000",
              remaining_amount: "2000.0000",
              variance_amount: "2000.0000",
              percent_used: 90,
              is_over_budget: false,
              currency: "INR",
              created_at: "2026-01-01",
              updated_at: "2026-12-01",
            },
          ],
        });
      }
      if (path.startsWith("/dashboard/goals")) {
        return Promise.resolve({
          active_goals: 1,
          total_target: "200000.0000",
          total_current: "50000.0000",
          total_monthly_contribution: "5000.0000",
          overall_progress_percent: 25,
          goals: [],
        });
      }
      if (path.startsWith("/accounts")) {
        return Promise.resolve([
          {
            id: "acc-1",
            name: "HDFC Savings",
            account_type: "savings",
            institution_name: "HDFC",
            masked_account_number: "1234",
            currency: "INR",
            opening_balance: "10000.0000",
            opening_balance_date: "2026-01-01",
            is_active: true,
            derived_balance: "250000.0000",
            transaction_count: 5,
            created_at: "2026-01-01",
            updated_at: "2026-12-01",
          },
        ]);
      }
      if (path.startsWith("/transactions")) {
        return Promise.resolve({
          items: [],
          total: 0,
          limit: 6,
          offset: 0,
          credits: "0",
          debits: "0",
          net: "0",
          transfers: "0",
        });
      }
      if (path.startsWith("/insights")) {
        return Promise.resolve({
          period_month: `${nowMonth}-01`,
          generated_at: "2026-12-01T00:00:00Z",
          provider: "finpath-deterministic",
          data_sources: ["transactions"],
          insights: [],
        });
      }
      return Promise.resolve([]);
    }),
  },
}));

function renderDashboard() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MotionConfig reducedMotion="user">
      <QueryClientProvider client={client}>
        <TooltipProvider>
          <MemoryRouter>
            <DashboardPage />
          </MemoryRouter>
        </TooltipProvider>
      </QueryClientProvider>
    </MotionConfig>,
  );
}

describe("DashboardPage", () => {
  it("renders grounded KPI figures from backend endpoints", async () => {
    renderDashboard();

    expect(await screen.findByRole("heading", { level: 1, name: "Overview" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Net worth" })).toBeInTheDocument();
    expect((await screen.findAllByText(/6,50,000/)).length).toBeGreaterThan(0);
    expect((await screen.findAllByText(/7,50,000/)).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/1,00,000/).length).toBeGreaterThan(0);
    expect(await screen.findByText(/Savings rate 70\.0%/)).toBeInTheDocument();
    expect(await screen.findByText("Budget gauge")).toBeInTheDocument();
    expect(screen.getAllByText("Dining").length).toBeGreaterThan(0);
    expect(screen.getByText("Net worth trend")).toBeInTheDocument();
  });

  it("filters recent transactions by account", async () => {
    renderDashboard();

    const accountSelect = await screen.findByLabelText("Filter recent transactions by account");
    await waitFor(() => {
      expect(screen.getByRole("option", { name: "HDFC Savings" })).toBeInTheDocument();
    });
    fireEvent.change(accountSelect, { target: { value: "acc-1" } });

    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith("/transactions?limit=6&account_id=acc-1");
    });
  });

  it("toggles the optional signature widget row", async () => {
    renderDashboard();

    expect(await screen.findByText("Budget gauge")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Hide widget/ }));
    expect(screen.queryByText("Budget gauge")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Add widget/ }));
    expect(screen.getByText("Budget gauge")).toBeInTheDocument();
  });
});
