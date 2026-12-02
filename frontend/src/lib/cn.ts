import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/**
 * Merge conditional class names while resolving conflicting utilities.
 * Even though FinPath uses hand-written CSS tokens rather than Tailwind
 * utilities, `twMerge` keeps conditional class composition predictable.
 */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
