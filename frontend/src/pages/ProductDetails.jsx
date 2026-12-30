
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import ProductCard from "../components/ProductCard";
import { useAuth } from "../context/AuthContext";
import { authenticatedFetch, readApiError } from "../api/auth";
import { API_BASE_URL } from "../api/config";

function ProductDetails() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { profile, authLoading, addToCart } = useAuth();
  const [product, setProduct] = useState(null);
  const [artisan, setArtisan] = useState(null);
  const [related, setRelated] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [quantity, setQuantity] = useState(1);
  const [added, setAdded] = useState(false);
  const [cartBusy, setCartBusy] = useState(false);
  const [cartError, setCartError] = useState("");
  const [activeImage, setActiveImage] = useState("");
  const [customisationOpen, setCustomisationOpen] = useState(false);
  const [customisationSent, setCustomisationSent] = useState(false);
  const [customisationSubmitting, setCustomisationSubmitting] = useState(false);
  const [customisationError, setCustomisationError] = useState("");
  const [customisationForm, setCustomisationForm] = useState({
    name: "",
    message: "",
  });

  useEffect(() => {
    let cancelled = false;

    async function loadProduct() {
      setLoading(true);
      setLoadError("");
      try {
        const [productResponse, categoriesResponse, artisansResponse, productsResponse] = await Promise.all([
          fetch(`/api/products/${id}/`),
          fetch("/api/products/categories/"),
          fetch("/api/users/artisans/"),
          fetch("/api/products/?page_size=20"),
        ]);

        if (!productResponse.ok) {
          if (productResponse.status === 404) throw new Error("This product could not be found.");
          throw new Error(`Product API request failed (${productResponse.status})`);
        }
        if (!categoriesResponse.ok) throw new Error(`Category API request failed (${categoriesResponse.status})`);
        if (!artisansResponse.ok) throw new Error(`Artisan API request failed (${artisansResponse.status})`);
        if (!productsResponse.ok) throw new Error(`Product list API request failed (${productsResponse.status})`);

        const [apiProduct, categories, publicArtisans, productsPage] = await Promise.all([
          productResponse.json(),
          categoriesResponse.json(),
          artisansResponse.json(),
          productsResponse.json(),
        ]);

        const categoryNames = new Map(
          (Array.isArray(categories) ? categories : []).map((category) => [category.id, category.name])
        );
        const artisanProfiles = new Map(
          (Array.isArray(publicArtisans) ? publicArtisans : []).map((artisanProfile) => [
            artisanProfile.id,
            artisanProfile,
          ])
        );
        const categoryName = categoryNames.get(apiProduct.category) || "";
        const categoryMap = {
          Jewellery: "Jewelry & Accessories",
          Crochet: "Clothing & Fabrics",
          Paintings: "Art & Stationery",
          Pottery: "Home & Living",
          "Home Decor": "Home & Living",
        };
        const displayCategory = categoryMap[categoryName] || categoryName;
        const artisanProfile = apiProduct.artisan ? artisanProfiles.get(apiProduct.artisan) : null;

        const resolveImage = (image) => {
          if (typeof image === "string" && image.trim()) {
            if (/^https?:\/\//i.test(image)) return image;
            if (image.startsWith("/")) return `${API_BASE_URL}${image}`;
          }
          return "/images/categories/home-and-living.jpg";
        };

        const normalizedProduct = {
          id: apiProduct.id,
          name: apiProduct.name,
          description: apiProduct.description,
          price: Number(apiProduct.price),
          available: Number(apiProduct.stock) > 0,
          stock: Number(apiProduct.stock),
          category: displayCategory,
          artisan: artisanProfile?.store_name?.trim() || artisanProfile?.username || "Independent artisan",
          artisanId: apiProduct.artisan,
          image: resolveImage(apiProduct.image),
          gallery: [resolveImage(apiProduct.image)],
        };

        const normalizedRelated = (Array.isArray(productsPage.results) ? productsPage.results : [])
          .filter((item) => item.id !== apiProduct.id)
          .slice(0, 4)
          .map((item) => {
            const itemCategoryName = categoryNames.get(item.category) || "";
            const itemArtisan = item.artisan ? artisanProfiles.get(item.artisan) : null;
            return {
              id: item.id,
              name: item.name,
              description: item.description,
              price: Number(item.price),
              available: Number(item.stock) > 0,
              stock: Number(item.stock),
              category: categoryMap[itemCategoryName] || itemCategoryName,
              artisan: itemArtisan?.store_name?.trim() || itemArtisan?.username || "Independent artisan",
              image: resolveImage(item.image),
            };
          });

        if (!cancelled) {
          setProduct(normalizedProduct);
          setArtisan(artisanProfile ? {
            id: artisanProfile.id,
            name: artisanProfile.store_name?.trim() || artisanProfile.username,
            location: artisanProfile.location,
            speciality: artisanProfile.craft_specialisation,
            bio: artisanProfile.bio,
            profilePhoto: resolveImage(artisanProfile.profile_photo),
          } : null);
          setRelated(normalizedRelated);
        }
      } catch (error) {
        if (!cancelled) setLoadError(error instanceof Error ? error.message : "Unable to load this product.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadProduct();
    return () => {
      cancelled = true;
    };
  }, [id]);

  if (loading) {
    return (
      <div className="detail-not-found">
        <p className="eyebrow">Loading product</p>
        <h1>Gathering this creation.</h1>
      </div>
    );
  }

  if (!product || loadError) {
    return (
      <div className="detail-not-found">
        <p className="eyebrow">404 · Product not found</p>
        <h1>This piece has wandered away.</h1>
        <p>{loadError || "The product you are looking for may be unavailable or no longer listed."}</p>
        <Link to="/products" className="btn btn-primary">Return to Shop</Link>
      </div>
    );
  }

  const productImage = product.image;
  const galleryImages = [productImage].filter(Boolean);
  const displayedImage = galleryImages.includes(activeImage) ? activeImage : galleryImages[0];

  const handleAddToCart = async () => {
    setCartError("");
    setAdded(false);
    if (!authLoading && !profile) {
      navigate("/login", { state: { from: `/products/${product.id}` } });
      return;
    }
    if (profile?.role !== "BUYER") {
      setCartError("Buyer account required to use the cart.");
      return;
    }
    if (cartBusy) return;

    setCartBusy(true);
    try {
      await addToCart(product.id, quantity);
      setAdded(true);
    } catch (error) {
      setCartError(error instanceof Error ? error.message : "Unable to add product to cart.");
    } finally {
      setCartBusy(false);
    }
  };

  const submitCustomisation = async (event) => {
    event.preventDefault();
    if (customisationSubmitting) return;
    setCustomisationError("");
    setCustomisationSent(false);
    if (!authLoading && !profile) {
      navigate("/login", { state: { from: `/products/${product.id}` } });
      return;
    }
    if (profile?.role !== "BUYER") {
      setCustomisationError("Buyer account required to send a customization request.");
      return;
    }
    if (!customisationForm.name.trim() || !customisationForm.message.trim()) {
      setCustomisationError("Name and message are required.");
      return;
    }
    if (!product.artisanId) {
      setCustomisationError("This product does not have an available artisan.");
      return;
    }

    setCustomisationSubmitting(true);
    try {
      const description = [
        `Customer: ${customisationForm.name.trim()}`,
        customisationForm.message.trim(),
        `Product: ${product.name} (product ID ${product.id})`,
      ].join("\n\n");
      const response = await authenticatedFetch("/api/users/custom-requests/", {
        method: "POST",
        body: JSON.stringify({
          artisan: product.artisanId,
          title: `Customization: ${product.name}`,
          description,
          quantity: 1,
        }),
      });
      if (!response.ok) throw new Error(await readApiError(response));
      setCustomisationSent(true);
      setCustomisationForm({ name: "", message: "" });
    } catch (error) {
      setCustomisationError(error instanceof Error ? error.message : "Unable to send customization request.");
    } finally {
      setCustomisationSubmitting(false);
    }
  };

  return (
    <div className="detail-page">
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <Link to="/">Home</Link><span>/</span><Link to="/products">Shop</Link><span>/</span><span>{product.name}</span>
      </nav>
      <section className="detail-grid">
        <div className="detail-gallery">
          <div className="detail-main-image"><img src={displayedImage} alt={product.name} /></div>
          {galleryImages.length > 1 && (
            <div className="detail-thumbnails">
              {galleryImages.map((image, index) => (
                <button
                  type="button"
                  className={displayedImage === image ? "active" : ""}
                  key={`${image}-${index}`}
                  onClick={() => setActiveImage(image)}
                  aria-label={`View image ${index + 1}`}
                  aria-pressed={displayedImage === image}
                >
                  <img src={image} alt="" />
                </button>
              ))}
            </div>
          )}
        </div>
        <div className="detail-info">
          <p className="eyebrow">{product.category}</p>
          <h1>{product.name}</h1>
          <p className="detail-price">₹{product.price.toLocaleString("en-IN")}</p>
          <p className="detail-description">{product.description}</p>
          <p className={`availability ${product.available ? "in-stock" : ""}`}><span></span>{product.available ? "Available to ship" : "Made to order · ships in 7–10 days"}</p>
          <div className="quantity-row">
            <label>Quantity</label>
            <div className="quantity-control"><button type="button" onClick={() => setQuantity((value) => Math.max(1, value - 1))} aria-label="Decrease quantity">−</button><span>{quantity}</span><button type="button" disabled={!product.stock || quantity >= product.stock} onClick={() => setQuantity((value) => Math.min(product.stock || 1, value + 1))} aria-label="Increase quantity">+</button></div>
          </div>
          <button type="button" className="btn btn-primary detail-cart" disabled={cartBusy || !product.available} onClick={handleAddToCart}>{cartBusy ? "Adding..." : added ? "Added to Cart" : "Add to Cart"}</button>
          {added && <p className="cart-feedback" role="status">{quantity} × {product.name} added to your cart.</p>}
          {cartError && <p className="field-error" role="alert">{cartError}</p>}
          <button type="button" className="customisation-button" onClick={() => { setCustomisationOpen((open) => !open); setCustomisationSent(false); }} aria-expanded={customisationOpen}>
            Request Customization
          </button>
          {customisationOpen && (
            <form className="customisation-form" onSubmit={submitCustomisation}>
              <label>
                Your name
                <input
                  required
                  name="name"
                  value={customisationForm.name}
                  onChange={(event) => setCustomisationForm({ ...customisationForm, name: event.target.value })}
                  placeholder="Enter your name"
                />
              </label>
              <label>
                Your message
                <textarea
                  required
                  name="message"
                  value={customisationForm.message}
                  onChange={(event) => setCustomisationForm({ ...customisationForm, message: event.target.value })}
                  placeholder="Tell the artisan what you would like changed..."
                />
              </label>
              <button type="submit" className="btn btn-primary" disabled={customisationSubmitting}>
                {customisationSubmitting ? "Sending..." : "Send Enquiry"}
              </button>
              {customisationError && <p className="field-error" role="alert">{customisationError}</p>}
              {customisationSent && <p className="cart-feedback" role="status">Customization request sent. It is now available in My Requests.</p>}
            </form>
          )}
        </div>
      </section>

      {artisan && (
        <section className="artisan-spotlight">
          <div className={`spotlight-photo ${artisan.profilePhoto ? "" : "artisan-profile-placeholder"}`}>
            {artisan.profilePhoto
              ? <img src={artisan.profilePhoto} alt={artisan.name} />
              : <span>{artisan.name?.charAt(0).toUpperCase()}</span>}
          </div>
          <div className="spotlight-copy">
            <p className="eyebrow">Meet the artisan</p>
            <h2>{artisan.name}</h2>
            <p className="spotlight-location">{artisan.location}</p>
            <p className="spotlight-speciality">{artisan.speciality}</p>
            <p className="spotlight-bio">{artisan.bio}</p>
            <Link to={`/artisans/${artisan.id}`} className="btn btn-primary">View Artisan Store</Link>
          </div>
        </section>
      )}

      <section className="related-section">
        <div className="section-heading"><div><p className="eyebrow">You may also like</p><h2>Related Creations</h2></div></div>
        <div className="product-grid related-grid">
          {related.map((item) => <ProductCard product={item} key={item.id} />)}
        </div>
      </section>
    </div>
  );
}

export default ProductDetails;
