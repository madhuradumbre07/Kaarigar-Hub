import { useEffect, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { authenticatedFetch, readApiError } from "../api/auth";
import { useAuth } from "../context/AuthContext";

const sections = [
  ["overview", "Overview"],
  ["users", "Users"],
  ["products", "Products"],
  ["orders", "Orders"],
  ["payments", "Payments"],
  ["payouts", "Payout management"],
  ["refunds", "Refunds"],
  ["requests", "Custom requests"],
];

const filtersBySection = {
  orders: ["PENDING_PAYMENT", "PAID", "PAYMENT_REVIEW", "EXPIRED", "REFUND_PENDING", "PARTIALLY_REFUNDED", "REFUNDED", "CANCELLED"],
  payments: ["CREATED", "AUTHORIZED", "CAPTURED", "FAILED", "REFUNDED"],
  refunds: ["PENDING", "PROCESSED", "FAILED"],
  requests: ["PENDING", "ACCEPTED", "DECLINED", "COMPLETED"],
};

const statCards = [
  ["buyers", "Buyers", "users"],
  ["artisans", "Artisans", "users"],
  ["products", "Products", "products"],
  ["categories", "Categories", "products"],
  ["orders", "Orders", "orders"],
  ["payments", "Payments", "payments"],
  ["simulated_payouts", "Simulated payouts", "payouts"],
  ["refunds", "Refunds", "refunds"],
  ["custom_requests", "Custom requests", "requests"],
];

function formatMoney(value, currency = "INR") {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return "—";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency,
    maximumFractionDigits: 2,
  }).format(amount);
}

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function StatusBadge({ status }) {
  const label = String(status || "UNKNOWN").replaceAll("_", " ").toLowerCase();
  return <span className={`admin-status admin-status-${String(status || "unknown").toLowerCase()}`}>{label}</span>;
}

function RefundDialog({ order, onClose, onCreated }) {
  const [amount, setAmount] = useState(String(order.refundable_amount));
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const submitRefund = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const idempotencyKey = globalThis.crypto?.randomUUID?.()
        || `refund-${Date.now()}-${Math.random().toString(16).slice(2)}`;
      const response = await authenticatedFetch(`/api/payments/orders/${order.id}/refunds/`, {
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body: JSON.stringify({ amount, reason }),
      });
      if (!response.ok) throw new Error(await readApiError(response));
      await response.json();
      onCreated();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to submit refund.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="admin-modal-backdrop" role="presentation" onMouseDown={(event) => {
      if (event.target === event.currentTarget && !saving) onClose();
    }}>
      <section className="admin-modal" role="dialog" aria-modal="true" aria-labelledby="refund-dialog-title">
        <button type="button" className="admin-modal-close" onClick={onClose} aria-label="Close refund form">×</button>
        <p className="eyebrow">Refund · {order.reference}</p>
        <h2 id="refund-dialog-title">Create a refund</h2>
        <p className="admin-modal-warning">
          Submitting this form calls the payment provider and may initiate a real refund. Confirm the amount before continuing.
        </p>
        {error && <p className="dashboard-feedback error" role="alert">{error}</p>}
        <form className="admin-refund-form" onSubmit={submitRefund}>
          <label>
            Refund amount ({order.currency})
            <input
              type="number"
              min="0.01"
              max={order.refundable_amount}
              step="0.01"
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
              required
            />
            <small>Remaining refundable amount: {formatMoney(order.refundable_amount, order.currency)}</small>
          </label>
          <label>
            Reason
            <textarea maxLength="255" value={reason} onChange={(event) => setReason(event.target.value)} />
          </label>
          <div className="admin-modal-actions">
            <button type="button" className="btn btn-light" onClick={onClose} disabled={saving}>Cancel</button>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? "Submitting..." : "Submit refund"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}

