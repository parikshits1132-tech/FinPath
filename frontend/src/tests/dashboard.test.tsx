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
            },
          ],
        });
      }
      if (path.startsWith("/cash-flow")) {
        return Promise.resolve({
          period_month: `${nowMonth}-01`,
          income: "150000.0000",
          expenses: "45000.0000",
          net: "105000.0000",
          savings_rate: 70,
          transfers_excluded: "10000.0000",
          by_category: [],
        });
      }
      if (path.startsWith("/dashboard/net-worth")) {
        return Promise.resolve({
          snapshots: [
            {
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
            },
          ],
          latest: {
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
          },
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
      if (path.startsWith("/analytics/allocation")) {
        return Promise.resolve({
          as_of: `${nowMonth}-01`,
          accounts_cash_total: "250000.0000",
          accounts_debt_total: "0.0000",
          assets_total: "500000.0000",
          liabilities_total: "100000.0000",
          investments_total: "0.0000",
          total_assets: "750000.0000",
          total_liabilities: "100000.0000",
          net_worth: "650000.0000",
          asset_allocation: [],
          liability_allocation: [],
          investments_note: "Investments module coming soon.",
        });
      }
      if (path.startsWith("/dashboard/currency-exposure")) {
        return Promise.resolve({
          reporting_currency: "INR",
          as_of: "2026-12-01T00:00:00Z",
          total_financial_assets_inr: "750000.0000",
          exposures: [],
        });
      }
      return Promise.resolve([]);
    }),
  },
}));

describe("DashboardPage", () => {
  it("renders grounded KPI figures and filters recent transactions by account", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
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

    expect(await screen.findByText("Total net worth")).toBeInTheDocument();
    expect(screen.getAllByText(/6,50,000\.00/).length).toBeGreaterThan(0);
    expect(screen.getByText(/1,50,000\.00/)).toBeInTheDocument();
    expect(screen.getByText(/45,000\.00/)).toBeInTheDocument();
    expect(screen.getByText("70.0%")).toBeInTheDocument();

    const accountSelect = screen.getByLabelText("Filter recent transactions by account");
    fireEvent.change(accountSelect, { target: { value: "acc-1" } });

    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith("/transactions?limit=6&account_id=acc-1");
    });
  });
});
