import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import apiClient from "../services/apiClient";
import LeadsPanel from "../components/LeadsPanel";
import { SkeletonRows } from "../components/Skeleton";
import { useToast } from "../components/Toast";

const TABS = ["Patients", "Staff", "Leads", "Monitoring"];

const ROLE_BADGE = {
  admin: "bg-brand-50 text-brand-700 ring-1 ring-brand-200",
  doctor: "bg-sky-50 text-sky-700 ring-1 ring-sky-200",
  assistant: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200",
};

export default function AdminDashboard() {
  const [tab, setTab] = useState("Patients");
  return (
    <div>
      <h1 className="text-2xl font-bold">Admin</h1>
      <p className="text-sm text-slate-500">Assign patients, manage staff, review leads and clinic-wide monitoring.</p>

      <div className="mt-5 flex gap-1 border-b border-slate-200">
        {TABS.map((t) => (
          <button key={t} onClick={() => setTab(t)}
            className={`-mb-px border-b-2 px-4 py-2.5 text-sm font-medium transition ${
              tab === t ? "border-brand-500 text-brand-600" : "border-transparent text-slate-500 hover:text-slate-700"
            }`}>
            {t}
          </button>
        ))}
      </div>

      <div className="mt-5">
        {tab === "Patients" && <PatientsTab />}
        {tab === "Staff" && <StaffTab />}
        {tab === "Leads" && <LeadsPanel />}
        {tab === "Monitoring" && <MonitoringTab />}
      </div>
    </div>
  );
}

