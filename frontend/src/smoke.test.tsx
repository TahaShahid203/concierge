import { render, screen } from "@testing-library/react";

import { money } from "./api";
import { Tag, human, statusTone } from "./components/ui";

describe("ui helpers", () => {
  it("formats cents as dollars", () => expect(money(38_500_000)).toBe("$385,000"));
  it("humanises enums", () => expect(human("AWAITING_LEAD_CONFIRM")).toBe("awaiting lead confirm"));
  it("marks what needs a decision and calms the rest", () => {
    expect(statusTone("URGENT")).toBe("bad");
    expect(statusTone("OFFERS_SENT")).toBe("warn");
    expect(statusTone("CONFIRMED")).toBe("good");
    expect(statusTone("BOT_ACTIVE")).toBe("neutral");
  });
  it("renders a tag", () => {
    render(<Tag tone="good">ok</Tag>);
    expect(screen.getByText("ok")).toBeInTheDocument();
  });
});
