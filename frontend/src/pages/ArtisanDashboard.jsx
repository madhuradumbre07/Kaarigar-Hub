import { useEffect, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { authenticatedFetch, readApiError } from "../api/auth";
import { useAuth } from "../context/AuthContext";
import ArtisanEarnings from "../components/ArtisanEarnings";
import { imageConfig } from "../data/imageConfig";
import { API_BASE_URL } from "../api/config";

const emptyForm = {
  name: "",
  category: "",
  description: "",
  price: "",
  stock: "",
  image: null,
};

const emptyStorefrontForm = {
  store_name: "",
  location: "",
  craft_specialisation: "",
  bio: "",
  story_heading: "",
  techniques: "",
  inspiration: "",
  profile_photo: null,
  cover_image: null,
  craft_image: null,
};

const fulfilmentStatuses = [
  "PENDING",
  "PROCESSING",
  "PACKED",
  "SHIPPED",
  "DELIVERED",
];

function formatOrderDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function formatOrderMoney(value, currency = "INR") {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return "—";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency,
    maximumFractionDigits: 2,
  }).format(amount);
}

function resolveImage(image) {
  if (typeof image === "string" && image.trim()) {
    if (/^https?:\/\//i.test(image)) return image;
    if (image.startsWith("/")) return `${API_BASE_URL}${image}`;
  }
  return imageConfig.categories["Home & Living"];
}

function ArtisanDashboard() {
  const { profile, authLoading, loadProfile } = useAuth();
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [deletingId, setDeletingId] = useState(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(emptyForm);
  const [storefrontForm, setStorefrontForm] = useState(emptyStorefrontForm);
  const [savingStorefront, setSavingStorefront] = useState(false);
  const [orders, setOrders] = useState([]);
  const [ordersLoading, setOrdersLoading] = useState(true);
  const [updatingItemId, setUpdatingItemId] = useState(null);

  const loadProducts = async () => {
    setLoading(true);
    setError("");
    try {
      let nextUrl = "/api/products/";
      const ownProducts = [];

      while (nextUrl) {
        const response = await authenticatedFetch(nextUrl);
        if (!response.ok) throw new Error(await readApiError(response));
        const page = await response.json();
        const results = Array.isArray(page.results) ? page.results : [];
        ownProducts.push(...results.filter((product) => product.artisan === profile.id));
        nextUrl = page.next
          ? new URL(page.next, window.location.origin).pathname +
            new URL(page.next, window.location.origin).search
          : null;
      }

      setProducts(ownProducts);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to load products.");
    } finally {
      setLoading(false);
    }
  };

  const loadOrders = async () => {
    setOrdersLoading(true);
    setError("");
    try {
      let nextUrl = "/api/payments/artisan/orders/";
      const artisanOrders = [];

      while (nextUrl) {
        const response = await authenticatedFetch(nextUrl);
        if (!response.ok) throw new Error(await readApiError(response));
        const page = await response.json();
        if (!Array.isArray(page.results)) {
          throw new Error("Artisan order response was invalid.");
        }
        artisanOrders.push(...page.results);
        nextUrl = page.next
          ? new URL(page.next, window.location.origin).pathname +
            new URL(page.next, window.location.origin).search
          : null;
      }

      setOrders(artisanOrders);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to load orders.");
    } finally {
      setOrdersLoading(false);
    }
  };

  useEffect(() => {
    if (authLoading || !profile || profile.role !== "ARTISAN") return;

    setStorefrontForm({
      store_name: profile.store_name || "",
      location: profile.location || "",
      craft_specialisation: profile.craft_specialisation || "",
      bio: profile.bio || "",
      story_heading: profile.story_heading || "",
      techniques: profile.techniques || "",
      inspiration: profile.inspiration || "",
      profile_photo: null,
      cover_image: null,
      craft_image: null,
    });

    let cancelled = false;

    async function loadCategories() {
      try {
        const response = await authenticatedFetch("/api/products/categories/");
        if (!response.ok) throw new Error(await readApiError(response));
        const data = await response.json();
        if (!cancelled) setCategories(Array.isArray(data) ? data : []);
      } catch (requestError) {
        if (!cancelled) {
          setError(requestError instanceof Error ? requestError.message : "Unable to load categories.");
        }
      }
    }

    loadCategories();
    loadProducts();
    loadOrders();
    return () => {
      cancelled = true;
    };
  }, [authLoading, profile]);

  if (!authLoading && !profile) {
    return <Navigate to="/login" replace />;
  }

  if (!authLoading && profile?.role !== "ARTISAN") {
    return <Navigate to="/products" replace />;
  }

  const openAddForm = () => {
    setEditingId(null);
    setForm(emptyForm);
    setError("");
    setSuccess("");
    setFormOpen(true);
  };

  const openEditForm = (product) => {
    setEditingId(product.id);
    setForm({
      name: product.name,
      category: String(product.category),
      description: product.description,
      price: String(product.price),
      stock: String(product.stock),
      image: null,
    });
    setError("");
    setSuccess("");
    setFormOpen(true);
  };

  const closeForm = () => {
    if (saving) return;
    setFormOpen(false);
    setEditingId(null);
    setForm(emptyForm);
  };

  const submitProduct = async (event) => {
    event.preventDefault();
    if (saving) return;

    setSaving(true);
    setError("");
    setSuccess("");

    try {
      const formData = new FormData();
      formData.append("name", form.name.trim());
      formData.append("category", form.category);
      formData.append("description", form.description.trim());
      formData.append("price", form.price);
      formData.append("stock", form.stock);
      if (form.image) formData.append("image", form.image);

      const url = editingId
        ? `/api/products/${editingId}/`
        : "/api/products/";
      const response = await authenticatedFetch(url, {
        method: editingId ? "PATCH" : "POST",
        body: formData,
      });

      if (!response.ok) throw new Error(await readApiError(response));

      setSuccess(editingId ? "Product updated successfully." : "Product added successfully.");
      setFormOpen(false);
      setEditingId(null);
      setForm(emptyForm);
      await loadProducts();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to save product.");
    } finally {
      setSaving(false);
    }
  };

  const deleteProduct = async (productId) => {
    if (!window.confirm("Delete this product? This action cannot be undone.")) return;

    setDeletingId(productId);
    setError("");
    setSuccess("");
    try {
      const response = await authenticatedFetch(`/api/products/${productId}/`, {
        method: "DELETE",
      });
      if (!response.ok) throw new Error(await readApiError(response));

      setSuccess("Product deleted successfully.");
      await loadProducts();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to delete product.");
    } finally {
      setDeletingId(null);
    }
  };

  const submitStorefront = async (event) => {
    event.preventDefault();
    if (savingStorefront) return;

    setSavingStorefront(true);
    setError("");
    setSuccess("");

    try {
      const formData = new FormData();
      [
        "store_name",
        "location",
        "craft_specialisation",
        "bio",
        "story_heading",
        "techniques",
        "inspiration",
      ].forEach((field) => {
        formData.append(field, storefrontForm[field]);
      });
      if (storefrontForm.profile_photo) {
        formData.append("profile_photo", storefrontForm.profile_photo);
      }
      if (storefrontForm.cover_image) {
        formData.append("cover_image", storefrontForm.cover_image);
      }
      if (storefrontForm.craft_image) {
        formData.append("craft_image", storefrontForm.craft_image);
      }

      const response = await authenticatedFetch("/api/users/profile/", {
        method: "PATCH",
        body: formData,
      });
      if (!response.ok) throw new Error(await readApiError(response));

      await loadProfile();
      setSuccess("Storefront details saved successfully.");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to save storefront.");
    } finally {
      setSavingStorefront(false);
    }
  };

  const updateFulfilmentStatus = async (orderId, itemId, fulfilmentStatus) => {
    if (updatingItemId) return;

    setUpdatingItemId(itemId);
    setError("");
    setSuccess("");
    try {
      const response = await authenticatedFetch(
        `/api/payments/artisan/orders/${orderId}/items/${itemId}/fulfilment/`,
        {
          method: "PATCH",
          body: JSON.stringify({ fulfilment_status: fulfilmentStatus }),
        },
      );
      if (!response.ok) throw new Error(await readApiError(response));
      const updatedOrder = await response.json();
      setOrders((currentOrders) =>
        currentOrders.map((order) => order.id === updatedOrder.id ? updatedOrder : order),
      );
      setSuccess("Fulfilment status updated successfully.");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to update fulfilment status.");
    } finally {
      setUpdatingItemId(null);
    }
  };

  return (
    <main className="artisan-dashboard">
      <header className="artisan-dashboard-header">
        <div>
          <p className="eyebrow">Artisan dashboard</p>
          <h1>My Products</h1>
        </div>
        <div className="artisan-dashboard-header-actions">
          <Link to="/artisan/requests" className="btn btn-light">Incoming Requests</Link>
          <button type="button" className="btn btn-primary" onClick={openAddForm}>
            Add Product
          </button>
        </div>
      </header>

      {error && <p className="dashboard-feedback error" role="alert">{error}</p>}
      {success && <p className="dashboard-feedback success" role="status">{success}</p>}

      <ArtisanEarnings />

      <section className="artisan-orders-panel" aria-labelledby="artisan-orders-title">
        <div className="artisan-orders-heading">
          <div>
            <p className="eyebrow">Marketplace sales</p>
            <h2 id="artisan-orders-title">My Orders</h2>
          </div>
          <span>{orders.length} order{orders.length === 1 ? "" : "s"}</span>
        </div>

        {ordersLoading ? (
          <div className="dashboard-empty artisan-orders-empty" role="status">
            Loading your orders...
          </div>
        ) : orders.length ? (
          <div className="artisan-orders-list">
            {orders.map((order) => (
              <article className="artisan-order-card" key={order.id}>
                <div className="artisan-order-card-heading">
                  <div>
                    <p className="eyebrow">Order #{order.id}</p>
                    <span>{formatOrderDate(order.created_at)}</span>
                  </div>
                  <span className={`artisan-order-payment-status artisan-order-payment-status-${String(order.status).toLowerCase()}`}>
                    {String(order.status).replaceAll("_", " ").toLowerCase()}
                  </span>
                </div>

                <div className="artisan-order-items">
                  {order.items.map((item) => (
                    <article className="artisan-order-item" key={item.id}>
                      <div className="artisan-order-item-details">
                        <h3>{item.product_name}</h3>
                        <p>{item.quantity} × {formatOrderMoney(item.unit_price, order.currency)}</p>
                        <strong>{formatOrderMoney(item.gross_amount, order.currency)}</strong>
                      </div>
                      <label className="artisan-order-status-control">
                        Fulfilment status
                        <select
                          value={item.fulfilment_status}
                          disabled={updatingItemId === item.id || order.status !== "PAID"}
                          onChange={(event) =>
                            updateFulfilmentStatus(order.id, item.id, event.target.value)
                          }
                        >
                          {fulfilmentStatuses.map((status) => (
                            <option value={status} key={status}>
                              {status.charAt(0) + status.slice(1).toLowerCase()}
                            </option>
                          ))}
                        </select>
                      </label>
                    </article>
                  ))}
                </div>
              </article>
            ))}
          </div>
        ) : (
          <div className="dashboard-empty artisan-orders-empty">
            <p className="eyebrow">Customer orders</p>
            <h2>No orders containing your products yet</h2>
            <p>When a customer purchases your handmade pieces, their fulfilment details will appear here.</p>
          </div>
        )}
      </section>

      <section className="storefront-editor" aria-labelledby="storefront-editor-title">
        <div className="storefront-editor-heading">
          <div>
            <p className="eyebrow">Public storefront</p>
            <h2 id="storefront-editor-title">Edit Storefront</h2>
          </div>
          {profile.id && (
            <Link className="btn btn-light" to={`/artisans/${profile.id}`} target="_blank">
              Preview storefront
            </Link>
          )}
        </div>

        <form className="dashboard-storefront-form" onSubmit={submitStorefront}>
          <label>
            Shop name
            <input value={storefrontForm.store_name} onChange={(event) => setStorefrontForm({ ...storefrontForm, store_name: event.target.value })} required />
          </label>
          <label>
            Location
            <input value={storefrontForm.location} onChange={(event) => setStorefrontForm({ ...storefrontForm, location: event.target.value })} />
          </label>
          <label>
            Craft specialisation
            <input value={storefrontForm.craft_specialisation} onChange={(event) => setStorefrontForm({ ...storefrontForm, craft_specialisation: event.target.value })} />
          </label>
          <label className="dashboard-storefront-wide">
            Personal craft introduction
            <textarea value={storefrontForm.bio} onChange={(event) => setStorefrontForm({ ...storefrontForm, bio: event.target.value })} />
          </label>
          <label>
            Behind the Craft heading
            <input value={storefrontForm.story_heading} onChange={(event) => setStorefrontForm({ ...storefrontForm, story_heading: event.target.value })} />
          </label>
          <label>
            Techniques used
            <textarea value={storefrontForm.techniques} onChange={(event) => setStorefrontForm({ ...storefrontForm, techniques: event.target.value })} />
          </label>
          <label>
            What inspires your work
            <textarea value={storefrontForm.inspiration} onChange={(event) => setStorefrontForm({ ...storefrontForm, inspiration: event.target.value })} />
          </label>
          <label>
            Profile photograph
            <input type="file" accept="image/*" onChange={(event) => setStorefrontForm({ ...storefrontForm, profile_photo: event.target.files?.[0] || null })} />
          </label>
          <label>
            Storefront cover image
            <input type="file" accept="image/*" onChange={(event) => setStorefrontForm({ ...storefrontForm, cover_image: event.target.files?.[0] || null })} />
          </label>
          <label>
            Craft photograph
            <input type="file" accept="image/*" onChange={(event) => setStorefrontForm({ ...storefrontForm, craft_image: event.target.files?.[0] || null })} />
          </label>
          <button type="submit" className="btn btn-primary dashboard-storefront-submit" disabled={savingStorefront}>
            {savingStorefront ? "Saving storefront..." : "Save storefront"}
          </button>
        </form>
      </section>

      {loading ? (
        <div className="dashboard-empty">Loading your products...</div>
      ) : products.length ? (
        <div className="dashboard-product-grid">
          {products.map((product) => (
            <article className="dashboard-product-card" key={product.id}>
              <img
                className="dashboard-product-image"
                src={resolveImage(product.image)}
                alt={product.name}
              />
              <div className="dashboard-product-body">
                <p className="product-category">
                  {categories.find((category) => category.id === product.category)?.name || "Category"}
                </p>
                <h2>{product.name}</h2>
                <p className="dashboard-product-description">{product.description}</p>
                <div className="dashboard-product-meta">
                  <strong>₹{Number(product.price).toLocaleString("en-IN")}</strong>
                  <span>Stock: {product.stock}</span>
                </div>
                <div className="dashboard-product-actions">
                  <button type="button" className="btn btn-light" onClick={() => openEditForm(product)}>
                    Edit
                  </button>
                  <button
                    type="button"
                    className="dashboard-delete-button"
                    disabled={deletingId === product.id}
                    onClick={() => deleteProduct(product.id)}
                  >
                    {deletingId === product.id ? "Deleting..." : "Delete"}
                  </button>
                </div>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <div className="dashboard-empty">
          <p className="eyebrow">Your collection</p>
          <h2>No products have been added yet</h2>
          <p>Add your first handmade piece to begin your collection.</p>
          <button type="button" className="btn btn-primary" onClick={openAddForm}>
            Add Product
          </button>
        </div>
      )}

      {formOpen && (
        <div
          className="dashboard-modal-backdrop"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) closeForm();
          }}
        >
          <div className="dashboard-modal" role="dialog" aria-modal="true" aria-labelledby="product-form-title">
            <button type="button" className="dashboard-modal-close" onClick={closeForm} aria-label="Close product form">
              ×
            </button>
            <p className="eyebrow">{editingId ? "Edit product" : "New handmade piece"}</p>
            <h2 id="product-form-title">{editingId ? "Update product" : "Add product"}</h2>

            <form className="dashboard-product-form" onSubmit={submitProduct}>
              <label>
                Product name
                <input
                  value={form.name}
                  onChange={(event) => setForm({ ...form, name: event.target.value })}
                  required
                />
              </label>
              <label>
                Category
                <select
                  value={form.category}
                  onChange={(event) => setForm({ ...form, category: event.target.value })}
                  required
                >
                  <option value="">Select a category</option>
                  {categories.map((category) => (
                    <option value={category.id} key={category.id}>{category.name}</option>
                  ))}
                </select>
              </label>
              <label>
                Description
                <textarea
                  value={form.description}
                  onChange={(event) => setForm({ ...form, description: event.target.value })}
                  required
                />
              </label>
              <label>
                Price (₹)
                <input
                  type="number"
                  min="0.01"
                  step="0.01"
                  value={form.price}
                  onChange={(event) => setForm({ ...form, price: event.target.value })}
                  required
                />
              </label>
              <label>
                Stock quantity
                <input
                  type="number"
                  min="0"
                  step="1"
                  value={form.stock}
                  onChange={(event) => setForm({ ...form, stock: event.target.value })}
                  required
                />
              </label>
              <label>
                Product image
                <input
                  type="file"
                  accept="image/*"
                  onChange={(event) => setForm({ ...form, image: event.target.files?.[0] || null })}
                />
              </label>

              {error && <p className="field-error" role="alert">{error}</p>}
              <button type="submit" className="btn btn-primary" disabled={saving}>
                {saving ? "Saving..." : editingId ? "Save changes" : "Add product"}
              </button>
            </form>
          </div>
        </div>
      )}
    </main>
  );
}

export default ArtisanDashboard;
