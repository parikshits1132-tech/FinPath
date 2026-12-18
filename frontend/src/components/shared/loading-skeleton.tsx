import { LoadingState, MetricSkeleton } from "../ui/states";

export function LoadingSkeleton({
  label = "Loading",
  rows = 3,
  variant = "page",
}: {
  label?: string;
  rows?: number;
  variant?: "page" | "metrics";
}) {
  if (variant === "metrics") {
    return <MetricSkeleton count={rows} />;
  }
  return <LoadingState label={label} rows={rows} />;
}
