import type { ReactNode } from "react";

import { cn } from "../../lib/cn";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../ui/card";

export function ChartCard({
  title,
  description,
  actions,
  children,
  footer,
  className,
  contentClassName,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  className?: string;
  contentClassName?: string;
}) {
  return (
    <Card className={cn("ui-chart-card", className)}>
      <CardHeader>
        <div>
          <CardTitle>{title}</CardTitle>
          {description && <CardDescription>{description}</CardDescription>}
        </div>
        {actions && <div className="ui-card-actions">{actions}</div>}
      </CardHeader>
      <CardContent className={cn("ui-chart-content", contentClassName)}>{children}</CardContent>
      {footer && <div className="ui-card-footer-content">{footer}</div>}
    </Card>
  );
}
