import { useEffect, useState } from "react";
import api from "../api/api";
import type { AnomaliesResponse } from "../analytics";
import { formatMoney, timesTypical } from "../charts";

const SHOWN = 5;

export default function AnomalyList({ refreshKey }: { refreshKey: number }) {
  const [data, setData] = useState<AnomaliesResponse | null>(null);
  const [failed, setFailed] = useState(false);
  const [showAll, setShowAll] = useState(false);

  useEffect(() => {
    let active = true;
    api
      .get<AnomaliesResponse>("dashboard/anomalies/")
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

  const items = data ? (showAll ? data.anomalies : data.anomalies.slice(0, SHOWN)) : [];

  return (
    <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100">
      <h3 className="text-lg font-bold text-gray-800">Unusual transactions</h3>
      <p className="text-xs text-gray-500">
        Compared with the typical (median) amount in the same category.
      </p>
      {failed && <p className="text-sm text-red-600 mt-3">Could not load anomalies.</p>}
      {!data && !failed && <p className="text-sm text-gray-500 mt-3">Loading…</p>}
      {data && data.anomalies.length === 0 && (
        <p className="text-sm text-gray-500 mt-3">Nothing unusual found.</p>
      )}

      <ul className="mt-3 divide-y divide-gray-100">
        {items.map((a) => (
          <li key={a.id} className="py-2">
            <div className="flex justify-between gap-2">
              <span className="text-sm font-medium text-gray-900 truncate" title={a.description}>
                {a.description}
              </span>
              <span className="text-sm font-semibold text-gray-900 whitespace-nowrap">
                {formatMoney(a.amount)}
              </span>
            </div>
            <div className="flex justify-between gap-2 text-xs text-gray-500">
              <span>
                {a.date} · {a.category_name}
              </span>
              <span className="whitespace-nowrap" title={`robust z = ${a.z} (${a.method})`}>
                {a.direction === "high" ? "▲" : "▼"} {timesTypical(a.amount, a.median)} (
                {formatMoney(a.median)})
              </span>
            </div>
          </li>
        ))}
      </ul>

      {data && data.anomalies.length > SHOWN && (
        <button
          type="button"
          onClick={() => setShowAll(!showAll)}
          className="text-xs text-indigo-600 hover:underline mt-1"
        >
          {showAll ? "Show fewer" : `Show all ${data.anomalies.length}`}
        </button>
      )}

      {data && (
        <p className="text-xs text-gray-400 mt-3">
          Robust z-score (median and MAD{data.log_scale ? " of log amounts" : ""}); flagged when
          |z| &gt; {data.threshold}.
          {data.skipped.length > 0 &&
            ` Not checked (fewer than ${data.min_count} expenses): ${data.skipped
              .map((s) => `${s.category_name} (${s.count})`)
              .join(", ")}.`}
        </p>
      )}
    </div>
  );
}
