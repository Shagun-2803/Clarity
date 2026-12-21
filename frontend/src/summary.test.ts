import { describe, expect, it } from "vitest";
import { summarize } from "./summary";

describe("summarize", () => {
  it("adds income and expenses (amounts arrive as decimal strings) and the balance", () => {
    const result = summarize([
      { amount: "1000.50", transaction_type: "INCOME" },
      { amount: "200.25", transaction_type: "EXPENSE" },
      { amount: "0.10", transaction_type: "EXPENSE" },
      { amount: "0.20", transaction_type: "EXPENSE" },
    ]);
    expect(result).toEqual({ income: 1000.5, expense: 200.55, balance: 799.95 });
  });

  it("is all zeros for no transactions", () => {
    expect(summarize([])).toEqual({ income: 0, expense: 0, balance: 0 });
  });
});