function TableCard({ head, children, empty, isEmpty }) {
  return (
    <div className="card overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-100 bg-slate-50/80 text-left text-xs uppercase tracking-wide text-slate-400">
              {head.map((h) => <th key={h} className="px-5 py-3 font-medium">{h}</th>)}
            </tr>
          </thead>
          <tbody>
            {isEmpty ? <tr><td colSpan={head.length} className="px-5 py-12 text-center text-slate-400">{empty}</td></tr> : children}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ── All patients + assign doctor ─────────────────────────────────────────────
function PatientsTab() {
  const [patients, setPatients] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();
  const toast = useToast();

  const load = () => {
    Promise.all([apiClient.get("/api/admin/patients"), apiClient.get("/api/admin/doctors")])
      .then(([p, d]) => { setPatients(p.data); setDoctors(d.data); })
      .finally(() => setLoading(false));
  };
  useEffect(() => { load(); }, []);

  const assign = async (patientId, doctorId) => {
    if (!doctorId) return;
    const doc = doctors.find((d) => d.id === doctorId);
    await apiClient.post(`/api/admin/patients/${patientId}/assign`, null, { params: { doctor_id: doctorId } });
    toast(`Assigned to ${doc ? doc.full_name : "doctor"}`);
    load();
  };

  if (loading) return <SkeletonRows rows={5} />;

  return (
    <TableCard head={["Name", "Status", "Assigned doctor"]} empty="No patients yet." isEmpty={patients.length === 0}>
      {patients.map((p) => (
        <tr key={p.id} className="border-b border-slate-50 last:border-0">
          <td className="px-5 py-3">
            <button onClick={() => navigate(`/staff/patients/${p.id}`)}
              className="font-medium text-slate-800 hover:text-brand-600 hover:underline">
              {p.full_name}
            </button>
            {p.is_monitored && <span className="ml-2 badge bg-amber-50 text-amber-700 ring-1 ring-amber-200">⚠ Monitored</span>}
          </td>
          <td className="px-5 py-3 capitalize text-slate-600">{p.admission_status}</td>
          <td className="px-5 py-3">
            <select value={p.assigned_doctor_id || ""} onChange={(e) => assign(p.id, e.target.value)}
              className="input max-w-xs py-1.5 text-sm">
              <option value="">— Unassigned —</option>
              {doctors.map((d) => <option key={d.id} value={d.id}>{d.full_name}</option>)}
            </select>
          </td>
        </tr>
      ))}
    </TableCard>
  );
}

// ── Staff list + create ──────────────────────────────────────────────────────
function StaffTab() {
  const [staff, setStaff] = useState([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState({ email: "", full_name: "", password: "", role: "assistant" });
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const navigate = useNavigate();
  const toast = useToast();
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const load = () => {
    setLoading(true);
    apiClient.get("/api/admin/staff").then((res) => setStaff(res.data)).finally(() => setLoading(false));
  };
  useEffect(() => { load(); }, []);

  const submit = async (e) => {
    e.preventDefault();
    setMsg(""); setError("");
    try {
      const res = await apiClient.post("/api/admin/staff", form);
      setMsg(`Created ${res.data.email} (${res.data.role}).`);
      toast(`Staff account created for ${res.data.email}`);
      setForm({ email: "", full_name: "", password: "", role: "assistant" });
      load();
    } catch (err) {
      setError(err.response?.data?.detail || "Could not create staff.");
    }
  };

  const counts = staff.reduce((a, u) => ({ ...a, [u.role]: (a[u.role] || 0) + 1 }), {});

  return (
    <div className="grid gap-6 lg:grid-cols-5">
      {/* Staff list */}
      <div className="lg:col-span-3">
        <div className="mb-3 flex flex-wrap gap-2">
          {["admin", "doctor", "assistant"].map((r) => (
            <span key={r} className={`badge capitalize ${ROLE_BADGE[r]}`}>{r}s: {counts[r] || 0}</span>
          ))}
        </div>
        <TableCard head={["Name", "Email", "Role", "Status"]} empty="No staff yet." isEmpty={!loading && staff.length === 0}>
          {loading ? (
            <tr><td colSpan={4} className="px-5 py-10 text-center text-slate-400">Loading…</td></tr>
          ) : staff.map((u) => (
            <tr key={u.id} onClick={() => navigate(`/staff/admin/staff/${u.id}`)}
              className="cursor-pointer border-b border-slate-50 transition last:border-0 hover:bg-brand-50/40">
              <td className="px-5 py-3 font-medium text-slate-800 hover:text-brand-600">{u.full_name}</td>
              <td className="px-5 py-3 text-slate-600">{u.email}</td>
              <td className="px-5 py-3"><span className={`badge capitalize ${ROLE_BADGE[u.role] || "bg-slate-100 text-slate-600"}`}>{u.role}</span></td>
              <td className="px-5 py-3">
                <span className={`badge ${u.is_active ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200" : "bg-slate-200 text-slate-500"}`}>
                  {u.is_active ? "Active" : "Inactive"}
                </span>
              </td>
            </tr>
          ))}
        </TableCard>
      </div>

      {/* Create form */}
      <form onSubmit={submit} className="card grid h-fit gap-4 p-6 lg:col-span-2">
        <h3 className="text-base font-semibold text-slate-900">Add staff account</h3>
        {msg && <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-700">{msg}</div>}
        {error && <div className="rounded-xl border border-brand-200 bg-brand-50 px-3.5 py-2.5 text-sm text-brand-700">{error}</div>}

        <div>
          <label className="label">Full name</label>
          <input required value={form.full_name} onChange={set("full_name")} className="input" />
        </div>
        <div>
          <label className="label">Email</label>
          <input type="email" required value={form.email} onChange={set("email")} className="input" placeholder="staff@clinic.com" />
        </div>
        <div>
          <label className="label">Password</label>
          <input type="password" required value={form.password} onChange={set("password")} className="input" />
        </div>
        <div>
          <label className="label">Role</label>
          <select value={form.role} onChange={set("role")} className="input">
            <option value="assistant">Assistant</option>
            <option value="doctor">Doctor</option>
            <option value="admin">Admin</option>
          </select>
        </div>
        <button className="btn-primary">Create account</button>
      </form>
    </div>
  );
}

// ── Clinic-wide monitoring ───────────────────────────────────────────────────
function MonitoringTab() {
  const [monitored, setMonitored] = useState([]);
  const [flagged, setFlagged] = useState([]);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();
  const toast = useToast();

  const load = () => {
    setLoading(true);
    apiClient.get("/api/admin/monitoring")
      .then((res) => { setMonitored(res.data.monitored || []); setFlagged(res.data.flagged || []); })
      .finally(() => setLoading(false));
  };
  useEffect(() => { load(); }, []);

  const removeFromMonitoring = async (patientId) => {
    await apiClient.post(`/api/patients/${patientId}/monitor`, { monitored: false });
    toast("Removed from monitoring");
    load();
  };

  if (loading) return <SkeletonRows rows={5} />;

  return (
    <div className="space-y-5">
      {/* Manually monitored — serious-condition patients staff shifted here */}
      <div className="card overflow-hidden">
        <div className="flex items-center gap-2 border-b border-amber-100 bg-amber-50 px-5 py-3">
          <span className="text-amber-600">⚠</span>
          <h3 className="text-sm font-semibold text-amber-800">Under monitoring</h3>
          <span className="badge bg-amber-100 text-amber-700">{monitored.length}</span>
        </div>
        <div className="px-5 py-4">
          {monitored.length === 0 ? (
            <p className="text-sm text-slate-500">
              No patients under monitoring. Open a patient and use “Add to monitoring” to flag serious cases here.
            </p>
          ) : (
            <ul className="space-y-3">
              {monitored.map((m) => (
                <li key={m.patient_id} className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <button onClick={() => navigate(`/staff/patients/${m.patient_id}`)}
                      className="text-sm font-semibold text-slate-800 hover:text-brand-600 hover:underline">
                      {m.full_name}
                    </button>
                    <span className="text-xs text-slate-400">
                      {m.room_number ? ` · Room ${m.room_number}` : ""} · {m.admission_status}
                      {m.latest_risk ? <> · latest: <span className="font-medium text-brand-600">{m.latest_risk}</span></> : ""}
                    </span>
                    {m.reason && <p className="mt-0.5 text-xs text-slate-500">“{m.reason}”</p>}
                  </div>
                  <button onClick={() => removeFromMonitoring(m.patient_id)}
                    className="shrink-0 rounded-lg border border-slate-300 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-50">
                    Remove
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* Auto-detected worsening risk */}
      <div className="card overflow-hidden">
        <div className="flex items-center gap-2 border-b border-slate-100 bg-slate-50 px-5 py-3">
          <span className="text-slate-400">📈</span>
          <h3 className="text-sm font-semibold text-slate-700">Risk trending worse (auto-detected)</h3>
          <span className="badge bg-slate-200 text-slate-600">{flagged.length}</span>
        </div>
        <div className="px-5 py-4">
          {flagged.length === 0 ? (
            <p className="text-sm text-slate-500">No patients trending worse. 👍</p>
          ) : (
            <ul className="space-y-2">
              {flagged.map((f) => (
                <li key={f.patient_id} className="flex items-center justify-between text-sm">
                  <button onClick={() => navigate(`/staff/patients/${f.patient_id}`)}
                    className="font-medium text-slate-800 hover:text-brand-600 hover:underline">
                    {f.full_name}{f.room_number ? <span className="text-slate-400"> · Room {f.room_number}</span> : ""}
                  </button>
                  <span className="text-slate-500">{f.previous_risk} → <span className="font-semibold text-brand-600">{f.latest_risk}</span></span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
