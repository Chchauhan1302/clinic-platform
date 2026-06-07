/**
 * Reusable department contact card. The emergency number is shown prominently.
 */
function Row({ icon, label, value, href }) {
  if (!value) return null;
  return (
    <div className="flex items-center gap-3">
      <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-slate-100 text-slate-500">{icon}</span>
      <div className="min-w-0">
        <div className="text-xs text-slate-400">{label}</div>
        {href ? (
          <a href={href} className="block truncate text-sm font-medium text-slate-700 hover:text-brand-600">{value}</a>
        ) : (
          <div className="truncate text-sm font-medium text-slate-700">{value}</div>
        )}
      </div>
    </div>
  );
}

export default function DepartmentContact({ contact }) {
  if (!contact) return null;
  return (
    <div className="card p-6">
      <h3 className="text-base font-semibold text-slate-900">{contact.name || "Cardiology Department"}</h3>

      {contact.emergency && (
        <a
          href={`tel:${contact.emergency}`}
          className="mt-4 flex items-center justify-between rounded-xl border border-brand-200 bg-brand-50 px-4 py-3 transition hover:bg-brand-100"
        >
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-brand-600">Emergency — call now</p>
            <p className="text-xl font-bold text-brand-700">{contact.emergency}</p>
          </div>
          <span className="grid h-10 w-10 place-items-center rounded-full bg-brand-600 text-white">
            <svg viewBox="0 0 24 24" fill="currentColor" className="h-5 w-5"><path d="M6.6 10.8a15.5 15.5 0 0 0 6.6 6.6l2.2-2.2c.3-.3.7-.4 1-.2 1.1.4 2.3.6 3.6.6.6 0 1 .4 1 1V20c0 .6-.4 1-1 1A17 17 0 0 1 3 4c0-.6.4-1 1-1h3.6c.6 0 1 .4 1 1 0 1.2.2 2.4.6 3.6.1.4 0 .8-.2 1l-2.2 2.2z"/></svg>
          </span>
        </a>
      )}

      <div className="mt-4 space-y-3">
        <Row label="Phone" value={contact.phone} href={contact.phone ? `tel:${contact.phone}` : null}
          icon={<svg viewBox="0 0 24 24" fill="currentColor" className="h-4 w-4"><path d="M6.6 10.8a15.5 15.5 0 0 0 6.6 6.6l2.2-2.2c.3-.3.7-.4 1-.2 1.1.4 2.3.6 3.6.6.6 0 1 .4 1 1V20c0 .6-.4 1-1 1A17 17 0 0 1 3 4c0-.6.4-1 1-1h3.6c.6 0 1 .4 1 1 0 1.2.2 2.4.6 3.6.1.4 0 .8-.2 1l-2.2 2.2z"/></svg>} />
        <Row label="Email" value={contact.email} href={contact.email ? `mailto:${contact.email}` : null}
          icon={<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/></svg>} />
        <Row label="Address" value={contact.address}
          icon={<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4"><path d="M12 21s-7-5.5-7-11a7 7 0 0 1 14 0c0 5.5-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/></svg>} />
      </div>
    </div>
  );
}
