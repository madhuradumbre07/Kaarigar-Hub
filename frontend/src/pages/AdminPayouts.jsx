import { useEffect, useMemo, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { authenticatedFetch, readApiError } from "../api/auth";
import { useAuth } from "../context/AuthContext";

const statuses = [
  ["PENDING", "Pending"],
  ["ELIGIBLE", "Eligible"],
  ["PROCESSING", "Processing"],
  ["SIMULATED_PAID", "Simulated paid"],
  ["FAILED", "Failed"],
];

const nextStatuses = {
  PENDING: ["ELIGIBLE", "FAILED"],
  ELIGIBLE: ["PROCESSING", "FAILED"],
  PROCESSING: ["SIMULATED_PAID", "FAILED"],
  FAILED: ["ELIGIBLE"],
  SIMULATED_PAID: [],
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

function getStatusLabel(status) {
  return statuses.find(([value]) => value === status)?.[1] || status;
}

function AdminPayouts() {
  const { profile, authLoading } = useAuth();
  const isAdmin = profile?.is_staff === true;
  const [payouts, setPayouts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [filterStatus, setFilterStatus] = useState("ALL");
  const [selectedStatuses, setSelectedStatuses] = useState({});
  const [updatingId, setUpdatingId] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (authLoading || !isAdmin) return undefined;
    let cancelled = false;

    async function loadPayouts() {
      try {
        const response = await authenticatedFetch("/api/payments/admin/payouts/");
        if (!response.ok) throw new Error(await readApiError(response));
        const data = await response.json();
        if (!Array.isArray(data)) throw new Error("Payout list response was invalid.");
        if (!cancelled) {
          setPayouts(data);
          setSelectedStatuses({});
          setError("");
        }
      } catch (requestError) {
        if (!cancelled) {
          setError(requestError instanceof Error ? requestError.message : "Unable to load payouts.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadPayouts();
    return () => {
      cancelled = true;
    };
  }, [authLoading, isAdmin, reloadKey]);

  const visiblePayouts = useMemo(
    () => filterStatus === "ALL"
      ? payouts
      : payouts.filter((payout) => payout.status === filterStatus),
    [filterStatus, payouts],
  );
  const processingCount = payouts.filter((payout) => payout.status === "PROCESSING").length;
  const paidCount = payouts.filter((payout) => payout.status === "SIMULATED_PAID").length;
  const failedCount = payouts.filter((payout) => payout.status === "FAILED").length;

  if (authLoading) {
    return <main className="admin-payouts-page"><div className="dashboard-empty">Checking access...</div></main>;
  }
  if (!profile) return <Navigate to="/login" replace />;
  if (!isAdmin) return <Navigate to="/products" replace />;

  const updatePayoutStatus = async (payout) => {
    const nextStatus = selectedStatuses[payout.id] || payout.status;
    if (nextStatus === payout.status || updatingId !== null) return;

    setUpdatingId(payout.id);
    setError("");
    setSuccess("");
    try {
      const response = await authenticatedFetch(`/api/payments/admin/payouts/${payout.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      if (!response.ok) throw new Error(await readApiError(response));
      const updated = await response.json();
      setPayouts((current) => current.map((row) => row.id === updated.id ? updated : row));
      setSelectedStatuses((current) => ({ ...current, [updated.id]: updated.status }));
      setSuccess(`${updated.order_reference} updated to ${getStatusLabel(updated.status)}.`);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to update payout status.");
    } finally {
      setUpdatingId(null);
    }
  };

  return (
    <main className="admin-payouts-page">
      <header className="artisan-dashboard-header">
        <div>
          <p className="eyebrow">Administration</p>
          <h1>Simulated payouts</h1>
        </div>
        <div className="artisan-dashboard-header-actions">
          <Link className="btn btn-light" to="/admin">Admin dashboard</Link>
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
      </header>

      <aside className="payout-simulation-notice" role="note">
        These records simulate payout tracking only. No real bank transfer or Razorpay Route payout is initiated.
      </aside>

      {error && <p className="dashboard-feedback error" role="alert">{error}</p>}
      {success && <p className="dashboard-feedback success" role="status">{success}</p>}

      <div className="payout-summary-grid admin-payout-summary">
        <article className="payout-summary-card">
          <p>Processing</p>
          <strong>{processingCount}</strong>
          <small>Awaiting simulated completion</small>
        </article>
        <article className="payout-summary-card">
          <p>Simulated paid</p>
          <strong>{paidCount}</strong>
          <small>Recorded as paid, not transferred</small>
        </article>
        <article className="payout-summary-card">
          <p>Failed</p>
          <strong>{failedCount}</strong>
          <small>Can be reviewed and retried</small>
        </article>
      </div>

      <section className="payout-history-panel" aria-labelledby="admin-payout-history-title">
        <div className="payout-history-heading">
          <div>
            <p className="eyebrow">Payout review</p>
            <h2 id="admin-payout-history-title">All artisan payouts</h2>
          </div>
          <label className="payout-filter">
            Filter by status
            <select value={filterStatus} onChange={(event) => setFilterStatus(event.target.value)}>
              <option value="ALL">All statuses</option>
              {statuses.map(([value, label]) => <option value={value} key={value}>{label}</option>)}
            </select>
          </label>
        </div>

        {loading ? (
          <div className="dashboard-empty" role="status">Loading payout records...</div>
        ) : error && payouts.length === 0 ? (
          <div className="dashboard-empty">
            <h3>We couldn’t load payout records</h3>
            <p>Check your access and connection, then try again.</p>
          </div>
        ) : visiblePayouts.length === 0 ? (
          <div className="dashboard-empty">
            <h3>No payout records found</h3>
            <p>{filterStatus === "ALL" ? "Payouts will appear after verified orders are paid." : "There are no payouts with this status."}</p>
          </div>
        ) : (
          <div className="payout-table-wrap">
            <table className="payout-table admin-payout-table">
              <thead>
                <tr>
                  <th scope="col">Artisan</th>
                  <th scope="col">Order</th>
                  <th scope="col">Merchandise</th>
                  <th scope="col">Commission</th>
                  <th scope="col">Earnings / payout</th>
                  <th scope="col">Status</th>
                  <th scope="col">Update status</th>
                </tr>
              </thead>
              <tbody>
                {visiblePayouts.map((payout) => {
                  const allowedNextStatuses = nextStatuses[payout.status] || [];
                  const selectedStatus = selectedStatuses[payout.id] || payout.status;
                  return (
                    <tr key={payout.id}>
                      <th scope="row">
                        <span>{payout.artisan_name}</span>
                        <small>Artisan #{payout.artisan_id}</small>
                      </th>
                      <td>{payout.order_reference}</td>
                      <td>{formatRupees(toPaise(payout.gross_amount))}</td>
                      <td>{formatRupees(toPaise(payout.commission_amount))}</td>
                      <td>{formatRupees(toPaise(payout.payout_amount))}</td>
                      <td>
                        <span className={`payout-status payout-status-${payout.status.toLowerCase()}`}>
                          {getStatusLabel(payout.status)}
                        </span>
                      </td>
                      <td>
                        <div className="payout-status-controls">
                          <select
                            aria-label={`Next status for ${payout.order_reference}`}
                            value={selectedStatus}
                            disabled={updatingId !== null || allowedNextStatuses.length === 0}
                            onChange={(event) => setSelectedStatuses((current) => ({
                              ...current,
                              [payout.id]: event.target.value,
                            }))}
                          >
                            <option value={payout.status}>{getStatusLabel(payout.status)}</option>
                            {allowedNextStatuses.map((status) => (
                              <option value={status} key={status}>{getStatusLabel(status)}</option>
                            ))}
                          </select>
                          <button
                            type="button"
                            className="btn btn-light"
                            disabled={
                              updatingId !== null
                              || selectedStatus === payout.status
                              || allowedNextStatuses.length === 0
                            }
                            onClick={() => updatePayoutStatus(payout)}
                          >
                            {updatingId === payout.id ? "Saving..." : "Save"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}

export default AdminPayouts;
