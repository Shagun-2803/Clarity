import { describe, expect, it } from "vitest";
import { chargesWithin, daysUntil, dueLabel, periodLabel, upcoming } from "./subscriptions";
import type { RecurringSeries } from "./subscriptions";

const series = (name: string, next: string, status: "active" | "overdue" = "active") =>
  ({ name, next_expected: next, status }) as RecurringSeries;

describe("daysUntil", () => {
  it("counts calendar days between two local dates", () => {
    expect(daysUntil("2026-12-25", "2026-12-21")).toBe(4);
    expect(daysUntil("2027-01-01", "2026-12-21")).toBe(11);
    expect(daysUntil("2026-12-07", "2026-12-21")).toBe(-14);
  });

  it("is not thrown off by daylight-saving changes", () => {
    expect(daysUntil("2027-03-30", "2027-03-27")).toBe(3);
  });
});

describe("dueLabel", () => {
  it("speaks in plain words", () => {
    expect(dueLabel(0)).toBe("today");
    expect(dueLabel(1)).toBe("tomorrow");
    expect(dueLabel(5)).toBe("in 5 days");
    expect(dueLabel(-3)).toBe("3 days ago");
  });
});

describe("upcoming", () => {
  it("keeps active series due within the window, soonest first", () => {
    const list = [
      series("Rent", "2027-01-01"),
      series("Yoga", "2026-12-22"),
      series("Insurance", "2027-03-01"),
      series("Old gym", "2026-12-03", "overdue"),
    ];
    expect(upcoming(list, "2026-12-21", 30).map((s) => s.name)).toEqual(["Yoga", "Rent"]);
  });
});

describe("chargesWithin", () => {
  const s = (period: string, next: string) =>
    ({ period, next_expected: next, status: "active" }) as RecurringSeries;

  it("repeats weekly charges inside the window", () => {
    // 22, 29 Dec, 5, 12, 19 Jan are all within 30 days of 21 Dec.
    expect(chargesWithin(s("weekly", "2026-12-22"), "2026-12-21", 30)).toBe(5);
    expect(chargesWithin(s("biweekly", "2026-12-22"), "2026-12-21", 30)).toBe(3);
  });

  it("counts a monthly charge once, and none if it falls outside", () => {
    expect(chargesWithin(s("monthly", "2027-01-07"), "2026-12-21", 30)).toBe(1);
    expect(chargesWithin(s("monthly", "2027-02-07"), "2026-12-21", 30)).toBe(0);
  });

  it("ignores overdue series", () => {
    expect(chargesWithin({ ...s("monthly", "2026-12-07"), status: "overdue" }, "2026-12-21", 30)).toBe(0);
  });
});

describe("periodLabel", () => {
  it("capitalises the period", () => {
    expect(periodLabel("biweekly")).toBe("Every 2 weeks");
    expect(periodLabel("monthly")).toBe("Monthly");
  });
});
