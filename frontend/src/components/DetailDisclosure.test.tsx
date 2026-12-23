import {render, screen} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {DetailDisclosure} from "./DetailDisclosure";

test("keeps technical detail collapsed until user expands it", async () => {
  render(<DetailDisclosure label="查看技术详情" detail="Error 401: [已脱敏]" />);

  expect(screen.queryByText(/Error 401/)).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", {name: "查看技术详情"}));
  expect(screen.getByText(/Error 401/)).toBeInTheDocument();
});
