import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { api } from "../api";
import TransactionsPage from "../pages/TransactionsPage";
import type { Transaction } from "../types";

const month = new Date().toISOString().slice(0, 7);

function transaction(id: number, day: string): Transaction {
  return {
    id: `tx-${id}`,
    account_id: "account-1",
    account_name: "Primary account",
    transaction_date: `${month}-${day}`,
    direction: "debit",
    amount: "10.0000",
    currency: "INR",
    description_raw: `Transaction ${id}`,
    description_clean: `Transaction ${id}`,
    reference_number: null,
    category_id: null,
    category_name: null,
    category_kind: null,
    categorisation_source: "uncategorised",
    is_transfer: false,
    import_batch_id: null,
    created_at: `${month}-${day}T12:00:00Z`,
  };
}

vi.mock("../api", () => ({
  api: {
    get: vi.fn((path: string) => {
      if (path.startsWith("/transactions?")) {
        const params = new URLSearchParams(path.split("?")[1]);
        if (params.get("limit") === "200") {
          if (params.get("offset") === "0") {
            return Promise.resolve({
              items: Array.from({ length: 200 }, (_, index) => transaction(index, "01")),
              total: 201,
              limit: 200,
              offset: 0,
              credits: "0",
              debits: "2000",
              net: "-2000",
              transfers: "0",
            });
          }
          return Promise.resolve({
            items: [transaction(200, "02")],
            total: 201,
            limit: 200,
            offset: 200,
            credits: "0",
            debits: "10",
            net: "-10",
            transfers: "0",
          });
        }
        return Promise.resolve({
          items: [],
          total: 0,
          limit: 25,
          offset: 0,
          credits: "0",
          debits: "0",
          net: "0",
          transfers: "0",
        });
      }
      if (path.startsWith("/accounts")) return Promise.resolve([]);
      if (path === "/categories") return Promise.resolve([]);
      return Promise.resolve([]);
    }),
  },
}));

describe("Transactions daily activity", () => {
  it("loads every 200-row API page before counting daily activity", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter>
          <TransactionsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByRole("button", { name: /200 transactions/ })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /1 transaction/ })).toBeInTheDocument();
    expect(await screen.findByText(/201 transactions in/)).toBeInTheDocument();

    await waitFor(() => {
      const requestedPages = vi
        .mocked(api.get)
        .mock.calls.map(([path]) => String(path))
        .filter((path) => path.includes("limit=200"));
      expect(requestedPages.some((path) => path.includes("offset=200"))).toBe(true);
    });
  });
});
