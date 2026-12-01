import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import {
  Bell,
  ChevronLeft,
  ChevronRight,
  LogOut,
  Menu,
  Search,
  Settings,
  SlidersHorizontal,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "../../auth";
import { cn } from "../../lib/cn";
import { NAV_SECTIONS, titleForPath } from "../navigation";
import { Button } from "../../components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogTitle,
} from "../../components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "../../components/ui/dropdown-menu";
import { Input } from "../../components/ui/input";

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

function NavList({ collapsed = false, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  return (
    <nav className="ui-nav" aria-label="Primary">
      {NAV_SECTIONS.map((section) => (
        <div className="ui-nav-section" key={section.title}>
          {!collapsed && <p className="ui-nav-section-title">{section.title}</p>}
          {section.items.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={onNavigate}
                title={collapsed ? item.label : undefined}
                className={({ isActive }) =>
                  cn("ui-nav-link", isActive && "ui-nav-link-active", collapsed && "ui-nav-link-collapsed")
                }
              >
                <Icon size={17} aria-hidden="true" />
                {!collapsed && (
                  <span className="ui-nav-text">
                    <span>{item.label}</span>
                    <small>{item.hint}</small>
                  </span>
                )}
              </NavLink>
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
        <small>Money, clearly</small>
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
  const [search, setSearch] = useState("");
  const title = titleForPath(location.pathname);
  const initials = useMemo(
    () => (user?.full_name ?? "U").slice(0, 1).toUpperCase(),
    [user?.full_name],
  );

  useEffect(() => setMobileOpen(false), [location.pathname]);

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
          <Button
            variant="ghost"
            size="icon"
            className="ui-collapse-btn"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            onClick={() => setCollapsed((value) => !value)}
          >
            {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
          </Button>
        </div>
        <NavList collapsed={collapsed} />
        <div className="ui-sidebar-footer">
          <Link to="/settings" className="ui-sidebar-user" title={collapsed ? user?.full_name : undefined}>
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

          <div className="ui-header-actions">
            <Button variant="ghost" size="icon" asChild aria-label="Open insights">
              <Link to="/insights">
                <Bell size={18} aria-hidden="true" />
              </Link>
            </Button>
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
              initial={reducedMotion ? false : { opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={reducedMotion ? undefined : { opacity: 0, y: -4 }}
              transition={{ duration: 0.18, ease: "easeOut" }}
            >
              <Outlet />
            </motion.div>
          </AnimatePresence>
        </main>
      </div>

      <Dialog open={mobileOpen} onOpenChange={setMobileOpen}>
        <DialogContent className="ui-sheet">
          <DialogTitle className="visually-hidden">Navigation</DialogTitle>
          <Brand />
          <NavList onNavigate={() => setMobileOpen(false)} />
        </DialogContent>
      </Dialog>
    </div>
  );
}
