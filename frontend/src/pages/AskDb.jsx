import { useState } from "react";
import mcpClient from "../services/mcpClient";
import authService from "../services/authService";

const EXAMPLES_DOCTOR = [
  "How many of my patients have severe risk?",
  "List my admitted patients and their rooms",
  "Which of my patients are under monitoring?",
];
const EXAMPLES_ADMIN = [
  "How many patients have severe risk?",
  "Count patients by admission status",
  "List doctors and how many patients each is assigned",
];

function cell(value) {
  if (value === null || value === undefined || value === "") return "—";
  return String(value);
}

export default function AskDb() {
  const role = authService.getRole();
  const examples = role === "admin" ? EXAMPLES_ADMIN : EXAMPLES_DOCTOR;

  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  const ask = async (q) => {
    const text = (q ?? question).trim();
    if (!text || loading) return;
    setQuestion(text);
    setLoading(true);
    setError("");
    setResult(null);
    try {
      const res = await mcpClient.post("/mcp/call", { question: text });
      setResult(res.data);
    } catch (err) {
      const status = err.response?.status;
      const detail = err.response?.data?.detail;
      if (status === 403) {
        setError("Only doctors and admins can use the query assistant.");
      } else if (status === 400) {
        setError(detail || "That question couldn't be turned into a safe query. Try rephrasing.");
      } else {
        setError(detail || "Something went wrong running that query.");
      }
    } finally {
      setLoading(false);
    }
  };

  const onSubmit = (e) => {
    e.preventDefault();
    ask();
  };

  return (
    <div>
      <h1 className="text-2xl font-bold">Ask the database</h1>
      <p className="text-sm text-slate-500">
        Ask a question in plain English about{" "}
        {role === "admin" ? "patients and assessments across the clinic" : "your patients"}.
        Read-only — it can only look things up, never change anything.
      </p>

      <form onSubmit={onSubmit} className="card mt-5 p-5">
        <label className="label" htmlFor="q">Your question</label>
        <div className="flex flex-col gap-3 sm:flex-row">
          <input
            id="q"
            className="input flex-1"
            placeholder="e.g. how many of my patients have severe risk?"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            disabled={loading}
          />
          <button type="submit" className="btn-primary px-5 py-2.5" disabled={loading || !question.trim()}>
            {loading ? "Asking…" : "Ask"}
          </button>
        </div>

        <div className="mt-3 flex flex-wrap gap-2">
          {examples.map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => ask(ex)}
              disabled={loading}
              className="chip transition hover:bg-brand-50 hover:text-brand-700 disabled:opacity-50"
            >
              {ex}
            </button>
          ))}
        </div>
      </form>

      {error && (
        <div className="mt-4 rounded-xl border border-brand-200 bg-brand-50 px-4 py-3 text-sm text-brand-700">
          {error}
        </div>
      )}

      {result && (
        <div className="mt-4 space-y-4">
          {/* The exact SQL that was generated — shown for transparency. */}
          <div className="card p-4">
            <p className="label mb-1.5">Query that ran</p>
            <pre className="overflow-x-auto rounded-lg bg-slate-900 px-4 py-3 text-xs leading-relaxed text-slate-100">
              {result.sql}
            </pre>
            <p className="mt-2 text-xs text-slate-400">
              {result.row_count} row{result.row_count === 1 ? "" : "s"}
              {typeof result.exec_time_ms === "number" ? ` · ${Math.round(result.exec_time_ms)} ms` : ""}
            </p>
          </div>

          {/* Results table */}
          <div className="card overflow-hidden">
            {result.row_count === 0 ? (
              <p className="px-5 py-12 text-center text-sm text-slate-400">No rows matched.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-100 bg-slate-50/80 text-left text-xs uppercase tracking-wide text-slate-400">
                      {result.columns.map((c) => (
                        <th key={c} className="px-5 py-3 font-medium">{c}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {result.rows.map((row, i) => (
                      <tr key={i} className="border-b border-slate-50 last:border-0">
                        {result.columns.map((c) => (
                          <td key={c} className="px-5 py-3 text-slate-700">{cell(row[c])}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
