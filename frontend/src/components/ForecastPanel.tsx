import { useEffect, useState } from "react";
import api from "../api/api";
import type { ForecastResponse } from "../analytics";
import { formatMoney, monthLabel } from "../charts";
import ForecastChart from "./ForecastChart";

export default function ForecastPanel({ refreshKey }: { refreshKey: number }) {
  const [data, setData] = useState<ForecastResponse | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    api
      .get<ForecastResponse>("dashboard/forecast/")
      .then((response) => {
        if (active) {
          setData(response.data);
          setFailed(false);
        }
      })
      .catch(() => active && setFailed(true));
    return () => {
      active = false;
    };
  }, [refreshKey]);

  if (failed) return <Card><p className="text-sm text-red-600">Could not load the forecast.</p></Card>;
  if (!data) return <Card><p className="text-sm text-gray-500">Loading forecast…</p></Card>;

  const month = monthLabel(data.month);
  const { total, backtest } = data;
  if (data.history_months.length === 0 || total.forecast === null) {
    return (
      <Card>
        <h3 className="text-lg font-bold text-gray-800">Spending forecast</h3>
        <p className="text-sm text-gray-500 mt-2">
          The forecast needs at least one complete month of expenses (your first month is
          treated as partial). Spent so far in {month}: {formatMoney(total.spent_so_far)}.
        </p>
      </Card>
    );
  }

  const share = total.forecast > 0 ? Math.round((total.spent_so_far / total.forecast) * 100) : 0;
  return (
    <Card>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h3 className="text-lg font-bold text-gray-800">Spending forecast for {month}</h3>
          <p className="text-xs text-gray-500">
            Holt's exponential smoothing per category, from your {data.history_months.length} completed
            months. Columns: total spending; hatched: {month} so far; dashed line: forecast.
          </p>
        </div>
        <div>
          <p className="text-2xl font-bold text-gray-900">{formatMoney(total.forecast)}</p>
          <p className="text-xs text-gray-500">
            {formatMoney(total.spent_so_far)} spent so far ({share}%)
          </p>
        </div>
      </div>

      <div className="mt-4">
        <ForecastChart
          months={data.history_months}
          history={total.history}
          currentMonth={data.month}
          spentSoFar={total.spent_so_far}
          forecast={total.forecast}
        />
      </div>

      {backtest.points > 0 && backtest.mae_holt !== null && backtest.mae_last_month !== null && (
        <p className="text-xs text-gray-600 mt-2">
          Backtest on your own history ({backtest.points} category-months, each forecast only from
          earlier months): average miss <strong>{formatMoney(backtest.mae_holt)}</strong> vs{" "}
          {formatMoney(backtest.mae_last_month)} for "same as last month".
        </p>
      )}

      <table className="w-full text-sm mt-4">
        <caption className="sr-only">Forecast and spending so far per category</caption>
        <thead>
          <tr className="text-left text-xs text-gray-500 border-b">
            <th className="py-1 font-medium">Category</th>
            <th className="py-1 font-medium text-right">Last month</th>
            <th className="py-1 font-medium text-right">Forecast</th>
            <th className="py-1 font-medium text-right">So far</th>
            <th className="py-1 font-medium pl-4 w-1/4">Progress</th>
          </tr>
        </thead>
        <tbody>
          {data.categories.map((c) => {
            const progress = c.forecast ? c.spent_so_far / c.forecast : 0;
            const over = c.forecast !== null && c.spent_so_far > c.forecast;
            return (
              <tr key={c.category ?? "none"} className="border-b last:border-0">
                <td className="py-1.5 text-gray-800">{c.category_name}</td>
                <td className="py-1.5 text-right text-gray-600">
                  {c.history.length ? formatMoney(c.history[c.history.length - 1]) : "–"}
                </td>
                <td className="py-1.5 text-right font-medium text-gray-900">{formatMoney(c.forecast)}</td>
                <td className="py-1.5 text-right text-gray-600">{formatMoney(c.spent_so_far)}</td>
                <td className="py-1.5 pl-4">
                  <div className="flex items-center gap-2">
                    <div className="h-2 flex-1 rounded-full bg-gray-100 overflow-hidden">
                      <div
                        className="h-2 rounded-full"
                        style={{ width: `${Math.min(progress, 1) * 100}%`, background: "#257de0" }}
                      />
                    </div>
                    {over && (
                      <span className="text-xs text-amber-800 whitespace-nowrap" title="Spent more than forecast">
                        ▲ over
                      </span>
                    )}
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>

      <details className="mt-3 text-xs text-gray-600">
        <summary className="cursor-pointer">Monthly totals as a table</summary>
        <table className="mt-2">
          <tbody>
            {data.history_months.map((m, i) => (
              <tr key={m}>
                <td className="pr-4">{m}</td>
                <td className="text-right">{formatMoney(total.history[i])}</td>
              </tr>
            ))}
            <tr>
              <td className="pr-4">{data.month} (so far / forecast)</td>
              <td className="text-right">
                {formatMoney(total.spent_so_far)} / {formatMoney(total.forecast)}
              </td>
            </tr>
          </tbody>
        </table>
      </details>
    </Card>
  );
}

function Card({ children }: { children: React.ReactNode }) {
  return <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100">{children}</div>;
}
