import { useEffect, useState } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import apiClient from "../services/apiClient";

const ROLE_BADGE = {
  admin: "bg-brand-50 text-brand-700 ring-1 ring-brand-200",
  doctor: "bg-sky-50 text-sky-700 ring-1 ring-sky-200",
  assistant: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200",
};

const STATUS_BADGE = {
  outpatient: "bg-slate-100 text-slate-600",
  admitted: "bg-sky-50 text-sky-700 ring-1 ring-sky-200",
  discharged: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200",
  deceased: "bg-slate-200 text-slate-500",
};

const ROLE_BLURB = {
  doctor: "Reviews assigned patients and their assessment history.",
  assistant: "Onboards patients and runs front-desk assessments.",
  admin: "Manages staff, patient assignments and clinic-wide monitoring.",
};

function Stat({ label, value }) {
  return (
    <div className="card p-5">
      <p className="text-2xl font-bold text-slate-900">{value}</p>
      <p className="text-xs uppercase tracking-wide text-slate-400">{label}</p>
    </div>
  );
}

export default function StaffDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [staff, setStaff] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiClient
      .get(`/api/admin/staff/${id}`)
      .then((res) => setStaff(res.data))
      .catch((err) => setError(err.response?.data?.detail || "Could not load this staff member."));
  }, [id]);

  if (error) {
    return (
      <div>
        <Link to="/staff/admin" className="text-sm font-medium text-brand-600 hover:text-brand-700">← Back to admin</Link>
        <p className="mt-4 text-brand-600">{error}</p>
      </div>
    );
  }
  if (!staff) return <p className="text-slate-400">Loading…</p>;

  const initials = (staff.full_name || "?").split(" ").map((n) => n[0]).join("").toUpperCase().slice(0, 2);

  return (
    <div className="mx-auto max-w-3xl">
      <Link to="/staff/admin" className="text-sm font-medium text-brand-600 hover:text-brand-700">← Back to admin</Link>

      {/* Header */}
      <div className="mt-3 flex items-center gap-4">
        <div className="grid h-14 w-14 place-items-center rounded-2xl bg-slate-100 text-lg font-bold text-slate-600 ring-1 ring-slate-200">
          {initials}
        </div>
        <div className="flex-1">
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold">{staff.full_name}</h1>
            <span className={`badge capitalize ${ROLE_BADGE[staff.role] || "bg-slate-100 text-slate-600"}`}>{staff.role}</span>
          </div>
          <p className="text-sm text-slate-500">{staff.email}</p>
        </div>
        <span className={`badge ${staff.is_active ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200" : "bg-slate-200 text-slate-500"}`}>
          {staff.is_active ? "Active" : "Inactive"}
        </span>
      </div>

      <p className="mt-2 text-sm text-slate-500">{ROLE_BLURB[staff.role]}</p>

      {/* Stats */}
      <div className="mt-5 grid gap-4 sm:grid-cols-3">
        <Stat label="Assessments run" value={staff.assessments_run} />
        {staff.role === "doctor" && <Stat label="Patients assigned" value={staff.patients.length} />}
        {staff.role === "doctor" && (
          <Stat label="Under monitoring" value={staff.patients.filter((p) => p.is_monitored).length} />
        )}
        <Stat label="Joined" value={staff.created_at ? new Date(staff.created_at).toLocaleDateString("en-IN") : "—"} />
      </div>

      {/* Doctor's assigned patients */}
      {staff.role === "doctor" && (
        <div className="card mt-5 overflow-hidden">
          <div className="border-b border-slate-100 bg-slate-50/80 px-5 py-3">
            <h3 className="text-sm font-semibold text-slate-800">Assigned patients</h3>
          </div>
          {staff.patients.length === 0 ? (
            <p className="px-5 py-10 text-center text-sm text-slate-400">No patients assigned to this doctor.</p>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-100 text-left text-xs uppercase tracking-wide text-slate-400">
                  <th className="px-5 py-3 font-medium">Name</th>
                  <th className="px-5 py-3 font-medium">Room</th>
                  <th className="px-5 py-3 font-medium">Status</th>
                  <th className="px-5 py-3 font-medium">Monitoring</th>
                </tr>
              </thead>
              <tbody>
                {staff.patients.map((p) => (
                  <tr key={p.id} onClick={() => navigate(`/staff/patients/${p.id}`)}
                    className="cursor-pointer border-b border-slate-50 transition last:border-0 hover:bg-brand-50/40">
                    <td className="px-5 py-3 font-medium text-slate-800">{p.full_name}</td>
                    <td className="px-5 py-3 text-slate-600">{p.room_number || "—"}</td>
                    <td className="px-5 py-3">
                      <span className={`badge capitalize ${STATUS_BADGE[p.admission_status] || "bg-slate-100"}`}>{p.admission_status}</span>
                    </td>
                    <td className="px-5 py-3">
                      {p.is_monitored
                        ? <span className="badge bg-amber-50 text-amber-700 ring-1 ring-amber-200">⚠ Monitored</span>
                        : <span className="text-slate-400">—</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  );
}
