import { Link } from "react-router-dom";
import { useNavigate } from "react-router-dom";
import { useState } from "react";
import { useAuth } from "../context/AuthContext";

function ProductCard({ product }) {
  const navigate = useNavigate();
  const { profile, wishlistIds, toggleWishlist } = useAuth();
  const [wishlistBusy, setWishlistBusy] = useState(false);
  const [wishlistError, setWishlistError] = useState("");
  const wishlisted = wishlistIds?.has(product.id) || false;

  const handleWishlist = async () => {
    setWishlistError("");
    if (!profile) {
      navigate("/login");
      return;
    }
    if (profile.role !== "BUYER") {
      setWishlistError("Wishlist is available for buyer accounts.");
      return;
    }
    if (wishlistBusy) return;

    setWishlistBusy(true);
    try {
      await toggleWishlist(product.id);
    } catch (error) {
      setWishlistError(error instanceof Error ? error.message : "Unable to update wishlist.");
    } finally {
      setWishlistBusy(false);
    }
  };

  return (
    <article className="product-card">
      <Link to={`/products/${product.id}`} className="product-image-wrap">
        <img src={product.image} alt={product.name} />
        {!product.available && <span className="sold-label">Made to order</span>}
      </Link>
      <button
        type="button"
        className={`wishlist-button ${wishlisted ? "active" : ""}`}
        aria-label={wishlisted ? "Remove from wishlist" : "Add to wishlist"}
        aria-pressed={wishlisted}
        disabled={wishlistBusy}
        onClick={handleWishlist}
        title={wishlistError || undefined}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8l1.1 1.1L12 21.3l7.8-7.8 1.1-1.1a5.5 5.5 0 0 0-.1-7.8Z"/></svg>
      </button>
      <div className="product-card-body">
        <p className="product-category">{product.category}</p>
        <Link to={`/products/${product.id}`} className="product-name">{product.name}</Link>
        <p className="product-artisan">by {product.artisan}</p>
        <div className="product-card-footer">
          <strong>₹{product.price.toLocaleString("en-IN")}</strong>
          <Link to={`/products/${product.id}`} className="text-link">View Product</Link>
        </div>
      </div>
    </article>
  );
}

export default ProductCard;
