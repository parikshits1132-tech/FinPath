import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { forwardRef } from "react";

import { cn } from "../../lib/cn";

const buttonVariants = cva("ui-btn", {
  variants: {
    variant: {
      primary: "ui-btn-primary",
      secondary: "ui-btn-secondary",
      outline: "ui-btn-outline",
      ghost: "ui-btn-ghost",
      danger: "ui-btn-danger",
      link: "ui-btn-link",
    },
    size: {
      sm: "ui-btn-sm",
      md: "ui-btn-md",
      lg: "ui-btn-lg",
      icon: "ui-btn-icon",
    },
  },
  defaultVariants: { variant: "primary", size: "md" },
});

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { className, variant, size, asChild = false, type, ...props },
  ref,
) {
  const Component = asChild ? Slot : "button";
  return (
    <Component
      ref={ref}
      type={asChild ? undefined : (type ?? "button")}
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    />
  );
});

export { buttonVariants };
