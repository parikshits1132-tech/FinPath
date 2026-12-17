import { useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Bell, LogOut, Moon, Search, Sparkles, Sun } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";

import { api } from "../../api";
import { useAuth } from "../../auth";
import { FinpathLogo } from "../../components/brand/FinpathLogo";
import { GlassCommandPalette } from "../../components/glass/command-palette";
import {
  GlassPopover,
  GlassPopoverContent,
  GlassPopoverTrigger,
} from "../../components/glass/glass-surface";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "../../components/ui/dropdown-menu";
import { cn } from "../../lib/cn";
import { currentMonth } from "../../lib/format";
import { MOTION_TRANSITION, pageVariants } from "../../lib/motion";
import { useTheme } from "../../lib/theme";
import type { InsightsBundle } from "../../types";
import {
  DESKTOP_PILLS,
  MOBILE_TABS,
  SECONDARY_NAV,
  TABLET_RAIL,
  titleForPath,
} from "../navigation";

function isActivePath(pathname: string, to: string): boolean {
  return pathname === to || (to === "/dashboard" && pathname === "/");
}

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-blue focus-visible:ring-offset-2 focus-visible:ring-offset-light-surface dark:focus-visible:ring-offset-dark-surface";

const ICON_BUTTON =
  "inline-flex items-center justify-center w-target-min h-target-min rounded-full bg-light-surface-container-lowest dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface transition-colors duration-control-tap";

/* ── Desktop pill navigation ─────────────────────────────────────────── */
function DesktopPillNav() {
  const location = useLocation();
  const reducedMotion = useReducedMotion();

  return (
    <nav
      aria-label="Primary"
      className="hidden lg:flex items-center justify-self-center gap-0.5 liquid-glass p-1 rounded-full"
    >
      {DESKTOP_PILLS.map((item) => {
        const active = isActivePath(location.pathname, item.to);
        return (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === "/dashboard"}
            className={cn(
              "relative inline-flex items-center justify-center min-h-target-min px-gutter-lg py-gutter-sm rounded-full font-label text-label-md transition-colors duration-control-tap",
              FOCUS_RING,
              active
                ? "text-light-inverse-on-surface dark:text-dark-inverse-on-surface"
                : "text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface",
            )}
          >
            {active && (
              <motion.span
                layoutId="desktop-nav-active"
                className="absolute inset-0 rounded-full bg-light-inverse-surface dark:bg-dark-inverse-surface"
                transition={reducedMotion ? { duration: 0 } : MOTION_TRANSITION.standard}
                aria-hidden="true"
              />
            )}
            <span className="relative z-10">{item.label}</span>
          </NavLink>
        );
      })}
    </nav>
  );
}

/* ── Tablet slim icon rail (md..lg) ──────────────────────────────────── */
function TabletRail() {
  const location = useLocation();
  const { logout } = useAuth();

  return (
    <aside
      aria-label="Tablet rail navigation"
      className="hidden md:flex lg:hidden flex-col items-center justify-between py-gutter-sm px-gutter-xs rounded-xl liquid-glass shrink-0"
    >
      <div className="flex flex-col items-center gap-gutter-sm">
        <Link
          to="/dashboard"
          aria-label="Finpath home"
          className={cn(
            "inline-flex items-center justify-center w-target-min h-target-min rounded mb-gutter-sm",
            FOCUS_RING,
          )}
        >
          <FinpathLogo variant="symbol" size={28} />
        </Link>
        {TABLET_RAIL.map((item) => {
          const active = isActivePath(location.pathname, item.to);
          const Icon = item.icon;
          return (
            <Link
              key={item.to}
              to={item.to}
              aria-label={item.label}
              title={item.label}
              aria-current={active ? "page" : undefined}
              className={cn(
                "w-target-min h-target-min rounded-full inline-flex items-center justify-center transition-colors duration-control-tap",
                FOCUS_RING,
                active
                  ? "bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-on-surface"
                  : "text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface",
              )}
            >
              <Icon size={20} aria-hidden="true" />
            </Link>
          );
        })}
      </div>
      <button
        type="button"
        aria-label="Sign out"
        title="Sign out"
        onClick={logout}
        className={cn(
          "w-target-min h-target-min rounded-full inline-flex items-center justify-center text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface transition-colors duration-control-tap",
          FOCUS_RING,
        )}
      >
        <LogOut size={20} aria-hidden="true" />
      </button>
    </aside>
  );
}

