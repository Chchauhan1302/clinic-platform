import { Routes, Route, Navigate } from "react-router-dom";
import ProtectedRoute from "./components/ProtectedRoute";
import Navbar from "./components/Navbar";
import PublicCheckup from "./pages/PublicCheckup";
import Login from "./pages/Login";
import AssistantDashboard from "./pages/AssistantDashboard";
import DoctorDashboard from "./pages/DoctorDashboard";
import AdminDashboard from "./pages/AdminDashboard";
import PatientForm from "./pages/PatientForm";
import PatientDetail from "./pages/PatientDetail";
import StaffDetail from "./pages/StaffDetail";
import AskDb from "./pages/AskDb";

// Wraps a staff page with the navbar
function Staff({ children }) {
  return (
    <>
      <Navbar />
      <div className="mx-auto max-w-6xl px-4 py-6">{children}</div>
    </>
  );
}

export default function App() {
  return (
    <Routes>
      {/* Public front door — no login */}
      <Route path="/" element={<PublicCheckup />} />
      <Route path="/login" element={<Login />} />

      {/* Assistant */}
      <Route
        path="/staff/assistant"
        element={
          <ProtectedRoute role="assistant">
            <Staff><AssistantDashboard /></Staff>
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/patients/new"
        element={
          <ProtectedRoute role="assistant">
            <Staff><PatientForm /></Staff>
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/patients/:id"
        element={
          <ProtectedRoute role="assistant">
            <Staff><PatientDetail /></Staff>
          </ProtectedRoute>
        }
      />

      {/* Doctor */}
      <Route
        path="/staff/doctor"
        element={
          <ProtectedRoute role="doctor">
            <Staff><DoctorDashboard /></Staff>
          </ProtectedRoute>
        }
      />

      {/* Admin */}
      <Route
        path="/staff/admin"
        element={
          <ProtectedRoute role="admin">
            <Staff><AdminDashboard /></Staff>
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/admin/staff/:id"
        element={
          <ProtectedRoute role="admin">
            <Staff><StaffDetail /></Staff>
          </ProtectedRoute>
        }
      />

      {/* Ask the database — read-only NL query layer (File 2), doctor + admin only */}
      <Route
        path="/staff/ask"
        element={
          <ProtectedRoute role={["doctor", "admin"]}>
            <Staff><AskDb /></Staff>
          </ProtectedRoute>
        }
      />

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
