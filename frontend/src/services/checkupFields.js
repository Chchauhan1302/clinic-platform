// Shared definition of the 21 model features, used by both the public checkup
// wizard and the staff "assess patient" form. Keep keys/order aligned with the
// backend FEATURE_COLUMNS (the order here is for display only — the API keys by name).
//
// Each field may also carry:
//   help    — a plain-language explanation
//   normal  — the healthy/normal range (shown as a hint)
//   optional— true for advanced cardiac fields (kept at normal defaults for the
//             public form, since laypeople won't have ECG/angiogram numbers)
//   default — starting value
//   status  — (value) => "good" | "caution" | "bad" | null  (drives border colour)

export const NUM = "number";
export const SEL = "select";

// parse a numeric input; empty/invalid → null (neutral, no colour)
const n = (v) => {
  if (v === "" || v === null || v === undefined) return null;
  const x = parseFloat(v);
  return Number.isNaN(x) ? null : x;
};
// map a categorical value to a status via a lookup table
const cat = (table) => (v) => (v === "" || v == null ? null : table[v] ?? null);

export const STATUS_COLORS = { good: "#16a34a", caution: "#f59e0b", bad: "#dc2626" };
export const STATUS_LABELS = {
  good: "Looks healthy",
  caution: "Worth watching",
  bad: "Outside healthy range",
};
export const NEUTRAL_BORDER = "#cbd5e1"; // slate-300

