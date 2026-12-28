export const API_BASE = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/$/, "");

function getCookie(name) {
  const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[2]) : "";
}

export class ApiError extends Error {
  constructor(message, status, code = "request_error", details = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

let csrfBootstrapped = false;

export async function ensureCsrfCookie() {
  if (getCookie("csrftoken") && csrfBootstrapped) return;
  await fetch(`${API_BASE}/auth/csrf/`, { credentials: "include" });
  csrfBootstrapped = true;
}

async function parseErrorResponse(res) {
  let payload = null;
  try {
    payload = await res.json();
  } catch {
    return new ApiError(`Request failed with status ${res.status}`, res.status);
  }
  const err = payload?.error;
  return new ApiError(
    err?.message || payload?.detail || `Request failed (${res.status})`,
    res.status,
    err?.code || "request_error",
    err?.details || null
  );
}

async function rawRequest(path, { method = "GET", body = null, headers = {} } = {}, retried = false) {
  const upperMethod = method.toUpperCase();
  const isUnsafe = !["GET", "HEAD", "OPTIONS"].includes(upperMethod);
  if (isUnsafe) {
    await ensureCsrfCookie();
  }

  const finalHeaders = { ...headers };
  if (isUnsafe) {
    finalHeaders["X-CSRFToken"] = getCookie("csrftoken");
  }
  if (body !== null && !(body instanceof FormData)) {
    finalHeaders["Content-Type"] = "application/json";
  }

  const res = await fetch(`${API_BASE}${path}`, {
    method: upperMethod,
    credentials: "include",
    headers: finalHeaders,
    body: body === null ? undefined : body instanceof FormData ? body : JSON.stringify(body),
  });

  if (res.status === 401 && !retried && !path.startsWith("/auth/login") && !path.startsWith("/auth/refresh")) {
    const refreshRes = await fetch(`${API_BASE}/auth/refresh/`, {
      method: "POST",
      credentials: "include",
      headers: { "X-CSRFToken": getCookie("csrftoken") },
    });
    if (refreshRes.ok) {
      return rawRequest(path, { method, body, headers }, true);
    }
  }

  if (!res.ok) {
    throw await parseErrorResponse(res);
  }

  if (res.status === 204) return null;
  return res.json();
}

export const api = {
  get: (path) => rawRequest(path, { method: "GET" }),
  post: (path, body = null) => rawRequest(path, { method: "POST", body }),
  patch: (path, body = null) => rawRequest(path, { method: "PATCH", body }),
  put: (path, body = null) => rawRequest(path, { method: "PUT", body }),
  delete: (path) => rawRequest(path, { method: "DELETE" }),
};
