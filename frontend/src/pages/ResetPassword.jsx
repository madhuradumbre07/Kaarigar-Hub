import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ensureCsrfToken, readApiError } from "../api/auth";

function getCsrfToken() {
  return document.cookie
    .split("; ")
    .find((item) => item.startsWith("csrftoken="))
    ?.split("=")[1];
}

function ResetPassword() {
  const { uid, token } = useParams();
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    if (submitting) return;
    setError("");
    setSuccess("");
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    try {
      await ensureCsrfToken();
      const response = await fetch("/api/users/password-reset/confirm/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": decodeURIComponent(getCsrfToken() || ""),
        },
        credentials: "include",
        body: JSON.stringify({ uid, token, password }),
      });
      if (!response.ok) throw new Error(await readApiError(response));
      const data = await response.json();
      setSuccess(data.detail);
      window.setTimeout(() => navigate("/login"), 1800);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to reset password.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="auth-page">
      <div className="auth-panel reset-password-panel">
        <form className="auth-form" onSubmit={submit}>
          <p className="eyebrow">Account recovery</p>
          <h1>Reset password</h1>
          <label>
            New password
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />
          </label>
          <label>
            Confirm password
            <input
              type="password"
              value={confirmPassword}
              onChange={(event) => setConfirmPassword(event.target.value)}
              required
            />
          </label>
          {error && <p className="field-error" role="alert">{error}</p>}
          {success && <p className="auth-demo-feedback" role="status">{success}</p>}
          <button type="submit" className="btn btn-primary auth-submit" disabled={submitting}>
            {submitting ? "Resetting..." : "Reset password"}
          </button>
          <p className="auth-switch"><Link to="/login">Return to login</Link></p>
        </form>
      </div>
    </main>
  );
}

export default ResetPassword;
