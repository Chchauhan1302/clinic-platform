// Reusable heart mark + wordmark, used in the navbar, login and public pages.

export function HeartIcon({ className = "h-5 w-5" }) {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" className={className} aria-hidden="true">
      <path d="M12 21s-6.7-4.35-9.33-8.07C1.1 10.7 1.6 7.6 4 6.1c1.9-1.2 4.2-.6 5.4 1L12 9.8l2.6-2.7c1.2-1.6 3.5-2.2 5.4-1 2.4 1.5 2.9 4.6 1.33 6.83C18.7 16.65 12 21 12 21z" />
    </svg>
  );
}

export default function Brand({ size = "md", light = false }) {
  const badge = size === "lg" ? "h-11 w-11" : "h-8 w-8";
  const icon = size === "lg" ? "h-6 w-6" : "h-4 w-4";
  const text = size === "lg" ? "text-lg" : "text-base";
  return (
    <span className="inline-flex items-center gap-2.5">
      <span className={`grid ${badge} place-items-center rounded-xl bg-brand-600 text-white shadow-sm shadow-brand-600/30`}>
        <HeartIcon className={icon} />
      </span>
      <span className={`font-bold ${text} ${light ? "text-white" : "text-slate-900"}`}>
        Cardiology<span className="text-brand-600">Clinic</span>
      </span>
    </span>
  );
}
