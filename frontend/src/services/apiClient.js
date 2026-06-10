import axios from "axios";
import authService from "./authService";
import { makeAuthErrorHandler } from "./authErrorHandler";

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000",
});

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