function AdminDashboard() {
  const { profile, authLoading } = useAuth();
  const navigate = useNavigate();
  const isAdmin = profile?.is_staff === true;
  const [section, setSection] = useState("overview");
  const [stats, setStats] = useState(null);
  const [rows, setRows] = useState([]);
  const [categories, setCategories] = useState([]);
  const [page, setPage] = useState(1);
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null });
  const [search, setSearch] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [reloadKey, setReloadKey] = useState(0);
  const [refundOrder, setRefundOrder] = useState(null);

  useEffect(() => {
    if (authLoading || !isAdmin) return undefined;
    let cancelled = false;

    async function loadSection() {
      setLoading(true);
      setError("");
      const params = new URLSearchParams({ section, page: String(page) });
      if (appliedSearch) params.set("search", appliedSearch);
      if (roleFilter) params.set("role", roleFilter);
      if (statusFilter) params.set("status", statusFilter);
      try {
        const response = await authenticatedFetch(`/api/admin/dashboard/?${params.toString()}`);
        if (!response.ok) throw new Error(await readApiError(response));
        const data = await response.json();
        if (cancelled) return;
        if (section === "overview") {
          setStats(data.stats);
          setRows([]);
          setCategories([]);
        } else {
          if (!Array.isArray(data.results)) throw new Error("Dashboard list response was invalid.");
          setRows(data.results);
          setCategories(Array.isArray(data.categories) ? data.categories : []);
          setPageInfo({ count: data.count, next: data.next, previous: data.previous });
        }
      } catch (requestError) {
        if (!cancelled) {
          setError(requestError instanceof Error ? requestError.message : "Unable to load dashboard data.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadSection();
    return () => {
      cancelled = true;
    };
  }, [authLoading, isAdmin, section, page, appliedSearch, roleFilter, statusFilter, reloadKey]);

  if (authLoading) {
    return <main className="admin-dashboard"><div className="dashboard-empty" role="status">Checking access...</div></main>;
  }
  if (!profile) return <Navigate to="/login" replace />;
  if (!isAdmin) return <Navigate to="/products" replace />;

  const chooseSection = (nextSection) => {
    if (nextSection === "payouts") {
      navigate("/admin/payouts");
      return;
    }
    setNotice("");
    setSection(nextSection);
    setPage(1);
    setRoleFilter("");
    setStatusFilter("");
    setSearch("");
    setAppliedSearch("");
  };

  const handleRefundCreated = () => {
    setRefundOrder(null);
    setNotice("Refund request submitted. Its final status will update when the payment provider confirms it.");
    setReloadKey((value) => value + 1);
  };

  const renderUsers = () => (
    <div className="admin-table-wrap">
      <table className="admin-table">
        <thead><tr><th>Account</th><th>Email</th><th>Type</th><th>Store</th><th>Access</th><th>Joined</th></tr></thead>
        <tbody>{rows.map((user) => (
          <tr key={user.id}>
            <th scope="row">{user.username}</th><td>{user.email || "—"}</td><td>{user.role}</td>
            <td>{user.store_name || "—"}</td><td><StatusBadge status={user.is_active ? "ACTIVE" : "INACTIVE"} /></td>
            <td>{formatDate(user.joined_at)}</td>
          </tr>
        ))}</tbody>
      </table>
      <p className="admin-section-note">Account actions are not available through the current account-management API.</p>
    </div>
  );

  const renderProducts = () => (
    <>
      {categories.length > 0 && (
        <div className="admin-category-list" aria-label="Product categories">
          <span>Categories</span>
          {categories.map((category) => <span className="admin-category-chip" key={category.id}>{category.name}</span>)}
        </div>
      )}
      <div className="admin-table-wrap">
        <table className="admin-table">
          <thead><tr><th>Product</th><th>Artisan</th><th>Category</th><th>Price</th><th>Stock</th><th>Listing</th></tr></thead>
          <tbody>{rows.map((product) => (
            <tr key={product.id}>
              <th scope="row">{product.name}</th><td>{product.artisan_name}</td><td>{product.category_name}</td>
              <td>{formatMoney(product.price)}</td><td>{product.stock}</td>
              <td><StatusBadge status={product.listing_status} /> <small>{product.availability.replaceAll("_", " ").toLowerCase()}</small></td>
            </tr>
          ))}</tbody>
        </table>
        <p className="admin-section-note">Listings are read-only here; product moderation status is not modeled separately.</p>
      </div>
    </>
  );

  const renderOrders = () => (
    <div className="admin-table-wrap">
      <table className="admin-table">
        <thead><tr><th>Order</th><th>Buyer</th><th>Items</th><th>Status</th><th>Total</th><th>Created</th><th>Refund</th></tr></thead>
        <tbody>{rows.map((order) => (
          <tr key={order.id}>
            <th scope="row">{order.reference}</th><td>{order.buyer_name}</td>
            <td><details className="admin-order-items">
              <summary>{order.items.length} item{order.items.length === 1 ? "" : "s"}</summary>
              <ul>{order.items.map((item, index) => (
                <li key={`${order.id}-${index}`}>
                  {item.product_name} · {item.quantity} × {formatMoney(item.unit_price, order.currency)}
                  <small>Artisan: {item.artisan_name || "Unassigned"}</small>
                </li>
              ))}</ul>
            </details></td>
            <td><StatusBadge status={order.status} /></td>
            <td>{formatMoney(order.total_amount, order.currency)}</td><td>{formatDate(order.created_at)}</td>
            <td>{order.has_captured_payment && Number(order.refundable_amount) > 0
              ? <button type="button" className="admin-text-button" onClick={() => setRefundOrder(order)}>Create refund</button>
              : "—"}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );

  const renderPayments = () => (
    <div className="admin-table-wrap">
      <table className="admin-table">
        <thead><tr><th>Transaction</th><th>Order</th><th>Buyer</th><th>Status</th><th>Method</th><th>Amount</th><th>Date</th></tr></thead>
        <tbody>{rows.map((payment) => (
          <tr key={payment.id}>
            <th scope="row">{payment.transaction_id}</th><td>{payment.order_reference}</td><td>{payment.buyer_name}</td>
            <td><StatusBadge status={payment.status} /></td><td>{payment.method || "—"}</td>
            <td>{formatMoney(payment.amount, payment.currency)}</td><td>{formatDate(payment.created_at)}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );

  const renderRefunds = () => (
    <div className="admin-table-wrap">
      <table className="admin-table">
        <thead><tr><th>Order</th><th>Refund transaction</th><th>Status</th><th>Amount</th><th>Reason</th><th>Created</th></tr></thead>
        <tbody>{rows.map((refund) => (
          <tr key={refund.id}>
            <th scope="row">{refund.order_reference}</th><td>{refund.transaction_id || "Pending provider ID"}</td>
            <td><StatusBadge status={refund.status} /></td><td>{formatMoney(refund.amount)}</td>
            <td>{refund.reason || "—"}</td><td>{formatDate(refund.created_at)}</td>
          </tr>
        ))}</tbody>
      </table>
      <p className="admin-section-note">New refunds can be submitted from eligible orders. Refund requests may initiate a real provider refund.</p>
    </div>
  );

  const renderRequests = () => (
    <div className="admin-table-wrap">
      <table className="admin-table">
        <thead><tr><th>Request</th><th>Buyer</th><th>Artisan</th><th>Status</th><th>Quantity</th><th>Budget</th><th>Updated</th></tr></thead>
        <tbody>{rows.map((request) => (
          <tr key={request.id}>
            <th scope="row"><details className="admin-order-items">
              <summary>{request.title}</summary>
              <p>{request.description}</p>
              {request.occasion && <small>Occasion: {request.occasion}</small>}
            </details></th>
            <td>{request.buyer_name}</td><td>{request.artisan_name}</td><td><StatusBadge status={request.status} /></td>
            <td>{request.quantity}</td><td>{request.preferred_budget ? formatMoney(request.preferred_budget) : "Not specified"}</td>
            <td>{formatDate(request.updated_at)}</td>
          </tr>
        ))}</tbody>
      </table>
      <p className="admin-section-note">Custom-request statuses can only be changed by the assigned artisan.</p>
    </div>
  );

  const currentLabel = sections.find(([key]) => key === section)?.[1] || "Overview";

  return (
    <main className="admin-dashboard">
      <header className="admin-dashboard-header">
        <div>
          <p className="eyebrow">Kaarigar Hub · Administration</p>
          <h1>Marketplace control room</h1>
          <p>Good to see you, {profile.username}. Review marketplace activity and account health.</p>
        </div>
        <button type="button" className="btn btn-light" onClick={() => setReloadKey((value) => value + 1)} disabled={loading}>
          {loading ? "Loading..." : "Refresh"}
        </button>
      </header>

      <div className="admin-dashboard-layout">
        <nav className="admin-sidebar" aria-label="Admin dashboard sections">
          <p className="eyebrow">Workspace</p>
          {sections.map(([key, label]) => (
            <button
              type="button"
              key={key}
              className={section === key ? "active" : ""}
              aria-current={section === key ? "page" : undefined}
              onClick={() => chooseSection(key)}
            >
              <span>{label}</span>{key === "payouts" && <span className="admin-nav-arrow" aria-hidden="true">↗</span>}
            </button>
          ))}
          <p className="admin-sidebar-note">Staff access · Read-only unless an existing API supports an action.</p>
        </nav>

        <section className="admin-dashboard-content" aria-labelledby="admin-section-title">
          <div className="admin-content-heading">
            <div>
              <p className="eyebrow">Marketplace overview</p>
              <h2 id="admin-section-title">{section === "overview" ? "At a glance" : currentLabel}</h2>
            </div>
            {section === "overview" && <span className="admin-live-label"><i /> Live data</span>}
          </div>

          {error && <p className="dashboard-feedback error" role="alert">{error}</p>}
          {notice && <p className="dashboard-feedback success" role="status">{notice}</p>}

          {section === "overview" && !loading && !error && stats && (
            <>
              <div className="admin-stats-grid">
                {statCards.map(([key, label, target]) => (
                  <button type="button" className="admin-stat-card" key={key} onClick={() => chooseSection(target)}>
                    <span>{label}</span><strong>{stats[key]}</strong><small>Current total</small>
                  </button>
                ))}
              </div>
              <aside className="payout-simulation-notice" role="note">
                Simulated payout totals count tracking records only. They are not bank transfers or confirmed settlements.
              </aside>
            </>
          )}

          {section !== "overview" && section !== "payouts" && (
            <div className="admin-list-toolbar">
              <form className="admin-search-form" onSubmit={(event) => {
                event.preventDefault();
                setPage(1);
                setAppliedSearch(search.trim());
              }}>
                <label className="admin-sr-only" htmlFor="admin-search">Search {currentLabel.toLowerCase()}</label>
                <input id="admin-search" type="search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder={`Search ${currentLabel.toLowerCase()}...`} />
                <button type="submit" className="btn btn-light">Search</button>
              </form>
              {section === "users" && (
                <label className="admin-filter">
                  Account type
                  <select value={roleFilter} onChange={(event) => { setRoleFilter(event.target.value); setPage(1); }}>
                    <option value="">All accounts</option><option value="BUYER">Buyers</option><option value="ARTISAN">Artisans</option>
                  </select>
                </label>
              )}
              {filtersBySection[section] && (
                <label className="admin-filter">
                  Status
                  <select value={statusFilter} onChange={(event) => { setStatusFilter(event.target.value); setPage(1); }}>
                    <option value="">All statuses</option>
                    {filtersBySection[section].map((value) => <option value={value} key={value}>{value.replaceAll("_", " ")}</option>)}
                  </select>
                </label>
              )}
              <span className="admin-record-count">{pageInfo.count} records</span>
            </div>
          )}

          {loading ? (
            <div className="dashboard-empty" role="status">Loading {currentLabel.toLowerCase()}...</div>
          ) : !error && section !== "overview" && rows.length === 0 ? (
            <div className="dashboard-empty"><h2>No records found</h2><p>There is no data for this section or filter yet.</p></div>
          ) : !error && section !== "overview" && section !== "payouts" && (
            <>
              {section === "users" && renderUsers()}
              {section === "products" && renderProducts()}
              {section === "orders" && renderOrders()}
              {section === "payments" && renderPayments()}
              {section === "refunds" && renderRefunds()}
              {section === "requests" && renderRequests()}
              <div className="admin-pagination">
                <button type="button" className="btn btn-light" disabled={!pageInfo.previous} onClick={() => setPage((value) => Math.max(1, value - 1))}>Previous</button>
                <span>Page {page} · {pageInfo.count} total</span>
                <button type="button" className="btn btn-light" disabled={!pageInfo.next} onClick={() => setPage((value) => value + 1)}>Next</button>
              </div>
            </>
          )}
        </section>
      </div>

      {refundOrder && <RefundDialog order={refundOrder} onClose={() => setRefundOrder(null)} onCreated={handleRefundCreated} />}
    </main>
  );
}

export default AdminDashboard;
