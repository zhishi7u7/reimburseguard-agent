import {render, screen} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {Stepper} from "./Stepper";

test("allows returning to completed steps but blocks future steps", async () => {
  const user = userEvent.setup();
  const onChange = vi.fn();
  render(
    <Stepper
      current="policy"
      completed={["recognition", "matching"]}
      onChange={onChange}
      steps={[
        {id: "recognition", label: "识别核对"},
        {id: "matching", label: "交易匹配"},
        {id: "policy", label: "政策校验"},
        {id: "agent", label: "智能处理"}
      ]}
    />
  );

  await user.click(screen.getByRole("button", {name: /识别核对/}));
  await user.click(screen.getByRole("button", {name: /智能处理/}));

  expect(onChange).toHaveBeenCalledWith("recognition");
  expect(onChange).not.toHaveBeenCalledWith("agent");
  expect(screen.getByRole("button", {name: /智能处理/})).toBeDisabled();
});


test("highlights agent step while the agent is running", () => {
  render(
    <Stepper
      current="agent"
      completed={["recognition", "matching", "policy"]}
      agentActiveStepId="agent"
      onChange={vi.fn()}
      steps={[
        {id: "recognition", label: "识别核对"},
        {id: "matching", label: "交易匹配"},
        {id: "policy", label: "政策校验"},
        {id: "agent", label: "智能处理"}
      ]}
    />
  );

  expect(screen.getByRole("button", {name: /智能处理/})).toHaveClass("is-agent-active");
});
