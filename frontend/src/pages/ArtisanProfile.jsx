
import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { Link } from "react-router-dom";
import ProductCard from "../components/ProductCard";
import { authenticatedFetch, readApiError } from "../api/auth";
import { useAuth } from "../context/AuthContext";

import { API_BASE_URL } from "../api/config";

function resolveImage(image) {
  if (typeof image === "string" && image.trim()) {
    if (/^https?:\/\//i.test(image)) return image;
    if (image.startsWith("/")) return `${API_BASE_URL}${image}`;
  }
  return "";
}

function resolveProductImage(image) {
  return resolveImage(image) || "/images/categories/home-and-living.jpg";
}

function ArtisanProfile() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { profile, authLoading } = useAuth();
  const [apiArtisan, setApiArtisan] = useState(null);
  const [loading, setLoading] = useState(true);
  const [enquiryOpen, setEnquiryOpen] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [requestSubmitting, setRequestSubmitting] = useState(false);
  const [requestError, setRequestError] = useState("");
  const [requestForm, setRequestForm] = useState({
    title: "",
    description: "",
    preferred_budget: "",
    quantity: "1",
    occasion: "",
    reference_image: null,
  });

  useEffect(() => {
    let cancelled = false;

    async function loadArtisan() {
      try {
        const response = await fetch(`/api/users/artisans/${id}/`);
        if (response.ok) {
          const data = await response.json();
          if (!cancelled) setApiArtisan(data);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadArtisan();
    return () => {
      cancelled = true;
    };
  }, [id]);

  const artisan = apiArtisan ? {
    id: apiArtisan.id,
    name: apiArtisan.store_name || apiArtisan.username,
    location: apiArtisan.location,
    speciality: apiArtisan.craft_specialisation,
    bio: apiArtisan.bio,
    profilePhoto: resolveImage(apiArtisan.profile_photo),
    coverImage: resolveImage(apiArtisan.cover_image),
    craftImage: resolveImage(apiArtisan.craft_image),
    storyHeading: apiArtisan.story_heading,
    technique: apiArtisan.techniques || "Not added yet.",
    inspiration: apiArtisan.inspiration || "Not added yet.",
  } : null;

  if (loading && !artisan) {
    return (
      <div className="artisan-not-found">
        <p className="eyebrow">Loading artisan</p>
        <h1>Gathering the maker&apos;s story.</h1>
      </div>
    );
  }

  if (!artisan) {
    return (
      <div className="artisan-not-found">
        <p className="eyebrow">Artisan profile unavailable</p>
        <h1>We could not find this maker.</h1>
        <p>Please return to the collection and discover another independent artisan.</p>
        <Link to="/artisans" className="btn btn-primary">Meet Our Artisans</Link>
      </div>
    );
  }

  const catalogProducts = (apiArtisan?.products || []).map((product) => ({
    id: product.id,
    name: product.name,
    description: product.description,
    price: Number(product.price),
    available: Number(product.stock) > 0,
    category: product.category_name || "",
    artisan: apiArtisan?.store_name?.trim() || apiArtisan?.username || "",
    image: resolveProductImage(product.image),
  }));
  const profileInitial = artisan.name?.trim()?.charAt(0)?.toUpperCase() || "A";

  const openRequestForm = () => {
    setRequestError("");
    setSubmitted(false);
    if (!authLoading && !profile) {
      navigate("/login", { state: { from: `/artisans/${id}` } });
      return;
    }
    if (profile?.role !== "BUYER") {
      setRequestError("Buyer account required to send a custom request.");
      setEnquiryOpen(true);
      return;
    }
    setEnquiryOpen(true);
  };

  const submitCustomRequest = async (event) => {
    event.preventDefault();
    if (requestSubmitting) return;
    if (!profile || profile.role !== "BUYER") {
      setRequestError("Buyer account required to send a custom request.");
      return;
    }

    setRequestSubmitting(true);
    setRequestError("");
    setSubmitted(false);
    try {
      const formData = new FormData();
      formData.append("artisan", String(apiArtisan.id));
      formData.append("title", requestForm.title.trim());
      formData.append("description", requestForm.description.trim());
      formData.append("quantity", requestForm.quantity);
      formData.append("occasion", requestForm.occasion.trim());
      if (requestForm.preferred_budget) {
        formData.append("preferred_budget", requestForm.preferred_budget);
      }
      if (requestForm.reference_image) {
        formData.append("reference_image", requestForm.reference_image);
      }

      const response = await authenticatedFetch("/api/users/custom-requests/", {
        method: "POST",
        body: formData,
      });
      if (!response.ok) throw new Error(await readApiError(response));

      setSubmitted(true);
      setRequestForm({
        title: "",
        description: "",
        preferred_budget: "",
        quantity: "1",
        occasion: "",
        reference_image: null,
      });
    } catch (error) {
      setRequestError(error instanceof Error ? error.message : "Unable to send custom request.");
    } finally {
      setRequestSubmitting(false);
    }
  };

  return (
    <div className="artisan-page">
      <section className="artisan-hero">
        <div className={`artisan-cover ${artisan.coverImage ? "" : "artisan-cover-placeholder"}`}>
          {artisan.coverImage
            ? <img src={artisan.coverImage} alt={`${artisan.name}'s craft studio`} />
            : <span aria-label="No storefront cover image has been uploaded">Craft studio</span>}
        </div>
        <div className="artisan-profile-card">
          <div className={`artisan-profile-photo ${artisan.profilePhoto ? "" : "artisan-profile-placeholder"}`}>
            {artisan.profilePhoto
              ? <img src={artisan.profilePhoto} alt={artisan.name} />
              : <span aria-label={`${artisan.name} profile image not added`}>{profileInitial}</span>}
          </div>
          <p className="eyebrow">Independent artisan</p>
          <h1>{artisan.name}</h1>
          <p className="artisan-location">{artisan.location}</p>
          <p className="artisan-speciality">{artisan.speciality}</p>
          <p className="artisan-bio">{artisan.bio || "This artisan has not shared an introduction yet."}</p>
        </div>
      </section>

      <section className="artisan-stats" aria-label="Artisan statistics">
        <div><strong>{catalogProducts.length}</strong><span>Products Created</span></div>
        <div><strong>{artisan.location || "Location unavailable"}</strong><span>Location</span></div>
        <div><strong>{artisan.speciality}</strong><span>Craft Specialisation</span></div>
      </section>

      <section className="artisan-story">
        <div className={`artisan-story-image ${artisan.craftImage ? "" : "artisan-story-placeholder"}`}>
          {artisan.craftImage
            ? <img src={artisan.craftImage} alt={`Inside ${artisan.name}'s craft practice`} />
            : <span>Craft details to come</span>}
        </div>
        <div className="artisan-story-copy">
          <p className="eyebrow">Behind the craft</p>
          <h2>{artisan.storyHeading || "Behind the Craft"}</h2>
          <p>{artisan.bio || "This artisan has not shared their craft story yet."}</p>
          <div className="artisan-story-details">
            <div><span>Technique</span><p>{artisan.technique}</p></div>
            <div><span>Inspired by</span><p>{artisan.inspiration}</p></div>
          </div>
        </div>
      </section>

      <section className="artisan-products">
        <div className="section-heading">
          <div><p className="eyebrow">From the studio</p><h2>{artisan.name}&apos;s Collection</h2></div>
          <p className="artisan-product-count">{catalogProducts.length} handmade pieces</p>
        </div>
        {catalogProducts.length ? (
          <div className="product-grid artisan-product-grid">
            {catalogProducts.map((product) => <ProductCard product={product} key={product.id} />)}
          </div>
        ) : (
          <p>No products have been added yet.</p>
        )}
      </section>

      <section className="artisan-contact">
        <div className="artisan-contact-copy">
          <p className="eyebrow">Made just for you</p>
          <h2>Have Something Special in Mind?</h2>
          <p>Share an idea, occasion or colour palette with {artisan.name} and begin a personal conversation about a custom creation.</p>
          <button type="button" className="btn btn-light" onClick={openRequestForm}>
            Contact Artisan / Request Custom Order
          </button>
        </div>
        <div className={`artisan-contact-image ${artisan.craftImage ? "" : "artisan-contact-placeholder"}`} aria-label="Custom order craft showcase">
          {artisan.craftImage
            ? <img src={artisan.craftImage} alt={`${artisan.name}'s custom order craftwork`} />
            : null}
        </div>
      </section>

      {enquiryOpen && (
        <div className="enquiry-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setEnquiryOpen(false); }}>
          <div className="enquiry-modal" role="dialog" aria-modal="true" aria-labelledby="enquiry-title">
            <button type="button" className="enquiry-close" onClick={() => setEnquiryOpen(false)} aria-label="Close enquiry">×</button>
            <p className="eyebrow">Custom order</p>
            <h2 id="enquiry-title">Begin with your idea</h2>
            <form onSubmit={submitCustomRequest}>
              <label>Request title<input required value={requestForm.title} onChange={(event) => setRequestForm({ ...requestForm, title: event.target.value })} placeholder="What would you like made?" /></label>
              <label>Description<textarea required value={requestForm.description} onChange={(event) => setRequestForm({ ...requestForm, description: event.target.value })} placeholder="Describe size, colour, materials or changes..." /></label>
              <label>Preferred budget (₹)<input type="number" min="0.01" step="0.01" value={requestForm.preferred_budget} onChange={(event) => setRequestForm({ ...requestForm, preferred_budget: event.target.value })} placeholder="Optional" /></label>
              <label>Quantity<input type="number" min="1" step="1" required value={requestForm.quantity} onChange={(event) => setRequestForm({ ...requestForm, quantity: event.target.value })} /></label>
              <label>Occasion<input value={requestForm.occasion} onChange={(event) => setRequestForm({ ...requestForm, occasion: event.target.value })} placeholder="Wedding, gift, festival..." /></label>
              <label>Reference image<input type="file" accept="image/*" onChange={(event) => setRequestForm({ ...requestForm, reference_image: event.target.files?.[0] || null })} /></label>
              <button type="submit" className="btn btn-primary" disabled={requestSubmitting}>
                {requestSubmitting ? "Sending request..." : "Send Custom Request"}
              </button>
              {requestError && <p className="field-error" role="alert">{requestError}</p>}
              {submitted && <p className="enquiry-feedback" role="status">Your custom request was sent. Track it in My Requests.</p>}
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

export default ArtisanProfile;
