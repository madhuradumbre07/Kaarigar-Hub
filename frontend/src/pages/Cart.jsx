import { useEffect, useRef, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { authenticatedFetch, readApiError } from "../api/auth";

import { API_BASE_URL } from "../api/config";
const RAZORPAY_CHECKOUT_URL = "https://checkout.razorpay.com/v1/checkout.js";

function loadRazorpayCheckout() {
  if (window.Razorpay) return Promise.resolve();

  return new Promise((resolve, reject) => {
    let script = document.querySelector(`script[src="${RAZORPAY_CHECKOUT_URL}"]`);
    if (!script) {
      script = document.createElement("script");
      script.src = RAZORPAY_CHECKOUT_URL;
      script.async = true;
      document.body.appendChild(script);
    }

    script.addEventListener("load", resolve, { once: true });
    script.addEventListener("error", () => reject(new Error("Unable to load secure checkout.")), { once: true });
  });
}

function newIdempotencyKey() {
  return window.crypto?.randomUUID
    ? window.crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function resolveImage(image) {
  if (typeof image === "string" && image.trim()) {
    if (/^https?:\/\//i.test(image)) return image;
    if (image.startsWith("/")) return `${API_BASE_URL}${image}`;
  }
  return "/images/categories/home-and-living.jpg";
}

function Cart() {
  const {
    profile,
    authLoading,
    cartItems,
    cartTotal,
    cartLoading,
    cartError,
    updateCartQuantity,
    removeFromCart,
    loadCart,
  } = useAuth();
  const [busyId, setBusyId] = useState(null);
  const [actionError, setActionError] = useState("");
  const [checkoutBusy, setCheckoutBusy] = useState(false);
  const [checkoutError, setCheckoutError] = useState("");
  const [checkoutMessage, setCheckoutMessage] = useState("");
  const [trackedOrder, setTrackedOrder] = useState(null);
  const [awaitingConfirmation, setAwaitingConfirmation] = useState(false);
  const idempotencyKey = useRef("");
  const checkoutLock = useRef(false);

  useEffect(() => {
    if (!awaitingConfirmation || !trackedOrder?.id) return undefined;
    let cancelled = false;
    let timeoutId;
    const startedAt = Date.now();

    const refreshStatus = async () => {
      try {
        const response = await authenticatedFetch(`/api/payments/orders/${trackedOrder.id}/`);
        if (!response.ok) throw new Error(await readApiError(response));
        const order = await response.json();
        if (cancelled) return;
        setTrackedOrder(order);

        if (order.status === "PAID") {
          setAwaitingConfirmation(false);
          setCheckoutMessage("Payment confirmed. Your order has been placed.");
          await loadCart();
          return;
        }
        if (order.status === "PAYMENT_REVIEW" || order.status === "EXPIRED") {
          setAwaitingConfirmation(false);
          setCheckoutMessage(
            order.status === "EXPIRED"
              ? "This checkout expired. Start checkout again to create a new order."
              : "Payment needs a manual review. Your order status is shown below.",
          );
          return;
        }
        if (Date.now() - startedAt >= 60000) {
          setAwaitingConfirmation(false);
          setCheckoutMessage("Payment confirmation is taking longer than usual. Check the order status again shortly.");
          return;
        }
        timeoutId = window.setTimeout(refreshStatus, 3000);
      } catch (error) {
        if (!cancelled) {
          setAwaitingConfirmation(false);
          setCheckoutError(error instanceof Error ? error.message : "Unable to check payment status.");
        }
      }
    };

    refreshStatus();
    return () => {
      cancelled = true;
      window.clearTimeout(timeoutId);
    };
  }, [awaitingConfirmation, trackedOrder?.id, loadCart]);

  if (!authLoading && !profile) {
    return <Navigate to="/login" replace />;
  }
  if (!authLoading && profile?.role !== "BUYER") {
    return <Navigate to="/products" replace />;
  }

  const changeQuantity = async (productId, quantity, stock) => {
    const nextQuantity = Number(quantity);
    if (!Number.isInteger(nextQuantity) || nextQuantity < 1) return;
    if (nextQuantity > stock) {
      setActionError(`Only ${stock} item(s) are available.`);
      return;
    }
    setBusyId(productId);
    setActionError("");
    try {
      await updateCartQuantity(productId, nextQuantity);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Unable to update quantity.");
    } finally {
      setBusyId(null);
    }
  };

  const cartLocked = ["PENDING_PAYMENT", "PAYMENT_REVIEW"].includes(trackedOrder?.status);

  const removeItem = async (productId) => {
    setBusyId(productId);
    setActionError("");
    try {
      await removeFromCart(productId);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Unable to remove item.");
    } finally {
      setBusyId(null);
    }
  };

  const startCheckout = async () => {
    if (checkoutLock.current) return;
    checkoutLock.current = true;
    setCheckoutBusy(true);
    setCheckoutError("");
    setCheckoutMessage("");
    try {
      await loadRazorpayCheckout();
      if (!idempotencyKey.current) idempotencyKey.current = newIdempotencyKey();

      const orderResponse = await authenticatedFetch("/api/payments/orders/", {
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey.current },
      });
      if (!orderResponse.ok) {
        const message = await readApiError(orderResponse);
        if (orderResponse.status === 409) idempotencyKey.current = "";
        throw new Error(message);
      }
      const checkoutOrder = await orderResponse.json();
      if (checkoutOrder.status !== "PENDING_PAYMENT") {
        idempotencyKey.current = "";
        setTrackedOrder({ id: checkoutOrder.id, status: checkoutOrder.status });
        throw new Error("This checkout order is no longer available. Start checkout again.");
      }
      setTrackedOrder({ id: checkoutOrder.id, status: checkoutOrder.status });

      const checkout = new window.Razorpay({
        key: checkoutOrder.key_id,
        amount: checkoutOrder.amount,
        currency: checkoutOrder.currency,
        name: "Kaarigar Hub",
        description: "Marketplace order",
        order_id: checkoutOrder.razorpay_order_id,
        method: {
          upi: true,
          card: true,
          netbanking: true,
          wallet: true,
        },
        retry: { enabled: true },
        theme: { color: "#844832" },
        modal: {
          ondismiss: () => {
            checkoutLock.current = false;
            setCheckoutBusy(false);
            setCheckoutMessage("Checkout closed. You can retry this order while it is still pending.");
          },
        },
        handler: async (paymentResponse) => {
          try {
            const verificationResponse = await authenticatedFetch("/api/payments/verify/", {
              method: "POST",
              body: JSON.stringify({
                order_id: checkoutOrder.id,
                razorpay_order_id: paymentResponse.razorpay_order_id,
                razorpay_payment_id: paymentResponse.razorpay_payment_id,
                razorpay_signature: paymentResponse.razorpay_signature,
              }),
            });
            if (!verificationResponse.ok) {
              throw new Error(await readApiError(verificationResponse));
            }
            const verification = await verificationResponse.json();
            setTrackedOrder(verification.order);
            idempotencyKey.current = "";
            if (verification.order.status === "PAID") {
              setCheckoutMessage("Payment confirmed. Your order has been placed.");
              await loadCart();
            } else {
              setCheckoutMessage("Payment was submitted and is awaiting server confirmation.");
              setAwaitingConfirmation(true);
            }
          } catch (error) {
            setCheckoutError(error instanceof Error ? error.message : "Unable to verify payment.");
          } finally {
            checkoutLock.current = false;
            setCheckoutBusy(false);
          }
        },
      });

      checkout.on("payment.failed", () => {
        setCheckoutError("Payment did not complete. You can retry checkout.");
        checkoutLock.current = false;
        setCheckoutBusy(false);
      });
      checkout.open();
    } catch (error) {
      setCheckoutError(error instanceof Error ? error.message : "Unable to start checkout.");
      checkoutLock.current = false;
      setCheckoutBusy(false);
    }
  };

  return (
    <main className="cart-page">
      <header className="cart-header">
        <p className="eyebrow">Your selection</p>
        <h1>Shopping Cart</h1>
      </header>

      {(cartError || actionError) && (
        <p className="cart-feedback error" role="alert">{actionError || cartError}</p>
      )}
      {checkoutError && <p className="cart-feedback error" role="alert">{checkoutError}</p>}
      {checkoutMessage && <p className="cart-feedback success" role="status">{checkoutMessage}</p>}
      {trackedOrder && (
        <div className="cart-order-status" role="status">
          <span>Order #{trackedOrder.id}: {trackedOrder.status.replaceAll("_", " ").toLowerCase()}</span>
          <Link to={`/my-orders/${trackedOrder.id}`}>View order details</Link>
        </div>
      )}

      {cartLoading ? (
        <div className="cart-empty">Loading your cart...</div>
      ) : cartItems.length ? (
        <div className="cart-layout">
          <div className="cart-items">
            {cartItems.map((item) => {
              const product = item.product;
              const stock = Number(product.stock);
              return (
                <article className="cart-item" key={item.id}>
                  <Link to={`/products/${product.id}`} className="cart-item-image">
                    <img src={resolveImage(product.image)} alt={product.name} />
                  </Link>
                  <div className="cart-item-info">
                    <p className="product-category">{product.category_name || "Handmade"}</p>
                    <Link to={`/products/${product.id}`} className="cart-item-name">{product.name}</Link>
                    <p className="cart-item-artisan">by {product.artisan_name || "Independent artisan"}</p>
                    <strong className="cart-item-price">₹{Number(product.price).toLocaleString("en-IN")}</strong>
                  </div>
                  <div className="cart-item-controls">
                    <div className="cart-quantity-control">
                      <button
                        type="button"
                        disabled={busyId === product.id || cartLocked || item.quantity <= 1}
                        onClick={() => changeQuantity(product.id, item.quantity - 1, stock)}
                        aria-label={`Decrease ${product.name} quantity`}
                      >
                        −
                      </button>
                      <span>{item.quantity}</span>
                      <button
                        type="button"
                        disabled={busyId === product.id || cartLocked || item.quantity >= stock}
                        onClick={() => changeQuantity(product.id, item.quantity + 1, stock)}
                        aria-label={`Increase ${product.name} quantity`}
                      >
                        +
                      </button>
                    </div>
                    <strong>₹{(Number(product.price) * item.quantity).toLocaleString("en-IN")}</strong>
                    <button
                      type="button"
                      className="cart-remove"
                      disabled={busyId === product.id || cartLocked}
                      onClick={() => removeItem(product.id)}
                    >
                      Remove
                    </button>
                  </div>
                </article>
              );
            })}
          </div>

          <aside className="cart-summary">
            <p className="eyebrow">Order summary</p>
            <h2>Subtotal</h2>
            <div className="cart-total">
              <span>Total</span>
              <strong>₹{Number(cartTotal).toLocaleString("en-IN")}</strong>
            </div>
            <button
              type="button"
              className="btn btn-primary"
              disabled={
                checkoutBusy
                || cartLoading
                || cartItems.length === 0
                || trackedOrder?.status === "PAYMENT_REVIEW"
              }
              onClick={startCheckout}
            >
              {checkoutBusy ? "Opening secure checkout..." : "Continue to payment"}
            </button>
            <p className="cart-payment-note">Secure payment by Razorpay. UPI options appear when enabled for this account.</p>
            {cartLocked && (
              <p className="cart-payment-note">
                Cart changes are paused while this order is pending or under payment review.
              </p>
            )}
          </aside>
        </div>
      ) : (
        <div className="cart-empty">
          <p className="eyebrow">Your cart</p>
          <h2>No items in your cart yet</h2>
          <p>Explore handmade creations and add something you love.</p>
          <Link to="/products" className="btn btn-primary">Explore Collection</Link>
        </div>
      )}
    </main>
  );
}

export default Cart;