export const STEPS = [
  {
    title: "Basics",
    fields: [
      {
        key: "age", label: "Age", type: NUM, min: 1, max: 120, default: "",
        help: "Your current age in years.",
        normal: "Risk rises gradually with age",
      },
      {
        key: "sex", label: "Sex", type: SEL, options: [["1", "Male"], ["0", "Female"]], default: "",
        help: "Biological sex (used by the model's training data).",
      },
      {
        key: "bmi", label: "BMI", type: NUM, min: 10, max: 80, step: 0.1, default: "",
        help: "Body Mass Index = weight(kg) ÷ height(m)². A rough body-fat measure.",
        normal: "Healthy: 18.5 – 24.9",
        status: (v) => { const x = n(v); if (x === null) return null; if (x < 18.5) return "caution"; if (x < 25) return "good"; if (x < 30) return "caution"; return "bad"; },
      },
      {
        key: "family_history", label: "Family history of heart disease", type: SEL,
        options: [["0", "No"], ["1", "Yes"]], default: "",
        help: "Has a parent or sibling had heart disease?",
        status: cat({ "0": "good", "1": "caution" }),
      },
    ],
  },
  {
    title: "Clinical",
    fields: [
      {
        key: "trestbps", label: "Resting blood pressure (mm Hg)", type: NUM, min: 50, max: 250, default: "",
        help: "Systolic (top) blood pressure measured while seated and calm.",
        normal: "Normal: < 120",
        status: (v) => { const x = n(v); if (x === null) return null; if (x < 90) return "caution"; if (x < 120) return "good"; if (x < 140) return "caution"; return "bad"; },
      },
      {
        key: "chol", label: "Cholesterol (mg/dl)", type: NUM, min: 50, max: 700, default: "",
        help: "Total cholesterol from a blood test.",
        normal: "Desirable: < 200",
        status: (v) => { const x = n(v); if (x === null) return null; if (x < 200) return "good"; if (x < 240) return "caution"; return "bad"; },
      },
      {
        key: "fbs", label: "Fasting blood sugar > 120 mg/dl", type: SEL,
        options: [["0", "No"], ["1", "Yes"]], default: "",
        help: "Was your fasting blood sugar above 120 mg/dl?",
        status: cat({ "0": "good", "1": "bad" }),
      },
      {
        key: "thalach", label: "Max heart rate achieved", type: NUM, min: 40, max: 250, default: "",
        help: "Highest heart rate reached during exercise/stress testing.",
        normal: "Roughly 220 − your age",
      },
      {
        key: "cp", label: "Chest pain type", type: SEL,
        options: [["1", "Typical angina"], ["2", "Atypical angina"], ["3", "Non-anginal"], ["4", "Asymptomatic"]],
        default: "",
        help: "The kind of chest pain you experience, if any.",
        status: cat({ "1": "bad", "2": "caution", "3": "caution", "4": "good" }),
      },
    ],
  },
  {
    title: "Cardiac (optional details)",
    // Shown only on the staff/clinical form. The public self-checkup uses a model
    // trained without these 6 ECG/angiogram fields, so the public wizard skips this step.
    clinicalOnly: true,
    note: "From an ECG or angiogram report. Leave any you don't have blank — the clinical model estimates them from the other answers instead of assuming they're normal.",
    fields: [
      {
        key: "restecg", label: "Resting ECG", type: SEL,
        options: [["0", "Normal"], ["1", "ST-T abnormality"], ["2", "LV hypertrophy"]],
        optional: true, default: "0",
        help: "Resting electrocardiogram result.",
        status: cat({ "0": "good", "1": "caution", "2": "bad" }),
      },
      {
        key: "exang", label: "Exercise-induced angina", type: SEL,
        options: [["0", "No"], ["1", "Yes"]], optional: true, default: "0",
        help: "Did physical exertion bring on chest pain?",
        status: cat({ "0": "good", "1": "bad" }),
      },
      {
        key: "oldpeak", label: "ST depression (oldpeak)", type: NUM, min: 0, max: 10, step: 0.1,
        optional: true, default: "0",
        help: "ST-segment depression induced by exercise, from an ECG.",
        normal: "Normal: ≤ 1.0",
        status: (v) => { const x = n(v); if (x === null) return null; if (x <= 1) return "good"; if (x <= 2) return "caution"; return "bad"; },
      },
      {
        key: "slope", label: "Slope of peak ST", type: SEL,
        options: [["1", "Upsloping"], ["2", "Flat"], ["3", "Downsloping"]],
        optional: true, default: "1",
        help: "Slope of the ST segment at peak exercise.",
        status: cat({ "1": "good", "2": "caution", "3": "bad" }),
      },
      {
        key: "ca", label: "Major vessels narrowed (0-4)", type: SEL,
        options: [["0", "0"], ["1", "1"], ["2", "2"], ["3", "3"], ["4", "4"]],
        optional: true, default: "0",
        help: "Number of major vessels showing narrowing on angiogram.",
        status: (v) => { if (v === "") return null; const x = parseInt(v, 10); if (x === 0) return "good"; if (x === 1) return "caution"; return "bad"; },
      },
      {
        key: "thal", label: "Thalassemia", type: SEL,
        options: [["3", "Normal"], ["6", "Fixed defect"], ["7", "Reversible defect"]],
        optional: true, default: "3",
        help: "Blood-flow (thalassemia) test result.",
        status: cat({ "3": "good", "6": "bad", "7": "caution" }),
      },
    ],
  },
  {
    title: "Lifestyle",
    fields: [
      {
        key: "smoking_status", label: "Cigarettes per day", type: NUM, min: 0, max: 60, default: "",
        help: "Average cigarettes you smoke per day (0 if you don't smoke).",
        normal: "Healthy: 0",
        status: (v) => { const x = n(v); if (x === null) return null; if (x === 0) return "good"; if (x <= 10) return "caution"; return "bad"; },
      },
      {
        key: "alcohol_consumption", label: "Alcohol units per week", type: NUM, min: 0, max: 60, default: "",
        help: "Average alcohol units per week (1 unit ≈ 1 small drink).",
        normal: "Lower risk: ≤ 7 / week",
        status: (v) => { const x = n(v); if (x === null) return null; if (x <= 7) return "good"; if (x <= 14) return "caution"; return "bad"; },
      },
      {
        key: "physical_activity", label: "Exercise hours per week", type: NUM, min: 0, max: 40, step: 0.5, default: "",
        help: "Hours of moderate physical activity per week.",
        normal: "Healthy: ≥ 3 hrs/week",
        status: (v) => { const x = n(v); if (x === null) return null; if (x >= 3) return "good"; if (x >= 1) return "caution"; return "bad"; },
      },
      {
        key: "diet_quality", label: "Diet quality", type: SEL,
        options: [["1", "1 – poor"], ["2", "2"], ["3", "3 – average"], ["4", "4"], ["5", "5 – excellent"]],
        default: "",
        help: "Rate your overall diet from 1 (poor) to 5 (excellent).",
        status: (v) => { if (v === "") return null; const x = parseInt(v, 10); if (x >= 4) return "good"; if (x === 3) return "caution"; return "bad"; },
      },
      {
        key: "stress_level", label: "Stress level (1-10)", type: NUM, min: 1, max: 10, default: "",
        help: "Your typical stress level, from 1 (very low) to 10 (very high).",
        normal: "Healthy: ≤ 3",
        status: (v) => { const x = n(v); if (x === null) return null; if (x <= 3) return "good"; if (x <= 6) return "caution"; return "bad"; },
      },
      {
        key: "sleep_hours", label: "Sleep hours per night", type: NUM, min: 0, max: 24, step: 0.5, default: "",
        help: "Average hours of sleep you get per night.",
        normal: "Healthy: 7 – 9 hrs",
        status: (v) => { const x = n(v); if (x === null) return null; if (x >= 7 && x <= 9) return "good"; if ((x >= 6 && x < 7) || (x > 9 && x <= 10)) return "caution"; return "bad"; },
      },
    ],
  },
];

