import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { PublicRiskResult } from "../components/RiskResult";

const base = {
  risk_tier: 1,
  risk_label: "Medium risk",
  risk_probability: 0.42,
  borderline: false,
  recommended_action: "Consider a checkup.",
};

describe("PublicRiskResult", () => {
  it("renders the risk label and probability", () => {
    render(<PublicRiskResult result={base} />);
    expect(screen.getByText("Medium risk")).toBeInTheDocument();
    expect(screen.getAllByText("42%").length).toBeGreaterThan(0);
  });

  it("shows the borderline notice when borderline is true", () => {
    render(<PublicRiskResult result={{ ...base, borderline: true }} />);
    expect(screen.getByText(/close to a risk-tier boundary/i)).toBeInTheDocument();
  });

  it("hides the borderline notice when borderline is false", () => {
    render(<PublicRiskResult result={base} />);
    expect(screen.queryByText(/close to a risk-tier boundary/i)).not.toBeInTheDocument();
  });

  it("renders nothing when no result is given", () => {
    const { container } = render(<PublicRiskResult result={null} />);
    expect(container).toBeEmptyDOMElement();
  });
});
