import { AlertTriangle, Inbox, RefreshCw } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";
import { Button } from "./button";
import { Skeleton } from "./feedback";

export function EmptyState({
  title,
  description,
  action,
  icon,
  className,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
  icon?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("ui-empty", className)}>
      <div className="ui-empty-icon" aria-hidden="true">
        {icon ?? <Inbox size={22} />}
      </div>
      <h3>{title}</h3>
      {description && <p>{description}</p>}
      {action}
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
  className,
}: {
  message: string;
  onRetry?: () => void;
  className?: string;
}) {
  return (
    <div className={cn("ui-error-state", className)} role="alert">
      <AlertTriangle size={20} aria-hidden="true" />
      <div>
        <strong>Something went wrong</strong>
        <p>{message}</p>
      </div>
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry}>
          <RefreshCw size={14} aria-hidden="true" />
          Retry
        </Button>
      )}
    </div>
  );
}

export function LoadingState({
  label = "Loading",
  rows = 4,
  className,
}: {
  label?: string;
  rows?: number;
  className?: string;
}) {
  return (
    <div className={cn("ui-loading", className)} aria-busy="true" aria-label={label}>
      <div className="ui-loading-header">
        <Skeleton className="ui-skeleton-title" />
        <Skeleton className="ui-skeleton-pill" />
      </div>
      <div className="ui-loading-grid">
        {Array.from({ length: rows }).map((_, index) => (
          <Skeleton key={index} className="ui-skeleton-card" />
        ))}
      </div>
      <span className="visually-hidden">{label}</span>
    </div>
  );
}

export function MetricSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="ui-metric-grid" aria-busy="true" aria-label="Loading metrics">
      {Array.from({ length: count }).map((_, index) => (
        <Skeleton key={index} className="ui-skeleton-metric" />
      ))}
    </div>
  );
}
