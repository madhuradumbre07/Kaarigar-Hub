
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { homeImages } from "../data/homeImages";
import { useAuth } from "../context/AuthContext";
import GoogleAuthButton from "../components/GoogleAuthButton";

function Register() {
  const [showPassword, setShowPassword] = useState(false);
  const [values, setValues] = useState({ name: "", email: "", password: "", confirm: "", account: "Buyer", phone: "", shopName: "", craft: "", location: "", introduction: "", terms: false });
  const [errors, setErrors] = useState({});
  const [feedback, setFeedback] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [googleSubmitting, setGoogleSubmitting] = useState(false);
  const [googleError, setGoogleError] = useState("");
  const navigate = useNavigate();
  const { register, login, loginWithGoogle } = useAuth();

  const submit = async (event) => {
    event.preventDefault();
    if (submitting) return;

    const next = {};
    setFeedback("");
    if (!values.name.trim()) next.name = "Full name is required.";
    else if (values.name.trim().length < 2) next.name = "Enter your full name.";
    if (!values.email.trim()) next.email = "Email address is required.";
    else if (!/^\S+@\S+\.\S+$/.test(values.email)) next.email = "Enter a valid email address.";
    if (!values.password) next.password = "Password is required.";
    else if (values.password.length < 8) next.password = "Password must be at least 8 characters.";
    if (!values.confirm) next.confirm = "Please confirm your password.";
    else if (values.confirm !== values.password) next.confirm = "Passwords do not match.";
    if (!values.terms) next.terms = "Accept the terms and conditions to continue.";
    if (values.account === "Artisan" && values.shopName.trim().length < 2) next.shopName = "Enter your shop name.";
    setErrors(next);
    if (Object.keys(next).length !== 0) return;

    const namePart = values.name
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .slice(0, 130);
    const suffix = Date.now().toString().slice(-8);
    const username = `${namePart || "user"}_${suffix}`;

    setSubmitting(true);
    try {
      await register({
        username,
        email: values.email.trim(),
        password: values.password,
        role: values.account === "Artisan" ? "ARTISAN" : "BUYER",
        phone: values.phone.trim(),
      });
      setFeedback("Account created successfully.");

      try {
        await login(values.email.trim(), values.password, true);
      } catch {
        navigate("/login", { state: { registered: true, email: values.email.trim() } });
        return;
      }

      if (values.account === "Artisan") {
        navigate("/profile/complete", {
          state: {
            store_name: values.shopName.trim(),
            craft_specialisation: values.craft.trim(),
            location: values.location.trim(),
            bio: values.introduction.trim(),
          },
        });
      } else {
        navigate("/products");
      }
    } catch (error) {
      setFeedback("");
      setErrors({ form: error instanceof Error ? error.message : "Registration failed." });
    } finally {
      setSubmitting(false);
    }
  };

  const continueWithGoogle = async (credential) => {
    if (googleSubmitting) return;
    setGoogleSubmitting(true);
    setGoogleError("");
    try {
      const role = values.account === "Artisan" ? "ARTISAN" : "BUYER";
      const data = await loginWithGoogle(credential, role, true);
      if (data.profile?.role === "ARTISAN") {
        navigate(data.is_new ? "/profile/complete" : "/");
      } else {
        navigate("/products");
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
        <img src={homeImages.promotional.meaningfulHome} alt="Thoughtfully curated handmade artisan objects" />
        <div className="auth-image-overlay">
          <p>Kaarigar Hub</p>
          <h2>Crafted by people.<br />Chosen with care.</h2>
        </div>
      </div>

      <div className="auth-panel">
        <form className="auth-form register-form" onSubmit={submit} noValidate>
          <p className="eyebrow">Join the community</p>
          <h1>Create account</h1>

          <label>Full name
            <input value={values.name} onChange={(event) => setValues({ ...values, name: event.target.value })} placeholder="Your name" aria-invalid={Boolean(errors.name)} />
            {errors.name && <span className="field-error">{errors.name}</span>}
          </label>

          <label>Email
            <input type="email" value={values.email} onChange={(event) => setValues({ ...values, email: event.target.value })} placeholder="you@example.com" aria-invalid={Boolean(errors.email)} />
            {errors.email && <span className="field-error">{errors.email}</span>}
          </label>

          <label>Phone <span>(optional)</span>
            <input value={values.phone} onChange={(event) => setValues({ ...values, phone: event.target.value })} placeholder="Your phone number" />
          </label>

          <label>Password
            <div className="password-field">
              <input type={showPassword ? "text" : "password"} value={values.password} onChange={(event) => setValues({ ...values, password: event.target.value })} placeholder="At least 8 characters" aria-invalid={Boolean(errors.password)} />
              <button type="button" onClick={() => setShowPassword((value) => !value)} aria-label={showPassword ? "Hide password" : "Show password"}>{showPassword ? "Hide" : "Show"}</button>
            </div>
            {errors.password && <span className="field-error">{errors.password}</span>}
          </label>

          <label>Confirm password
            <input type={showPassword ? "text" : "password"} value={values.confirm} onChange={(event) => setValues({ ...values, confirm: event.target.value })} placeholder="Repeat password" aria-invalid={Boolean(errors.confirm)} />
            {errors.confirm && <span className="field-error">{errors.confirm}</span>}
          </label>

          <fieldset className="account-type">
            <legend>I am joining as</legend>
            <label><input type="radio" name="account" value="Buyer" checked={values.account === "Buyer"} onChange={(event) => setValues({ ...values, account: event.target.value })} /> Buyer</label>
            <label><input type="radio" name="account" value="Artisan" checked={values.account === "Artisan"} onChange={(event) => setValues({ ...values, account: event.target.value })} /> Artisan</label>
          </fieldset>

          {values.account === "Artisan" && (
            <div className="artisan-fields">
              <label>Shop name<input value={values.shopName} onChange={(event) => setValues({ ...values, shopName: event.target.value })} placeholder="Your storefront name" />{errors.shopName && <span className="field-error">{errors.shopName}</span>}</label>
              <label>Craft specialisation<input value={values.craft} onChange={(event) => setValues({ ...values, craft: event.target.value })} placeholder="Pottery, jewellery..." /></label>
              <label>Location<input value={values.location} onChange={(event) => setValues({ ...values, location: event.target.value })} placeholder="City, State" /></label>
              <label>Short introduction<textarea value={values.introduction} onChange={(event) => setValues({ ...values, introduction: event.target.value })} placeholder="Tell customers about your craft" /></label>
            </div>
          )}

          <label className="terms-row">
            <input type="checkbox" checked={values.terms} onChange={(event) => setValues({ ...values, terms: event.target.checked })} />
            I agree to the terms and conditions
          </label>
          {errors.terms && <span className="field-error">{errors.terms}</span>}

          <button type="submit" className="btn btn-primary auth-submit" disabled={submitting}>
            {submitting ? "Creating account..." : "Register"}
          </button>
          {errors.form && <p className="field-error" role="alert">{errors.form}</p>}
          {feedback && <p className="auth-demo-feedback" role="status">{feedback}</p>}
          <div className="auth-divider"><span>or continue with</span></div>
          <GoogleAuthButton onCredential={continueWithGoogle} onError={setGoogleError} />
          {googleSubmitting && <p className="auth-demo-feedback" role="status">Creating your account with Google...</p>}
          {googleError && <p className="field-error" role="alert">{googleError}</p>}
          <p className="auth-switch">Already have an account? <Link to="/login">Login</Link></p>
        </form>
      </div>
    </div>
  );
}

export default Register;
