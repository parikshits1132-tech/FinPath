import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { api } from "../api";
import InsightsPage from "../pages/InsightsPage";

vi.mock("../api", () => ({
  api: {
    get: vi.fn(),
  },
}));

const month = new Date().toISOString().slice(0, 7);

function renderInsights() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <InsightsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Insights page presentation", () => {
  it("formats financial evidence and sentence values and capitalizes category names", async () => {
    vi.mocked(api.get).mockResolvedValue({
      period_month: `${month}-01`,
      generated_at: `${month}-01T00:00:00Z`,
      provider: "finpath-deterministic",
      data_sources: ["transactions"],
      insights: [
        {
          key: "net-worth-change",
          category: "net_worth",
          severity: "warning",
          title: "Net worth moved",
          message: "Net worth changed by 60.97 after 43191.1600 was recorded.",
          evidence: {
            current_net_worth: "43191.1600",
            change_percent: "60.97",
          },
        },
        {
          key: "savings-progress",
          category: "savings",
          severity: "positive",
          title: "Savings improved",
          message: "Your savings rate is 12.50%.",
          evidence: { savings_rate_percent: "12.50" },
        },
      ],
    });

    renderInsights();

    expect(await screen.findByText("₹43,191.16")).toBeInTheDocument();
    expect(screen.getByText("60.97%")).toBeInTheDocument();
    expect(
      screen.getByText("Net worth changed by 60.97% after ₹43,191.16 was recorded."),
    ).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Net worth" })).toBeInTheDocument();
  });

  it("filters observations by severity and category and shows a useful empty state", async () => {
    vi.mocked(api.get).mockResolvedValue({
      period_month: `${month}-01`,
      generated_at: `${month}-01T00:00:00Z`,
      provider: "finpath-deterministic",
      data_sources: ["transactions"],
      insights: [
        {
          key: "spending-warning",
          category: "spending",
          severity: "warning",
          title: "Spending alert",
          message: "Spending needs attention.",
          evidence: {},
        },
        {
          key: "savings-positive",
          category: "savings",
          severity: "positive",
          title: "Savings progress",
          message: "Savings improved.",
          evidence: {},
        },
      ],
    });

    renderInsights();

    fireEvent.mouseDown(await screen.findByRole("tab", { name: "Warnings" }), { button: 0 });
    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "Warnings" })).toHaveAttribute(
        "data-state",
        "active",
      );
    });
    await waitFor(() => {
      expect(screen.getByText("Spending alert")).toBeInTheDocument();
      expect(screen.queryByText("Savings progress")).not.toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Filter insight category"), {
      target: { value: "savings" },
    });
    expect(await screen.findByText("Nothing in this filter")).toBeInTheDocument();
  });
});
