
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { homeImages } from "../data/homeImages";
import { useAuth } from "../context/AuthContext";
import GoogleAuthButton from "../components/GoogleAuthButton";
import { ensureCsrfToken, readApiError } from "../api/auth";

function Login() {
  const [showPassword, setShowPassword] = useState(false);
  const [values, setValues] = useState({ email: "", password: "", remember: false });
  const [errors, setErrors] = useState({});
  const [demoMessage, setDemoMessage] = useState("");
  const [forgotOpen, setForgotOpen] = useState(false);
  const [forgotEmail, setForgotEmail] = useState("");
  const [forgotError, setForgotError] = useState("");
  const [forgotMessage, setForgotMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [googleSubmitting, setGoogleSubmitting] = useState(false);
  const [googleError, setGoogleError] = useState("");
  const navigate = useNavigate();
  const location = useLocation();
  const { login, loginWithGoogle } = useAuth();

  const submit = async (event) => {
    event.preventDefault();
    if (submitting) return;

    const next = {};
    setDemoMessage("");
    if (!values.email.trim()) next.email = "Email address is required.";
    else if (!/^\S+@\S+\.\S+$/.test(values.email)) next.email = "Enter a valid email address.";
    if (!values.password) next.password = "Password is required.";
    else if (values.password.length < 8) next.password = "Password must be at least 8 characters.";
    setErrors(next);
    if (Object.keys(next).length !== 0) return;

    setSubmitting(true);
    try {
      const data = await login(values.email.trim(), values.password, values.remember);
      setDemoMessage("Login successful.");
      if (data.profile?.role === "ARTISAN") {
        navigate(location.state?.from || "/");
      } else {
        navigate(location.state?.from || "/products");
      }
    } catch (error) {
      setDemoMessage("");
      setErrors({ form: error instanceof Error ? error.message : "Login failed." });
    } finally {
      setSubmitting(false);
    }
  };

  const submitForgotPassword = async (event) => {
    event.preventDefault();
    setForgotMessage("");
    if (!forgotEmail.trim()) {
      setForgotError("Enter your email address.");
      return;
    }
    if (!/^\S+@\S+\.\S+$/.test(forgotEmail)) {
      setForgotError("Enter a valid email address.");
      return;
    }
    setForgotError("");
    try {
      await ensureCsrfToken();
      const csrfToken = document.cookie
        .split("; ")
        .find((item) => item.startsWith("csrftoken="))
        ?.split("=")[1];
      const response = await fetch("/api/users/password-reset/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": decodeURIComponent(csrfToken || ""),
        },
        credentials: "include",
        body: JSON.stringify({ email: forgotEmail.trim() }),
      });
      if (!response.ok) throw new Error(await readApiError(response));
      const data = await response.json();
      setForgotMessage(data.detail);
    } catch (error) {
      setForgotError(error instanceof Error ? error.message : "Unable to request a password reset.");
    }
  };

  const continueWithGoogle = async (credential) => {
    if (googleSubmitting) return;
    setGoogleSubmitting(true);
    setGoogleError("");
    try {
      const data = await loginWithGoogle(
        credential,
        "BUYER",
        values.remember,
      );
      if (data.profile?.role === "ARTISAN") {
        navigate(location.state?.from || "/");
      } else {
        navigate(location.state?.from || "/products");
      }
    } catch (error) {
      setGoogleError(error instanceof Error ? error.message : "Google sign-in failed.");
    } finally {
      setGoogleSubmitting(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-image">
        <img src={homeImages.categories["Home & Living"]} alt="Handcrafted pottery and handmade home objects" />
        <div className="auth-image-overlay">
          <p>Kaarigar Hub</p>
          <h2>Made slowly.<br />Chosen with care.</h2>
        </div>
      </div>

      <div className="auth-panel">
        <form className="auth-form" onSubmit={submit} noValidate>
          <p className="eyebrow">Welcome back</p>
          <h1>Login</h1>

          <label>
            Email address
            <input
              type="email"
              value={values.email}
              onChange={(event) => setValues({ ...values, email: event.target.value })}
              placeholder="you@example.com"
              aria-invalid={Boolean(errors.email)}
              aria-describedby={errors.email ? "login-email-error" : undefined}
            />
            {errors.email && <span className="field-error" id="login-email-error">{errors.email}</span>}
          </label>

          <label>
            Password
            <div className="password-field">
              <input
                type={showPassword ? "text" : "password"}
                value={values.password}
                onChange={(event) => setValues({ ...values, password: event.target.value })}
                placeholder="Enter your password"
                aria-invalid={Boolean(errors.password)}
              />
              <button type="button" onClick={() => setShowPassword((value) => !value)} aria-label={showPassword ? "Hide password" : "Show password"}>
                {showPassword ? "Hide" : "Show"}
              </button>
            </div>
            {errors.password && <span className="field-error" id="login-password-error">{errors.password}</span>}
          </label>

          <div className="auth-options">
            <label>
              <input
                type="checkbox"
                checked={values.remember}
                onChange={(event) => setValues({ ...values, remember: event.target.checked })}
              />
              Remember me
            </label>
            <button type="button" className="forgot-link" onClick={() => { setForgotOpen(true); setForgotMessage(""); setForgotError(""); }}>Forgot password?</button>
          </div>

          <button type="submit" className="btn btn-primary auth-submit" disabled={submitting}>
            {submitting ? "Logging in..." : "Login"}
          </button>
          {errors.form && <p className="field-error" role="alert">{errors.form}</p>}
          {location.state?.registered && <p className="auth-demo-feedback" role="status">Account created. Please login to continue.</p>}
          {demoMessage && <p className="auth-demo-feedback" role="status">{demoMessage}</p>}
          <div className="auth-divider"><span>or continue with</span></div>
          <GoogleAuthButton onCredential={continueWithGoogle} onError={setGoogleError} />
          {googleSubmitting && <p className="auth-demo-feedback" role="status">Signing in with Google...</p>}
          {googleError && <p className="field-error" role="alert">{googleError}</p>}
          <p className="auth-switch">New to Kaarigar Hub? <Link to="/register">Create an account</Link></p>
        </form>
      </div>

      {forgotOpen && (
        <div className="auth-modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setForgotOpen(false); }}>
          <div className="auth-modal" role="dialog" aria-modal="true" aria-labelledby="forgot-title">
            <button type="button" className="auth-modal-close" onClick={() => setForgotOpen(false)} aria-label="Close forgot password">×</button>
            <p className="eyebrow">Account recovery</p>
            <h2 id="forgot-title">Reset your password</h2>
            <p>Enter your email address. If the account exists and email delivery is configured, reset instructions will be sent.</p>
            <form onSubmit={submitForgotPassword} noValidate>
              <label>Email address<input type="email" value={forgotEmail} onChange={(event) => setForgotEmail(event.target.value)} placeholder="you@example.com" /></label>
              {forgotError && <span className="field-error">{forgotError}</span>}
              <button type="submit" className="btn btn-primary auth-submit">Continue</button>
              {forgotMessage && <p className="auth-demo-feedback" role="status">{forgotMessage}</p>}
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

export default Login;
