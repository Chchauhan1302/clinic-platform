import { SEL, STATUS_COLORS, STATUS_LABELS, NEUTRAL_BORDER } from "../services/checkupFields";

const isEmpty = (v) => v === "" || v === null || v === undefined;

/**
 * One checkup field: label, input/select, help text, normal range and a live
 * colour-coded border (green / amber / red) reflecting the entered value.
 * Shared by the public wizard and the staff assessment form.
 */
export default function CheckupField({ field: f, value, onChange, showMissing }) {
  const missing = showMissing && !f.optional && isEmpty(value);
  const st = f.status ? f.status(value) : null;
  const borderColor = missing ? STATUS_COLORS.bad : st ? STATUS_COLORS[st] : NEUTRAL_BORDER;
  const emphasize = Boolean(st) || missing;

  return (
    <div>
      <label className="label">
        {f.label}{!f.optional && <span className="text-brand-500"> *</span>}
      </label>

      {f.type === SEL ? (
        <select className="input" value={value} onChange={onChange}
          style={{ borderColor, borderWidth: emphasize ? 2 : 1 }}>
          {f.optional
            ? <option value="">Not sure — estimate it</option>
            : <option value="" disabled>Select…</option>}
          {f.options.map(([v, lbl]) => <option key={v} value={v}>{lbl}</option>)}
        </select>
      ) : (
        <input className="input" type="number" min={f.min} max={f.max} step={f.step || 1}
          value={value} onChange={onChange}
          placeholder={f.optional ? "Not sure — leave blank" : (f.normal ? f.normal.replace(/^[^:]*:\s*/, "") : "")}
          style={{ borderColor, borderWidth: emphasize ? 2 : 1 }} />
      )}

      {f.help && <p className="mt-1.5 text-xs leading-snug text-slate-500">{f.help}</p>}

      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs">
        {f.normal && <span className="text-slate-400">{f.normal}</span>}
        {st && !isEmpty(value) && (
          <span className="inline-flex items-center gap-1 font-medium" style={{ color: STATUS_COLORS[st] }}>
            <span className="h-1.5 w-1.5 rounded-full" style={{ background: STATUS_COLORS[st] }} />
            {STATUS_LABELS[st]}
          </span>
        )}
        {missing && <span className="font-medium text-brand-600">Required</span>}
      </div>
    </div>
  );
}