export const ALL_FIELDS = STEPS.flatMap((s) => s.fields);

// Staff form: every field starts at a sensible default (a quick internal tool).
export const DEFAULTS = Object.fromEntries(
  ALL_FIELDS.map((f) => [f.key, f.default !== "" ? f.default : ({
    age: 50, sex: "1", bmi: 25, family_history: "0", trestbps: 130, chol: 200,
    fbs: "0", thalach: 150, cp: "4", smoking_status: 0, alcohol_consumption: 0,
    physical_activity: 3, diet_quality: "3", stress_level: 5, sleep_hours: 7,
  }[f.key] ?? "")])
);

// Public form: everything starts blank. Required fields must be filled; the
// optional cardiac fields stay "" ("Not sure"), which the backend estimates
// from the rest — assuming 'normal' would hide real risk.
export const INITIAL_PUBLIC = Object.fromEntries(ALL_FIELDS.map((f) => [f.key, ""]));

// Staff assessment: start blank, but pre-fill the few fields the patient record
// already knows (age, sex). Everything else stays empty rather than a dummy
// default, so the assistant fills in real measurements.
export function initialFromPatient(patient) {
  const base = { ...INITIAL_PUBLIC };
  if (patient?.age != null) base.age = String(patient.age);
  if (patient?.sex != null) base.sex = String(patient.sex);
  return base;
}

// Fields the backend expects as ints (the rest are floats)
export const INT_FIELDS = new Set([
  "sex", "cp", "fbs", "restecg", "exang", "slope", "ca", "thal",
  "diet_quality", "family_history", "stress_level",
]);

export function toPayload(form) {
  const out = {};
  for (const [k, v] of Object.entries(form)) {
    if (v === "" || v === null || v === undefined) {
      out[k] = null; // empty optional field → backend estimates it
      continue;
    }
    out[k] = INT_FIELDS.has(k) ? parseInt(v, 10) : parseFloat(v);
  }
  return out;
}

// ── Public self-checkup fields (cardiovascular risk-tier model) ───────────────
// Separate from the clinical STEPS above. These 11 objective, non-invasive inputs
// feed the Kaggle Cardiovascular Disease model — no ECG or angiogram required.
// The backend derives BMI from height + weight; all other fields map 1-to-1.

