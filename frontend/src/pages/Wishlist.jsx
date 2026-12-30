import { Link, Navigate } from "react-router-dom";
import { useState } from "react";
import { useAuth } from "../context/AuthContext";

import { API_BASE_URL } from "../api/config";

function resolveImage(image) {
  if (typeof image === "string" && image.trim()) {
    if (/^https?:\/\//i.test(image)) return image;
    if (image.startsWith("/")) return `${API_BASE_URL}${image}`;
  }
  return "/images/categories/home-and-living.jpg";
}

function Wishlist() {
  const {
    profile,
    authLoading,
    wishlistItems,
    wishlistLoading,
    wishlistError,
    toggleWishlist,
  } = useAuth();
  const [removingId, setRemovingId] = useState(null);
  const [removeError, setRemoveError] = useState("");

  if (!authLoading && !profile) {
    return <Navigate to="/login" replace />;
  }

  if (!authLoading && profile?.role !== "BUYER") {
    return <Navigate to="/products" replace />;
  }

  const removeItem = async (productId) => {
    if (removingId != null) return;
    setRemovingId(productId);
    setRemoveError("");
    try {
      await toggleWishlist(productId);
    } catch (error) {
      setRemoveError(error instanceof Error ? error.message : "Unable to remove item.");
    } finally {
      setRemovingId(null);
    }
  };

  return (
    <main className="wishlist-page">
      <header className="wishlist-header">
        <p className="eyebrow">Saved pieces</p>
        <h1>My Wishlist</h1>
        <p>Keep the handmade creations you would like to revisit.</p>
      </header>

      {(wishlistError || removeError) && (
        <p className="wishlist-feedback error" role="alert">{removeError || wishlistError}</p>
      )}

      {wishlistLoading ? (
        <div className="wishlist-empty">Loading your saved pieces...</div>
      ) : wishlistItems.length ? (
        <div className="wishlist-grid">
          {wishlistItems.map((item) => {
            const product = item.product;
            return (
              <article className="wishlist-card" key={item.id}>
                <Link to={`/products/${product.id}`} className="wishlist-image">
                  <img src={resolveImage(product.image)} alt={product.name} />
                </Link>
                <div className="wishlist-card-body">
                  <p className="product-category">{product.category_name || "Handmade"}</p>
                  <Link to={`/products/${product.id}`} className="wishlist-name">{product.name}</Link>
                  <p className="wishlist-artisan">by {product.artisan_name || "Independent artisan"}</p>
                  <div className="wishlist-card-footer">
                    <strong>₹{Number(product.price).toLocaleString("en-IN")}</strong>
                    <button
                      type="button"
                      className="wishlist-remove"
                      disabled={removingId === product.id}
                      onClick={() => removeItem(product.id)}
                    >
                      {removingId === product.id ? "Removing..." : "Remove"}
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      ) : (
        <div className="wishlist-empty">
          <p className="eyebrow">Your wishlist</p>
          <h2>No saved pieces yet</h2>
          <p>Explore the collection and tap a heart to save a creation.</p>
          <Link to="/products" className="btn btn-primary">Explore Collection</Link>
        </div>
      )}
    </main>
  );
}

export default Wishlist;
