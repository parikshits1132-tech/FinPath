import { useEffect, useState } from "react";

const THEME_KEY = "finpath.theme";

export type Theme = "light" | "dark";

function readInitialTheme(): Theme {
  try {
    const stored = localStorage.getItem(THEME_KEY);
    if (stored === "light" || stored === "dark") return stored;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  } catch {
    return "light";
  }
}

/**
 * Shared light/dark theme state. Applies the `dark` class to <html> and
 * persists the choice so auth screens and the app shell stay in sync.
 */
export function useTheme() {
  const [theme, setTheme] = useState<Theme>(readInitialTheme);

  useEffect(() => {
    const html = document.documentElement;
    if (theme === "dark") html.classList.add("dark");
    else html.classList.remove("dark");
    try {
      localStorage.setItem(THEME_KEY, theme);
    } catch {
      // Storage unavailable in private mode; theme still applies this session.
    }
  }, [theme]);

  return { theme, setTheme };
}
