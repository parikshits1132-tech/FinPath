import { clsx, type ClassValue } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

/**
 * `tailwind-merge` v3 classifies unknown `text-*` utilities as colors, so
 * custom font sizes such as `text-label-sm` or `text-body-md` would collide
 * with semantic color classes (`text-primary`, `text-light-on-primary`).
 * Registering FinPath's `theme.fontSize` scale keeps both utilities intact.
 */
const twMerge = extendTailwindMerge({
  extend: {
    theme: {
      text: [
        "display-xl",
        "display-xl-mobile",
        "display-lg",
        "display-lg-mobile",
        "display-md",
        "display-md-mobile",
        "headline-md",
        "title-md",
        "body-md",
        "label-md",
        "label-sm",
        "caption-xs",
        "mono-sm",
      ],
    },
  },
});

/**
 * Merge conditional class names while resolving conflicting utilities.
 * Even though FinPath uses hand-written CSS tokens rather than Tailwind
 * utilities, `twMerge` keeps conditional class composition predictable.
 */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
