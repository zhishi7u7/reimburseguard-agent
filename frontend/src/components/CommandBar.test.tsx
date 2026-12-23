import {render, screen} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {CommandBar} from "./CommandBar";

test("runs quick commands and sends typed text as an agent instruction", async () => {
  const user = userEvent.setup();
  const onRun = vi.fn();
  const onExplain = vi.fn();
  const onRestart = vi.fn();
  render(<CommandBar disabled={false} onRun={onRun} onExplain={onExplain} onRestart={onRestart} />);

  await user.click(screen.getByRole("button", {name: "重新判断"}));
  await user.click(screen.getByRole("button", {name: "解释一下为什么拦截"}));
  await user.type(screen.getByPlaceholderText("告诉 Agent 你想关注什么"), "帮我再核对金额");
  await user.click(screen.getByRole("button", {name: "发送"}));
  await user.click(screen.getByRole("button", {name: "重新开始对话"}));

  expect(onRun).toHaveBeenCalledTimes(2);
  expect(onRun).toHaveBeenLastCalledWith("帮我再核对金额");
  expect(onExplain).toHaveBeenCalledTimes(1);
  expect(onRestart).toHaveBeenCalledTimes(1);
});
