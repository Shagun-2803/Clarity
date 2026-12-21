import { describe, expect, it } from "vitest";
import { axisTicks, formatMoney, formatMoneyAxis, monthLabel, niceCeiling, timesTypical } from "./charts";

describe("niceCeiling", () => {
  it("rounds up to a clean number (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8 x 10^k)", () => {
    expect(niceCeiling(3583)).toBe(4000);
    expect(niceCeiling(5291)).toBe(6000);
    expect(niceCeiling(180)).toBe(200);
    expect(niceCeiling(2400)).toBe(2500);
    expect(niceCeiling(1000)).toBe(1000);
  });

  it("handles zero and tiny values", () => {
    expect(niceCeiling(0)).toBe(1);
    expect(niceCeiling(0.43)).toBe(0.5);
  });
});

describe("axisTicks", () => {
  it("splits [0, max] into 3-6 equal steps that are themselves clean", () => {
    expect(axisTicks(4000)).toEqual([0, 1000, 2000, 3000, 4000]);
    expect(axisTicks(6000)).toEqual([0, 2000, 4000, 6000]);
    expect(axisTicks(2500)).toEqual([0, 500, 1000, 1500, 2000, 2500]);
  });
});

describe("money formatting", () => {
  it("formats values with cents", () => {
    expect(formatMoney(3583.5)).toBe("$3,583.50");
    expect(formatMoney(null)).toBe("–");
  });

  it("keeps axis labels in full under 10,000 and compact above", () => {
    expect(formatMoneyAxis(2000)).toBe("$2,000");
    expect(formatMoneyAxis(20000)).toBe("$20K");
  });
});

describe("monthLabel", () => {
  it("turns YYYY-MM into a short month name", () => {
    expect(monthLabel("2026-12")).toBe("Dec");
    expect(monthLabel("2027-01")).toBe("Jan");
  });
});

describe("timesTypical", () => {
  it("expresses an amount relative to the category median", () => {
    expect(timesTypical(412, 17.91)).toBe("23× typical");
    expect(timesTypical(30, 60)).toBe("0.5× typical");
  });
});
