import { Download, LogOut, ShieldCheck, UserRound } from "lucide-react";
import { toast } from "sonner";

import { api } from "../api";
import { useAuth } from "../auth";
import { PageHeader } from "../components/shared/page-header";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { formatDate } from "../lib/format";

const EXPORTS = [
  { label: "Transactions", path: "/exports/transactions.csv", filename: "finpath-transactions.csv" },
  { label: "Accounts", path: "/exports/accounts.csv", filename: "finpath-accounts.csv" },
  { label: "Budgets (this month)", path: "/exports/budgets.csv", filename: "finpath-budgets.csv" },
  { label: "Net worth (12m)", path: "/exports/net-worth.csv?months=12", filename: "finpath-net-worth.csv" },
];

export default function SettingsPage() {
  const { user, logout } = useAuth();

  async function download(path: string, filename: string) {
    try {
      await api.download(path, filename);
      toast.success("Export ready", { description: filename });
    } catch (caught) {
      toast.error("Export failed", {
        description: caught instanceof Error ? caught.message : "Could not download the export",
      });
    }
  }

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Settings"
        title="Profile & data"
        description="Review your account, export your data, and manage your session."
      />

      <div className="ui-module-grid">
        <Card>
          <CardHeader>
            <CardTitle>Profile</CardTitle>
            <UserRound size={18} aria-hidden="true" className="ui-muted-icon" />
          </CardHeader>
          <CardContent>
            <dl className="ui-detail-list">
              <div>
                <dt>Name</dt>
                <dd>{user?.full_name ?? "—"}</dd>
              </div>
              <div>
                <dt>Email</dt>
                <dd>{user?.email ?? "—"}</dd>
              </div>
              <div>
                <dt>Base currency</dt>
                <dd>
                  <Badge variant="neutral">{user?.base_currency ?? "INR"}</Badge>
                </dd>
              </div>
              <div>
                <dt>Member since</dt>
                <dd>{user ? formatDate(user.created_at) : "—"}</dd>
              </div>
            </dl>
            <p className="ui-muted">
              FinPath currently supports INR only. Multi-currency reporting will require an approved
              FX source and timestamped conversion policy.
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Export your data</CardTitle>
            <Download size={18} aria-hidden="true" className="ui-muted-icon" />
          </CardHeader>
          <CardContent>
            <p className="ui-muted">
              Download CSV snapshots computed from your own ledger. No data leaves your account.
            </p>
            <div className="ui-export-grid">
              {EXPORTS.map((item) => (
                <Button
                  key={item.filename}
                  variant="outline"
                  onClick={() => void download(item.path, item.filename)}
                >
                  {item.label}
                </Button>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Security & session</CardTitle>
            <ShieldCheck size={18} aria-hidden="true" className="ui-muted-icon" />
          </CardHeader>
          <CardContent>
            <p className="ui-muted">
              Your data is isolated with PostgreSQL row-level security. Signing out clears the
              access and refresh tokens from this browser.
            </p>
            <Button variant="danger" onClick={logout}>
              <LogOut size={15} aria-hidden="true" />
              Sign out
            </Button>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
