import type { InputHTMLAttributes, ReactNode } from "react";
import { Link } from "react-router-dom";
import { LoaderCircle, Moon, Sun } from "lucide-react";
import { toast } from "sonner";

import { FinpathLogo } from "../brand/FinpathLogo";
import { Button } from "../ui/button";
import { useTheme } from "../../lib/theme";

interface AuthLayoutProps {
  children: ReactNode;
}

export function AuthLayout({ children }: AuthLayoutProps) {
  const { theme, setTheme } = useTheme();
  const isDark = theme === "dark";

  return (
    <main className="auth-layout">
      <button
        type="button"
        onClick={() => setTheme(isDark ? "light" : "dark")}
        aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
        className="auth-theme-toggle"
      >
        {isDark ? <Sun size={19} aria-hidden="true" /> : <Moon size={19} aria-hidden="true" />}
      </button>

      <section className="auth-form-panel">
        <div className="auth-form-content">
          <Link to="/" className="auth-logo" aria-label="Finpath home">
            <FinpathLogo variant="lockup" size={32} />
          </Link>
          {children}
        </div>
      </section>

      <aside className="auth-brand-panel" aria-label="About Finpath">
        <div aria-hidden="true" className="auth-visual-backdrop auth-brand-backdrop" />
        <div aria-hidden="true" className="auth-brand-tint" />
        <div className="auth-brand-content">
          <span className="auth-brand-badge">
            <span className="auth-brand-indicator" />
            Calm, clear financial visibility
          </span>

          <div className="auth-brand-glass">
            <div className="auth-brand-metric-row">
              <div>
                <span className="auth-brand-caption">Settled liquidity</span>
                <strong className="auth-brand-metric">₹18,42,650</strong>
              </div>
              <span className="auth-brand-change">+14.2%</span>
            </div>
            <svg
              viewBox="0 0 360 92"
              className="auth-brand-chart"
              role="img"
              aria-label="Illustrative liquidity growth"
            >
              <defs>
                <linearGradient id="authChartLine" x1="0" y1="0" x2="1" y2="0">
                  <stop offset="0%" stopColor="#2F6BFF" />
                  <stop offset="55%" stopColor="#27D3E6" />
                  <stop offset="100%" stopColor="#7BE35A" />
                </linearGradient>
              </defs>
              <path
                d="M4 74 C48 70 72 56 114 58 S184 36 226 38 S304 16 354 12"
                fill="none"
                stroke="url(#authChartLine)"
                strokeWidth="3"
                strokeLinecap="round"
              />
            </svg>
            <div className="auth-brand-card-footer">
              <span>One calm workspace</span>
              <span>Built for clarity</span>
            </div>
          </div>

          <div className="auth-brand-copy">
            <h2>Every rupee has a path.</h2>
            <p>
              Real-time financial visibility, thoughtful insights, and a clearer view of what comes
              next.
            </p>
          </div>
        </div>
      </aside>
    </main>
  );
}

interface AuthInputProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  error?: ReactNode;
  trailing?: ReactNode;
}

export function AuthInput({
  label,
  error,
  trailing,
  className = "",
  id,
  ...props
}: AuthInputProps) {
  if (!id) throw new Error("AuthInput requires an id");
  const errorId = `${id}-error`;
  const describedBy = [props["aria-describedby"], error ? errorId : undefined]
    .filter(Boolean)
    .join(" ");

  return (
    <div className="auth-field">
      <label className="auth-field-label" htmlFor={id}>
        {label}
      </label>
      <div className="auth-input-wrap">
        <input
          {...props}
          id={id}
          className={`auth-input${trailing ? " auth-input-with-trailing" : ""}${className ? ` ${className}` : ""}`}
          aria-invalid={error ? true : props["aria-invalid"]}
          aria-describedby={describedBy || undefined}
        />
        {trailing}
      </div>
      {error && (
        <p id={errorId} className="auth-field-error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

interface AuthSubmitButtonProps {
  children: ReactNode;
  loading?: boolean;
  disabled?: boolean;
}

export function AuthSubmitButton({
  children,
  loading = false,
  disabled = false,
}: AuthSubmitButtonProps) {
  return (
    <Button
      type="submit"
      disabled={loading || disabled}
      aria-busy={loading}
      className="auth-submit-button"
    >
      {loading && <LoaderCircle size={18} className="auth-spinner" aria-hidden="true" />}
      {loading ? "Please wait..." : children}
    </Button>
  );
}

function GoogleIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.5 12.3c0-.8-.1-1.6-.2-2.3H12v4.4h6.5c-.3 1.5-1.1 2.7-2.4 3.6v3h3.9c2.3-2.1 3.5-5.2 3.5-8.7z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.2 0 6-1.1 8-3l-3.9-3c-1.1.7-2.5 1.2-4.1 1.2-3.1 0-5.8-2.1-6.7-5H1.3v3.1C3.3 21.3 7.3 24 12 24z"
      />
      <path
        fill="#FBBC05"
        d="M5.3 14.2c-.2-.7-.4-1.4-.4-2.2s.1-1.5.4-2.2V6.7H1.3C.5 8.3 0 10.1 0 12s.5 3.7 1.3 5.3l4-3.1z"
      />
      <path
        fill="#EA4335"
        d="M12 4.8c1.8 0 3.4.6 4.6 1.8l3.5-3.5C18 1.1 15.2 0 12 0 7.3 0 3.3 2.7 1.3 6.7l4 3.1c.9-2.9 3.6-5 6.7-5z"
      />
    </svg>
  );
}

function AppleIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M16.37 1.97c0 1.14-.42 2.2-1.15 2.98-.77.82-1.92 1.3-3.03 1.22-.08-1.1.4-2.22 1.14-2.98.76-.8 1.98-1.31 3.04-1.22zM20.38 17.56c-.45 1.04-.66 1.5-1.24 2.41-.81 1.27-1.95 2.85-3.36 2.86-1.26.01-1.58-.82-3.29-.81-1.7.01-2.06.83-3.32.81-1.41-.01-2.49-1.44-3.3-2.7-2.26-3.53-2.5-7.67-1.1-9.87.99-1.56 2.55-2.48 4.02-2.48 1.5 0 2.44.83 3.68.83 1.2 0 1.93-.83 3.67-.83 1.31 0 2.69.72 3.68 1.96-3.24 1.78-2.71 6.41.56 7.72z" />
    </svg>
  );
}

export function AuthSocialButtons() {
  return (
    <div className="auth-social-section">
      <div className="auth-divider">
        <span>or continue with</span>
      </div>
      <div className="auth-social-buttons">
        <Button
          type="button"
          variant="outline"
          className="auth-social-button"
          onClick={() => toast.info("Google sign-in isn't configured yet — use your email.")}
        >
          <GoogleIcon />
          Google
        </Button>
        <Button
          type="button"
          variant="outline"
          className="auth-social-button"
          onClick={() => toast.info("Apple sign-in isn't configured yet — use your email.")}
        >
          <AppleIcon />
          Apple
        </Button>
      </div>
    </div>
  );
}
