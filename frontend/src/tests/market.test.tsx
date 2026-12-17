import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MotionConfig } from "framer-motion";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { TooltipProvider } from "../components/ui/tooltip";
import MarketOverviewPage from "../pages/MarketOverviewPage";

vi.mock("../api", () => ({
  api: {
    get: vi.fn((path: string) => {
      if (path === "/market/overview") {
        return Promise.resolve({
          instruments: 12,
          latest_prices: 45,
          exchange_rate_rows: 8,
          newest_price_at: "2026-12-14T10:00:00Z",
          oldest_price_at: "2026-12-01T00:00:00Z",
          providers: [
            { name: "finnhub", configured: true },
            { name: "frankfurter", configured: true },
          ],
          note: "Stored observations only.",
        });
      }
      if (path === "/market/quotes") {
        return Promise.resolve([
          {
            id: "q1",
            asset_symbol: "AAPL",
            asset_type: "equity",
            provider: "finnhub",
            provider_asset_id: "AAPL",
            price: "332.6700",
            quote_currency: "USD",
            market_timestamp: "2026-12-14T09:30:00Z",
            retrieved_at: "2026-12-14T10:00:00Z",
            data_status: "stale",
            open_price: null,
            high_price: null,
            low_price: null,
            volume: null,
          },
          {
            id: "q2",
            asset_symbol: "RELIANCE.BSE",
            asset_type: "equity",
            provider: "alpha_vantage",
            provider_asset_id: "RELIANCE.BSE",
            price: "2845.5000",
            quote_currency: "INR",
            market_timestamp: "2026-12-13T12:00:00Z",
            retrieved_at: "2026-12-13T18:00:00Z",
            data_status: "live",
            open_price: null,
            high_price: null,
            low_price: null,
            volume: null,
          },
        ]);
      }
      if (path === "/market/providers/health") {
        return Promise.resolve([
          { name: "finnhub", configured: true, available: true },
          { name: "frankfurter", configured: true, available: true },
        ]);
      }
      return Promise.resolve([]);
    }),
  },
}));

describe("MarketOverviewPage", () => {
  it("renders market overview stats and quotes table", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <MotionConfig reducedMotion="user">
        <QueryClientProvider client={client}>
          <TooltipProvider>
            <MemoryRouter>
              <MarketOverviewPage />
            </MemoryRouter>
          </TooltipProvider>
        </QueryClientProvider>
      </MotionConfig>,
    );

    expect(await screen.findByText("Market overview")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("Instruments tracked")).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getAllByText("12").length).toBeGreaterThanOrEqual(1);
    });
    await waitFor(() => {
      expect(screen.getAllByText("45").length).toBeGreaterThanOrEqual(1);
    });
    expect(await screen.findByText("AAPL")).toBeInTheDocument();
    expect(await screen.findByText("RELIANCE.BSE")).toBeInTheDocument();
    expect(
      await screen.findByText("No stored historical prices are available for AAPL yet."),
    ).toBeInTheDocument();
    expect(screen.getByText("Stale")).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();

    // Provider health row
    expect(screen.getAllByText("finnhub").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Yes").length).toBeGreaterThanOrEqual(1);
  });
});
