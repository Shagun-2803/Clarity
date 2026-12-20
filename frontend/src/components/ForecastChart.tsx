import { useState } from "react";
import { axisTicks, formatMoney, formatMoneyAxis, monthLabel, niceCeiling } from "../charts";

// Reference palette (dataviz skill): categorical slot 1 + neutral chrome.
const SERIES = "#257de0";
const GRID = "#e5e5e5";
const TEXT_PRIMARY = "#191919";
const TEXT_SECONDARY = "#666666";
const SURFACE = "#ffffff";

const WIDTH = 640;
const HEIGHT = 240;
const MARGIN = { top: 20, right: 112, bottom: 28, left: 56 };
const BAR_WIDTH = 24; // thin columns; the rest of each band is air

interface Props {
  months: string[]; // completed months, "YYYY-MM"
  history: number[]; // total spending per completed month
  currentMonth: string;
  spentSoFar: number;
  forecast: number | null;
}

interface Column {
  key: string;
  label: string;
  value: number;
  inProgress: boolean;
}

// Column with a 4px rounded top and a square base on the baseline.
function columnPath(x: number, y: number, w: number, h: number): string {
  const r = Math.min(4, h, w / 2);
  if (h <= 0) return "";
  return `M${x},${y + h} V${y + r} Q${x},${y} ${x + r},${y} H${x + w - r} Q${x + w},${y} ${x + w},${y + r} V${y + h} Z`;
}

export default function ForecastChart({ months, history, currentMonth, spentSoFar, forecast }: Props) {
  const [active, setActive] = useState<number | null>(null);

  const columns: Column[] = [
    ...months.map((m, i) => ({ key: m, label: monthLabel(m), value: history[i], inProgress: false })),
    { key: currentMonth, label: `${monthLabel(currentMonth)} (so far)`, value: spentSoFar, inProgress: true },
  ];
  const top = niceCeiling(Math.max(...columns.map((c) => c.value), forecast ?? 0));
  const ticks = axisTicks(top);
  const plotW = WIDTH - MARGIN.left - MARGIN.right;
  const plotH = HEIGHT - MARGIN.top - MARGIN.bottom;
  const band = plotW / columns.length;
  const y = (v: number) => MARGIN.top + plotH - (v / top) * plotH;
  const baseline = y(0);
  const activeColumn = active === null ? null : columns[active];

  return (
    <div className="relative">
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        className="w-full h-auto"
        role="img"
        aria-label={`Monthly spending. Forecast for ${monthLabel(currentMonth)}: ${formatMoney(forecast)}.`}
      >
        <defs>
          {/* 45-degree texture marks the month that is still in progress */}
          <pattern id="in-progress" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" fill={SERIES} fillOpacity="0.25" />
            <line x1="0" y1="0" x2="0" y2="6" stroke={SERIES} strokeWidth="3" />
          </pattern>
        </defs>

        {ticks.map((t) => (
          <g key={t}>
            <line x1={MARGIN.left} x2={MARGIN.left + plotW} y1={y(t)} y2={y(t)} stroke={GRID} strokeWidth="1" />
            <text x={MARGIN.left - 8} y={y(t)} dy="0.32em" textAnchor="end" fontSize="11" fill={TEXT_SECONDARY}>
              {formatMoneyAxis(t)}
            </text>
          </g>
        ))}

        {columns.map((c, i) => {
          const cx = MARGIN.left + band * i + band / 2;
          const yTop = y(c.value);
          return (
            <g key={c.key}>
              <path
                d={columnPath(cx - BAR_WIDTH / 2, yTop, BAR_WIDTH, baseline - yTop)}
                fill={c.inProgress ? "url(#in-progress)" : SERIES}
                opacity={active === null || active === i ? 1 : 0.55}
              />
              <text x={cx} y={baseline + 18} textAnchor="middle" fontSize="11" fill={TEXT_SECONDARY}>
                {c.label}
              </text>
              {/* Hit target: the whole band, bigger than the bar; also keyboard-focusable. */}
              <rect
                x={MARGIN.left + band * i}
                y={MARGIN.top}
                width={band}
                height={plotH}
                fill="transparent"
                tabIndex={0}
                aria-label={`${c.label}: ${formatMoney(c.value)}`}
                onPointerEnter={() => setActive(i)}
                onPointerLeave={() => setActive(null)}
                onFocus={() => setActive(i)}
                onBlur={() => setActive(null)}
                style={{ outline: "none" }}
              />
            </g>
          );
        })}

        {forecast !== null && (
          <g pointerEvents="none">
            {/* Reference line: dashed, secondary ink, named and valued at its end. */}
            <line
              x1={MARGIN.left}
              x2={MARGIN.left + plotW}
              y1={y(forecast)}
              y2={y(forecast)}
              stroke={TEXT_SECONDARY}
              strokeWidth="1.5"
              strokeDasharray="6 4"
            />
            <text x={MARGIN.left + plotW + 6} y={y(forecast)} dy="-0.2em" fontSize="11" fill={TEXT_SECONDARY}>
              Forecast
            </text>
            <text x={MARGIN.left + plotW + 6} y={y(forecast)} dy="1em" fontSize="11" fontWeight="600" fill={TEXT_PRIMARY}>
              {formatMoney(forecast)}
            </text>
          </g>
        )}
        <line x1={MARGIN.left} x2={MARGIN.left + plotW} y1={baseline} y2={baseline} stroke="#cccccc" strokeWidth="1" />
      </svg>

      {activeColumn && active !== null && (
        <div
          className="absolute pointer-events-none rounded-md shadow-md border border-gray-200 px-3 py-2 text-xs"
          style={{
            background: SURFACE,
            left: `${((MARGIN.left + band * active + band / 2) / WIDTH) * 100}%`,
            top: 0,
            transform: "translateX(-50%)",
          }}
        >
          <div className="font-semibold text-sm" style={{ color: TEXT_PRIMARY }}>
            {formatMoney(activeColumn.value)}
          </div>
          <div style={{ color: TEXT_SECONDARY }}>
            {activeColumn.inProgress
              ? `${monthLabel(activeColumn.key)}: spent so far (forecast ${formatMoney(forecast)})`
              : `${monthLabel(activeColumn.key)} ${activeColumn.key.slice(0, 4)}: total spending`}
          </div>
        </div>
      )}
    </div>
  );
}
