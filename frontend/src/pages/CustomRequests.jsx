import { useEffect, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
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

function statusClass(status) {
  return `request-status status-${String(status).toLowerCase()}`;
}

function CustomRequests() {
  const { id } = useParams();
  const { profile, authLoading } = useAuth();
  const [requests, setRequests] = useState([]);
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [messageBody, setMessageBody] = useState("");
  const [sending, setSending] = useState(false);
  const [updatingStatus, setUpdatingStatus] = useState(false);

  const loadList = async () => {
    setLoading(true);
    setError("");
    try {
      const response = await authenticatedFetch("/api/users/custom-requests/");
      if (!response.ok) throw new Error(await readApiError(response));
      const data = await response.json();
      setRequests(Array.isArray(data) ? data : []);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to load requests.");
    } finally {
      setLoading(false);
    }
  };

  const loadDetail = async () => {
    if (!id) return;
    setLoading(true);
    setError("");
    try {
      const response = await authenticatedFetch(`/api/users/custom-requests/${id}/`);
      if (!response.ok) throw new Error(await readApiError(response));
      setDetail(await response.json());
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to load conversation.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (authLoading || !profile) return;
    if (id) loadDetail();
    else loadList();

    if (!id) return undefined;
    const interval = window.setInterval(loadDetail, 15000);
    return () => window.clearInterval(interval);
  }, [authLoading, profile, id]);

  if (!authLoading && !profile) {
    return <Navigate to="/login" replace />;
  }

  const sendMessage = async (event) => {
    event.preventDefault();
    if (sending) return;
    setSending(true);
    setError("");
    try {
      const response = await authenticatedFetch(`/api/users/custom-requests/${id}/messages/`, {
        method: "POST",
        body: JSON.stringify({ body: messageBody }),
      });
      if (!response.ok) throw new Error(await readApiError(response));
      setMessageBody("");
      await loadDetail();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to send message.");
    } finally {
      setSending(false);
    }
  };

  const updateStatus = async (status) => {
    if (updatingStatus) return;
    setUpdatingStatus(true);
    setError("");
    try {
      const response = await authenticatedFetch(`/api/users/custom-requests/${id}/`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      if (!response.ok) throw new Error(await readApiError(response));
      await loadDetail();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to update status.");
    } finally {
      setUpdatingStatus(false);
    }
  };

  if (id) {
    if (loading) {
      return <main className="custom-request-page"><div className="custom-request-empty">Loading conversation...</div></main>;
    }
    if (!detail) {
      return <main className="custom-request-page"><div className="custom-request-empty">{error || "Request unavailable."}</div></main>;
    }

    const referenceImage = resolveImage(detail.reference_image);
    const closed = detail.status === "DECLINED" || detail.status === "COMPLETED";

    return (
      <main className="custom-request-page">
        <header className="conversation-header">
          <Link className="conversation-back" to={profile.role === "ARTISAN" ? "/artisan/requests" : "/my-requests"}>
            ← Back to requests
          </Link>
          <div>
            <p className="eyebrow">Custom request</p>
            <h1>{detail.title}</h1>
          </div>
          <span className={statusClass(detail.status)}>{detail.status}</span>
        </header>

        {error && <p className="custom-request-feedback error" role="alert">{error}</p>}

        <section className="conversation-layout">
          <aside className="request-summary">
            <p className="eyebrow">Request details</p>
            <h2>{detail.title}</h2>
            <p>{detail.description}</p>
            <dl>
              <div><dt>Buyer</dt><dd>{detail.buyer_name}</dd></div>
              <div><dt>Artisan</dt><dd>{detail.artisan_name}</dd></div>
              <div><dt>Quantity</dt><dd>{detail.quantity}</dd></div>
              <div><dt>Budget</dt><dd>{detail.preferred_budget ? `₹${Number(detail.preferred_budget).toLocaleString("en-IN")}` : "Not specified"}</dd></div>
              <div><dt>Occasion</dt><dd>{detail.occasion || "Not specified"}</dd></div>
            </dl>
            {referenceImage && (
              <div className="reference-image">
                <span>Reference image</span>
                <img src={referenceImage} alt="Customer reference" />
              </div>
            )}

            {profile.role === "ARTISAN" && (
              <div className="status-actions">
                {detail.status !== "ACCEPTED" && detail.status !== "COMPLETED" && (
                  <button type="button" className="btn btn-primary" disabled={updatingStatus} onClick={() => updateStatus("ACCEPTED")}>
                    Accept
                  </button>
                )}
                {detail.status !== "DECLINED" && detail.status !== "COMPLETED" && (
                  <button type="button" className="status-decline" disabled={updatingStatus} onClick={() => updateStatus("DECLINED")}>
                    Decline
                  </button>
                )}
                {detail.status === "ACCEPTED" && (
                  <button type="button" className="status-complete" disabled={updatingStatus} onClick={() => updateStatus("COMPLETED")}>
                    Mark completed
                  </button>
                )}
              </div>
            )}
          </aside>

          <section className="conversation-panel" aria-label="Conversation history">
            <div className="conversation-messages">
              {detail.messages?.length ? detail.messages.map((message) => (
                <article
                  className={`conversation-message ${message.sender_role === profile.role ? "own" : ""}`}
                  key={message.id}
                >
                  <p>{message.body}</p>
                  <span>{message.sender_name} · {new Date(message.created_at).toLocaleString()}</span>
                </article>
              )) : (
                <p className="conversation-empty">No messages yet.</p>
              )}
            </div>
            {closed ? (
              <p className="conversation-closed">This request is closed and no longer accepts messages.</p>
            ) : (
              <form className="conversation-form" onSubmit={sendMessage}>
                <textarea
                  value={messageBody}
                  onChange={(event) => setMessageBody(event.target.value)}
                  placeholder="Write a message..."
                  required
                />
                <button type="submit" className="btn btn-primary" disabled={sending}>
                  {sending ? "Sending..." : "Send message"}
                </button>
              </form>
            )}
          </section>
        </section>
      </main>
    );
  }

  const isBuyer = profile?.role === "BUYER";
  return (
    <main className="custom-request-page">
      <header className="custom-request-list-header">
        <div>
          <p className="eyebrow">{isBuyer ? "My custom orders" : "Incoming custom orders"}</p>
          <h1>{isBuyer ? "My Requests" : "Customization Requests"}</h1>
        </div>
      </header>

      {error && <p className="custom-request-feedback error" role="alert">{error}</p>}
      {loading ? (
        <div className="custom-request-empty">Loading requests...</div>
      ) : requests.length ? (
        <div className="custom-request-grid">
          {requests.map((item) => (
            <Link className="custom-request-card" to={`/custom-requests/${item.id}`} key={item.id}>
              <div className="custom-request-card-header">
                <div>
                  <p className="eyebrow">{isBuyer ? item.artisan_name : item.buyer_name}</p>
                  <h2>{item.title}</h2>
                </div>
                <span className={statusClass(item.status)}>{item.status}</span>
              </div>
              <p>{item.description}</p>
              <div className="custom-request-card-footer">
                <span>{item.quantity} item(s)</span>
                {item.unread_count > 0 && <b>{item.unread_count} unread</b>}
                <span>View conversation →</span>
              </div>
            </Link>
          ))}
        </div>
      ) : (
        <div className="custom-request-empty">
          <p className="eyebrow">No requests</p>
          <h2>{isBuyer ? "No custom requests yet" : "No incoming requests yet"}</h2>
          {isBuyer && <Link className="btn btn-primary" to="/artisans">Meet Artisans</Link>}
        </div>
      )}
    </main>
  );
}

export default CustomRequests;
