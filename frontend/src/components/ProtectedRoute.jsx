import { Navigate } from "react-router-dom";
import authService from "../services/authService";

/**
 * Guards staff routes. Pass an optional `role` (a string or an array of strings) to
 * restrict access. Admin can access everything (mirrors the backend's require_role).
 */
export default function ProtectedRoute({ children, role }) {
  if (!authService.isAuthenticated()) return <Navigate to="/login" replace />;

  const current = authService.getRole();
  const allowed = Array.isArray(role) ? role : role ? [role] : null;
  if (allowed && !allowed.includes(current) && current !== "admin") {
    return <Navigate to={authService.dashboardFor(current)} replace />;
  }
  return children;
}
