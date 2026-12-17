import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CashFlowChart } from "../components/charts/cash-flow-chart";
import { DotMatrixProgress } from "../components/charts/dot-matrix-progress";
import { InsightComparison } from "../components/charts/insight-comparison";
import type { CashFlowPoint } from "../types";

const point: CashFlowPoint = {
  month: "2026-03-01",
  income: "43191.1600",
  expenses: "12000.0000",
  net: "31191.1600",
  savings_rate: 60.97,
  transfers_excluded: "0.0000",
  income_change_percent: 5.2,
  expenses_change_percent: null,
  savings_rate_change: null,
};

describe("shared chart system", () => {
  it("shows budget utilisation as the matching number of dots and warns above 80%", () => {
    const { container, rerender } = render(
      <DotMatrixProgress value={87} label="Overall budget utilisation" dots={100} />,
    );

    expect(screen.getByRole("progressbar", { name: "Overall budget utilisation" })).toHaveAttribute(
      "aria-valuenow",
      "87",
    );
    expect(container.querySelectorAll(".dot-matrix-dot-filled")).toHaveLength(87);
    expect(container.firstElementChild).toHaveClass("dot-matrix-progress-warning");

    rerender(<DotMatrixProgress value={107} label="Overall budget utilisation" dots={100} />);
    expect(container.querySelectorAll(".dot-matrix-dot-filled")).toHaveLength(100);
    expect(container.firstElementChild).toHaveClass("dot-matrix-progress-danger");
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuetext", "107% used; over budget");
  });

  it("keeps at least one cash-flow series visible while allowing the other series to toggle", () => {
    render(<CashFlowChart points={[point]} />);

    const income = screen.getByRole("button", { name: "Income" });
    const expenses = screen.getByRole("button", { name: "Expenses" });
    const net = screen.getByRole("button", { name: "Net" });

    fireEvent.click(income);
    fireEvent.click(expenses);
    expect(income).toHaveAttribute("aria-pressed", "false");
    expect(expenses).toHaveAttribute("aria-pressed", "false");
    expect(net).toHaveAttribute("aria-pressed", "true");

    fireEvent.click(net);
    expect(net).toHaveAttribute("aria-pressed", "true");
  });

  it("compares only paired numeric evidence and leaves single metrics uncharted", () => {
    const { container, rerender } = render(
      <InsightComparison
        evidence={{ income: "43191.1600", expenses: "12000.0000" }}
        formatValue={(_, value) => value}
      />,
    );

    expect(screen.getByRole("group", { name: "income: 43191.1600; expenses: 12000.0000" })).toBeInTheDocument();

    rerender(
      <InsightComparison
        evidence={{ savings_rate_percent: "60.97" }}
        formatValue={(_, value) => value}
      />,
    );
    expect(container.firstChild).toBeNull();
  });
});
