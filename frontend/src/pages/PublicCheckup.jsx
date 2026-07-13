import { useState, useRef, useEffect } from "react";
import { Link } from "react-router-dom";
import apiClient, { describeApiError, SLOW_REQUEST_HINT_MS } from "../services/apiClient";
import { PublicRiskResult } from "../components/RiskResult";
import DepartmentContact from "../components/DepartmentContact";
import Brand, { HeartIcon } from "../components/Brand";
import CheckupField from "../components/CheckupField";
import { PUBLIC_STEPS, PUBLIC_INITIAL, toPublicPayload } from "../services/checkupFields";

const isEmpty = (v) => v === "" || v === null || v === undefined;
const stepDone = (s, form) => s.fields.filter((f) => !f.optional).every((f) => !isEmpty(form[f.key]));

function PageShell({ children }) {
  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white/80 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-3xl items-center justify-between px-4">
          <Brand />
          <Link to="/login" className="btn-ghost px-3 py-2">Staff login</Link>
        </div>
      </header>
      {children}
    </div>
  );
}

export default function PublicCheckup() {
  const [step, setStep] = useState(0);
  const [form, setForm] = useState(PUBLIC_INITIAL);
  const [showMissing, setShowMissing] = useState(false);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [slow, setSlow] = useState(false);   // request is taking long enough to explain itself
  const [error, setError] = useState("");
  const slowTimer = useRef(null);

  useEffect(() => () => clearTimeout(slowTimer.current), []);

  const [consent, setConsent] = useState(false);
  const [lead, setLead] = useState({ contact_name: "", contact_phone: "", contact_email: "" });
  const [leadMsg, setLeadMsg] = useState("");

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  const isLast = step === PUBLIC_STEPS.length - 1;

  const next = () => {
    if (!stepDone(PUBLIC_STEPS[step], form)) {
      setShowMissing(true);
      setError("Please fill in all required fields on this step.");
      return;
    }
    setShowMissing(false);
    setError("");
    setStep((s) => Math.min(PUBLIC_STEPS.length - 1, s + 1));
  };

  const submit = async () => {
    const firstBad = PUBLIC_STEPS.findIndex((s) => !stepDone(s, form));
    if (firstBad !== -1) {
      setShowMissing(true);
      setError("Please complete all required fields before submitting.");
      setStep(firstBad);
      return;
    }
    setLoading(true);
    setError("");
    setSlow(false);
    slowTimer.current = setTimeout(() => setSlow(true), SLOW_REQUEST_HINT_MS);
    try {
      const res = await apiClient.post("/api/public/checkup", toPublicPayload(form));
      setResult(res.data);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      setError(describeApiError(err, "Could not run the checkup. Please check your inputs."));
    } finally {
      clearTimeout(slowTimer.current);
      setLoading(false);
      setSlow(false);
    }
  };

  const submitLead = async () => {
    setLeadMsg("");
    try {
      await apiClient.post("/api/public/lead", {
        consented: true,
        contact_name: lead.contact_name || null,
        contact_phone: lead.contact_phone || null,
        contact_email: lead.contact_email || null,
        // Map tier result to the lead schema
        predicted_class: result.risk_tier,
        risk_level: result.risk_label,
        confidence: Math.round(result.risk_probability * 100),
        inputs: toPublicPayload(form),
      });
      setLeadMsg("Thank you — the clinic will reach out to you.");
    } catch (err) {
      setLeadMsg(err.response?.data?.detail || "Could not save your details.");
    }
  };

  const restart = () => {
    setResult(null);
    setStep(0);
    setForm(PUBLIC_INITIAL);
    setShowMissing(false);
    setConsent(false);
    setLead({ contact_name: "", contact_phone: "", contact_email: "" });
    setLeadMsg("");
  };

  // ── Result screen ──────────────────────────────────────────────────────────
  if (result) {
    return (
      <PageShell>
        <div className="mx-auto max-w-2xl px-4 py-8">
          <h1 className="mb-1 text-2xl font-bold">Your heart health result</h1>
          <p className="mb-5 text-sm text-slate-500">
            Informational only — this is a population risk estimate, not a medical diagnosis.
          </p>

          <PublicRiskResult result={result} />

          <div className="mt-6">
            <DepartmentContact contact={result.department_contact} />
          </div>

          {/* Consented lead capture */}
          <div className="card mt-6 p-6">
            <h3 className="text-base font-semibold text-slate-900">Want the clinic to contact you?</h3>
            <p className="mt-1 text-sm text-slate-500">Optional. We only store your details if you tick consent below.</p>

            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              <input className="input" placeholder="Name" value={lead.contact_name}
                onChange={(e) => setLead({ ...lead, contact_name: e.target.value })} />
              <input className="input" placeholder="Phone" value={lead.contact_phone}
                onChange={(e) => setLead({ ...lead, contact_phone: e.target.value })} />
              <input className="input" placeholder="Email" value={lead.contact_email}
                onChange={(e) => setLead({ ...lead, contact_email: e.target.value })} />
            </div>

            <label className="mt-4 flex items-start gap-2.5 text-sm text-slate-600">
              <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)}
                className="mt-0.5 h-4 w-4 accent-brand-600" />
              <span>I consent to the cardiology clinic storing these details to follow up about my result.</span>
            </label>

            <button onClick={submitLead} disabled={!consent} className="btn-primary mt-4">
              Request a follow-up
            </button>
            {leadMsg && <p className="mt-3 text-sm font-medium text-emerald-700">{leadMsg}</p>}
          </div>

          <button onClick={restart} className="mt-6 inline-flex items-center gap-1.5 text-sm font-medium text-brand-600 hover:text-brand-700">
            <HeartIcon className="h-4 w-4" /> Start a new checkup
          </button>
        </div>
      </PageShell>
    );
  }

  // ── Wizard ───────────────────────────────────────────────────────────────
  const current = PUBLIC_STEPS[step];
  return (
    <PageShell>
      {/* Hero */}
      <div className="relative overflow-hidden border-b border-slate-200 bg-gradient-to-b from-brand-50 to-slate-50">
        <div className="pointer-events-none absolute -top-16 right-1/4 h-56 w-56 rounded-full bg-brand-200/40 blur-3xl" />
        <div className="mx-auto max-w-3xl px-4 py-10 text-center">
          <span className="grid mx-auto h-14 w-14 place-items-center rounded-2xl bg-brand-600 text-white shadow-lg shadow-brand-600/30">
            <HeartIcon className="h-7 w-7" />
          </span>
          <h1 className="mt-4 text-3xl font-extrabold text-slate-900">Free heart health self-checkup</h1>
          <p className="mx-auto mt-2 max-w-xl text-slate-600">
            Answer a few questions and get an instant, colour-coded estimate of your cardiovascular risk.
            No account needed — takes about a minute.
          </p>
          <div className="mt-4 flex flex-wrap items-center justify-center gap-3 text-xs">
            {[["bg-emerald-500", "Low risk"], ["bg-amber-500", "Medium risk"], ["bg-brand-500", "High risk"]].map(([c, l]) => (
              <span key={l} className="inline-flex items-center gap-1.5 rounded-full bg-white px-3 py-1 ring-1 ring-slate-200">
                <span className={`h-2 w-2 rounded-full ${c}`} /> {l}
              </span>
            ))}
          </div>
        </div>
      </div>

      <div className="mx-auto max-w-3xl px-4 py-8">
        {/* Stepper */}
        <div className="mb-6 flex items-center">
          {PUBLIC_STEPS.map((s, i) => {
            const done   = i < step;
            const active = i === step;
            return (
              <div key={s.title} className="flex flex-1 items-center last:flex-none">
                <div className="flex items-center gap-2">
                  <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-full text-xs font-semibold transition
                    ${active ? "bg-brand-600 text-white" : done ? "bg-brand-100 text-brand-700" : "bg-slate-200 text-slate-500"}`}>
                    {done ? "✓" : i + 1}
                  </span>
                  <span className={`hidden text-sm sm:block ${active ? "font-semibold text-slate-800" : "text-slate-400"}`}>
                    {s.title}
                  </span>
                </div>
                {i < PUBLIC_STEPS.length - 1 && (
                  <div className={`mx-2 h-0.5 flex-1 rounded ${done ? "bg-brand-300" : "bg-slate-200"}`} />
                )}
              </div>
            );
          })}
        </div>

        {error && (
          <div className="mb-4 rounded-xl border border-brand-200 bg-brand-50 px-4 py-2.5 text-sm text-brand-700">{error}</div>
        )}

        {current.note && (
          <div className="mb-4 flex gap-2.5 rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-800">
            <span aria-hidden>ℹ️</span><span>{current.note}</span>
          </div>
        )}

        <div className="card p-6">
          <h2 className="mb-5 text-lg font-semibold">{current.title}</h2>
          <div className="grid gap-5 sm:grid-cols-2">
            {current.fields.map((f) => (
              <div key={f.key} className={f.type === "select" && f.options?.length > 4 ? "sm:col-span-2" : ""}>
                <CheckupField field={f} value={form[f.key]} onChange={set(f.key)} showMissing={showMissing} />
              </div>
            ))}
          </div>
        </div>

        <div className="mt-6 flex items-center justify-between">
          <button onClick={() => { setStep((s) => Math.max(0, s - 1)); setError(""); }}
            disabled={step === 0} className="btn-ghost">
            ← Back
          </button>
          {isLast ? (
            <button onClick={submit} disabled={loading} className="btn-primary">
              {loading ? "Analysing…" : "Get my result →"}
            </button>
          ) : (
            <button onClick={next} className="btn-dark">Next →</button>
          )}
        </div>

        {slow && (
          <p className="mt-4 text-center text-sm text-slate-500">
            Still working — the server may be waking up after a quiet period. This can take up to a minute.
          </p>
        )}

        <p className="mt-5 text-center text-xs text-slate-400">
          Colour guidance is general and not a substitute for professional medical advice.
        </p>
      </div>
    </PageShell>
  );
}
