import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MotionConfig } from "framer-motion";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import AppLayout from "../app/layouts/AppLayout";
import { TooltipProvider } from "../components/ui/tooltip";

vi.mock("../auth", () => ({
  useAuth: () => ({
    user: {
      id: "u1",
      email: "a@example.com",
      full_name: "Aarav Mehta",
      base_currency: "INR",
      is_active: true,
      created_at: "2026-01-01",
    },
    loading: false,
    logout: vi.fn(),
  }),
}));

vi.mock("../api", () => ({
  api: {
    get: vi.fn().mockResolvedValue({
      period_month: "2026-12-01",
      generated_at: "2026-12-02T00:00:00Z",
      provider: "finpath-deterministic",
      data_sources: ["transactions", "budgets"],
      insights: [
        {
          key: "budget_alert",
          category: "budget",
          severity: "warning",
          title: "Dining near limit",
          message: "85% of monthly Dining budget used.",
          evidence: {},
        },
      ],
    }),
  },
}));

function renderShell(initialEntry = "/dashboard") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MotionConfig reducedMotion="user">
      <QueryClientProvider client={client}>
        <TooltipProvider>
          <MemoryRouter initialEntries={[initialEntry]}>
            <Routes>
              <Route element={<AppLayout />}>
                <Route path="/dashboard" element={<div>Overview View</div>} />
                <Route path="/transactions" element={<div>Transactions View</div>} />
                <Route path="/budgets" element={<div>Budgets View</div>} />
              </Route>
            </Routes>
          </MemoryRouter>
        </TooltipProvider>
      </QueryClientProvider>
    </MotionConfig>,
  );
}

afterEach(() => {
  cleanup();
  document.documentElement.classList.remove("dark");
  localStorage.clear();
});

describe("AppLayout prototype shell & Liquid Glass navigation", () => {
  it("renders the floating shell with desktop pill nav, tablet rail and mobile tab bar", () => {
    renderShell();

    const pillNav = screen.getByRole("navigation", { name: "Primary" });
    const overviewLink = within(pillNav).getByRole("link", { name: "Overview" });
    expect(overviewLink).toHaveAttribute("aria-current", "page");
    expect(within(pillNav).getByRole("link", { name: "Budgets" })).toBeInTheDocument();

    expect(screen.getByRole("navigation", { name: "Mobile navigation" })).toBeInTheDocument();
    expect(screen.getByRole("complementary", { name: "Tablet rail navigation" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Collapse sidebar" })).not.toBeInTheDocument();
  });

  it("toggles dark mode, updates the root class and persists the theme", () => {
    renderShell();

    const toggle = screen.getByRole("button", { name: "Switch to dark theme" });
    fireEvent.click(toggle);

    expect(document.documentElement).toHaveClass("dark");
    expect(localStorage.getItem("finpath.theme")).toBe("dark");
    expect(screen.getByRole("button", { name: "Switch to light theme" })).toBeInTheDocument();
  });

  it("opens Liquid Glass command palette via Ctrl+K and navigates on selection", async () => {
    renderShell();

    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const input = await screen.findByPlaceholderText("Jump to a module or action…");
    fireEvent.change(input, { target: { value: "Budgets" } });
    fireEvent.keyDown(input, { key: "Enter" });

    await waitFor(() => {
      expect(screen.getByText("Budgets View")).toBeInTheDocument();
    });
  });

  it("opens Liquid Glass notifications popover with real backend observations", async () => {
    renderShell();

    const bell = await screen.findByRole("button", { name: /Notifications \(1 observations\)/i });
    fireEvent.click(bell);

    expect(await screen.findByText("Dining near limit")).toBeInTheDocument();
    expect(screen.getByText("85% of monthly Dining budget used.")).toBeInTheDocument();
  });
});
