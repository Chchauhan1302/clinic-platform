const STYLES = {
  0: { ring: "ring-emerald-200", bg: "bg-emerald-50", text: "text-emerald-700", bar: "bg-emerald-500", dot: "bg-emerald-500" },
  1: { ring: "ring-amber-200", bg: "bg-amber-50", text: "text-amber-700", bar: "bg-amber-500", dot: "bg-amber-500" },
  2: { ring: "ring-orange-200", bg: "bg-orange-50", text: "text-orange-700", bar: "bg-orange-500", dot: "bg-orange-500" },
  3: { ring: "ring-brand-200", bg: "bg-brand-50", text: "text-brand-700", bar: "bg-brand-500", dot: "bg-brand-500" },
};

const PUBLIC_TIER_STYLES = {
  0: { ring: "ring-emerald-200", bg: "bg-emerald-50", text: "text-emerald-700", bar: "bg-emerald-500" },
  1: { ring: "ring-amber-200",   bg: "bg-amber-50",   text: "text-amber-700",   bar: "bg-amber-500"   },
  2: { ring: "ring-brand-200",   bg: "bg-brand-50",   text: "text-brand-700",   bar: "bg-brand-500"   },
};

const HeartSvg = () => (
  <svg viewBox="0 0 24 24" fill="currentColor" className="h-6 w-6" aria-hidden="true">
    <path d="M12 21s-6.7-4.35-9.33-8.07C1.1 10.7 1.6 7.6 4 6.1c1.9-1.2 4.2-.6 5.4 1L12 9.8l2.6-2.7c1.2-1.6 3.5-2.2 5.4-1 2.4 1.5 2.9 4.6 1.33 6.83C18.7 16.65 12 21 12 21z" />
  </svg>
);

/**
 * Tier-based result for the public cardiovascular risk screener.
 * Shows Low / Medium / High + calibrated probability bar + recommended action.
 */
export function PublicRiskResult({ result }) {
  if (!result) return null;
  const s   = PUBLIC_TIER_STYLES[result.risk_tier] ?? PUBLIC_TIER_STYLES[0];
  const pct = Math.round(result.risk_probability * 100);

  return (
    <div className={`card overflow-hidden ring-1 ${s.ring}`}>
      {/* Tier header */}
      <div className={`${s.bg} px-6 py-5`}>
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className={`grid h-11 w-11 place-items-center rounded-xl ${s.bar} text-white`}>
              <HeartSvg />
            </span>
            <div>
              <h2 className={`text-xl font-bold ${s.text}`}>{result.risk_label}</h2>
              <p className="text-sm text-slate-500">Cardiovascular risk estimate</p>
            </div>
          </div>
          <div className="text-right">
            <div className={`text-2xl font-bold ${s.text}`}>{pct}%</div>
            <div className="text-xs text-slate-500">risk probability</div>
          </div>
        </div>
      </div>

      <div className="px-6 py-5">
        {/* Probability bar with tier markers */}
        <div>
          <div className="mb-1 flex justify-between text-xs">
            <span className="text-slate-500">Risk probability</span>
            <span className="font-semibold text-slate-800">{pct}%</span>
          </div>
          <div className="relative h-3 w-full overflow-hidden rounded-full bg-slate-100">
            <div className={`h-full rounded-full transition-all ${s.bar}`} style={{ width: `${pct}%` }} />
          </div>
          <div className="mt-1 flex justify-between text-xs text-slate-400">
            <span>0%</span>
            <span>Low · Medium · High</span>
            <span>100%</span>
          </div>
        </div>

        {/* Borderline honesty notice */}
        {result.borderline && (
          <div className="mt-4 rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-600 ring-1 ring-slate-200">
            <span className="font-semibold text-slate-700">Note:</span> your result sits
            close to a risk-tier boundary, so it could shift with small changes in your
            inputs. Treat the tier as approximate and consider a professional checkup.
          </div>
        )}

        {/* Recommended action */}
        {result.recommended_action && (
          <div className="mt-5">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">Recommended action</p>
            <p className="mt-1.5 text-sm leading-relaxed text-slate-700">{result.recommended_action}</p>
          </div>
        )}

        {/* Route-generated advice */}
        {result.advice && result.advice !== result.recommended_action && (
          <p className="mt-4 border-t border-slate-100 pt-4 text-sm text-slate-600">{result.advice}</p>
        )}

        <p className="mt-5 text-xs italic text-slate-400">
          Based on ~70,000 real patients (Kaggle Cardiovascular Disease dataset).
          This is a population risk estimate — not a diagnosis.
        </p>
      </div>
    </div>
  );
}

