// "YYYY-MM-DD" for the user's local calendar day (what <input type="date"> expects).
// Date.toISOString() would give the UTC day, which is "yesterday" after local
// midnight in time zones east of UTC (e.g. India, UTC+5:30).
export function localDateString(d: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}
