import { useCallback, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, CircleAlert, MailCheck, Moon, Sun, Unlink, X } from "lucide-react";

import { FinpathLogo } from "../../components/brand/FinpathLogo";
import { useTheme } from "../../lib/theme";

type RpState = "default" | "success" | "expired";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function ResetPasswordPage() {
  const { theme, setTheme } = useTheme();
  const isDark = theme === "dark";

  const [state, setState] = useState<RpState>("default");
  const [email, setEmail] = useState("claire.vance@finpath.io");
  const [sentTo, setSentTo] = useState("");
  const [emailError, setEmailError] = useState(false);

  const handleStatePill = useCallback((next: RpState) => {
    setState(next);
    setEmailError(false);
    if (next === "default") setEmail("claire.vance@finpath.io");
  }, []);

  const handleSubmit = useCallback(
    (e: React.FormEvent) => {
      e.preventDefault();
      const value = email.trim();
      if (!EMAIL_RE.test(value)) {
        setEmailError(true);
        return;
      }
      setEmailError(false);
      setSentTo(value);
      setState("success");
    },
    [email],
  );

  const handleResend = useCallback(() => {
    setState("default");
  }, []);

  const pillClasses = (next: RpState) => {
    const active = state === next;
    return `px-gutter-sm py-gutter-xs rounded-full font-label text-label-sm transition-colors ${
      active
        ? "bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-on-surface"
        : "bg-light-surface-container-lowest/85 dark:bg-dark-surface-container-low text-light-on-surface-variant dark:text-dark-on-surface-variant border border-light-outline-variant dark:border-dark-outline-variant"
    }`;
  };

  const showRequest = state !== "success";

  return (
    <div className="min-h-screen bg-light-background dark:bg-dark-background text-light-on-background dark:text-dark-on-background font-body antialiased relative overflow-x-hidden">
      {/* Blurred login background (split 45/55 shell softened behind modal) */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 flex items-center justify-center p-card-pad overflow-hidden"
      >
        <div className="w-full max-w-[1320px] h-[780px] rounded-2xl bg-light-surface dark:bg-dark-surface border border-light-outline-variant dark:border-dark-outline-variant overflow-hidden grid grid-cols-1 lg:grid-cols-12 blur-md scale-[1.02] opacity-85">
          <div className="hidden lg:flex lg:col-span-5 items-center justify-center p-shell-pad relative bg-light-surface dark:bg-dark-surface">
            <div className="w-full max-w-[400px] rounded-xl bg-light-surface-container-lowest dark:bg-dark-surface-container-lowest p-shell-pad shadow-md flex flex-col gap-gutter-lg">
              <div className="w-24 h-6 rounded-full bg-light-surface-container dark:bg-dark-surface-container" />
              <div className="w-48 h-10 rounded-sm bg-light-surface-container-high dark:bg-dark-surface-container-high" />
              <div className="w-full h-11 rounded bg-light-surface-container dark:bg-dark-surface-container" />
              <div className="w-full h-11 rounded bg-light-surface-container dark:bg-dark-surface-container" />
              <div className="w-full h-11 rounded bg-accent-blue/60" />
            </div>
          </div>
          <div className="col-span-12 lg:col-span-7 relative">
            <div aria-hidden="true" className="auth-visual-backdrop absolute inset-0" />
            <div className="absolute inset-0 bg-gradient-to-t from-light-scrim/75 via-light-scrim/25 to-transparent" />
            <div className="absolute bottom-10 left-10 text-light-on-primary">
              <p className="font-display text-display-lg">Every rupee has a path.</p>
            </div>
          </div>
        </div>
      </div>

      {/* Modal scrim */}
      <div aria-hidden="true" className="fixed inset-0 bg-light-scrim/20 dark:bg-dark-scrim/55 backdrop-blur-sm" />

      {/* Top utility bar (state switcher + dark mode) */}
      <header className="relative z-20 max-w-[1360px] mx-auto px-gutter-lg pt-gutter-lg flex flex-wrap items-center justify-between gap-gutter-sm">
        <div className="flex flex-wrap items-center gap-gutter-xs">
          <span className="font-label text-label-sm text-light-on-surface dark:text-dark-on-surface bg-light-surface-container-lowest/80 dark:bg-dark-surface-container-low px-gutter-sm py-gutter-xs rounded-full">
            Preview:
          </span>
          <button
            type="button"
            onClick={() => handleStatePill("default")}
            aria-pressed={state === "default"}
            className={pillClasses("default")}
          >
            Default
          </button>
          <button
            type="button"
            onClick={() => handleStatePill("success")}
            aria-pressed={state === "success"}
            className={pillClasses("success")}
          >
            Success
          </button>
          <button
            type="button"
            onClick={() => handleStatePill("expired")}
            aria-pressed={state === "expired"}
            className={pillClasses("expired")}
          >
            Expired link
          </button>
        </div>

        <button
          type="button"
          onClick={() => setTheme(isDark ? "light" : "dark")}
          aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
          className="inline-flex items-center justify-center w-target-min h-target-min rounded-full bg-light-surface-container-lowest/85 dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-light-on-surface-variant dark:text-dark-on-surface-variant"
        >
          {isDark ? <Sun size={19} aria-hidden="true" /> : <Moon size={19} aria-hidden="true" />}
        </button>
      </header>

      {/* Compact Liquid Glass Modal */}
      <main className="relative z-10 min-h-[calc(100vh-80px)] flex items-center justify-center px-gutter-lg py-card-pad">
        <section
          role="dialog"
          aria-modal="true"
          aria-labelledby="fp-heading"
          className="modal-enter w-full max-w-[420px] liquid-glass rounded-xl p-card-pad sm:p-shell-pad flex flex-col gap-gutter-lg"
        >
          {/* Modal top row */}
          <div className="flex items-center justify-between">
            <Link to="/login" aria-label="Finpath home" className="inline-flex items-center gap-gutter-sm">
              <FinpathLogo variant="lockup" size={28} />
            </Link>
            <Link
              to="/login"
              aria-label="Close and return to sign in"
              className="inline-flex items-center justify-center w-10 h-10 rounded-full text-light-on-surface-variant dark:text-dark-on-surface-variant hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container"
            >
              <X size={20} aria-hidden="true" />
            </Link>
          </div>

          {/* Expired link error banner */}
          {state === "expired" && (
            <div
              role="alert"
              className="rounded bg-light-error-container dark:bg-dark-error-container text-light-on-error-container dark:text-dark-on-error-container p-gutter-md flex items-start gap-gutter-sm"
            >
              <Unlink size={18} aria-hidden="true" className="mt-0.5 shrink-0" />
              <div className="font-label text-label-sm">
                <strong className="block font-semibold">This reset link has expired</strong>
                <span>
                  For security, recovery links expire after 15 minutes. Request a new link below.
                </span>
              </div>
            </div>
          )}

          {/* DEFAULT STATE: Email input + send reset link */}
          {showRequest && (
            <div className="flex flex-col gap-gutter-lg">
              <div className="flex flex-col gap-gutter-xs">
                <h1
                  id="fp-heading"
                  className="font-display text-display-lg-mobile sm:text-display-md text-light-on-surface dark:text-dark-on-surface font-bold"
                >
                  Forgot password?
                </h1>
                <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  Enter your work email and we&apos;ll send a secure link to reset your password.
                </p>
              </div>

              <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-lg" noValidate>
                <div className="flex flex-col gap-gutter-xs">
                  <div className="relative">
                    <input
                      id="reset-email"
                      type="email"
                      value={email}
                      onChange={(e) => {
                        setEmail(e.target.value);
                        if (emailError) setEmailError(false);
                      }}
                      placeholder=" "
                      required
                      aria-invalid={emailError}
                      aria-describedby={emailError ? "reset-email-err" : undefined}
                      className={`peer w-full min-h-target-min pt-5 pb-1.5 px-gutter-lg rounded bg-light-surface-container-lowest dark:bg-dark-surface-container-low border text-light-on-surface dark:text-dark-on-surface font-body text-body-md transition-shadow duration-control-tap focus:outline-none focus:border-accent-blue focus:ring-4 focus:ring-accent-blue/20 ${
                        emailError
                          ? "border-light-error dark:border-dark-error"
                          : "border-light-outline-variant dark:border-dark-outline-variant"
                      }`}
                    />
                    <label
                      htmlFor="reset-email"
                      className="pointer-events-none absolute left-4 top-2 font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant transition-all peer-placeholder-shown:top-3.5 peer-placeholder-shown:text-body-md peer-focus:top-2 peer-focus:text-label-sm peer-focus:text-light-primary dark:peer-focus:text-dark-primary"
                    >
                      Work email
                    </label>
                  </div>
                  {emailError && (
                    <p
                      id="reset-email-err"
                      role="alert"
                      className="font-label text-label-sm text-light-error dark:text-dark-error flex items-center gap-gutter-xs"
                    >
                      <CircleAlert size={15} aria-hidden="true" />
                      <span>That email doesn&apos;t look right</span>
                    </p>
                  )}
                </div>

                <button
                  type="submit"
                  className="relative overflow-hidden w-full min-h-target-min px-gutter-xl rounded btn-gradient-primary text-light-on-primary font-label text-label-md font-semibold shadow-[0_10px_24px_-6px_rgba(31,84,224,0.45)] hover:-translate-y-0.5 active:scale-[0.97] transition-all"
                >
                  <span
                    aria-hidden="true"
                    className="btn-sweep pointer-events-none absolute inset-y-0 w-1/3 bg-white/25 blur-sm"
                  />
                  <span className="relative z-10">Send reset link</span>
                </button>
              </form>
            </div>
          )}

          {/* SUCCESS STATE: Animated envelope icon */}
          {state === "success" && (
            <div className="flex flex-col items-center text-center py-gutter-sm gap-gutter-lg">
              <div className="relative flex items-center justify-center w-16 h-16">
                <span
                  aria-hidden="true"
                  className="ring-pulse absolute inset-0 rounded-full border-2 border-accent-blue"
                />
                <span className="env-float relative inline-flex items-center justify-center w-14 h-14 rounded-full bg-light-secondary-container dark:bg-dark-secondary-container text-light-primary dark:text-dark-primary">
                  <MailCheck size={28} aria-hidden="true" />
                </span>
              </div>
              <div className="flex flex-col gap-gutter-xs">
                <h2 className="font-headline text-headline-md text-light-on-surface dark:text-dark-on-surface">
                  Check your inbox
                </h2>
                <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  We sent a reset link to{" "}
                  <strong className="font-semibold text-light-on-surface dark:text-dark-on-surface">
                    {sentTo || email}
                  </strong>
                  .
                </p>
              </div>
              <button
                type="button"
                onClick={handleResend}
                className="w-full min-h-target-min px-gutter-lg rounded bg-light-surface-container-lowest/85 dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant font-label text-label-md text-light-on-surface dark:text-dark-on-surface"
              >
                Resend reset link
              </button>
            </div>
          )}

          {/* Back to sign in link */}
          <Link
            to="/login"
            className="inline-flex items-center justify-center gap-gutter-xs min-h-target-min font-label text-label-md text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface"
          >
            <ArrowLeft size={17} aria-hidden="true" />
            <span>Back to sign in</span>
          </Link>
        </section>
      </main>
    </div>
  );
}
