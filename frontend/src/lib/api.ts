import axios, { type AxiosInstance } from "axios";

const TOKEN_KEY = "marco_token";
const REFRESH_KEY = "marco_refresh";
const REFRESH_AT_KEY = "marco_token_refreshed_at";

const MIN_REFRESH_INTERVAL_MS = 5 * 60 * 1000; // 5 minutes

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export function setRefreshToken(token: string | null): void {
  if (token) {
    localStorage.setItem(REFRESH_KEY, token);
  } else {
    localStorage.removeItem(REFRESH_KEY);
  }
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_KEY);
}

export function clearAuth(): void {
  setToken(null);
  setRefreshToken(null);
  localStorage.removeItem(REFRESH_AT_KEY);
}

let refreshPromise: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  if (refreshPromise) return refreshPromise;
  const refreshToken = getRefreshToken();
  if (!refreshToken) return null;
  refreshPromise = (async () => {
    try {
      const resp = await axios.post("/api/auth/refresh", {
        refresh_token: refreshToken,
      });
      const access = resp.data?.access_token as string | undefined;
      const nextRefresh = resp.data?.refresh_token as string | null | undefined;
      if (!access) return null;
      setToken(access);
      if (nextRefresh) setRefreshToken(nextRefresh);
      localStorage.setItem(REFRESH_AT_KEY, String(Date.now()));
      return access;
    } catch {
      clearAuth();
      return null;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

function shouldTryRefresh(): boolean {
  const last = Number(localStorage.getItem(REFRESH_AT_KEY) ?? 0);
  return Date.now() - last > MIN_REFRESH_INTERVAL_MS;
}

export const api: AxiosInstance = axios.create({
  baseURL: "/api",
  timeout: 30_000,
});

api.interceptors.request.use((config) => {
  const token = getToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (resp) => {
    // Best-effort background refresh; never block the response
    if (shouldTryRefresh()) {
      void refreshAccessToken();
    }
    return resp;
  },
  async (err) => {
    const original = err?.config as { _retried?: boolean } | undefined;
    if (err?.response?.status === 401 && original && !original._retried && getRefreshToken()) {
      const next = await refreshAccessToken();
      if (next) {
        original._retried = true;
        err.config.headers.Authorization = `Bearer ${next}`;
        return api.request(err.config);
      }
      clearAuth();
      if (location.pathname !== "/login") {
        location.href = "/login";
      }
      return Promise.reject(err);
    }
    if (err?.response?.status === 401) {
      clearAuth();
      if (location.pathname !== "/login") {
        location.href = "/login";
      }
    }
    return Promise.reject(err);
  }
);