/* ── Mobile bottom tab bar ───────────────────────────────────────────── */
function MobileTabBar() {
  const location = useLocation();
  return (
    <nav
      aria-label="Mobile navigation"
      className="md:hidden fixed bottom-3 inset-x-3 z-40 liquid-glass rounded-full px-gutter-sm py-gutter-xs flex items-center justify-around shadow-lg"
    >
      {MOBILE_TABS.map((item) => {
        const active = isActivePath(location.pathname, item.to);
        const Icon = item.icon;
        return (
          <Link
            key={item.to}
            to={item.to}
            aria-label={item.label}
            aria-current={active ? "page" : undefined}
            className={cn(
              "inline-flex flex-col items-center justify-center min-w-target-min min-h-target-min px-gutter-sm rounded-full transition-colors duration-control-tap",
              FOCUS_RING,
              active
                ? "bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-on-surface"
                : "text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface",
            )}
          >
            <Icon size={20} aria-hidden="true" />
          </Link>
        );
      })}
    </nav>
  );
}

export default function AppLayout() {
  const { user, logout } = useAuth();
  const { theme, setTheme } = useTheme();
  const location = useLocation();
  const reducedMotion = useReducedMotion();
  const [commandOpen, setCommandOpen] = useState(false);
  const month = currentMonth();
  const pageTitle = titleForPath(location.pathname);

  const insightsQuery = useQuery({
    queryKey: ["insights", month],
    queryFn: () => api.get<InsightsBundle>(`/insights?month=${month}-01`),
  });
  const insights = insightsQuery.data?.insights ?? [];
  const warningCount = insights.filter((item) => item.severity === "warning").length;

  const initials = useMemo(() => {
    const name = user?.full_name?.trim();
    if (!name) return "U";
    const parts = name.split(/\s+/);
    if (parts.length === 1) return parts[0].slice(0, 1).toUpperCase();
    return `${parts[0].slice(0, 1)}${parts[parts.length - 1].slice(0, 1)}`.toUpperCase();
  }, [user?.full_name]);

  useEffect(() => {
    document.title = `FinPath — ${pageTitle}`;
  }, [pageTitle]);

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCommandOpen((open) => !open);
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  return (
    <div className="min-h-screen bg-light-background dark:bg-dark-background text-light-on-background dark:text-dark-on-background font-body antialiased relative overflow-x-hidden transition-colors duration-control-tap">
      {/* Ambient Drifting Orbs Behind Liquid Glass */}
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 overflow-hidden">
        <div className="orb-a absolute -top-24 -left-16 w-[500px] h-[500px] rounded-full bg-accent-blue/15 blur-3xl" />
        <div className="orb-b absolute top-1/3 -right-24 w-[440px] h-[440px] rounded-full bg-accent-cyan/15 blur-3xl" />
        <div className="orb-a absolute -bottom-24 left-1/3 w-[400px] h-[400px] rounded-full bg-accent-orange/15 blur-3xl" />
      </div>

      {/* Outer Canvas Wrapper (extra bottom padding on mobile for bottom tab bar) */}
      <div className="relative z-10 min-h-screen w-full pb-24 md:pb-6">
        <div className="min-h-screen w-full bg-light-surface/90 dark:bg-dark-surface/90 backdrop-blur-xl px-4 py-4 sm:px-6 sm:py-6 lg:px-8 lg:py-8 2xl:px-12 flex gap-gutter-xl">
          <TabletRail />

          {/* Main Column */}
          <div className="flex-1 min-w-0 flex flex-col gap-gutter-xl">
            {/* Top Navigation Bar */}
            <header className="grid grid-cols-[auto_1fr_auto] items-center gap-gutter-lg">
              {/* Finpath Horizontal Lockup */}
              <Link
                to="/dashboard"
                aria-label="Finpath home"
                className={cn(
                  "inline-flex items-center min-h-target-min px-gutter-xs rounded",
                  FOCUS_RING,
                )}
              >
                <FinpathLogo variant="lockup" size={32} />
              </Link>

              <DesktopPillNav />

              {/* Right Utility Actions + Dark Mode Toggle */}
              <div className="flex items-center gap-gutter-sm">
                <button
                  type="button"
                  aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"}
                  title={theme === "light" ? "Switch to dark theme" : "Switch to light theme"}
                  onClick={() => setTheme(theme === "light" ? "dark" : "light")}
                  className={cn(ICON_BUTTON, FOCUS_RING)}
                >
                  {theme === "dark" ? (
                    <Sun size={19} aria-hidden="true" />
                  ) : (
                    <Moon size={19} aria-hidden="true" />
                  )}
                </button>

                <button
                  type="button"
                  aria-label="Search metrics and transactions"
                  title="Search (Ctrl+K)"
                  onClick={() => setCommandOpen(true)}
                  className={cn(ICON_BUTTON, FOCUS_RING)}
                >
                  <Search size={19} aria-hidden="true" />
                </button>

                <GlassPopover>
                  <GlassPopoverTrigger asChild>
                    <button
                      type="button"
                      aria-label={`Notifications (${insights.length} observations)`}
                      title="Notifications"
                      className={cn("relative", ICON_BUTTON, FOCUS_RING)}
                    >
                      <Bell size={19} aria-hidden="true" />
                      {warningCount > 0 && (
                        <span
                          className="absolute top-2.5 right-2.5 w-2 h-2 rounded-full bg-accent-orange ring-2 ring-light-surface-container-lowest dark:ring-dark-surface-container-low"
                          aria-hidden="true"
                        />
                      )}
                    </button>
                  </GlassPopoverTrigger>
                  <GlassPopoverContent
                    align="end"
                    className="!w-[min(360px,calc(100vw-24px))] !rounded-xl !border-light-outline-variant dark:!border-dark-outline-variant !bg-light-surface-container-lowest dark:!bg-dark-surface-container-low !p-gutter-md !shadow-[0_12px_40px_rgba(16,24,40,0.14)]"
                  >
                    <div className="flex items-center justify-between gap-gutter-sm pb-gutter-sm border-b border-light-outline-variant dark:border-dark-outline-variant">
                      <strong className="inline-flex items-center gap-gutter-xs font-label text-label-md text-light-on-surface dark:text-dark-on-surface">
                        <Sparkles size={15} aria-hidden="true" className="text-accent-blue" />
                        Latest observations
                      </strong>
                      <span
                        className={cn(
                          "inline-flex items-center px-gutter-sm py-gutter-xs rounded-full font-label text-label-sm tabular-nums",
                          warningCount > 0
                            ? "bg-light-warning-container dark:bg-dark-tertiary-container text-light-on-warning-container dark:text-dark-on-tertiary-container"
                            : "bg-light-secondary-container dark:bg-dark-secondary-container text-light-on-secondary-container dark:text-dark-on-secondary-container",
                        )}
                      >
                        {warningCount > 0
                          ? `${warningCount} alert${warningCount === 1 ? "" : "s"}`
                          : `${insights.length} note${insights.length === 1 ? "" : "s"}`}
                      </span>
                    </div>
                    {insights.length === 0 ? (
                      <p className="py-gutter-md font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
                        No observations yet for this month. Import statements or set budgets to
                        surface alerts.
                      </p>
                    ) : (
                      <div className="flex flex-col gap-gutter-sm py-gutter-sm max-h-[300px] overflow-y-auto">
                        {insights.slice(0, 4).map((item) => (
                          <Link
                            key={item.key}
                            to="/insights"
                            className="flex flex-col gap-0.5 px-gutter-md py-gutter-sm rounded bg-light-surface-container-low dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant hover:border-accent-blue transition-colors duration-control-tap"
                          >
                            <strong className="font-label text-label-md text-light-on-surface dark:text-dark-on-surface">
                              {item.title}
                            </strong>
                            <p className="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                              {item.message}
                            </p>
                          </Link>
                        ))}
                      </div>
                    )}
                    <Link
                      to="/insights"
                      className="inline-flex items-center justify-center min-h-target-min mt-gutter-xs w-full rounded-full bg-light-surface-container-low dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-md text-light-on-surface dark:text-dark-on-surface hover:border-accent-blue transition-colors duration-control-tap"
                    >
                      Open AI insights
                    </Link>
                  </GlassPopoverContent>
                </GlassPopover>

                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <button
                      type="button"
                      aria-label="Account & sign out"
                      title={user?.full_name ?? "Account"}
                      className={cn(
                        "inline-flex items-center justify-center w-target-min h-target-min rounded-full overflow-hidden border border-light-outline-variant dark:border-dark-outline-variant shadow-sm bg-light-primary dark:bg-dark-primary-container text-light-on-primary dark:text-dark-on-primary font-label text-label-md font-semibold",
                        FOCUS_RING,
                      )}
                    >
                      {initials}
                    </button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent
                    align="end"
                    className="!min-w-[230px] !rounded-xl !border-light-outline-variant dark:!border-dark-outline-variant !bg-light-surface-container-lowest dark:!bg-dark-surface-container-low !p-gutter-xs !shadow-[0_12px_40px_rgba(16,24,40,0.14)]"
                  >
                    <DropdownMenuLabel className="!px-gutter-sm !py-gutter-sm">
                      <span className="font-label text-label-md font-semibold text-light-on-surface dark:text-dark-on-surface">
                        {user?.full_name ?? "FinPath user"}
                      </span>
                      <span className="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                        {user?.email ?? ""}
                      </span>
                    </DropdownMenuLabel>
                    <DropdownMenuSeparator className="!bg-light-outline-variant dark:!bg-dark-outline-variant" />
                    {SECONDARY_NAV.map((item) => {
                      const Icon = item.icon;
                      return (
                        <DropdownMenuItem key={item.to} asChild>
                          <Link
                            to={item.to}
                            className="!flex !items-center !gap-gutter-sm !px-gutter-sm !py-gutter-sm !min-h-target-min !rounded !font-label !text-label-md !text-light-on-surface dark:!text-dark-on-surface"
                          >
                            <Icon size={16} aria-hidden="true" />
                            {item.label}
                          </Link>
                        </DropdownMenuItem>
                      );
                    })}
                    <DropdownMenuSeparator className="!bg-light-outline-variant dark:!bg-dark-outline-variant" />
                    <DropdownMenuItem
                      onSelect={logout}
                      className="!flex !items-center !gap-gutter-sm !px-gutter-sm !py-gutter-sm !min-h-target-min !rounded !font-label !text-label-md !text-light-error dark:!text-dark-error"
                    >
                      <LogOut size={16} aria-hidden="true" />
                      Sign out
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </div>
            </header>

            <main className="flex-1 min-w-0 flex flex-col">
              <AnimatePresence mode="wait" initial={false}>
                <motion.div
                  key={location.pathname}
                  variants={pageVariants}
                  initial={reducedMotion ? false : "initial"}
                  animate="animate"
                  exit={reducedMotion ? undefined : "exit"}
                  className="flex-1 min-w-0 flex flex-col gap-gutter-xl"
                >
                  <Outlet />
                </motion.div>
              </AnimatePresence>
            </main>
          </div>
        </div>
      </div>

      <MobileTabBar />
      <GlassCommandPalette open={commandOpen} onOpenChange={setCommandOpen} />
    </div>
  );
}
