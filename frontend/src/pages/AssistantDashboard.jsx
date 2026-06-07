import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import apiClient from "../services/apiClient";
import LeadsPanel from "../components/LeadsPanel";

const STATUS_BADGE = {
  outpatient: "bg-slate-100 text-slate-600",
  admitted: "bg-sky-50 text-sky-700 ring-1 ring-sky-200",
  discharged: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200",
  deceased: "bg-slate-200 text-slate-500",
};

export default function AssistantDashboard() {
  const [tab, setTab] = useState("Patients");

  return (
    <div>
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Front desk</h1>
          <p className="text-sm text-slate-500">Manage patient records and onboard new leads.</p>
        </div>
        {tab === "Patients" && <Link to="/staff/patients/new" className="btn-primary">+ Add patient</Link>}
      </div>

      <div className="mb-5 flex gap-1 border-b border-slate-200">
        {["Patients", "Leads"].map((t) => (
          <button key={t} onClick={() => setTab(t)}
            className={`-mb-px border-b-2 px-4 py-2.5 text-sm font-medium transition ${
              tab === t ? "border-brand-500 text-brand-600" : "border-transparent text-slate-500 hover:text-slate-700"
            }`}>
            {t}
          </button>
        ))}
      </div>

      {tab === "Patients" ? <PatientsTab /> : <LeadsPanel />}
    </div>
  );
}

function PatientsTab() {
  const [name, setName] = useState("");
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();

  const load = (q = "") => {
    setLoading(true);
    apiClient
      .get("/api/patients/search", { params: { name: q } })
      .then((res) => setRows(res.data))
      .catch(() => setRows([]))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  return (
    <div>
      <form onSubmit={(e) => { e.preventDefault(); load(name); }} className="mb-4 flex gap-2">
        <div className="relative max-w-sm flex-1">
          <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg>
          </span>
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Search by name…" className="input pl-10" />
        </div>
        <button className="btn-ghost">Search</button>
      </form>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/80 text-left text-xs uppercase tracking-wide text-slate-400">
                <th className="px-5 py-3 font-medium">Name</th>
                <th className="px-5 py-3 font-medium">Age / Sex</th>
                <th className="px-5 py-3 font-medium">Room</th>
                <th className="px-5 py-3 font-medium">Status</th>
                <th className="px-5 py-3 font-medium">Doctor</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={5} className="px-5 py-12 text-center text-slate-400">Loading…</td></tr>
              ) : rows.length === 0 ? (
                <tr><td colSpan={5} className="px-5 py-12 text-center text-slate-400">No patients found.</td></tr>
              ) : (
                rows.map((p) => (
                  <tr key={p.id} onClick={() => navigate(`/staff/patients/${p.id}`)}
                    className="cursor-pointer border-b border-slate-50 transition last:border-0 hover:bg-brand-50/40">
                    <td className="px-5 py-3 font-medium text-slate-800">{p.full_name}</td>
                    <td className="px-5 py-3 text-slate-600">
                      {p.age ?? "—"} / {p.sex === 1 ? "M" : p.sex === 0 ? "F" : "—"}
                    </td>
                    <td className="px-5 py-3 text-slate-600">{p.room_number || "—"}</td>
                    <td className="px-5 py-3">
                      <span className={`badge capitalize ${STATUS_BADGE[p.admission_status] || "bg-slate-100"}`}>
                        {p.admission_status}
                      </span>
                    </td>
                    <td className="px-5 py-3 text-slate-500">{p.assigned_doctor_id ? "Assigned" : "—"}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
