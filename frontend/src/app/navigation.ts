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

export const ROUTE_TITLES: Record<string, string> = {
  "/dashboard": "Overview",
  "/transactions": "Transactions",
  "/accounts": "Accounts",
  "/budgets": "Budgets",
  "/investments": "Investments",
  "/portfolio": "Assets & liabilities",
  "/net-worth": "Net worth",
  "/goals": "Financial goals",
  "/insights": "AI insights",
  "/reports": "Reports",
  "/imports": "Import",
  "/settings": "Settings",
};

export function titleForPath(pathname: string): string {
  return ROUTE_TITLES[pathname] ?? "FinPath";
}