// Human-readable names for the model's 4 output classes (0-3).
const CLASS_LABELS = {
  0: "No heart disease",
  1: "Mild risk — Angina",
  2: "Moderate risk — Coronary Artery Disease",
  3: "Severe risk — Heart attack",
};

// Plain-language explanation of each recommended test, so patients understand why.
const TEST_INFO = {
  "Regular checkup": "A routine physical and history review with your doctor.",
  "ECG": "Electrocardiogram — records your heart's electrical activity to spot rhythm problems.",
  "Cholesterol Test": "A blood test measuring lipid levels that affect artery health.",
  "Stress Test": "Monitors your heart while you exercise to reveal exertion-related issues.",
  "Echocardiogram": "An ultrasound that shows how well your heart pumps and its valves work.",
  "Angiogram": "Imaging that checks the coronary arteries for blockages.",
  "Cardiac MRI": "A detailed scan of the heart muscle and structures.",
  "Blood Tests": "Lab tests (e.g. troponin) that detect heart strain or damage.",
};

/**
 * Colour-coded verdict, confidence, a labelled probability breakdown,
 * recommended tests and the advice message.
 */
export default function RiskResult({ result }) {
  if (!result) return null;
  const s = STYLES[result.predicted_class] || STYLES[0];

  return (
    <div className={`card overflow-hidden ring-1 ${s.ring}`}>
      {/* Verdict header */}
      <div className={`${s.bg} px-6 py-5`}>
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className={`grid h-11 w-11 place-items-center rounded-xl ${s.bar} text-white`}>
              <HeartSvg />
            </span>
            <div>
              <h2 className={`text-xl font-bold ${s.text}`}>{result.risk_level}</h2>
              {result.predicted_class > 0 && (
                <p className="text-sm text-slate-600">
                  Most likely: <span className="font-medium">{result.disease_name}</span>
                </p>
              )}
            </div>
          </div>
          <div className="text-right">
            <div className={`text-2xl font-bold ${s.text}`}>{result.confidence}%</div>
            <div className="text-xs text-slate-500">confidence</div>
          </div>
        </div>
      </div>

      <div className="px-6 py-5">
        {result.advice && <p className="text-sm leading-relaxed text-slate-700">{result.advice}</p>}

        {/* Probability breakdown */}
        <div className="mt-5">
          <p className="mb-2.5 text-xs font-semibold uppercase tracking-wide text-slate-400">
            Estimated chance of each outcome
          </p>
          <div className="space-y-2.5">
            {Object.entries(result.probabilities || {})
              .sort((a, b) => b[1] - a[1])
              .map(([cls, pct]) => {
                const isTop = Number(cls) === result.predicted_class;
                return (
                  <div key={cls}>
                    <div className="mb-1 flex justify-between text-xs">
                      <span className={isTop ? "font-semibold text-slate-800" : "text-slate-500"}>
                        {CLASS_LABELS[cls] || `Class ${cls}`}
                      </span>
                      <span className={isTop ? "font-semibold text-slate-800" : "text-slate-400"}>{pct}%</span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className={`h-full rounded-full transition-all ${isTop ? s.bar : "bg-slate-300"}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
          </div>
        </div>

        {/* Recommended tests */}
        {result.recommended_tests?.length > 0 && (
          <div className="mt-5 border-t border-slate-100 pt-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">Recommended tests</p>
            <ul className="mt-2.5 space-y-2">
              {result.recommended_tests.map((t) => (
                <li key={t} className="flex gap-2.5">
                  <span className={`mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full ${s.dot}`} />
                  <div>
                    <span className="text-sm font-medium text-slate-800">{t}</span>
                    {TEST_INFO[t] && <span className="text-sm text-slate-500"> — {TEST_INFO[t]}</span>}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}
