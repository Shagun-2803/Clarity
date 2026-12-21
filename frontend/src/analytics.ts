// Response shapes of the dashboard analytics endpoints.

export interface BacktestSummary {
  points: number;
  mae_holt: number | null;
  mae_last_month: number | null;
}

export interface CategoryForecast {
  category: number | null;
  category_name: string;
  history: number[];
  forecast: number | null;
  method: "holt" | "last_value" | "insufficient_data";
  alpha: number | null;
  beta: number | null;
  spent_so_far: number;
  backtest: BacktestSummary;
}

export interface ForecastResponse {
  month: string;
  history_months: string[];
  categories: CategoryForecast[];
  total: { history: number[]; forecast: number | null; spent_so_far: number };
  backtest: BacktestSummary;
}

export interface Anomaly {
  id: number;
  date: string;
  description: string;
  category: number | null;
  category_name: string;
  amount: number;
  median: number;
  z: number;
  direction: "high" | "low";
  method: "mad" | "meanad" | "constant";
}

export interface AnomaliesResponse {
  anomalies: Anomaly[];
  skipped: { category_name: string; count: number }[];
  threshold: number;
  min_count: number;
  log_scale: boolean;
}
