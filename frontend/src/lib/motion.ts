import type { Transition, Variants } from "framer-motion";

/** Centralized motion timing tokens (seconds). */
export const MOTION_DURATION = {
  fast: 0.14,
  standard: 0.22,
  panel: 0.28,
} as const;

export const MOTION_EASE = [0.22, 1, 0.36, 1] as const;

export const MOTION_TRANSITION: Record<"fast" | "standard" | "panel", Transition> = {
  fast: { duration: MOTION_DURATION.fast, ease: MOTION_EASE },
  standard: { duration: MOTION_DURATION.standard, ease: MOTION_EASE },
  panel: { duration: MOTION_DURATION.panel, ease: MOTION_EASE },
};

/** Subtle route entrance/exit variants (no dramatic zoom or blocking delay). */
export const pageVariants: Variants = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0, transition: MOTION_TRANSITION.standard },
  exit: { opacity: 0, y: -4, transition: MOTION_TRANSITION.fast },
};

/** Floating dropdown, popover, and glass menu transitions. */
export const popoverVariants: Variants = {
  initial: { opacity: 0, scale: 0.97, y: -4 },
  animate: { opacity: 1, scale: 1, y: 0, transition: MOTION_TRANSITION.fast },
  exit: { opacity: 0, scale: 0.97, y: -4, transition: MOTION_TRANSITION.fast },
};

/** Modal dialog / command palette transitions. */
export const modalVariants: Variants = {
  initial: { opacity: 0, scale: 0.97, y: 8 },
  animate: { opacity: 1, scale: 1, y: 0, transition: MOTION_TRANSITION.panel },
  exit: { opacity: 0, scale: 0.98, y: 4, transition: MOTION_TRANSITION.fast },
};

/** Restrained KPI & card grid stagger. */
export const staggerGridVariants: Variants = {
  initial: {},
  animate: {
    transition: {
      staggerChildren: 0.04,
    },
  },
};

export const staggerItemVariants: Variants = {
  initial: { opacity: 0, y: 6 },
  animate: { opacity: 1, y: 0, transition: MOTION_TRANSITION.standard },
};
