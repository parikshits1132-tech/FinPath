import { useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import {
  Bell,
  Command,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";

import { api } from "../../api";
import { useAuth } from "../../auth";
import { GlassCommandPalette } from "../../components/glass/command-palette";
import {
  GlassPopover,
  GlassPopoverContent,
  GlassPopoverTrigger,
} from "../../components/glass/glass-surface";
import { Badge } from "../../components/ui/badge";
import { Button } from "../../components/ui/button";
import { Dialog, DialogContent, DialogTitle } from "../../components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "../../components/ui/dropdown-menu";
import { Input } from "../../components/ui/input";
import { Tooltip, TooltipContent, TooltipTrigger } from "../../components/ui/tooltip";
import { cn } from "../../lib/cn";
import { currentMonth } from "../../lib/format";
import { MOTION_TRANSITION, pageVariants } from "../../lib/motion";
import type { InsightsBundle } from "../../types";
import { NAV_SECTIONS, titleForPath } from "../navigation";

const COLLAPSE_KEY = "finpath.sidebar.collapsed";

function usePersistentCollapse() {
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem(COLLAPSE_KEY) === "true";
    } catch {
      return false;
    }
  });
  useEffect(() => {
    try {
      localStorage.setItem(COLLAPSE_KEY, String(collapsed));
    } catch {
      // Storage can be unavailable in private mode; collapsing still works.
    }
  }, [collapsed]);
  return [collapsed, setCollapsed] as const;
}

function NavList({
  collapsed = false,
  onNavigate,
  layoutIdPrefix = "sidebar",
}: {
  collapsed?: boolean;
  onNavigate?: () => void;
  layoutIdPrefix?: string;
}) {
  const location = useLocation();
  const reducedMotion = useReducedMotion();

  return (
    <nav className="ui-nav" aria-label="Primary">
      {NAV_SECTIONS.map((section) => (
        <div className="ui-nav-section" key={section.title}>
          {!collapsed && <p className="ui-nav-section-title">{section.title}</p>}
          {section.items.map((item) => {
            const Icon = item.icon;
            const active =
              location.pathname === item.to ||
              (item.to === "/dashboard" && location.pathname === "/");
            const link = (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={onNavigate}
                className={cn(
                  "ui-nav-link",
                  active && "ui-nav-link-active",
                  collapsed && "ui-nav-link-collapsed",
                )}
              >
                {active && (
                  <motion.span
                    layoutId={`${layoutIdPrefix}-active-pill`}
                    className="ui-nav-pill"
                    transition={reducedMotion ? { duration: 0 } : MOTION_TRANSITION.standard}
                    aria-hidden="true"
                  />
                )}
                <Icon size={17} aria-hidden="true" />
                {!collapsed && (
                  <span className="ui-nav-text">
                    <span>{item.label}</span>
                    <small>{item.hint}</small>
                  </span>
                )}
              </NavLink>
            );

            if (!collapsed) return link;
            return (
              <Tooltip key={item.to}>
                <TooltipTrigger asChild>{link}</TooltipTrigger>
                <TooltipContent side="right">
                  <strong>{item.label}</strong> · {item.hint}
                </TooltipContent>
              </Tooltip>
            );
          })}
        </div>
      ))}
    </nav>
  );
}

function Brand() {
  return (
    <Link to="/dashboard" className="ui-brand" aria-label="FinPath home">
      <span className="ui-brand-mark">₹</span>
      <span className="ui-brand-text">
        <strong>FinPath</strong>
        <small>Financial intelligence</small>
      </span>
    </Link>
  );
}

