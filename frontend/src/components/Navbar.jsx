import { Link, useNavigate } from "react-router-dom";
import authService from "../services/authService";
import Brand from "./Brand";

const ROLE_BADGE = {
  admin: "bg-brand-50 text-brand-700 ring-1 ring-brand-200",
  doctor: "bg-sky-50 text-sky-700 ring-1 ring-sky-200",
  assistant: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200",
};

export default function Navbar() {
  const navigate = useNavigate();
  const user = authService.getUser();
  const role = user?.role;

  const initials = (user?.full_name || "?")
    .split(" ")
    .map((n) => n[0])
    .join("")
    .toUpperCase()
    .slice(0, 2);

  const handleLogout = () => {
    authService.logout();
    navigate("/login");
  };

  return (
    <nav className="sticky top-0 z-20 border-b border-slate-200 bg-white/80 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4">
        <Link to={authService.dashboardFor(role)} className="transition hover:opacity-80">
          <Brand />
        </Link>

        <div className="flex items-center gap-3">
          {(role === "doctor" || role === "admin") && (
            <Link
              to="/staff/ask"
              className="hidden rounded-lg px-3 py-2 text-sm font-medium text-slate-600 transition hover:bg-brand-50 hover:text-brand-700 sm:inline-block"
            >
              Ask DB
            </Link>
          )}

          <span className={`badge capitalize ${ROLE_BADGE[role] || "bg-slate-100 text-slate-600"}`}>
            {role}
          </span>

          <div className="hidden items-center gap-2 sm:flex">
            <div className="grid h-9 w-9 place-items-center rounded-full bg-slate-100 text-xs font-semibold text-slate-600">
              {initials}
            </div>
            <span className="text-sm font-medium text-slate-700">{user?.full_name}</span>
          </div>

          <button onClick={handleLogout} className="btn-ghost px-3 py-2">
            Sign out
          </button>
        </div>
      </div>
    </nav>
  );
}
