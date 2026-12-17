import {
  ArrowLeftRight,
  ChartNoAxesCombined,
  FileBarChart,
  Landmark,
  LayoutDashboard,
  PiggyBank,
  Settings,
  Sparkles,
  Target,
  TrendingUp,
  UploadCloud,
  Wallet,
  Watch,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  to: string;
  label: string;
  hint: string;
  icon: LucideIcon;
}

export interface NavSection {
  title: string;
  items: NavItem[];
}

export const NAV_SECTIONS: NavSection[] = [
  {
    title: "Overview",
    items: [
      { to: "/dashboard", label: "Overview", hint: "Your money at a glance", icon: LayoutDashboard },
      { to: "/transactions", label: "Transactions", hint: "Search & categorise", icon: ArrowLeftRight },
      { to: "/accounts", label: "Accounts", hint: "Balances & cards", icon: Wallet },
      { to: "/budgets", label: "Budgets", hint: "Monthly limits", icon: PiggyBank },
    ],
  },
  {
    title: "Wealth",
    items: [
      { to: "/investments", label: "Investments", hint: "Portfolio & holdings", icon: TrendingUp },
      { to: "/market", label: "Market", hint: "Prices, indices & FX", icon: Watch },
      { to: "/portfolio", label: "Assets & liabilities", hint: "What you own & owe", icon: Landmark },
      { to: "/net-worth", label: "Net worth", hint: "Trend & composition", icon: ChartNoAxesCombined },
    ],
  },
  {
    title: "Plan",
    items: [
      { to: "/goals", label: "Financial goals", hint: "Savings targets", icon: Target },
      { to: "/insights", label: "AI insights", hint: "What changed", icon: Sparkles },
      { to: "/reports", label: "Reports", hint: "Cash flow & allocation", icon: FileBarChart },
    ],
  },
  {
    title: "Data",
    items: [
      { to: "/imports", label: "Import", hint: "CSV & Excel statements", icon: UploadCloud },
      { to: "/settings", label: "Settings", hint: "Profile & data", icon: Settings },
    ],
  },
];

export const ALL_NAV_ITEMS: NavItem[] = NAV_SECTIONS.flatMap((section) => section.items);

function navItem(to: string): NavItem {
  const found = ALL_NAV_ITEMS.find((item) => item.to === to);
  if (!found) throw new Error(`Unknown navigation destination: ${to}`);
  return found;
}

/** Desktop liquid-glass pill navigation (prototype: single horizontal pill bar). */
export const DESKTOP_PILLS: NavItem[] = [
  "/dashboard",
  "/transactions",
  "/accounts",
  "/budgets",
  "/investments",
  "/market",
  "/insights",
  "/reports",
].map(navItem);

/** Tablet slim icon rail (md..lg). */
export const TABLET_RAIL: NavItem[] = [
  "/dashboard",
  "/accounts",
  "/transactions",
  "/budgets",
  "/insights",
].map(navItem);

/** Mobile bottom liquid-glass tab bar (max 5 items, 44px targets). */
export const MOBILE_TABS: NavItem[] = [
  "/dashboard",
  "/transactions",
  "/accounts",
  "/budgets",
  "/insights",
].map(navItem);

/** Additional destinations surfaced in the profile menu. */
export const SECONDARY_NAV: NavItem[] = [
  "/net-worth",
  "/goals",
  "/portfolio",
  "/imports",
  "/settings",
].map(navItem);

export const ROUTE_TITLES: Record<string, string> = {
  "/dashboard": "Overview",
  "/transactions": "Transactions",
  "/accounts": "Accounts",
  "/budgets": "Budgets",
  "/investments": "Investments",
  "/market": "Market",
  "/portfolio": "Assets & liabilities",
  "/net-worth": "Net worth",
  "/goals": "Financial goals",
  "/insights": "AI insights",
  "/reports": "Reports",
  "/imports": "Import",
  "/settings": "Settings",
};

export function titleForPath(pathname: string): string {
  if (pathname === "/") return "Overview";
  return ROUTE_TITLES[pathname] ?? "FinPath";
}
