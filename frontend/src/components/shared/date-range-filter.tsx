import { CalendarDays } from "lucide-react";
import { useId } from "react";

import { cn } from "../../lib/cn";

export function DateRangeFilter({
  value,
  onChange,
  label = "Month",
  ariaLabel,
  id,
  className,
  hideLabel = false,
  min,
  max,
  required = false,
}: {
  value: string;
  onChange: (value: string) => void;
  label?: string;
  ariaLabel?: string;
  id?: string;
  className?: string;
  hideLabel?: boolean;
  min?: string;
  max?: string;
  required?: boolean;
}) {
  const generatedId = useId();
  const inputId = id ?? generatedId;

  return (
    <label
      htmlFor={inputId}
      className={cn(hideLabel ? "ui-date-filter ui-date-filter-compact" : "ui-form-field ui-date-filter", className)}
    >
      {!hideLabel && (
        <span className="ui-form-label ui-date-filter-label">
          <CalendarDays size={13} aria-hidden="true" />
          {label}
        </span>
      )}
      <span className="ui-date-filter-control">
        {hideLabel && <CalendarDays size={15} aria-hidden="true" className="ui-date-filter-icon" />}
        <input
          id={inputId}
          type="month"
          className="ui-input ui-month-input"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          aria-label={ariaLabel ?? label}
          min={min}
          max={max}
          required={required}
        />
      </span>
    </label>
  );
}
