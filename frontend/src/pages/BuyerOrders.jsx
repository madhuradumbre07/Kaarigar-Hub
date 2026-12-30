import { useEffect, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import { authenticatedFetch, readApiError } from "../api/auth";
import { useAuth } from "../context/AuthContext";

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
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function OrderStatus({ value }) {
  const status = String(value || "UNKNOWN");
  return (
    <span className={`buyer-order-status buyer-order-status-${status.toLowerCase()}`}>
      {status.replaceAll("_", " ").toLowerCase()}
    </span>
  );
}

function FulfilmentStatus({ value }) {
  const status = String(value || "PENDING");
  return (
    <span className={`buyer-fulfilment-status buyer-fulfilment-status-${status.toLowerCase()}`}>
      {status.replaceAll("_", " ").toLowerCase()}
    </span>
  );
}

function BuyerOrders() {
  const { orderId } = useParams();
  const { profile, authLoading } = useAuth();
  const [orders, setOrders] = useState([]);
  const [order, setOrder] = useState(null);
  const [page, setPage] = useState(1);
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retryKey, setRetryKey] = useState(0);
  const [cancelBusy, setCancelBusy] = useState(false);
  const [cancelError, setCancelError] = useState("");

  useEffect(() => {
    if (authLoading || !profile || profile.role !== "BUYER") return undefined;
    let cancelled = false;

    async function loadOrders() {
      setLoading(true);
      setError("");
      try {
        const url = orderId
          ? `/api/payments/orders/${orderId}/`
          : `/api/payments/orders/?page=${page}`;
        const response = await authenticatedFetch(url);
        if (!response.ok) throw new Error(await readApiError(response));
        const data = await response.json();
        if (cancelled) return;

        if (orderId) {
          setOrder(data);
        } else {
          if (!Array.isArray(data.results)) throw new Error("Order history response was invalid.");
          setOrders(data.results);
          setPageInfo({ count: data.count, next: data.next, previous: data.previous });
        }
      } catch (requestError) {
        if (!cancelled) {
          setError(requestError instanceof Error ? requestError.message : "Unable to load orders.");
          setOrder(null);
          setOrders([]);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadOrders();
    return () => {
      cancelled = true;
    };
  }, [authLoading, profile, orderId, page, retryKey]);

  const cancelPendingOrder = async () => {
    if (!order || cancelBusy) return;
    setCancelBusy(true);
    setCancelError("");
    try {
      const response = await authenticatedFetch(
        `/api/payments/orders/${order.id}/cancel/`,
        { method: "POST" },
      );
      if (!response.ok) throw new Error(await readApiError(response));
      setOrder(await response.json());
    } catch (requestError) {
      setCancelError(requestError instanceof Error ? requestError.message : "Unable to cancel this order.");
    } finally {
      setCancelBusy(false);
    }
  };

  if (authLoading) {
    return <main className="buyer-orders-page"><div className="dashboard-empty" role="status">Checking your account...</div></main>;
  }
  if (!profile) return <Navigate to="/login" replace />;
  if (profile.role !== "BUYER") return <Navigate to="/products" replace />;

  if (orderId) {
    return (
      <main className="buyer-orders-page">
        <Link className="buyer-orders-back" to="/my-orders">← Back to my orders</Link>
        {loading ? (
          <div className="dashboard-empty" role="status">Loading order details...</div>
        ) : error || !order ? (
          <div className="dashboard-empty">
            <p className="eyebrow">Order unavailable</p>
            <h1>We could not load this order.</h1>
            <p>{error || "This order may not exist or may belong to another account."}</p>
            <Link to="/my-orders" className="btn btn-primary">Return to my orders</Link>
          </div>
        ) : (
          <>
            <header className="buyer-orders-header buyer-order-detail-header">
              <div>
                <p className="eyebrow">Order #{order.id}</p>
                <h1>Order details</h1>
                <p>Placed {formatDate(order.created_at)}</p>
              </div>
              <div className="buyer-order-detail-statuses">
                <OrderStatus value={order.status} />
                {order.fulfilment_status && (
                  <div>
                    <span className="buyer-order-tracking-label">Tracking</span>
                    <FulfilmentStatus value={order.fulfilment_status} />
                  </div>
                )}
                {order.status === "PENDING_PAYMENT" && (
                  <button
                    type="button"
                    className="buyer-order-cancel"
                    onClick={cancelPendingOrder}
                    disabled={cancelBusy}
                  >
                    {cancelBusy ? "Cancelling..." : "Cancel order"}
                  </button>
                )}
              </div>
            </header>
            {cancelError && <p className="dashboard-feedback error" role="alert">{cancelError}</p>}

            <section className="buyer-order-panel" aria-labelledby="purchased-items-title">
              <div className="buyer-order-panel-heading">
                <div>
                  <p className="eyebrow">Your purchase</p>
                  <h2 id="purchased-items-title">Items in this order</h2>
                </div>
                <span>{order.items.length} item{order.items.length === 1 ? "" : "s"}</span>
              </div>
              <div className="buyer-order-items">
                {order.items.map((item, index) => (
                  <article className="buyer-order-item" key={`${order.id}-${index}`}>
                    <div>
                      <h3>{item.product_name}</h3>
                      <p>Artisan: {item.artisan_name || "Independent artisan"}</p>
                      <p>{item.quantity} × {formatMoney(item.unit_price, order.currency)}</p>
                      <div className="buyer-item-fulfilment">
                        <span>Fulfilment</span>
                        <FulfilmentStatus value={item.fulfilment_status} />
                      </div>
                      {Array.isArray(item.fulfilment_history) && item.fulfilment_history.length > 0 && (
                        <details className="buyer-fulfilment-history">
                          <summary>Status history</summary>
                          <ul>
                            {item.fulfilment_history.map((history, historyIndex) => (
                              <li key={`${item.product_id || item.product_name}-${historyIndex}`}>
                                <FulfilmentStatus value={history.status} />
                                <time dateTime={history.changed_at}>{formatDate(history.changed_at)}</time>
                              </li>
                            ))}
                          </ul>
                        </details>
                      )}
                    </div>
                    <strong>{formatMoney(item.gross_amount, order.currency)}</strong>
                  </article>
                ))}
                {order.items.length === 0 && <p className="buyer-orders-note">No item details are available for this order.</p>}
              </div>
              <dl className="buyer-order-totals">
                <div><dt>Subtotal</dt><dd>{formatMoney(order.subtotal, order.currency)}</dd></div>
                <div className="buyer-order-total"><dt>Order total</dt><dd>{formatMoney(order.total_amount, order.currency)}</dd></div>
              </dl>
            </section>

            <section className="buyer-order-panel" aria-labelledby="payment-status-title">
              <div className="buyer-order-panel-heading">
                <div>
                  <p className="eyebrow">Payment</p>
                  <h2 id="payment-status-title">Payment status</h2>
                </div>
              </div>
              {order.payments.length ? (
                <div className="buyer-payment-list">
                  {order.payments.map((payment, index) => (
                    <article className="buyer-payment-row" key={`${order.id}-payment-${index}`}>
                      <div>
                        <OrderStatus value={payment.status} />
                        <p>{payment.method ? `${payment.method.toUpperCase()} · ` : ""}{formatDate(payment.created_at)}</p>
                      </div>
                      <strong>{formatMoney(payment.amount, payment.currency || order.currency)}</strong>
                    </article>
                  ))}
                </div>
              ) : (
                <p className="buyer-orders-note">No payment record is available for this order yet.</p>
              )}
            </section>

            <section className="buyer-order-panel" aria-labelledby="refund-status-title">
              <div className="buyer-order-panel-heading">
                <div>
                  <p className="eyebrow">Refund</p>
                  <h2 id="refund-status-title">Refund history</h2>
                </div>
              </div>
              {order.refunds.length ? (
                <div className="buyer-refund-list">
                  {order.refunds.map((refund, index) => (
                    <article className="buyer-refund-row" key={`${order.id}-refund-${index}`}>
                      <div>
                        <OrderStatus value={refund.status} />
                        <p>{formatDate(refund.created_at)}</p>
                        {refund.status === "PENDING" && (
                          <p className="buyer-refund-note">This refund is still being processed.</p>
                        )}
                      </div>
                      <strong>{formatMoney(refund.amount, order.currency)}</strong>
                    </article>
                  ))}
                </div>
              ) : (
                <p className="buyer-orders-note">No refund has been recorded for this order.</p>
              )}
            </section>
          </>
        )}
      </main>
    );
  }

  return (
    <main className="buyer-orders-page">
      <header className="buyer-orders-header">
        <div>
          <p className="eyebrow">Your handmade finds</p>
          <h1>My Orders</h1>
          <p>Review your purchases, payment status and order progress.</p>
        </div>
        <Link to="/products" className="btn btn-light">Continue shopping</Link>
      </header>

      {error && <p className="dashboard-feedback error" role="alert">{error}</p>}
      {loading ? (
        <div className="dashboard-empty" role="status">Loading your orders...</div>
      ) : error ? (
        <div className="dashboard-empty">
          <h2>Order history could not be loaded</h2>
          <button type="button" className="btn btn-primary" onClick={() => setRetryKey((value) => value + 1)}>Try again</button>
        </div>
      ) : orders.length ? (
        <>
          <div className="buyer-order-list">
            {orders.map((item) => {
              const latestPayment = item.payments[0];
              return (
                <article className="buyer-order-card" key={item.id}>
                  <div className="buyer-order-card-heading">
                    <div>
                      <p className="eyebrow">Order #{item.id}</p>
                      <span className="buyer-order-date">{formatDate(item.created_at)}</span>
                    </div>
                    <OrderStatus value={item.status} />
                  </div>
                  <div className="buyer-order-card-summary">
                    <span>{item.items.length} item{item.items.length === 1 ? "" : "s"}</span>
                    <span>Payment: <strong>{latestPayment ? latestPayment.status.replaceAll("_", " ").toLowerCase() : "not recorded"}</strong></span>
                    {item.fulfilment_status && (
                      <span>Tracking: <strong>{item.fulfilment_status.replaceAll("_", " ").toLowerCase()}</strong></span>
                    )}
                    <strong>{formatMoney(item.total_amount, item.currency)}</strong>
                  </div>
                  <div className="buyer-order-card-footer">
                    <span>{item.items.slice(0, 2).map((product) => product.product_name).join(", ")}{item.items.length > 2 ? ` +${item.items.length - 2} more` : ""}</span>
                    <Link to={`/my-orders/${item.id}`} className="text-link">View order details →</Link>
                  </div>
                </article>
              );
            })}
          </div>
          <div className="buyer-order-pagination">
            <button type="button" className="btn btn-light" disabled={!pageInfo.previous} onClick={() => setPage((value) => Math.max(1, value - 1))}>Previous</button>
            <span>{pageInfo.count} order{pageInfo.count === 1 ? "" : "s"} · Page {page}</span>
            <button type="button" className="btn btn-light" disabled={!pageInfo.next} onClick={() => setPage((value) => value + 1)}>Next</button>
          </div>
        </>
      ) : (
        <div className="dashboard-empty">
          <p className="eyebrow">Your order history</p>
          <h2>No orders yet</h2>
          <p>When you place an order, its details and status will appear here.</p>
          <Link to="/products" className="btn btn-primary">Explore the collection</Link>
        </div>
      )}
    </main>
  );
}

export default BuyerOrders;
