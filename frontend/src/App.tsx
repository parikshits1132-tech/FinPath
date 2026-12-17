import { Suspense, lazy } from "react";
import { Navigate, Outlet, Route, Routes } from "react-router-dom";

import AppLayout from "./app/layouts/AppLayout";
import { useAuth } from "./auth";

const AccountsPage = lazy(() => import("./pages/AccountsPage"));
const BudgetsPage = lazy(() => import("./pages/BudgetsPage"));
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const GoalsPage = lazy(() => import("./pages/GoalsPage"));
const ImportPage = lazy(() => import("./pages/ImportPage"));
const InsightsPage = lazy(() => import("./pages/InsightsPage"));
const InvestmentsPage = lazy(() => import("./pages/InvestmentsPage"));
const LoginPage = lazy(() => import("./pages/auth/LoginPage"));
const CreateAccountPage = lazy(() => import("./pages/auth/CreateAccountPage"));
const ResetPasswordPage = lazy(() => import("./pages/auth/ResetPasswordPage"));
const MarketOverviewPage = lazy(() => import("./pages/MarketOverviewPage"));
const NetWorthPage = lazy(() => import("./pages/NetWorthPage"));
const PortfolioPage = lazy(() => import("./pages/PortfolioPage"));
const ReportsPage = lazy(() => import("./pages/ReportsPage"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));
const TransactionsPage = lazy(() => import("./pages/TransactionsPage"));

function FullPageLoader() {
  return (
    <div className="centered" aria-busy="true" aria-label="Loading page">
      <div className="spinner" />
    </div>
  );
}

function RequireAuth() {
  const { user, loading } = useAuth();
  if (loading) return <FullPageLoader />;
  if (!user) return <Navigate to="/login" replace />;
  return <Outlet />;
}

export default function App() {
  return (
    <Suspense fallback={<FullPageLoader />}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/create-account" element={<CreateAccountPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route element={<RequireAuth />}>
          <Route element={<AppLayout />}>
            <Route index element={<DashboardPage />} />
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/accounts" element={<AccountsPage />} />
            <Route path="/transactions" element={<TransactionsPage />} />
            <Route path="/budgets" element={<BudgetsPage />} />
            <Route path="/investments" element={<InvestmentsPage />} />
            <Route path="/market" element={<MarketOverviewPage />} />
            <Route path="/portfolio" element={<PortfolioPage />} />
            <Route path="/net-worth" element={<NetWorthPage />} />
            <Route path="/goals" element={<GoalsPage />} />
            <Route path="/insights" element={<InsightsPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/imports" element={<ImportPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
