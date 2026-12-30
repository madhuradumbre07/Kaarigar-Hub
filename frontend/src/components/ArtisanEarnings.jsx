import { useEffect, useState } from "react";
import { authenticatedFetch, readApiError } from "../api/auth";
import { useAuth } from "../context/AuthContext";

const payoutStatusLabels = {
  PENDING: "Pending",
  ELIGIBLE: "Eligible",
  PROCESSING: "Processing",
  SIMULATED_PAID: "Simulated paid",
  FAILED: "Failed",
};

function toPaise(value) {
  const amount = Number(value);
  return Number.isFinite(amount) ? Math.round(amount * 100) : 0;
}

function formatRupees(paise) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(paise / 100);
}

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleDateString("en-IN");
}

function ArtisanEarnings() {
  const { authLoading, profile } = useAuth();
  const [payouts, setPayouts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (authLoading || profile?.role !== "ARTISAN") return undefined;
    let cancelled = false;

    async function loadPayouts() {
      try {
        const response = await authenticatedFetch("/api/payments/artisan/payouts/");
        if (!response.ok) throw new Error(await readApiError(response));
        const data = await response.json();
        if (!Array.isArray(data)) throw new Error("Payout history response was invalid.");
        if (!cancelled) {
          setPayouts(data);
          setError("");
        }
      } catch (requestError) {
        if (!cancelled) {
          setError(requestError instanceof Error ? requestError.message : "Unable to load payout history.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadPayouts();
    return () => {
      cancelled = true;
    };
  }, [authLoading, profile?.role, reloadKey]);

  const totalMerchandise = payouts.reduce((total, payout) => total + toPaise(payout.gross_amount), 0);
  const totalEarnings = payouts.reduce((total, payout) => total + toPaise(payout.earnings), 0);
  const simulatedPaid = payouts
    .filter((payout) => payout.status === "SIMULATED_PAID")
    .reduce((total, payout) => total + toPaise(payout.payout_amount), 0);
  const pendingEarnings = payouts
    .filter((payout) => payout.status !== "SIMULATED_PAID")
    .reduce((total, payout) => total + toPaise(payout.earnings), 0);

  return (
    <section className="payout-dashboard-section" aria-labelledby="artisan-earnings-title">
      <div className="payout-section-heading">
        <div>
          <p className="eyebrow">Your earnings</p>
          <h2 id="artisan-earnings-title">Earnings &amp; Payouts</h2>
          <p>Amounts are based on completed, verified orders and their saved earnings breakdown.</p>
        </div>
        <button
          type="button"
          className="btn btn-light"
          onClick={() => {
            setLoading(true);
            setError("");
            setReloadKey((value) => value + 1);
          }}
          disabled={loading}
        >
          {loading ? "Loading..." : "Refresh"}
        </button>
      </div>

      <aside className="payout-simulation-notice" role="note">
        Simulated payout tracking only. No real bank transfer or Razorpay Route payout has taken place.
      </aside>

      {error && <p className="dashboard-feedback error" role="alert">{error}</p>}

      <div className="payout-summary-grid">
        <article className="payout-summary-card">
          <p>Merchandise sold</p>
          <strong>{formatRupees(totalMerchandise)}</strong>
          <small>Gross value of your order items</small>
        </article>
        <article className="payout-summary-card">
          <p>Total earnings</p>
          <strong>{formatRupees(totalEarnings)}</strong>
          <small>After marketplace commission</small>
        </article>
        <article className="payout-summary-card">
          <p>Pending earnings</p>
          <strong>{formatRupees(pendingEarnings)}</strong>
          <small>Includes failed payouts awaiting retry</small>
        </article>
        <article className="payout-summary-card">
          <p>Simulated paid</p>
          <strong>{formatRupees(simulatedPaid)}</strong>
          <small>Recorded as paid for project tracking only</small>
        </article>
      </div>

      <div className="payout-history-panel">
        <div className="payout-history-heading">
          <div>
            <p className="eyebrow">Order breakdown</p>
            <h3>Payout history</h3>
          </div>
        </div>

        {loading ? (
          <div className="dashboard-empty" role="status">Loading your payout history...</div>
        ) : error ? (
          <div className="dashboard-empty">
            <h3>We couldn’t load your payout history</h3>
            <p>Check your connection and try again.</p>
          </div>
        ) : payouts.length === 0 ? (
          <div className="dashboard-empty">
            <h3>No payout records yet</h3>
            <p>Your earnings will appear after a verified order is paid.</p>
          </div>
        ) : (
          <div className="payout-table-wrap">
            <table className="payout-table">
              <thead>
                <tr>
                  <th scope="col">Order</th>
                  <th scope="col">Merchandise</th>
                  <th scope="col">Commission</th>
                  <th scope="col">Earnings / payout</th>
                  <th scope="col">Status</th>
                  <th scope="col">Simulated paid</th>
                </tr>
              </thead>
              <tbody>
                {payouts.map((payout) => (
                  <tr key={payout.id}>
                    <th scope="row">{payout.order_reference}</th>
                    <td>{formatRupees(toPaise(payout.gross_amount))}</td>
                    <td>{formatRupees(toPaise(payout.commission_amount))}</td>
                    <td>{formatRupees(toPaise(payout.payout_amount))}</td>
                    <td>
                      <span className={`payout-status payout-status-${payout.status.toLowerCase()}`}>
                        {payoutStatusLabels[payout.status] || payout.status}
                      </span>
                    </td>
                    <td>{formatDate(payout.simulated_paid_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}

export default ArtisanEarnings;
