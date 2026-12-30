import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { API_BASE_URL } from "../api/config";

function resolveMediaUrl(image) {
  if (typeof image === "string" && image.trim()) {
    if (/^https?:\/\//i.test(image)) return image;
    if (image.startsWith("/")) return `${API_BASE_URL}${image}`;
  }
  return "";
}

function Artisans() {
  const [artisans, setArtisans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;

    async function loadArtisans() {
      try {
        const response = await fetch("/api/users/artisans/");
        if (!response.ok) throw new Error(`API request failed (${response.status})`);
        const data = await response.json();
        if (!cancelled) setArtisans(Array.isArray(data) ? data : []);
      } catch (requestError) {
        if (!cancelled) {
          setError(requestError instanceof Error ? requestError.message : "Unable to load artisans.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadArtisans();
    return () => {
      cancelled = true;
    };
  }, []);

  if (loading) {
    return (
      <main className="artisans-listing-page">
        <header className="artisans-listing-header">
          <p className="eyebrow">The makers behind the objects</p>
          <h1>Meet Our Artisans</h1>
        </header>
        <section className="artisans-listing-section">
          <p className="section-subtitle">Loading artisan profiles...</p>
        </section>
      </main>
    );
  }

  if (error) {
    return (
      <main className="artisans-listing-page">
        <header className="artisans-listing-header">
          <p className="eyebrow">The makers behind the objects</p>
          <h1>Meet Our Artisans</h1>
        </header>
        <section className="artisans-listing-section">
          <p className="field-error" role="alert">{error}</p>
        </section>
      </main>
    );
  }

  return (
    <main className="artisans-listing-page">
      <header className="artisans-listing-header">
        <p className="eyebrow">The makers behind the objects</p>
        <h1>Meet Our Artisans</h1>
        <p>
          Discover independent Indian makers, their craft traditions and the
          stories shaped by patient, human hands.
        </p>
      </header>

      <section className="artisans-listing-section" aria-label="Kaarigar Hub artisan profiles">
        <div className="artisans-listing-grid">
          {artisans.map((artisan) => (
            <Link
              to={`/artisans/${artisan.id}`}
              className="artisan-listing-card"
              key={artisan.id}
            >
              <div className={`artisan-listing-image ${resolveMediaUrl(artisan.profile_photo) ? "" : "artisan-listing-placeholder"}`}>
                {resolveMediaUrl(artisan.profile_photo) ? (
                  <img
                    src={resolveMediaUrl(artisan.profile_photo)}
                    alt={artisan.store_name || artisan.username}
                  />
                ) : (
                  <span>{(artisan.store_name || artisan.username)?.charAt(0).toUpperCase()}</span>
                )}
              </div>
              <div className="artisan-listing-copy">
                <h2>{artisan.store_name || artisan.username}</h2>
                <p className="artisan-listing-location">{artisan.location}</p>
                <p className="artisan-listing-speciality">{artisan.craft_specialisation}</p>
                <span className="artisan-listing-link">View Profile <b>↗</b></span>
              </div>
            </Link>
          ))}
        </div>
      </section>
    </main>
  );
}

export default Artisans;
