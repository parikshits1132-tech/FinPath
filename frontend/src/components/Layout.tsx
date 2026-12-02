import { NavLink, Outlet } from "react-router-dom";

import { useAuth } from "../auth";

type NavItem = { to: string; label: string; hint: string };

const sections: { title: string; links: NavItem[] }[] = [
  {
    title: "Overview",
    links: [
      { to: "/dashboard", label: "Dashboard", hint: "Your money at a glance" },
      { to: "/net-worth", label: "Net worth", hint: "Trend & composition" },
      { to: "/reports", label: "Reports", hint: "Cash flow & allocation" },
    ],
  },
  {
    title: "Plan & grow",
    links: [
      { to: "/goals", label: "Goals", hint: "Savings targets" },
      { to: "/insights", label: "Insights", hint: "What changed" },
      { to: "/budgets", label: "Budgets", hint: "Monthly limits" },
    ],
  },
  {
    title: "Money",
    links: [
      { to: "/accounts", label: "Accounts", hint: "Balances & cards" },
      { to: "/transactions", label: "Transactions", hint: "Categorise & review" },
      { to: "/portfolio", label: "Assets & liabilities", hint: "What you own & owe" },
    ],
  },
  {
    title: "Data",
    links: [
      { to: "/imports", label: "Import", hint: "CSV & Excel statements" },
    ],
  },
];

export default function Layout() {
  const { user, logout } = useAuth();

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">₹</span>
          <div>
            <strong>FinPath</strong>
            <small>Money, clearly</small>
          </div>
        </div>
        <nav className="nav" aria-label="Primary">
          {sections.map((section) => (
            <div className="nav-section" key={section.title}>
              <p className="nav-section-title">{section.title}</p>
              {section.links.map((link) => (
                <NavLink
                  key={link.to}
                  to={link.to}
                  className={({ isActive }) => `nav-link ${isActive ? "nav-link-active" : ""}`}
                >
                  <span>{link.label}</span>
                  <small>{link.hint}</small>
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-footer">
          <div className="avatar">{user?.full_name?.slice(0, 1).toUpperCase() ?? "?"}</div>
          <div className="sidebar-user">
            <strong>{user?.full_name}</strong>
            <small>{user?.email}</small>
          </div>
          <button type="button" className="button button-ghost" onClick={logout}>
            Sign out
          </button>
        </div>
      </aside>
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}
