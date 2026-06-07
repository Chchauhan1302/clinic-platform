import { useEffect, useState } from "react";
import apiClient from "../services/apiClient";
import { useToast } from "./Toast";

/**
 * Lists public self-checkup leads and lets staff convert one into a patient.
 * Used by both the admin and assistant dashboards.
 */
export default function LeadsPanel() {
  const [leads, setLeads] = useState([]);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(null);
  const toast = useToast();

  const load = () => {
    setLoading(true);
    apiClient.get("/api/leads").then((res) => setLeads(res.data)).catch(() => setLeads([])).finally(() => setLoading(false));
  };
  useEffect(() => { load(); }, []);

  const convert = async (lead) => {
    setBusy(lead.id); setMsg("");
    try {
      const res = await apiClient.post(`/api/leads/${lead.id}/convert`);
      setMsg(`✓ Converted "${res.data.full_name}" into a patient.`);
      toast(`Converted ${res.data.full_name} into a patient`);
      load();
    } catch (err) {
      setMsg(err.response?.data?.detail || "Could not convert lead.");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div>
      <p className="mb-3 text-sm text-slate-500">
        People who consented to follow-up after a public self-checkup. Convert one to onboard them as a patient.
      </p>
      {msg && <div className="mb-3 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-700">{msg}</div>}

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/80 text-left text-xs uppercase tracking-wide text-slate-400">
                <th className="px-5 py-3 font-medium">Name</th>
                <th className="px-5 py-3 font-medium">Phone</th>
                <th className="px-5 py-3 font-medium">Result</th>
                <th className="px-5 py-3 font-medium">Date</th>
                <th className="px-5 py-3 font-medium text-right">Action</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={5} className="px-5 py-12 text-center text-slate-400">Loading…</td></tr>
              ) : leads.length === 0 ? (
                <tr><td colSpan={5} className="px-5 py-12 text-center text-slate-400">No leads yet.</td></tr>
              ) : (
                leads.map((l) => (
                  <tr key={l.id} className="border-b border-slate-50 last:border-0">
                    <td className="px-5 py-3 font-medium text-slate-800">{l.contact_name || "—"}</td>
                    <td className="px-5 py-3 text-slate-600">{l.contact_phone || "—"}</td>
                    <td className="px-5 py-3 text-slate-600">{l.risk_level} ({l.confidence}%)</td>
                    <td className="px-5 py-3 text-xs text-slate-400">{l.created_at ? new Date(l.created_at).toLocaleDateString("en-IN") : ""}</td>
                    <td className="px-5 py-3 text-right">
                      {l.followed_up ? (
                        <span className="badge bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200">Converted</span>
                      ) : (
                        <button onClick={() => convert(l)} disabled={busy === l.id} className="btn-primary px-3 py-1.5 text-xs">
                          {busy === l.id ? "Converting…" : "Convert to patient"}
                        </button>
                      )}
                    </td>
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
