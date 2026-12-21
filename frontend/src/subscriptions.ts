// Types and small pure helpers for the Subscriptions page.

export type Period = "weekly" | "biweekly" | "monthly" | "yearly";

export interface RecurringSeries {
  name: string;
  transaction_type: "INCOME" | "EXPENSE";
  category: number | null;
  category_name: string | null;
  period: Period;
  median_gap_days: number;
  share_on_schedule: number;
  occurrences: number;
  first_date: string;
  last_date: string;
  amount: number;
  monthly_cost: number;
  next_expected: string;
  status: "active" | "overdue";
  transactions: { id: number; date: string; amount: number }[];
}

export interface RecurringResponse {
  series: RecurringSeries[];
  monthly_total: { expense: number; income: number };
}

// "YYYY-MM-DD" as a day number. Using UTC avoids off-by-one errors on
// daylight-saving days, when a local "day" is 23 or 25 hours long.
function dayNumber(yyyyMmDd: string): number {
  const [y, m, d] = yyyyMmDd.split("-").map(Number);
  return Date.UTC(y, m - 1, d) / 86_400_000;
}

export function daysUntil(date: string, today: string): number {
  return dayNumber(date) - dayNumber(today);
}

export function dueLabel(days: number): string {
  if (days === 0) return "today";
  if (days === 1) return "tomorrow";
  if (days === -1) return "yesterday";
  return days > 0 ? `in ${days} days` : `${-days} days ago`;
}

/** Active series whose next payment falls within the next `days` days, soonest first. */
export function upcoming(series: RecurringSeries[], today: string, days = 30): RecurringSeries[] {
  return series
    .filter((s) => s.status === "active")
    .filter((s) => {
      const d = daysUntil(s.next_expected, today);
      return d >= 0 && d <= days;
    })
    .sort((a, b) => a.next_expected.localeCompare(b.next_expected));
}

const STEP_DAYS: Partial<Record<Period, number>> = { weekly: 7, biweekly: 14 };
const STEP_MONTHS: Partial<Record<Period, number>> = { monthly: 1, yearly: 12 };

function addMonths(yyyyMmDd: string, months: number): string {
  const [y, m, d] = yyyyMmDd.split("-").map(Number);
  const index = y * 12 + (m - 1) + months;
  const year = Math.floor(index / 12);
  const month = (index % 12) + 1;
  const lastDay = new Date(Date.UTC(year, month, 0)).getUTCDate();
  return `${year}-${String(month).padStart(2, "0")}-${String(Math.min(d, lastDay)).padStart(2, "0")}`;
}

function addDays(yyyyMmDd: string, days: number): string {
  return new Date((dayNumber(yyyyMmDd) + days) * 86_400_000).toISOString().slice(0, 10);
}

/** The k-th charge after next_expected (k = 0 is next_expected itself). */
function nthCharge(s: RecurringSeries, k: number): string {
  const stepDays = STEP_DAYS[s.period];
  if (stepDays) return addDays(s.next_expected, stepDays * k);
  // Months are counted from next_expected each time, so a 31st stays a 31st.
  return addMonths(s.next_expected, (STEP_MONTHS[s.period] ?? 1) * k);
}

/** How many charges an active series should make in the next `days` days (weekly ones repeat). */
export function chargesWithin(s: RecurringSeries, today: string, days = 30): number {
  if (s.status !== "active") return 0;
  let count = 0;
  for (let k = 0; daysUntil(nthCharge(s, k), today) <= days; k++) {
    if (daysUntil(nthCharge(s, k), today) >= 0) count++;
  }
  return count;
}

const PERIOD_LABELS: Record<Period, string> = {
  weekly: "Weekly",
  biweekly: "Every 2 weeks",
  monthly: "Monthly",
  yearly: "Yearly",
};

export function periodLabel(period: Period): string {
  return PERIOD_LABELS[period];
}
