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

apiClient.interceptors.response.use(
  (res) => res,
  (err) => {
    // Only bounce staff out on auth failures; public endpoints never 401.
    if (err.response?.status === 401) {
      authService.logout();
      if (window.location.pathname.startsWith("/staff")) {
        window.location.href = "/login";
      }
    }
    return Promise.reject(err);
  }
);

export default apiClient;
