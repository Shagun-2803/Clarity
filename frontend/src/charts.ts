// Small, pure helpers for the dashboard charts (axis maths and number formatting).

const NICE = [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
const CLEAN_STEP = [1, 2, 2.5, 5];

/** Smallest "clean" number >= value, used as the top of a y-axis. */
export function niceCeiling(value: number): number {
  if (value <= 0) return 1;
  const power = 10 ** Math.floor(Math.log10(value));
  const mantissa = value / power;
  const nice = NICE.find((n) => n >= mantissa - 1e-9) ?? 10;
  return Number((nice * power).toPrecision(12));
}

function isClean(step: number): boolean {
  const power = 10 ** Math.floor(Math.log10(step));
  return CLEAN_STEP.some((c) => Math.abs(step / power - c) < 1e-9);
}

/** Tick values 0..max in 3-6 equal steps, preferring 4, where each step is clean. */
export function axisTicks(max: number): number[] {
  const count = [4, 5, 3, 6].find((n) => isClean(max / n)) ?? 4;
  return Array.from({ length: count + 1 }, (_, i) =>
    Number(((max / count) * i).toPrecision(12)),
  );
}

const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

export function formatMoney(value: number | null | undefined): string {
  return value === null || value === undefined ? "–" : money.format(value);
}

/** Axis labels: in full below 10,000 ($2,000), compact above ($20K). */
export function formatMoneyAxis(value: number): string {
  if (value >= 10000) return `$${Math.round(value / 1000)}K`;
  return `$${value.toLocaleString("en-US")}`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function monthLabel(yyyyMm: string): string {
  return MONTHS[Number(yyyyMm.slice(5, 7)) - 1];
}

/** "23× typical": how an anomalous amount compares with its category's median. */
export function timesTypical(amount: number, median: number): string {
  const ratio = amount / median;
  return `${ratio >= 10 ? Math.round(ratio) : Number(ratio.toFixed(1))}× typical`;
}