export default function AppLayout() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const reducedMotion = useReducedMotion();
  const [collapsed, setCollapsed] = usePersistentCollapse();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const [search, setSearch] = useState("");
  const month = currentMonth();
  const title = titleForPath(location.pathname);

  const insightsQuery = useQuery({
    queryKey: ["insights", month],
    queryFn: () => api.get<InsightsBundle>(`/insights?month=${month}-01`),
  });
  const insights = insightsQuery.data?.insights ?? [];
  const warningCount = insights.filter((item) => item.severity === "warning").length;

  const initials = useMemo(
    () => (user?.full_name ?? "U").slice(0, 1).toUpperCase(),
    [user?.full_name],
  );

  useEffect(() => setMobileOpen(false), [location.pathname]);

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

  function submitSearch(event: FormEvent) {
    event.preventDefault();
    const query = search.trim();
    if (!query) return;
    navigate(`/transactions?search=${encodeURIComponent(query)}`);
    setSearch("");
  }

  return (
    <div className={cn("ui-shell", collapsed && "ui-shell-collapsed")}>
      <aside className="ui-sidebar">
        <div className="ui-sidebar-top">
          <Brand />
        </div>
        <NavList collapsed={collapsed} layoutIdPrefix="desktop-nav" />
        <div className="ui-sidebar-footer">
          <Link
            to="/settings"
            className="ui-sidebar-user"
            title={collapsed ? user?.full_name : undefined}
          >
            <span className="ui-avatar">{initials}</span>
            {!collapsed && (
              <span className="ui-sidebar-user-text">
                <strong>{user?.full_name}</strong>
                <small>{user?.email}</small>
              </span>
            )}
          </Link>
          <Button
            variant="ghost"
            size={collapsed ? "icon" : "sm"}
            className="ui-signout"
            aria-label="Sign out"
            onClick={logout}
          >
            <LogOut size={15} aria-hidden="true" />
            {!collapsed && <span>Sign out</span>}
          </Button>
        </div>
      </aside>

      <div className="ui-main">
        <header className="ui-header">
          <div className="ui-header-left">
            <Button
              variant="ghost"
              size="icon"
              className="ui-mobile-menu"
              aria-label="Open navigation"
              onClick={() => setMobileOpen(true)}
            >
              <Menu size={19} />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="ui-desktop-sidebar-toggle"
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              onClick={() => setCollapsed((value) => !value)}
            >
              {collapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
            </Button>
            <div className="ui-breadcrumb">
              <span>FinPath</span>
              <span aria-hidden="true">/</span>
              <strong>{title}</strong>
            </div>
          </div>

          <form className="ui-global-search" onSubmit={submitSearch} role="search">
            <Search size={15} aria-hidden="true" />
            <Input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search transactions…"
              aria-label="Search transactions"
            />
          </form>

          <button
            type="button"
            className="ui-command-trigger"
            onClick={() => setCommandOpen(true)}
            aria-label="Open quick navigation palette"
          >
            <Command size={13} aria-hidden="true" />
            <span>Jump</span>
            <kbd className="ui-kbd">Ctrl K</kbd>
          </button>

          <div className="ui-header-actions">
            <GlassPopover>
              <GlassPopoverTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="ui-bell-btn"
                  aria-label={`Notifications (${insights.length} observations)`}
                >
                  <Bell size={18} aria-hidden="true" />
                  {warningCount > 0 && <span className="ui-notification-dot" aria-hidden="true" />}
                </Button>
              </GlassPopoverTrigger>
              <GlassPopoverContent align="end">
                <div className="ui-popover-header">
                  <strong className="ui-inline-icon">
                    <Sparkles size={14} aria-hidden="true" />
                    Latest observations
                  </strong>
                  <Badge variant={warningCount > 0 ? "warning" : "ai"}>
                    {warningCount > 0 ? `${warningCount} alerts` : `${insights.length} notes`}
                  </Badge>
                </div>
                {insights.length === 0 ? (
                  <p className="ui-muted">
                    No observations yet for this month. Import statements or set budgets to surface
                    alerts.
                  </p>
                ) : (
                  <div className="ui-popover-list">
                    {insights.slice(0, 4).map((item) => (
                      <Link key={item.key} to="/insights" className="ui-popover-item">
                        <strong>{item.title}</strong>
                        <p>{item.message}</p>
                      </Link>
                    ))}
                  </div>
                )}
                <Button asChild variant="link" size="sm" className="ui-full-button">
                  <Link to="/insights">Open AI insights</Link>
                </Button>
              </GlassPopoverContent>
            </GlassPopover>

            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <button type="button" className="ui-profile-trigger" aria-label="Open profile menu">
                  <span className="ui-avatar ui-avatar-sm">{initials}</span>
                </button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="ui-profile-menu">
                <DropdownMenuLabel>
                  <span className="ui-profile-name">{user?.full_name}</span>
                  <span className="ui-profile-email">{user?.email}</span>
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem asChild>
                  <Link to="/settings">
                    <Settings size={15} aria-hidden="true" /> Settings
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <Link to="/imports">
                    <SlidersHorizontal size={15} aria-hidden="true" /> Import data
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem onSelect={logout}>
                  <LogOut size={15} aria-hidden="true" /> Sign out
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </header>

        <main className="ui-content">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div
              key={location.pathname}
              variants={pageVariants}
              initial={reducedMotion ? false : "initial"}
              animate="animate"
              exit={reducedMotion ? undefined : "exit"}
            >
              <Outlet />
            </motion.div>
          </AnimatePresence>
        </main>
      </div>

      <GlassCommandPalette open={commandOpen} onOpenChange={setCommandOpen} />

      <Dialog open={mobileOpen} onOpenChange={setMobileOpen}>
        <DialogContent className="ui-sheet">
          <DialogTitle className="visually-hidden">Navigation</DialogTitle>
          <Brand />
          <NavList onNavigate={() => setMobileOpen(false)} layoutIdPrefix="mobile-nav" />
        </DialogContent>
      </Dialog>
    </div>
  );
}
