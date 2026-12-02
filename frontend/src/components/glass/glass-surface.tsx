import * as PopoverPrimitive from "@radix-ui/react-popover";
import { forwardRef } from "react";

import { cn } from "../../lib/cn";

/**
 * Subtle Apple-inspired Liquid Glass container reserved exclusively for floating
 * menus, popovers, command palettes, notification panels, and floating toolbars.
 */
export const GlassSurface = forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(
  function GlassSurface({ className, ...props }, ref) {
    return <div ref={ref} className={cn("glass-surface", className)} {...props} />;
  },
);

export const GlassPopover = PopoverPrimitive.Root;
export const GlassPopoverTrigger = PopoverPrimitive.Trigger;
export const GlassPopoverAnchor = PopoverPrimitive.Anchor;

export const GlassPopoverContent = forwardRef<
  React.ElementRef<typeof PopoverPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof PopoverPrimitive.Content>
>(function GlassPopoverContent(
  { className, align = "end", sideOffset = 8, children, ...props },
  ref,
) {
  return (
    <PopoverPrimitive.Portal>
      <PopoverPrimitive.Content
        ref={ref}
        align={align}
        sideOffset={sideOffset}
        className={cn("glass-surface ui-glass-popover", className)}
        {...props}
      >
        {children}
      </PopoverPrimitive.Content>
    </PopoverPrimitive.Portal>
  );
});
