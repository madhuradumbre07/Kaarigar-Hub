import { useEffect, useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { authenticatedFetch, readApiError } from "../api/auth";
import { useAuth } from "../context/AuthContext";
import { homeImages } from "../data/homeImages";

function ProfileComplete() {
  const { profile, authLoading, loadProfile } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [values, setValues] = useState({
    store_name: "",
    craft_specialisation: "",
    location: "",
    bio: "",
  });
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function loadProfileForForm() {
      const data = await loadProfile();
      if (!cancelled && data) {
        setValues({
          store_name: location.state?.store_name || data.store_name || "",
          craft_specialisation: location.state?.craft_specialisation || data.craft_specialisation || "",
          location: location.state?.location || data.location || "",
          bio: location.state?.bio || data.bio || "",
        });
      }
    }

    if (!authLoading && profile) loadProfileForForm();
    return () => {
      cancelled = true;
    };
  }, [authLoading, location.state, loadProfile]);

  if (!authLoading && !profile) {
    return <Navigate to="/login" replace />;
  }

  if (!authLoading && profile?.role !== "ARTISAN") {
    return <Navigate to="/products" replace />;
  }

  const submit = async (event) => {
    event.preventDefault();
    if (saving) return;

    setError("");
    setFeedback("");
    setSaving(true);
    try {
      const response = await authenticatedFetch("/api/users/profile/", {
        method: "PATCH",
        body: JSON.stringify(values),
      });
      if (!response.ok) throw new Error(await readApiError(response));
      await loadProfile();
      setFeedback("Artisan storefront details saved.");
      navigate("/artisans");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to save profile.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-image">
        <img src={homeImages.categories["Home & Living"]} alt="Handcrafted objects in an artisan setting" />
        <div className="auth-image-overlay">
          <p>Kaarigar Hub</p>
          <h2>Complete your<br />artisan storefront.</h2>
        </div>
      </div>
      <div className="auth-panel">
        <form className="auth-form register-form" onSubmit={submit}>
          <p className="eyebrow">Artisan profile</p>
          <h1>Show your craft</h1>

          <label>Shop name
            <input value={values.store_name} onChange={(event) => setValues({ ...values, store_name: event.target.value })} required />
          </label>
          <label>Craft specialisation
            <input value={values.craft_specialisation} onChange={(event) => setValues({ ...values, craft_specialisation: event.target.value })} required />
          </label>
          <label>Location
            <input value={values.location} onChange={(event) => setValues({ ...values, location: event.target.value })} required />
          </label>
          <label>Short introduction
            <textarea value={values.bio} onChange={(event) => setValues({ ...values, bio: event.target.value })} required />
          </label>

          <button type="submit" className="btn btn-primary auth-submit" disabled={saving}>
            {saving ? "Saving..." : "Save profile"}
          </button>
          {error && <p className="field-error" role="alert">{error}</p>}
          {feedback && <p className="auth-demo-feedback" role="status">{feedback}</p>}
        </form>
      </div>
    </div>
  );
}

export default ProfileComplete;
