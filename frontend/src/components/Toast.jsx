import { createContext, useCallback, useContext, useState } from "react";

const ToastContext = createContext(() => {});

// useToast() returns show(message, type) where type is "success" | "error" | "info".
export function useToast() {
  return useContext(ToastContext);
}

const STYLES = {
  success: "border-emerald-200 bg-emerald-50 text-emerald-800",
  error: "border-brand-200 bg-brand-50 text-brand-800",
  info: "border-sky-200 bg-sky-50 text-sky-800",
};
const ICONS = { success: "✓", error: "⚠", info: "ℹ" };

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);

  const show = useCallback((message, type = "success") => {
    const id = Math.random().toString(36).slice(2);
    setToasts((t) => [...t, { id, message, type }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 3200);
  }, []);

  return (
    <ToastContext.Provider value={show}>
      {children}
      <div className="pointer-events-none fixed right-4 top-4 z-50 flex w-full max-w-sm flex-col gap-2">
        {toasts.map((t) => (
          <div key={t.id}
            className={`pointer-events-auto flex items-start gap-2.5 rounded-xl border px-4 py-3 text-sm shadow-lg shadow-slate-900/5 ${STYLES[t.type] || STYLES.info}`}>
            <span aria-hidden className="mt-0.5 font-bold">{ICONS[t.type] || ICONS.info}</span>
            <span className="flex-1">{t.message}</span>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
