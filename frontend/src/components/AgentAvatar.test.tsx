import {render, screen} from "@testing-library/react";
import {AgentAvatar} from "./AgentAvatar";

test("renders a stateful agent avatar with accessible status text", () => {
  render(<AgentAvatar status="thinking" label="DeepSeek Agent 正在思考" />);

  const avatar = screen.getByRole("img", {name: "DeepSeek Agent 正在思考"});
  expect(avatar).toHaveClass("agent-avatar", "agent-avatar-thinking");
  expect(screen.getByText("思考中")).toBeInTheDocument();
});
