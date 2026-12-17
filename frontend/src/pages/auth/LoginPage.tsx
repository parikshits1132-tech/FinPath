import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Eye, EyeOff, Fingerprint, LockKeyhole, WifiOff } from "lucide-react";
import { toast } from "sonner";

import { ApiError } from "../../api";
import { useAuth } from "../../auth";
import {
  AuthInput,
  AuthLayout,
  AuthSocialButtons,
  AuthSubmitButton,
} from "../../components/auth/AuthLayout";
import { Button } from "../../components/ui/button";

type LoginStatus = "idle" | "loading" | "success" | "invalid-credentials" | "locked" | "offline" | "error";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function browserIsOffline() {
  return typeof navigator !== "undefined" && navigator.onLine === false;
}

export default function LoginPage() {
  const navigate = useNavigate();
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [emailError, setEmailError] = useState<string | undefined>();
  const [passwordError, setPasswordError] = useState<string | undefined>();
  const [status, setStatus] = useState<LoginStatus>("idle");
  const [requestError, setRequestError] = useState("");
  const submitLock = useRef(false);
  const redirectTimer = useRef<number | null>(null);

  useEffect(
    () => () => {
      if (redirectTimer.current !== null) window.clearTimeout(redirectTimer.current);
    },
    [],
  );

  useEffect(() => {
    function handleOffline() {
      setStatus("offline");
    }

    function handleOnline() {
      setStatus((current) => (current === "offline" ? "idle" : current));
    }

    window.addEventListener("offline", handleOffline);
    window.addEventListener("online", handleOnline);
    return () => {
      window.removeEventListener("offline", handleOffline);
      window.removeEventListener("online", handleOnline);
    };
  }, []);

  const validateEmail = useCallback((value: string) => {
    const message = EMAIL_RE.test(value.trim()) ? undefined : "Enter a valid email address.";
    setEmailError(message);
    return !message;
  }, []);

  const handleSubmit = useCallback(
    async (event: React.FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      if (submitLock.current || status === "success") return;
      setRequestError("");

      const emailIsValid = validateEmail(email);
      const passwordMessage = password ? undefined : "Enter your password.";
      setPasswordError(passwordMessage);
      if (!emailIsValid || passwordMessage) return;

      if (browserIsOffline()) {
        setStatus("offline");
        return;
      }

      submitLock.current = true;
      setStatus("loading");
      try {
        await login(email.trim(), password);
        setStatus("success");
        redirectTimer.current = window.setTimeout(
          () => navigate("/dashboard", { replace: true }),
          800,
        );
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          setStatus("invalid-credentials");
          setPasswordError("Email or password is incorrect.");
        } else if (error instanceof ApiError && error.status === 423) {
          setStatus("locked");
        } else if (browserIsOffline() || error instanceof TypeError) {
          setStatus("offline");
        } else {
          setStatus("error");
          setRequestError("We couldn't sign you in. Please try again shortly.");
        }
      } finally {
        submitLock.current = false;
      }
    },
    [email, login, navigate, password, status, validateEmail],
  );

  const loading = status === "loading";
  const locked = status === "locked";
  const offline = status === "offline";

  return (
    <AuthLayout>
      <div className="auth-form-heading">
        <h1>Welcome back</h1>
        <p>Sign in to continue your path.</p>
      </div>

      {offline && (
        <div className="auth-alert auth-alert-warning auth-offline" role="status">
          <WifiOff size={18} aria-hidden="true" />
          <span>
            You&apos;re offline. Check your connection and try again.
          </span>
        </div>
      )}

      {locked && (
        <div className="auth-alert auth-alert-error auth-offline" role="alert">
          <LockKeyhole size={18} aria-hidden="true" />
          <span>
            This account is temporarily locked. Reset your password or contact support.
          </span>
        </div>
      )}

      {status === "error" && (
        <div className="auth-alert auth-alert-error" role="alert">
          {requestError}
        </div>
      )}

      {status === "success" && (
        <div className="auth-alert" role="status" aria-live="polite">
          Signed in successfully. Redirecting to your dashboard…
        </div>
      )}

      <form className="auth-form" onSubmit={handleSubmit} noValidate>
        <AuthInput
          id="login-email"
          label="Work email"
          type="email"
          autoComplete="email"
          placeholder="name@company.com"
          value={email}
          error={emailError}
          required
          disabled={loading || status === "success"}
          onBlur={() => validateEmail(email)}
          onChange={(event) => {
            const value = event.target.value;
            setEmail(value);
            if (emailError) validateEmail(value);
            if (status === "invalid-credentials" || status === "error") {
              setStatus("idle");
              setPasswordError(undefined);
            }
          }}
        />

        <AuthInput
          id="login-password"
          label="Password"
          type={showPassword ? "text" : "password"}
          autoComplete="current-password"
          placeholder="Enter your password"
          value={password}
          error={passwordError}
          required
          disabled={loading || status === "success"}
          trailing={
            <button
              type="button"
              className="auth-input-trailing"
              onClick={() => setShowPassword((visible) => !visible)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              disabled={loading || status === "success"}
            >
              {showPassword ? <EyeOff size={19} aria-hidden="true" /> : <Eye size={19} aria-hidden="true" />}
            </button>
          }
          onChange={(event) => {
            setPassword(event.target.value);
            setPasswordError(undefined);
            if (status === "invalid-credentials" || status === "error") setStatus("idle");
          }}
        />

        <div className="auth-form-links">
          <label className="auth-checkbox-row">
            <input
              type="checkbox"
              checked={remember}
              onChange={(event) => setRemember(event.target.checked)}
            />
            Remember me
          </label>
          <Link to="/reset-password">Forgot password?</Link>
        </div>

        <AuthSubmitButton loading={loading} disabled={status === "success"}>
          Sign in
        </AuthSubmitButton>

        {loading && (
          <span className="visually-hidden" role="status">
            Signing in
          </span>
        )}

        <Button
          type="button"
          variant="outline"
          className="auth-social-button"
          onClick={() => toast.info("Biometric sign-in isn't set up on this device yet.")}
        >
          <Fingerprint size={19} aria-hidden="true" />
          Sign in with Biometrics
        </Button>

        <AuthSocialButtons />

        <p className="auth-footer">
          New to Finpath? <Link to="/create-account">Create account</Link>
        </p>
      </form>

    </AuthLayout>
  );
}
