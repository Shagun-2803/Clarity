import { useEffect, useState } from "react";
import api from "../api/api";
import NavBar from "../components/NavBar";
import { formatMoney } from "../charts";
import { localDateString } from "../dates";
import {
  chargesWithin,
  daysUntil,
  dueLabel,
  periodLabel,
  upcoming,
  type RecurringResponse,
  type RecurringSeries,
} from "../subscriptions";

export default function Subscriptions() {
  const [data, setData] = useState<RecurringResponse | null>(null);
  const [failed, setFailed] = useState(false);
  const today = localDateString(new Date());

  useEffect(() => {
    let active = true;
    api
      .get<RecurringResponse>("transactions/recurring/")
      .then((response) => active && setData(response.data))
      .catch(() => active && setFailed(true));
    return () => {
      active = false;
    };
  }, []);

  const expenses = data?.series.filter((s) => s.transaction_type === "EXPENSE") ?? [];
  const income = data?.series.filter((s) => s.transaction_type === "INCOME") ?? [];
  const soon = data ? upcoming(data.series, today, 30) : [];

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col">
      <NavBar />
      <main className="flex-grow max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8 w-full">
        <h2 className="text-xl font-bold text-gray-800">Subscriptions and recurring payments</h2>
        <p className="text-sm text-gray-500 mb-6">
          Found automatically in your transactions: the same merchant, charged at a regular
          interval (weekly, every 2 weeks, monthly or yearly).
        </p>

        {failed && <p className="text-sm text-red-600">Could not load recurring payments.</p>}
        {!data && !failed && <p className="text-sm text-gray-500">Loading…</p>}

        {data && (
          <>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
              <Stat label="Recurring expenses per month" value={formatMoney(data.monthly_total.expense)}
                note={plural(expenses.length, "subscription or bill", "subscriptions and bills")} />
              <Stat label="Recurring income per month" value={formatMoney(data.monthly_total.income)}
                note={plural(income.length, "regular payment in", "regular payments in")} />
              <Stat label="Expected charges, next 30 days"
                value={formatMoney(expenses.reduce((sum, s) => sum + s.amount * chargesWithin(s, today, 30), 0))}
                note={plural(expenses.reduce((n, s) => n + chargesWithin(s, today, 30), 0),
                  "charge", "charges")} />
            </div>

            {data.series.length === 0 ? (
              <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100 text-sm text-gray-500">
                No recurring payments found yet. A payment needs at least 3 charges at a
                regular interval before it shows up here.
              </div>
            ) : (
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                <div className="lg:col-span-2 space-y-6">
                  <SeriesTable title="Subscriptions and bills" series={expenses} today={today} />
                  {income.length > 0 && (
                    <SeriesTable title="Regular income" series={income} today={today} />
                  )}
                </div>
                <ComingUp series={soon} today={today} />
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}

function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

function Stat({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100">
      <p className="text-sm font-medium text-gray-500">{label}</p>
      <p className="text-2xl font-bold mt-2 text-gray-900">{value}</p>
      <p className="text-xs text-gray-500 mt-1">{note}</p>
    </div>
  );
}

function SeriesTable({ title, series, today }: { title: string; series: RecurringSeries[]; today: string }) {
  if (series.length === 0) return null;
  return (
    <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100 overflow-x-auto">
      <h3 className="text-lg font-bold text-gray-800 mb-3">{title}</h3>
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs text-gray-500 border-b">
            <th className="py-1 font-medium">Name</th>
            <th className="py-1 font-medium">How often</th>
            <th className="py-1 pl-4 font-medium text-right">Amount</th>
            <th className="py-1 pl-4 font-medium text-right">Per month</th>
            <th className="py-1 font-medium pl-4">Next expected</th>
          </tr>
        </thead>
        <tbody>
          {series.map((s) => {
            const days = daysUntil(s.next_expected, today);
            const history = s.transactions.map((t) => `${t.date}: ${formatMoney(t.amount)}`).join("\n");
            return (
              <tr key={`${s.transaction_type}-${s.name}`} className="border-b last:border-0 align-top">
                <td className="py-2">
                  <div className="font-medium text-gray-900">{s.name}</div>
                  <div className="text-xs text-gray-500">
                    {s.category_name ?? "Uncategorised"} ·{" "}
                    <span title={history} className="underline decoration-dotted cursor-help">
                      {s.occurrences} payments since {s.first_date}
                    </span>
                  </div>
                </td>
                <td className="py-2 text-gray-700">{periodLabel(s.period)}</td>
                <td className="py-2 pl-4 text-right text-gray-900">{formatMoney(s.amount)}</td>
                <td className="py-2 pl-4 text-right font-medium text-gray-900">{formatMoney(s.monthly_cost)}</td>
                <td className="py-2 pl-4">
                  <div className="text-gray-900">{s.next_expected}</div>
                  {s.status === "overdue" ? (
                    <div className="text-xs text-amber-800" title={`Last payment ${s.last_date}`}>
                      ⚠ Late: expected {dueLabel(days)}. Cancelled?
                    </div>
                  ) : (
                    <div className="text-xs text-gray-500">{dueLabel(days)}</div>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function ComingUp({ series, today }: { series: RecurringSeries[]; today: string }) {
  return (
    <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100 self-start">
      <h3 className="text-lg font-bold text-gray-800">Coming up</h3>
      <p className="text-xs text-gray-500">Expected in the next 30 days</p>
      {series.length === 0 && <p className="text-sm text-gray-500 mt-3">Nothing expected.</p>}
      <ul className="mt-3 divide-y divide-gray-100">
        {series.map((s) => (
          <li key={`${s.transaction_type}-${s.name}`} className="py-2 flex justify-between gap-2">
            <div className="min-w-0">
              <div className="text-sm font-medium text-gray-900 truncate" title={s.name}>
                {s.name}
              </div>
              <div className="text-xs text-gray-500">
                {s.next_expected} · {dueLabel(daysUntil(s.next_expected, today))}
              </div>
            </div>
            <div
              className={`text-sm font-semibold whitespace-nowrap ${
                s.transaction_type === "INCOME" ? "text-green-700" : "text-gray-900"
              }`}
            >
              {s.transaction_type === "INCOME" ? "+" : "−"}
              {formatMoney(s.amount)}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
