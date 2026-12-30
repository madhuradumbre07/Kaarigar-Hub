import { apiUrl } from "./config";

let accessToken = "";
let refreshPromise = null;
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS", "TRACE"]);

function getCookie(name) {
  const match = document.cookie
    .split("; ")
    .find((item) => item.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=").slice(1).join("=")) : "";
}

export async function ensureCsrfToken() {
  const existing = getCookie("csrftoken");
  if (existing) return existing;

  const response = await fetch(apiUrl("/api/users/csrf/"), {
    credentials: "include",
  });
  if (!response.ok) {
    throw new Error("Unable to prepare secure authentication.");
  }

  return getCookie("csrftoken");
}

export async function checkRefreshSession() {
  const response = await fetch(apiUrl("/api/users/csrf/"), {
    credentials: "include",
  });
  if (!response.ok) {
    throw new Error("Unable to check the authentication session.");
  }

  const data = await response.json();
  return data.has_refresh_cookie === true;
}

function csrfHeaders() {
  const csrfToken = getCookie("csrftoken");
  return csrfToken ? { "X-CSRFToken": csrfToken } : {};
}

export async function readApiError(response) {
  const data = await response.json().catch(() => ({}));
  if (data.detail) return data.detail;
  if (typeof data === "object") {
    const messages = [];
    Object.entries(data).forEach(([field, value]) => {
      const text = Array.isArray(value) ? value.join(" ") : String(value);
      messages.push(field === "non_field_errors" ? text : `${field}: ${text}`);
    });
    if (messages.length) return messages.join(" ");
  }
  return "The request could not be completed.";
}

export async function registerUser(payload) {
  const response = await fetch(apiUrl("/api/users/register/"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error(await readApiError(response));
  return response.json();
}

export async function loginUser(email, password, remember) {
  await ensureCsrfToken();
  const response = await fetch(apiUrl("/api/token/"), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...csrfHeaders(),
    },
    credentials: "include",
    body: JSON.stringify({ email, password, remember }),
  });
  if (!response.ok) throw new Error(await readApiError(response));

  const data = await response.json();
  accessToken = data.access;
  return data;
}

export async function loginWithGoogle(credential, role, remember = true) {
  await ensureCsrfToken();
  const response = await fetch(apiUrl("/api/token/google/"), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...csrfHeaders(),
    },
    credentials: "include",
    body: JSON.stringify({ credential, role, remember }),
  });
  if (!response.ok) throw new Error(await readApiError(response));

  const data = await response.json();
  accessToken = data.access;
  return data;
}

export async function refreshAccessToken() {
  if (refreshPromise) return refreshPromise;

  refreshPromise = (async () => {
    await ensureCsrfToken();
    const response = await fetch(apiUrl("/api/token/refresh/"), {
      method: "POST",
      headers: csrfHeaders(),
      credentials: "include",
    });
    if (!response.ok) {
      accessToken = "";
      throw new Error(await readApiError(response));
    }
    const data = await response.json();
    accessToken = data.access;
    return data.access;
  })();

  try {
    return await refreshPromise;
  } finally {
    refreshPromise = null;
  }
}

export function clearAccessToken() {
  accessToken = "";
}

export async function logoutUser() {
  await ensureCsrfToken();
  await authenticatedFetch("/api/users/logout/", {
    method: "POST",
    headers: csrfHeaders(),
  });
  accessToken = "";
}

export async function authenticatedFetch(url, options = {}) {
  const request = async (token) => {
    const headers = new Headers(options.headers || {});
    const method = (options.method || "GET").toUpperCase();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    if (!SAFE_METHODS.has(method)) {
      const csrfToken = await ensureCsrfToken();
      if (!csrfToken) {
        throw new Error("Unable to prepare secure request.");
      }
      headers.set("X-CSRFToken", csrfToken);
    }
    if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    return fetch(apiUrl(url), { ...options, headers, credentials: "include" });
  };

  let response = await request(accessToken);
  if (response.status === 401) {
    try {
      const token = await refreshAccessToken();
      response = await request(token);
    } catch {
      accessToken = "";
    }
  }
  return response;
}

