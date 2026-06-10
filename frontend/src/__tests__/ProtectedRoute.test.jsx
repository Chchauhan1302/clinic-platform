import { render, screen } from "@testing-library/react";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { describe, it, expect, vi, beforeEach } from "vitest";
import ProtectedRoute from "../components/ProtectedRoute";
import authService from "../services/authService";

// Mock the auth service so we control auth state per test.
vi.mock("../services/authService", () => ({
  default: {
    isAuthenticated: vi.fn(),
    getRole: vi.fn(),
    dashboardFor: vi.fn(() => "/staff/assistant"),
  },
}));

function renderAt(ui) {
  return render(
    <MemoryRouter initialEntries={["/secret"]}>
      <Routes>
        <Route path="/secret" element={ui} />
        <Route path="/login" element={<div>LOGIN PAGE</div>} />
        <Route path="/staff/assistant" element={<div>ASSISTANT DASH</div>} />
      </Routes>
    </MemoryRouter>
  );
}

describe("ProtectedRoute", () => {
  beforeEach(() => vi.clearAllMocks());

  it("redirects unauthenticated users to /login", () => {
    authService.isAuthenticated.mockReturnValue(false);
    renderAt(<ProtectedRoute><div>SECRET</div></ProtectedRoute>);
    expect(screen.getByText("LOGIN PAGE")).toBeInTheDocument();
    expect(screen.queryByText("SECRET")).not.toBeInTheDocument();
  });

  it("allows an authenticated user with the right role", () => {
    authService.isAuthenticated.mockReturnValue(true);
    authService.getRole.mockReturnValue("doctor");
    renderAt(<ProtectedRoute role="doctor"><div>SECRET</div></ProtectedRoute>);
    expect(screen.getByText("SECRET")).toBeInTheDocument();
  });

  it("redirects a wrong-role user to their own dashboard", () => {
    authService.isAuthenticated.mockReturnValue(true);
    authService.getRole.mockReturnValue("assistant");
    renderAt(<ProtectedRoute role="doctor"><div>SECRET</div></ProtectedRoute>);
    expect(screen.getByText("ASSISTANT DASH")).toBeInTheDocument();
    expect(screen.queryByText("SECRET")).not.toBeInTheDocument();
  });

  it("lets admin through any role gate", () => {
    authService.isAuthenticated.mockReturnValue(true);
    authService.getRole.mockReturnValue("admin");
    renderAt(<ProtectedRoute role="doctor"><div>SECRET</div></ProtectedRoute>);
    expect(screen.getByText("SECRET")).toBeInTheDocument();
  });
});
