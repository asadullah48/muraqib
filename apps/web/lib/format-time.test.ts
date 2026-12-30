import { expect, it } from "vitest";

import { formatTime } from "@/lib/format-time";

it("shows UAE time whatever the machine's own time zone is", () => {
  expect(formatTime("2026-12-28T21:30:00Z")).toBe("29 Dec 2026, 01:30:00 (UAE time)");
});
