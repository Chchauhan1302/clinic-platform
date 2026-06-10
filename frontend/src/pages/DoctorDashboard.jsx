import { useEffect, useState } from "react";
import apiClient from "../services/apiClient";

const RISK_COLOR = {
  "No Heart Disease": "text-emerald-700",
  "Mild Risk": "text-amber-700",
  "Moderate Risk": "text-orange-700",
  "Severe Risk": "text-brand-700",
};

export default function DoctorDashboard() {
  const [patients, setPatients] = useState([]);
  const [monitored, setMonitored] = useState([]);
  const [flagged, setFlagged] = useState([]);
  const [selected, setSelected] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      apiClient.get("/api/doctor/patients"),
      apiClient.get("/api/doctor/monitoring"),
    ])
      .then(([p, m]) => { setPatients(p.data); setMonitored(m.data.monitored || []); setFlagged(m.data.flagged || []); })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const openHistory = (p) => {
    setSelected(p);
    setHistory([]);
    apiClient.get(`/api/doctor/patients/${p.id}/assessments`)
      .then((res) => setHistory(res.data))
      .catch(() => setHistory([]));
  };

  return (
    <div>
      <h1 className="text-2xl font-bold">My patients</h1>
      <p className="text-sm text-slate-500">Read-only view of patients assigned to you.</p>

      {/* Monitoring */}
      <div className="card mt-5 overflow-hidden">
        <div className="flex items-center gap-2 border-b border-amber-100 bg-amber-50 px-5 py-3">
          <span className="text-amber-600">⚠</span>
          <h3 className="text-sm font-semibold text-amber-800">Monitoring</h3>
        </div>
        <div className="space-y-4 px-5 py-4">
          {loading ? (
            <p className="text-sm text-slate-400">Loading…</p>
          ) : (
            <>
              {/* Manually flagged by staff */}
              <div>
                <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">Under monitoring</p>
                {monitored.length === 0 ? (
                  <p className="text-sm text-slate-500">None of your patients are under monitoring.</p>
                ) : (
                  <ul className="space-y-2">
                    {monitored.map((m) => (
                      <li key={m.patient_id} className="flex items-center justify-between text-sm">
                        <span className="font-medium text-slate-800">
                          {m.full_name}{m.room_number ? <span className="text-slate-400"> · Room {m.room_number}</span> : ""}
                          {m.reason ? <span className="text-slate-400"> — {m.reason}</span> : ""}
                        </span>
                        {m.latest_risk && <span className="font-semibold text-brand-600">{m.latest_risk}</span>}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {/* Auto-detected worsening */}
              <div className="border-t border-slate-100 pt-3">
                <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-400">Risk trending worse</p>
                {flagged.length === 0 ? (
                  <p className="text-sm text-slate-500">No patients trending worse. 👍</p>
                ) : (
                  <ul className="space-y-2">
                    {flagged.map((f) => (
                      <li key={f.patient_id} className="flex items-center justify-between text-sm">
                        <span className="font-medium text-slate-800">
                          {f.full_name}{f.room_number ? <span className="text-slate-400"> · Room {f.room_number}</span> : ""}
                        </span>
                        <span className="text-slate-500">{f.previous_risk} → <span className="font-semibold text-brand-600">{f.latest_risk}</span></span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </>
          )}
        </div>
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-5">
        {/* Patient list */}
        <div className="card overflow-hidden lg:col-span-3">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/80 text-left text-xs uppercase tracking-wide text-slate-400">
                <th className="px-5 py-3 font-medium">Name</th>
                <th className="px-5 py-3 font-medium">Room</th>
                <th className="px-5 py-3 font-medium">Status</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={3} className="px-5 py-12 text-center text-slate-400">Loading…</td></tr>
              ) : patients.length === 0 ? (
                <tr><td colSpan={3} className="px-5 py-12 text-center text-slate-400">No patients assigned to you.</td></tr>
              ) : (
                patients.map((p) => (
                  <tr key={p.id} onClick={() => openHistory(p)}
                    className={`cursor-pointer border-b border-slate-50 transition last:border-0 hover:bg-brand-50/40 ${selected?.id === p.id ? "bg-brand-50/60" : ""}`}>
                    <td className="px-5 py-3 font-medium text-slate-800">{p.full_name}</td>
                    <td className="px-5 py-3 text-slate-600">{p.room_number || "—"}</td>
                    <td className="px-5 py-3 capitalize text-slate-600">{p.admission_status}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* History */}
        <div className="card p-5 lg:col-span-2">
          {!selected ? (
            <div className="flex h-full min-h-32 items-center justify-center text-center text-sm text-slate-400">
              Select a patient to view their assessment history.
            </div>
          ) : (
            <>
              <h3 className="mb-3 text-sm font-semibold text-slate-800">{selected.full_name} — history</h3>
              {history.length === 0 ? (
                <p className="text-sm text-slate-400">No assessments recorded.</p>
              ) : (
                <ul className="space-y-2.5">
                  {history.map((a) => {
                    const isPublic = a.provenance?.derived_from === "public_screening";
                    return (
                      <li key={a.assessment_id} className="border-b border-slate-50 pb-2.5 last:border-0">
                        <div className="flex items-center justify-between text-sm">
                          <div>
                            <p className={`font-semibold ${RISK_COLOR[a.risk_level] || ""}`}>{a.risk_level}</p>
                            <p className="text-xs text-slate-500">{a.disease_name} · {a.confidence}%</p>
                          </div>
                          <span className="text-xs text-slate-400">
                            {a.created_at ? new Date(a.created_at).toLocaleDateString("en-IN") : ""}
                          </span>
                        </div>

                        {/* Provenance badge — flags assessments built from a public screening, not measured data */}
                        {isPublic && (
                          <div className="mt-2 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800 ring-1 ring-amber-200">
                            <span className="font-semibold">Derived from public screening.</span>{" "}
                            Several clinical fields were proxied or estimated, not measured
                            {a.provenance?.proxied_fields?.length
                              ? ` (${a.provenance.proxied_fields.join(", ")})`
                              : ""}
                            . Re-assess with real values before relying on this result.
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
