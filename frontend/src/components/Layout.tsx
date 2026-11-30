import { NavLink, Outlet } from "react-router-dom";

import { useAuth } from "../auth";

const links = [
  { to: "/dashboard", label: "Dashboard", hint: "Your money at a glance" },
  { to: "/accounts", label: "Accounts", hint: "Balances & cards" },
  { to: "/transactions", label: "Transactions", hint: "Categorise & review" },
  { to: "/budgets", label: "Budgets", hint: "Monthly limits" },
  { to: "/portfolio", label: "Assets & liabilities", hint: "What you own & owe" },
  { to: "/net-worth", label: "Net worth", hint: "12-month trend" },
  { to: "/imports", label: "Import", hint: "CSV statements" },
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
        <nav className="nav">
          {links.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              className={({ isActive }) => `nav-link ${isActive ? "nav-link-active" : ""}`}
            >
              <span>{link.label}</span>
              <small>{link.hint}</small>
            </NavLink>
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