export const PUBLIC_STEPS = [
  {
    title: "About you",
    fields: [
      {
        key: "age", label: "Age", type: NUM, min: 1, max: 120, default: "",
        help: "Your current age in years.",
        normal: "Risk rises gradually with age",
      },
      {
        key: "sex", label: "Sex", type: SEL,
        options: [["1", "Male"], ["0", "Female"]], default: "",
        help: "Biological sex (used by the model's training data).",
      },
      {
        key: "height_cm", label: "Height (cm)", type: NUM, min: 100, max: 250, default: "",
        help: "Your height in centimetres.",
        normal: "e.g. 170 cm",
      },
      {
        key: "weight_kg", label: "Weight (kg)", type: NUM, min: 20, max: 300, step: 0.5, default: "",
        help: "Your weight in kilograms. BMI is calculated automatically.",
        normal: "e.g. 70 kg",
      },
    ],
  },
  {
    title: "Health numbers",
    fields: [
      {
        key: "systolic_bp", label: "Systolic blood pressure (mmHg)", type: NUM, min: 60, max: 250, default: "",
        help: "The top number when you measure your blood pressure.",
        normal: "Normal: < 120",
        status: (v) => { const x = n(v); if (x === null) return null; if (x < 90) return "caution"; if (x < 120) return "good"; if (x < 140) return "caution"; return "bad"; },
      },
      {
        key: "diastolic_bp", label: "Diastolic blood pressure (mmHg)", type: NUM, min: 40, max: 200, default: "",
        help: "The bottom number when you measure your blood pressure.",
        normal: "Normal: < 80",
        status: (v) => { const x = n(v); if (x === null) return null; if (x < 60) return "caution"; if (x < 80) return "good"; if (x < 90) return "caution"; return "bad"; },
      },
      {
        key: "cholesterol_band", label: "Cholesterol level", type: SEL,
        options: [["1", "Normal"], ["2", "Above normal"], ["3", "Well above normal"]], default: "",
        help: "Your last cholesterol test result, or your doctor's assessment.",
        status: cat({ "1": "good", "2": "caution", "3": "bad" }),
      },
      {
        key: "glucose_band", label: "Blood sugar / glucose", type: SEL,
        options: [["1", "Normal"], ["2", "Above normal (pre-diabetic)"], ["3", "Well above normal (diabetic)"]], default: "",
        help: "Your fasting blood sugar level or diabetes status.",
        status: cat({ "1": "good", "2": "caution", "3": "bad" }),
      },
    ],
  },
  {
    title: "Lifestyle",
    fields: [
      {
        key: "smoker", label: "Do you smoke?", type: SEL,
        options: [["0", "No"], ["1", "Yes"]], default: "",
        help: "Current regular smoker (cigarettes, cigars, or pipe).",
        status: cat({ "0": "good", "1": "bad" }),
      },
      {
        key: "alcohol", label: "Regular alcohol consumption?", type: SEL,
        options: [["0", "No"], ["1", "Yes"]], default: "",
        help: "Do you drink alcohol regularly (most weeks)?",
        status: cat({ "0": "good", "1": "caution" }),
      },
      {
        key: "physically_active", label: "Physically active?", type: SEL,
        options: [["0", "No"], ["1", "Yes"]], default: "",
        help: "Do you get at least 30 minutes of moderate exercise most days?",
        status: cat({ "0": "caution", "1": "good" }),
      },
    ],
  },
];

export const PUBLIC_INITIAL = {
  age: "", sex: "", height_cm: "", weight_kg: "",
  systolic_bp: "", diastolic_bp: "", cholesterol_band: "", glucose_band: "",
  smoker: "", alcohol: "", physically_active: "",
};

const PUBLIC_INT_FIELDS = new Set([
  "sex", "cholesterol_band", "glucose_band", "smoker", "alcohol", "physically_active",
]);

export function toPublicPayload(form) {
  const out = {};
  for (const [k, v] of Object.entries(form)) {
    if (v === "" || v === null || v === undefined) {
      out[k] = null;
      continue;
    }
    out[k] = PUBLIC_INT_FIELDS.has(k) ? parseInt(v, 10) : parseFloat(v);
  }
  return out;
}
