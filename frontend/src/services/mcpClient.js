import axios from "axios";
import authService from "./authService";

// Talks to the read-only NL->SQL query service (File 2), which runs on its own port
// (8100) separate from the main API (8000). Reuses the same clinic JWT.
const mcpClient = axios.create({
  baseURL: import.meta.env.VITE_MCP_URL || "http://localhost:8100",
});

mcpClient.interceptors.request.use((config) => {
  const token = authService.getToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

mcpClient.interceptors.response.use(
  (res) => res,
  (err) => {
    // A 401 means the token is invalid/expired — bounce staff to login.
    if (err.response?.status === 401) {
      authService.logout();
      if (window.location.pathname.startsWith("/staff")) {
        window.location.href = "/login";
      }
    }
    return Promise.reject(err);
  }
);

export default mcpClient;
