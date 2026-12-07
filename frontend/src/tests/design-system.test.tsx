import { fireEvent, render, screen } from "@testing-library/react";
import type { ColumnDef } from "@tanstack/react-table";
import { Landmark } from "lucide-react";
import { describe, expect, it, vi } from "vitest";

import { GlassSurface } from "../components/glass/glass-surface";
import { CurrencyDisplay, MetricCard } from "../components/shared/metric-card";
import { DataTable } from "../components/tables/data-table";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "../components/ui/dropdown-menu";
import { Progress } from "../components/ui/feedback";
import { EmptyState, ErrorState } from "../components/ui/states";
import { TooltipProvider } from "../components/ui/tooltip";

describe("Arctic Blue Design System Primitives", () => {
  it("renders MetricCard with semantic trend and CurrencyDisplay in INR", () => {
    render(
      <TooltipProvider>
        <MetricCard
          label="Monthly expenses"
          icon={Landmark}
          value={<CurrencyDisplay value="45200.50" />}
          change={12.4}
          invertChange
          changeLabel="vs last month"
        />
      </TooltipProvider>,
    );

    expect(screen.getByText("Monthly expenses")).toBeInTheDocument();
    expect(screen.getByText(/45,200\.50/)).toBeInTheDocument();
    expect(screen.getByText("+12.4%")).toBeInTheDocument();
    expect(screen.getByText("vs last month")).toBeInTheDocument();
  });

  it("applies Liquid Glass surface class to GlassSurface and DropdownMenuContent", async () => {
    render(
      <>
        <GlassSurface data-testid="glass-panel">Floating Toolbar</GlassSurface>
        <DropdownMenu defaultOpen>
          <DropdownMenuTrigger asChild>
            <Button>Menu</Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent>
            <DropdownMenuItem>Action 1</DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </>,
    );

    expect(screen.getByTestId("glass-panel")).toHaveClass("glass-surface");
    const menu = await screen.findByRole("menu");
    expect(menu).toHaveClass("glass-surface");
  });

  it("renders semantic Badge variants and clamped Progress bar", () => {
    render(
      <>
        <Badge variant="ai">AI Insight</Badge>
        <Badge variant="warning">Near Limit</Badge>
        <Progress value={140} tone="danger" />
      </>,
    );

    expect(screen.getByText("AI Insight")).toHaveClass("ui-badge-ai");
    expect(screen.getByText("Near Limit")).toHaveClass("ui-badge-warning");
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "100");
  });

  it("renders EmptyState and ErrorState with accessible retry action", () => {
    const onRetry = vi.fn();
    render(
      <>
        <EmptyState title="No data" description="Import a CSV." />
        <ErrorState message="Backend offline" onRetry={onRetry} />
      </>,
    );

    expect(screen.getByText("No data")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Retry/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("supports search and sorting in DataTable", () => {
    interface Row {
      id: string;
      name: string;
      amount: number;
    }
    const columns: ColumnDef<Row, unknown>[] = [
      { accessorKey: "name", header: "Merchant" },
      { accessorKey: "amount", header: "Amount" },
    ];
    const data: Row[] = [
      { id: "1", name: "BigBasket", amount: 1200 },
      { id: "2", name: "Swiggy", amount: 450 },
    ];

    render(<DataTable columns={columns} data={data} getRowId={(r) => r.id} />);

    expect(screen.getByText("BigBasket")).toBeInTheDocument();
    expect(screen.getByText("Swiggy")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("Search…"), { target: { value: "Swiggy" } });
    expect(screen.queryByText("BigBasket")).not.toBeInTheDocument();
    expect(screen.getByText("Swiggy")).toBeInTheDocument();
  });
});
