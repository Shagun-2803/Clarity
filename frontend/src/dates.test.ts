import { describe, expect, it } from "vitest";
import { localDateString } from "./dates";

describe("localDateString", () => {
  it("uses the local calendar date, not the UTC one", () => {
    // 00:30 on 21 Dec in local time. In any zone east of UTC this instant is
    // still 20 Dec in UTC, which toISOString() would return.
    const justAfterMidnight = new Date(2026, 11, 21, 0, 30);
    expect(localDateString(justAfterMidnight)).toBe("2026-12-21");
  });

  it("pads month and day", () => {
    expect(localDateString(new Date(2026, 0, 5, 12))).toBe("2026-01-05");
  });
});
