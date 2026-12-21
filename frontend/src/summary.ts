// Totals for the dashboard cards, computed from the transaction list.

export interface Totals {
  income: number;
  expense: number;
  balance: number;
}

// The API sends amounts as decimal strings ("12.30"). Adding them as floats drifts
// (0.1 + 0.2 = 0.30000000000000004), so they are added as whole cents.
function toCents(amount: string): number {
  return Math.round(parseFloat(amount) * 100);
}

export function summarize(
  transactions: { amount: string; transaction_type: "INCOME" | "EXPENSE" }[],
): Totals {
  let income = 0;
  let expense = 0;
  for (const t of transactions) {
    if (t.transaction_type === "INCOME") income += toCents(t.amount);
    else expense += toCents(t.amount);
  }
  return { income: income / 100, expense: expense / 100, balance: (income - expense) / 100 };
}
