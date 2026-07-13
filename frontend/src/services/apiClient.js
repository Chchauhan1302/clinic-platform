import axios from "axios";
import authService from "./authService";
import { makeAuthErrorHandler } from "./authErrorHandler";

// A request MUST eventually fail. With no timeout, axios waits indefinitely, so a backend
// that accepts the connection but never replies (crash-looping, or an edge holding the
// socket open with no upstream) shows up as a spinner that never stops — the user reads
// that as "slow", not "broken". The bound is generous because a cold start on a free-tier
// host legitimately takes ~50s; anything past that is genuinely wrong, not merely waking.
export const REQUEST_TIMEOUT_MS = 60000;

// How long to wait before telling the user the server is probably waking up. Short enough
// to arrive while they're still watching, long enough that a warm request never trips it.
export const SLOW_REQUEST_HINT_MS = 8000;

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000",
  timeout: REQUEST_TIMEOUT_MS,
});

/** Turn an axios error into something a patient or staff member can act on.
 *  A timeout / no-response error has no `err.response`, so the usual
 *  `err.response.data.detail` lookup yields nothing and callers would otherwise fall back
 *  to a misleading "check your inputs" — sending someone hunting for a mistake they did
 *  not make. Name the real fault instead. */
export function describeApiError(err, fallback) {
  if (err?.code === "ECONNABORTED" || !err?.response) {
    return "The server isn’t responding. It may be starting up after a period of inactivity — please try again in a minute.";
  }
  if (err.response.status === 503) {
    return err.response.data?.detail || "The service is temporarily unavailable. Please try again shortly.";
  }
  return err.response.data?.detail || fallback;
}

apiClient.interceptors.request.use((config) => {
  const token = authService.getToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Silent-refresh on 401, single retry, concurrent-refresh de-dupe. The logic lives
// in an injectable pure function (authErrorHandler.js) so it's unit-testable without
// axios; here we wire the real dependencies.
const onAuthError = makeAuthErrorHandler({
  getRefreshToken: () => authService.getRefreshToken(),
  setAccessToken: (t) => authService.setAccessToken(t),
  logout: () => {
    authService.logout();
    if (window.location.pathname.startsWith("/staff")) {
      window.location.href = "/login";
    }
  },
  doRefresh: (rt) => apiClient.post("/api/auth/refresh", { refresh_token: rt }),
  retry: (config) => apiClient(config),
});

apiClient.interceptors.response.use((res) => res, onAuthError);

export default apiClient;
