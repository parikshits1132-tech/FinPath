import { useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Check, CheckCircle2, Circle, Eye, EyeOff } from "lucide-react";

import { ApiError } from "../../api";
import { useAuth } from "../../auth";
import {
  AuthInput,
  AuthLayout,
  AuthSocialButtons,
  AuthSubmitButton,
} from "../../components/auth/AuthLayout";
import { Button } from "../../components/ui/button";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function CreateAccountPage() {
  const navigate = useNavigate();
  const { register } = useAuth();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [agreed, setAgreed] = useState(false);
  const [nameError, setNameError] = useState<string | undefined>();
  const [emailError, setEmailError] = useState<string | undefined>();
  const [passwordError, setPasswordError] = useState<string | undefined>();
  const [termsError, setTermsError] = useState<string | undefined>();
  const [emailExists, setEmailExists] = useState(false);
  const [requestError, setRequestError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [complete, setComplete] = useState(false);
  const submitLock = useRef(false);

  const passwordChecks = useMemo(
    () => [password.length >= 8, /\d/.test(password), /[^A-Za-z0-9]/.test(password)] as const,
    [password],
  );
  const strength = passwordChecks.filter(Boolean).length + (password.length >= 12 ? 1 : 0);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitLock.current || complete) return;
    setEmailExists(false);
    setRequestError("");

    const trimmedName = name.trim();
    const trimmedEmail = email.trim();
    const nextNameError = trimmedName.length < 2 ? "Enter your full name." : undefined;
    const nextEmailError = EMAIL_RE.test(trimmedEmail)
      ? undefined
      : "Enter a valid email address.";
    const nextPasswordError = passwordChecks.every(Boolean)
      ? undefined
      : "Use at least 8 characters, including a number and a symbol.";
    const nextTermsError = agreed ? undefined : "Accept the Terms and Privacy Policy to continue.";

    setNameError(nextNameError);
    setEmailError(nextEmailError);
    setPasswordError(nextPasswordError);
    setTermsError(nextTermsError);
    if (nextNameError || nextEmailError || nextPasswordError || nextTermsError) return;

    submitLock.current = true;
    setSubmitting(true);
    try {
      await register(trimmedEmail, password, trimmedName);
      setComplete(true);
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        setEmailExists(true);
        setEmailError(undefined);
      } else if (navigator.onLine === false || error instanceof TypeError) {
        setRequestError("We couldn't connect. Check your connection and try again.");
      } else if (error instanceof ApiError) {
        setRequestError(error.message);
      } else {
        setRequestError("We couldn't create your account. Please try again.");
      }
    } finally {
      submitLock.current = false;
      setSubmitting(false);
    }
  }

  if (complete) {
    return (
      <AuthLayout>
        <div className="auth-success" role="status" aria-live="polite">
          <span className="auth-success-icon">
            <Check size={26} aria-hidden="true" />
          </span>
          <div className="auth-form-heading">
            <h1>You&apos;re all set</h1>
            <p>Your account is ready. Continue to your Finpath dashboard.</p>
          </div>
          <Button
            type="button"
            className="auth-submit-button"
            onClick={() => navigate("/dashboard", { replace: true })}
          >
            Go to dashboard
          </Button>
        </div>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout>
      <div className="auth-form-heading">
        <h1>Create your account</h1>
        <p>Start with your details. You can set up your workspace after signing in.</p>
      </div>

      {requestError && (
        <div className="auth-alert auth-alert-error" role="alert">
          {requestError}
        </div>
      )}

      <form className="auth-form" onSubmit={handleSubmit} noValidate>
        <AuthInput
          id="create-name"
          label="Full name"
          type="text"
          autoComplete="name"
          placeholder="Your full name"
          value={name}
          error={nameError}
          required
          disabled={submitting}
          onChange={(event) => {
            setName(event.target.value);
            if (nameError) setNameError(undefined);
          }}
        />

        <AuthInput
          id="create-email"
          label="Work email"
          type="email"
          autoComplete="email"
          placeholder="name@company.com"
          value={email}
          error={
            emailExists ? (
              <>
                An account with this email already exists. <Link to="/login">Sign in instead</Link>
              </>
            ) : (
              emailError
            )
          }
          required
          disabled={submitting}
          onChange={(event) => {
            setEmail(event.target.value);
            setEmailError(undefined);
            setEmailExists(false);
          }}
        />

        <AuthInput
          id="create-password"
          label="Password"
          type={showPassword ? "text" : "password"}
          autoComplete="new-password"
          placeholder="Create a password"
          value={password}
          error={passwordError}
          required
          disabled={submitting}
          trailing={
            <button
              type="button"
              className="auth-input-trailing"
              onClick={() => setShowPassword((visible) => !visible)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              disabled={submitting}
            >
              {showPassword ? <EyeOff size={19} aria-hidden="true" /> : <Eye size={19} aria-hidden="true" />}
            </button>
          }
          onChange={(event) => {
            setPassword(event.target.value);
            setPasswordError(undefined);
          }}
        />

        <div className="auth-password-guidance" aria-label="Password requirements">
          <div className="auth-password-meter" aria-hidden="true">
            {[1, 2, 3, 4].map((segment) => (
              <span
                key={segment}
                className={segment <= strength ? "auth-password-meter-filled" : ""}
              />
            ))}
          </div>
          <div className="auth-password-checks">
            {(
              [
                ["8+ characters", passwordChecks[0]],
                ["Number", passwordChecks[1]],
                ["Symbol", passwordChecks[2]],
              ] as const
            ).map(([label, passed]) => (
              <span key={label} className={passed ? "auth-password-check-passed" : ""}>
                {passed ? (
                  <CheckCircle2 size={14} aria-hidden="true" />
                ) : (
                  <Circle size={14} aria-hidden="true" />
                )}
                {label}
              </span>
            ))}
          </div>
        </div>

        <div>
          <label className="auth-checkbox-row auth-terms-row">
            <input
              type="checkbox"
              checked={agreed}
              aria-invalid={Boolean(termsError)}
              aria-describedby={termsError ? "create-terms-error" : undefined}
              disabled={submitting}
              onChange={(event) => {
                setAgreed(event.target.checked);
                setTermsError(undefined);
              }}
            />
            <span>
              I agree to Finpath&apos;s <a href="#terms">Terms</a> and{" "}
              <a href="#privacy">Privacy Policy</a>.
            </span>
          </label>
          {termsError && (
            <p id="create-terms-error" className="auth-field-error" role="alert">
              {termsError}
            </p>
          )}
        </div>

        <AuthSubmitButton loading={submitting}>Create account</AuthSubmitButton>
      </form>

      <AuthSocialButtons />

      <p className="auth-footer">
        Already have an account? <Link to="/login">Sign in</Link>
      </p>
    </AuthLayout>
  );
}
