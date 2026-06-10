const TOKEN_KEY = "clinic_token";
const REFRESH_KEY = "clinic_refresh";
const USER_KEY = "clinic_user";

const authService = {
  // Store the TokenResponse from /api/auth/login
  saveSession: (data) => {
    localStorage.setItem(TOKEN_KEY, data.access_token);
    if (data.refresh_token) localStorage.setItem(REFRESH_KEY, data.refresh_token);
    localStorage.setItem(
      USER_KEY,
      JSON.stringify({ user_id: data.user_id, full_name: data.full_name, role: data.role })
    );
  },
  logout: () => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_KEY);
    localStorage.removeItem(USER_KEY);
  },
  getToken: () => localStorage.getItem(TOKEN_KEY),
  getRefreshToken: () => localStorage.getItem(REFRESH_KEY),
  setAccessToken: (t) => localStorage.setItem(TOKEN_KEY, t),
  isAuthenticated: () => !!localStorage.getItem(TOKEN_KEY),
  getUser: () => {
    try {
      return JSON.parse(localStorage.getItem(USER_KEY) || "null");
    } catch {
      return null;
    }
  },
  getRole: () => {
    try {
      return JSON.parse(localStorage.getItem(USER_KEY) || "null")?.role || null;
    } catch {
      return null;
    }
  },
  // The dashboard a given role lands on after login
  dashboardFor: (role) =>
    ({ admin: "/staff/admin", doctor: "/staff/doctor", assistant: "/staff/assistant" }[role] || "/login"),
};

export default authService;
