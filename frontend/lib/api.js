const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000";

// In-memory bearer for browsers that block cross-site cookies.
let token = null;

async function apiFetch(path, options = {}) {
  const headers = {
    ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
    ...(options.headers || {})
  };

  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    credentials: "include",
    headers
  });

  const text = await response.text();
  const data = text ? JSON.parse(text) : null;

  if (!response.ok) {
    if (response.status === 401) {
      token = null;
      if (typeof window !== "undefined" && path !== "/auth/login") {
        window.dispatchEvent(new Event("paklaw-logout"));
      }
    }
    throw new Error(data?.detail || "Request failed");
  }

  return data;
}

export async function login(username, password) {
  const data = await apiFetch("/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password })
  });
  token = data.access_token;
  return data;
}

export async function signup(username, password, inviteCode) {
  const data = await apiFetch("/auth/signup", {
    method: "POST",
    body: JSON.stringify({ username, password, invite_code: inviteCode })
  });
  token = data.access_token;
  return data;
}

export async function logout() {
  try {
    await apiFetch("/auth/logout", { method: "POST" });
  } finally {
    token = null;
  }
}

export function inviteMember(username) {
  return apiFetch("/auth/invitations", { method: "POST", body: JSON.stringify({ username }) });
}

export function getMe() {
  return apiFetch("/user/me");
}

export function runSearch(mode, payload) {
  return apiFetch(`/search/${mode}`, {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function uploadFirmPdf({ file, accessLevel }) {
  const body = new FormData();
  body.append("file", file);
  body.append("access_level", accessLevel);

  return apiFetch("/ingest/firm", {
    method: "POST",
    body
  });
}
