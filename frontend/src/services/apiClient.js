import axios from "axios";
import authService from "./authService";

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000",
});

apiClient.interceptors.request.use((config) => {
  const token = authService.getToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

let refreshing = null; // de-dupe concurrent refreshes

apiClient.interceptors.response.use(
  (res) => res,
  async (err) => {
    const original = err.config;
    const status = err.response?.status;

    // Try a single silent refresh on a 401, but never for the refresh call itself
    // and never more than once per original request.
    const isRefreshCall = original?.url?.includes("/api/auth/refresh");
    if (status === 401 && !original?._retried && !isRefreshCall) {
      const refreshToken = authService.getRefreshToken();
      if (refreshToken) {
        try {
          original._retried = true;
          // Share one in-flight refresh across concurrent 401s.
          refreshing =
            refreshing ||
            apiClient.post("/api/auth/refresh", { refresh_token: refreshToken });
          const r = await refreshing;
          refreshing = null;
          const newAccess = r.data.access_token;
          authService.setAccessToken(newAccess);
          original.headers.Authorization = `Bearer ${newAccess}`;
          return apiClient(original); // retry the original request
        } catch (e) {
          refreshing = null;
          // Refresh failed (expired/revoked) → fall through to logout below.
        }
      }
    }

    // Hard auth failure: clear session and bounce staff to login.
    if (status === 401) {
      authService.logout();
      if (window.location.pathname.startsWith("/staff")) {
        window.location.href = "/login";
      }
    }
    return Promise.reject(err);
  }
);

export default apiClient;
