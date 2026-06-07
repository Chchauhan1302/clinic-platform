import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import apiClient from "../services/apiClient";

export default function PatientForm() {
  const [form, setForm] = useState({
    full_name: "", age: "", sex: "1", phone: "", email: "",
    room_number: "", admission_status: "outpatient", notes: "",
  });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const payload = {
        full_name: form.full_name,
        age: form.age ? parseInt(form.age, 10) : null,
        sex: form.sex === "" ? null : parseInt(form.sex, 10),
        phone: form.phone || null,
        email: form.email || null,
        room_number: form.room_number || null,
        admission_status: form.admission_status,
        notes: form.notes || null,
      };
      const res = await apiClient.post("/api/patients", payload);
      navigate(`/staff/patients/${res.data.id}`);
    } catch (err) {
      setError(err.response?.data?.detail || "Could not create patient.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-xl">
      <Link to="/staff/assistant" className="text-sm font-medium text-brand-600 hover:text-brand-700">← Back to patients</Link>
      <h1 className="mb-5 mt-2 text-2xl font-bold">Register patient</h1>

      {error && <div className="mb-4 rounded-xl border border-brand-200 bg-brand-50 px-3.5 py-2.5 text-sm text-brand-700">{error}</div>}

      <form onSubmit={submit} className="card grid gap-4 p-6 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <label className="label">Full name *</label>
          <input required value={form.full_name} onChange={set("full_name")} className="input" />
        </div>
        <div>
          <label className="label">Age</label>
          <input type="number" min="0" max="120" value={form.age} onChange={set("age")} className="input" />
        </div>
        <div>
          <label className="label">Sex</label>
          <select value={form.sex} onChange={set("sex")} className="input">
            <option value="1">Male</option>
            <option value="0">Female</option>
          </select>
        </div>
        <div>
          <label className="label">Phone</label>
          <input value={form.phone} onChange={set("phone")} className="input" />
        </div>
        <div>
          <label className="label">Email</label>
          <input value={form.email} onChange={set("email")} className="input" />
        </div>
        <div>
          <label className="label">Room number</label>
          <input value={form.room_number} onChange={set("room_number")} placeholder="e.g. ICU-3" className="input" />
        </div>
        <div>
          <label className="label">Admission status</label>
          <select value={form.admission_status} onChange={set("admission_status")} className="input">
            <option value="outpatient">Outpatient</option>
            <option value="admitted">Admitted</option>
            <option value="discharged">Discharged</option>
            <option value="deceased">Deceased</option>
          </select>
        </div>
        <div className="sm:col-span-2">
          <label className="label">Notes</label>
          <textarea value={form.notes} onChange={set("notes")} rows={3} className="input" />
        </div>

        <div className="sm:col-span-2 flex gap-3">
          <button disabled={loading} className="btn-primary">{loading ? "Saving…" : "Create patient"}</button>
          <Link to="/staff/assistant" className="btn-ghost">Cancel</Link>
        </div>
      </form>
    </div>
  );
}
