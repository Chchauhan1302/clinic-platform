import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import apiClient from "../services/apiClient";
import RiskResult from "../components/RiskResult";
import CheckupField from "../components/CheckupField";
import Skeleton from "../components/Skeleton";
import { useToast } from "../components/Toast";
import { STEPS, initialFromPatient, INITIAL_PUBLIC, toPayload } from "../services/checkupFields";
import authService from "../services/authService";

const STATUSES = ["outpatient", "admitted", "discharged", "deceased"];
const isEmpty = (v) => v === "" || v === null || v === undefined;
const ALL_FIELDS = STEPS.flatMap((s) => s.fields);

export default function PatientDetail() {
  const { id } = useParams();
  const toast = useToast();
  const [patient, setPatient] = useState(null);
  const [error, setError] = useState("");
  const [savingStatus, setSavingStatus] = useState(false);
  const [monitorReason, setMonitorReason] = useState("");
  const [savingMonitor, setSavingMonitor] = useState(false);

  // Full edit form (name / age / phone / email / notes)
  const [editing, setEditing] = useState(false);
  const [editForm, setEditForm] = useState(null);
  const [savingEdit, setSavingEdit] = useState(false);

  // Assessment form — starts blank except what the patient record already knows.
  const [showAssess, setShowAssess] = useState(false);
  const [assessForm, setAssessForm] = useState(INITIAL_PUBLIC);
  const [showMissing, setShowMissing] = useState(false);
  const [assessResult, setAssessResult] = useState(null);
  const [assessing, setAssessing] = useState(false);
  const [history, setHistory] = useState([]);

  const load = () => {
    apiClient.get(`/api/patients/${id}`)
      .then((res) => {
        setPatient(res.data);
        setAssessForm(initialFromPatient(res.data)); // prefill age/sex, rest blank
      })
      .catch((err) => setError(err.response?.data?.detail || "Could not load patient."));
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [id]);

  // Assessment history is only available via the doctor endpoint (ownership-scoped).
  // For non-doctor roles this is skipped and the history panel won't render.
  useEffect(() => {
    if (authService.getRole() !== "doctor") return;
    apiClient
      .get(`/api/doctor/patients/${id}/assessments`)
      .then((res) => setHistory(res.data || []))
      .catch(() => setHistory([])); // not assigned / not a doctor → no history
  }, [id]);

  const updateField = async (patch) => {
    setSavingStatus(true);
    try {
      const res = await apiClient.patch(`/api/patients/${id}`, patch);
      setPatient(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Update failed.");
    } finally {
      setSavingStatus(false);
    }
  };

  const setMonitoring = async (monitored) => {
    setSavingMonitor(true);
    setError("");
    try {
      const res = await apiClient.post(`/api/patients/${id}/monitor`, {
        monitored,
        reason: monitored ? monitorReason.trim() || null : null,
      });
      setPatient(res.data);
      setMonitorReason("");
      toast(monitored ? "Added to monitoring" : "Removed from monitoring");
    } catch (err) {
      setError(err.response?.data?.detail || "Could not update monitoring.");
    } finally {
      setSavingMonitor(false);
    }
  };

  const openEdit = () => {
    setEditForm({
      full_name: patient.full_name ?? "",
      age: patient.age ?? "",
      phone: patient.phone ?? "",
      email: patient.email ?? "",
      notes: patient.notes ?? "",
    });
    setEditing(true);
  };

  const saveEdit = async () => {
    if (!editForm.full_name.trim()) { setError("Name can't be empty."); return; }
    setSavingEdit(true);
    setError("");
    try {
      const res = await apiClient.patch(`/api/patients/${id}`, {
        full_name: editForm.full_name.trim(),
        age: editForm.age === "" ? null : parseInt(editForm.age, 10),
        phone: editForm.phone.trim() || null,
        email: editForm.email.trim() || null,
        notes: editForm.notes.trim() || null,
      });
      setPatient(res.data);
      setEditing(false);
      toast("Patient details saved");
    } catch (err) {
      setError(err.response?.data?.detail || "Could not save details.");
    } finally {
      setSavingEdit(false);
    }
  };

  const runAssessment = async () => {
    const missing = ALL_FIELDS.some((f) => !f.optional && isEmpty(assessForm[f.key]));
    if (missing) {
      setShowMissing(true);
      setError("Please fill in all required fields (marked *) before running the assessment.");
      return;
    }
    setShowMissing(false);
    setAssessing(true);
    setError("");
    try {
      const res = await apiClient.post(`/api/patients/${id}/assess`, toPayload(assessForm));
      setAssessResult(res.data);
      toast("Assessment saved to the patient's record");
    } catch (err) {
      setError(err.response?.data?.detail || "Assessment failed.");
    } finally {
      setAssessing(false);
    }
  };

  if (error && !patient) {
    return (
      <div>
        <Link to="/staff/assistant" className="text-sm font-medium text-brand-600 hover:text-brand-700">← Back</Link>
        <p className="mt-4 text-brand-600">{error}</p>
      </div>
    );
  }
  if (!patient) return (
    <div className="mx-auto max-w-3xl space-y-4">
      <Skeleton className="h-5 w-24" />
      <Skeleton className="h-16 w-full" />
      <Skeleton className="h-32 w-full" />
      <Skeleton className="h-32 w-full" />
    </div>
  );

  const setAssess = (k) => (e) => setAssessForm({ ...assessForm, [k]: e.target.value });
  const initials = (patient.full_name || "?").split(" ").map((n) => n[0]).join("").toUpperCase().slice(0, 2);

  return (
    <div className="mx-auto max-w-3xl">
      <Link to="/staff/assistant" className="text-sm font-medium text-brand-600 hover:text-brand-700">← Back to patients</Link>

      {/* Header */}
      <div className="mt-3 flex items-center gap-4">
        <div className="grid h-14 w-14 place-items-center rounded-2xl bg-brand-50 text-lg font-bold text-brand-600 ring-1 ring-brand-100">
          {initials}
        </div>
        <div className="flex-1">
          <h1 className="text-2xl font-bold">{patient.full_name}</h1>
          <p className="text-sm text-slate-500">
            {patient.age ?? "—"} yrs · {patient.sex === 1 ? "Male" : patient.sex === 0 ? "Female" : "—"}
            {patient.room_number ? ` · Room ${patient.room_number}` : ""}
          </p>
          {(patient.phone || patient.email) && (
            <p className="text-sm text-slate-500">
              {patient.phone || ""}{patient.phone && patient.email ? " · " : ""}{patient.email || ""}
            </p>
          )}
        </div>
        <div className="flex flex-col items-end gap-1.5">
          {patient.is_monitored && (
            <span className="badge bg-amber-50 text-amber-700 ring-1 ring-amber-200">⚠ Under monitoring</span>
          )}
          <span className="badge bg-slate-100 capitalize text-slate-600">{patient.admission_status}</span>
          {!editing && <button onClick={openEdit} className="btn-ghost px-3 py-1.5 text-xs">Edit details</button>}
        </div>
      </div>

      {error && <div className="mt-4 rounded-xl border border-brand-200 bg-brand-50 px-3.5 py-2.5 text-sm text-brand-700">{error}</div>}

      {/* Edit details */}
      {editing && editForm && (
        <div className="card mt-5 p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-800">Edit patient details</h3>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label className="label">Full name *</label>
              <input value={editForm.full_name} onChange={(e) => setEditForm({ ...editForm, full_name: e.target.value })} className="input" />
            </div>
            <div>
              <label className="label">Age</label>
              <input type="number" min="0" max="120" value={editForm.age} onChange={(e) => setEditForm({ ...editForm, age: e.target.value })} className="input" />
            </div>
            <div>
              <label className="label">Phone</label>
              <input value={editForm.phone} onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })} className="input" />
            </div>
            <div className="sm:col-span-2">
              <label className="label">Email</label>
              <input value={editForm.email} onChange={(e) => setEditForm({ ...editForm, email: e.target.value })} className="input" />
            </div>
            <div className="sm:col-span-2">
              <label className="label">Notes</label>
              <textarea rows={3} value={editForm.notes} onChange={(e) => setEditForm({ ...editForm, notes: e.target.value })} className="input" />
            </div>
          </div>
          <p className="mt-2 text-xs text-slate-400">Sex isn't editable — it's fixed at registration as it drives the model.</p>
          <div className="mt-4 flex gap-3">
            <button onClick={saveEdit} disabled={savingEdit} className="btn-primary disabled:opacity-60">
              {savingEdit ? "Saving…" : "Save changes"}
            </button>
            <button onClick={() => { setEditing(false); setError(""); }} className="btn-ghost">Cancel</button>
          </div>
        </div>
      )}

      {/* Status controls */}
      <div className="card mt-5 p-5">
        <h3 className="mb-3 text-sm font-semibold text-slate-800">Admission status</h3>
        <div className="flex flex-wrap gap-2">
          {STATUSES.map((s) => (
            <button key={s} disabled={savingStatus || patient.admission_status === s}
              onClick={() => updateField({ admission_status: s })}
              className={`rounded-xl border px-3.5 py-1.5 text-sm capitalize transition ${
                patient.admission_status === s
                  ? "border-brand-300 bg-brand-50 font-medium text-brand-700"
                  : "border-slate-300 text-slate-600 hover:bg-slate-50"
              } disabled:opacity-60`}>
              {s}
            </button>
          ))}
        </div>

        <div className="mt-4 flex items-end gap-3">
          <div>
            <label className="label">Room number</label>
            <input defaultValue={patient.room_number || ""}
              onBlur={(e) => e.target.value !== (patient.room_number || "") && updateField({ room_number: e.target.value })}
              className="input max-w-[10rem]" placeholder="e.g. 204" />
          </div>
          <span className="pb-3 text-xs text-slate-400">Click away to save</span>
        </div>
      </div>

      {/* Monitoring */}
      <div className={`card mt-5 p-5 ${patient.is_monitored ? "ring-1 ring-amber-200" : ""}`}>
        <h3 className="text-sm font-semibold text-slate-800">Monitoring</h3>
        {patient.is_monitored ? (
          <div className="mt-2">
            <p className="text-sm text-slate-600">
              This patient is in the clinic-wide <span className="font-medium text-amber-700">Monitoring</span> section.
            </p>
            {patient.monitored_reason && (
              <p className="mt-1 text-sm text-slate-500">Reason: “{patient.monitored_reason}”</p>
            )}
            <button onClick={() => setMonitoring(false)} disabled={savingMonitor}
              className="btn-ghost mt-3 px-3 py-2 disabled:opacity-60">
              {savingMonitor ? "Saving…" : "Remove from monitoring"}
            </button>
          </div>
        ) : (
          <div className="mt-2">
            <p className="text-sm text-slate-500">
              Shift a serious-condition patient into the Monitoring section so it surfaces clinic-wide.
            </p>
            <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-end">
              <div className="flex-1">
                <label className="label">Reason (optional)</label>
                <input value={monitorReason} onChange={(e) => setMonitorReason(e.target.value)}
                  className="input" placeholder="e.g. post-MI, awaiting angiography" />
              </div>
              <button onClick={() => setMonitoring(true)} disabled={savingMonitor}
                className="btn-primary disabled:opacity-60">
                {savingMonitor ? "Saving…" : "Add to monitoring"}
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Assessment */}
      <div className="card mt-5 p-5">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-slate-800">Heart-disease assessment</h3>
            <p className="text-xs text-slate-500">Age &amp; sex are filled from the record; enter the rest from your measurements.</p>
          </div>
          <button onClick={() => setShowAssess((v) => !v)} className="btn-ghost px-3 py-2">
            {showAssess ? "Hide form" : "New assessment"}
          </button>
        </div>

        {assessResult && <div className="mt-4"><RiskResult result={assessResult} /></div>}

        {showAssess && (
          <div className="mt-4">
            <div className="grid gap-4 sm:grid-cols-2">
              {ALL_FIELDS.map((f) => (
                <CheckupField key={f.key} field={f} value={assessForm[f.key]} onChange={setAssess(f.key)} showMissing={showMissing} />
              ))}
            </div>
            <button onClick={runAssessment} disabled={assessing} className="btn-primary mt-5">
              {assessing ? "Analysing…" : "Run assessment"}
            </button>
          </div>
        )}
      </div>

      {history.length > 0 && (
        <div className="card mt-5 p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-800">Assessment history</h3>
          <ul className="space-y-3">
            {history.map((a) => {
              const isPublic = a.provenance?.derived_from === "public_screening";
              return (
                <li
                  key={a.assessment_id}
                  className="rounded-lg border border-slate-200 px-4 py-3"
                >
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <span className="text-sm font-semibold text-slate-800">
                        {a.risk_level}
                      </span>
                      {a.disease_name && (
                        <span className="ml-2 text-sm text-slate-500">{a.disease_name}</span>
                      )}
                    </div>
                    <span className="text-xs text-slate-400">
                      {a.created_at ? new Date(a.created_at).toLocaleDateString() : ""}
                    </span>
                  </div>

                  {typeof a.confidence === "number" && (
                    <p className="mt-1 text-xs text-slate-500">
                      Confidence: {a.confidence}%
                    </p>
                  )}

                  {/* Provenance badge — flags assessments NOT built from measured data */}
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

                  {/* Also surface estimated cardiac fields for any assessment */}
                  {!isPublic && a.estimated_fields?.length > 0 && (
                    <p className="mt-2 text-xs text-slate-500">
                      Estimated fields: {a.estimated_fields.join(", ")}
                    </p>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}

      {patient.notes && (
        <div className="card mt-5 p-5">
          <h3 className="mb-2 text-sm font-semibold text-slate-800">Notes</h3>
          <p className="whitespace-pre-wrap text-sm text-slate-600">{patient.notes}</p>
        </div>
      )}
    </div>
  );
}
