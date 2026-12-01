import { forwardRef, useId } from "react";

import { cn } from "../../lib/cn";

interface FormFieldProps {
  label: string;
  htmlFor?: string;
  hint?: string;
  error?: string;
  required?: boolean;
  className?: string;
  children: React.ReactNode;
}

/**
 * Consistent label / hint / error wrapper for form controls. The child receives
 * no injected props, so it works with native inputs and Radix primitives alike.
 */
export function FormField({
  label,
  htmlFor,
  hint,
  error,
  required,
  className,
  children,
}: FormFieldProps) {
  return (
    <div className={cn("ui-form-field", className)}>
      <label className="ui-form-label" htmlFor={htmlFor}>
        {label}
        {required && <span aria-hidden="true"> *</span>}
      </label>
      {children}
      {error ? (
        <p className="ui-form-error" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p className="ui-form-hint">{hint}</p>
      ) : null}
    </div>
  );
}

/** Convenience input that generates a stable id when one is not supplied. */
export const TextField = forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement> & {
    label: string;
    hint?: string;
    error?: string;
    /** Class applied to the field wrapper rather than the input. */
    fieldClassName?: string;
  }
>(function TextField(
  { label, hint, error, id, className, fieldClassName, required, ...props },
  ref,
) {
  const generated = useId();
  const fieldId = id ?? generated;
  return (
    <FormField
      label={label}
      htmlFor={fieldId}
      hint={hint}
      error={error}
      required={required}
      className={fieldClassName}
    >
      <input
        ref={ref}
        id={fieldId}
        className={cn("ui-input", className)}
        aria-invalid={Boolean(error)}
        required={required}
        {...props}
      />
    </FormField>
  );
});
