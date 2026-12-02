import { ArrowRight, ShieldCheck, Sparkles, TrendingUp } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";

import { useAuth } from "../auth";
import { Button } from "../components/ui/button";
import { FormField } from "../components/ui/form-field";
import { Input } from "../components/ui/input";
import { Tabs, TabsList, TabsTrigger } from "../components/ui/tabs";

export default function LoginPage() {
  const { user, login, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/dashboard" replace />;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "login") {
        await login(email.trim(), password);
      } else {
        await register(email.trim(), password, fullName.trim());
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-page">
      <section className="auth-hero">
        <div className="ui-brand auth-brand">
          <span className="ui-brand-mark">₹</span>
          <span className="ui-brand-text">
            <strong>FinPath</strong>
            <small>Money, clearly</small>
          </span>
        </div>
        <div>
          <p className="ui-eyebrow auth-eyebrow">Private financial workspace</p>
          <h1>Know where every rupee goes.</h1>
          <p>
            Import bank statements, categorise transactions, and watch your cash flow and net worth
            take shape — grounded in your own records.
          </p>
        </div>
        <ul className="auth-points">
          <li>
            <TrendingUp size={16} aria-hidden="true" />
            Statement imports with duplicate protection and Excel support
          </li>
          <li>
            <ShieldCheck size={16} aria-hidden="true" />
            Row-level security, derived balances, and transfer-aware totals
          </li>
          <li>
            <Sparkles size={16} aria-hidden="true" />
            Evidence-backed insights that never fabricate a number
          </li>
        </ul>
        <p className="auth-footnote">
          FinPath does not provide investment advice. Deterministic calculations are the source of
          truth.
        </p>
      </section>

      <section className="auth-card">
        <div>
          <h2>Welcome {mode === "login" ? "back" : "to FinPath"}</h2>
          <p className="ui-muted">
            {mode === "login"
              ? "Sign in to continue to your dashboard."
              : "Create a private workspace for your financial picture."}
          </p>
        </div>

        <Tabs
          value={mode}
          onValueChange={(value) => {
            setMode(value as "login" | "register");
            setError(null);
          }}
        >
          <TabsList aria-label="Authentication mode">
            <TabsTrigger value="login">Sign in</TabsTrigger>
            <TabsTrigger value="register">Create account</TabsTrigger>
          </TabsList>
        </Tabs>

        <form onSubmit={handleSubmit} className="ui-stack" noValidate>
          {mode === "register" && (
            <FormField label="Full name" htmlFor="auth-name" required>
              <Input
                id="auth-name"
                value={fullName}
                onChange={(event) => setFullName(event.target.value)}
                required
                minLength={1}
                maxLength={120}
                autoComplete="name"
              />
            </FormField>
          )}
          <FormField label="Email" htmlFor="auth-email" required>
            <Input
              id="auth-email"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              required
              autoComplete="email"
            />
          </FormField>
          <FormField
            label="Password"
            htmlFor="auth-password"
            hint={mode === "register" ? "At least 8 characters." : undefined}
            required
          >
            <Input
              id="auth-password"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
              minLength={8}
              maxLength={128}
              autoComplete={mode === "login" ? "current-password" : "new-password"}
            />
          </FormField>

          {error && (
            <p className="ui-form-error" role="alert">
              {error}
            </p>
          )}

          <Button type="submit" size="lg" className="ui-full-button" disabled={busy}>
            {busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}
            {!busy && <ArrowRight size={15} aria-hidden="true" />}
          </Button>
        </form>
      </section>
    </div>
  );
}
