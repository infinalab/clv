import type { Metric } from './metrics';

const usd0 = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 });
const usd2 = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: 2 });
const int = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });

export const fmtUsd = (v: number) => (Math.abs(v) < 100 ? usd2.format(v) : usd0.format(v));
export const fmtInt = (v: number) => int.format(v);
export const fmtPct = (v: number, digits = 1) => `${(v * 100).toFixed(digits)}%`;
export const fmtSignedPct = (v: number, digits = 1) => `${v > 0 ? '+' : ''}${(v * 100).toFixed(digits)}%`;
export const fmtNum = (v: number, digits = 3) => v.toFixed(digits);
export const fmtDate = (iso: string) => iso.slice(0, 10);
export const fmtCompactUsd = (v: number) =>
  v >= 1000 ? `$${(v / 1000).toFixed(v >= 10000 ? 0 : 1)}K` : `$${Math.round(v)}`;

export type MetricKey = 'mae' | 'rmse' | 'wape' | 'aggregate_bias' | 'top10_capture' | 'normalized_gini';

export const METRIC_META: Record<MetricKey, { label: string; hint: string; kind: 'error' | 'calibration' | 'ranking'; fmt: (v: number) => string }> = {
  mae: { label: 'MAE', hint: 'Mean absolute error, USD per customer. Lower is better.', kind: 'error', fmt: fmtUsd },
  rmse: { label: 'RMSE', hint: 'Root mean squared error, USD per customer. Dominated by large customers. Lower is better.', kind: 'error', fmt: fmtUsd },
  wape: { label: 'WAPE', hint: 'sum|y − ŷ| / sum|y|. Lower is better.', kind: 'error', fmt: (v) => fmtPct(v) },
  aggregate_bias: { label: 'Aggregate bias', hint: 'sum(ŷ − y) / sum|y|. Zero is calibrated in total; positive is over-forecast.', kind: 'calibration', fmt: (v) => fmtSignedPct(v) },
  top10_capture: { label: 'Top-10% captured value', hint: 'Share of realized spend held by the 10% of customers ranked highest by the forecast. Higher is better.', kind: 'ranking', fmt: (v) => fmtPct(v) },
  normalized_gini: { label: 'Normalized Gini', hint: 'Ranking quality relative to a perfect ordering (1) and an uninformative one (0).', kind: 'ranking', fmt: (v) => fmtNum(v) },
};
export const METRIC_KEYS = Object.keys(METRIC_META) as MetricKey[];

export function fmtMetric(key: MetricKey, m: Metric | { value: number | null; reason?: string | null }): string {
  return m.value === null ? 'n/a' : METRIC_META[key].fmt(m.value);
}

export const MODEL_COLORS: Record<string, string> = {
  two_stage: 'var(--series-1)',
  naive_run_rate: 'var(--series-2)',
  naive_cohort_mean: 'var(--series-3)',
};
export const MODEL_SHORT: Record<string, string> = {
  two_stage: 'Two-stage',
  naive_run_rate: 'Run rate',
  naive_cohort_mean: 'Cohort mean',
};
export const COHORT_LABEL: Record<string, string> = {
  new: 'New', never_purchased: 'Never purchased', high_frequency: 'High frequency', low_frequency: 'Low frequency',
};
