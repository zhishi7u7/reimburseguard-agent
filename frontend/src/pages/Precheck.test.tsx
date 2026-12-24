import {render, screen} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {QueryClient, QueryClientProvider} from "@tanstack/react-query";
import {MemoryRouter} from "react-router-dom";
import {describe, expect, it, vi} from "vitest";
import {ToastProvider} from "../components/ToastProvider";
import {Precheck} from "./Precheck";

vi.mock("../lib/apiClient", () => ({
  api: {
    precheck: vi.fn(async () => ({
      status: "review",
      validation: {valid: true, errors: [], warnings: []},
      risk_result: {risk_score: 20, triggered_checks: []},
      risk_score: 20,
      risk_level: "low",
      policy_result: {status: "warning", matched_rules: [{rule_id: "r1", rule_key: "meal_category_threshold", effect: "warn", detail: "餐饮超过阈值", clause_ref: "第 5.3 条"}]},
      suggestions: ["政策提醒：餐饮超过阈值"],
      checked_at: "2026-12-20"
    }))
  }
}));

describe("Precheck", () => {
  it("submits fields and renders precheck suggestions and matched rules", async () => {
    const client = new QueryClient({defaultOptions: {queries: {retry: false}}});
    render(
      <QueryClientProvider client={client}>
        <ToastProvider>
          <MemoryRouter>
            <Precheck />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>
    );
    expect(screen.getByRole("heading", {name: "报销前预检"})).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", {name: /开始预检/}));
    expect(await screen.findByText("政策提醒：餐饮超过阈值")).toBeInTheDocument();
    expect(screen.getByText("meal_category_threshold")).toBeInTheDocument();
    expect(screen.getByText("需要复核")).toBeInTheDocument();
  });
});
