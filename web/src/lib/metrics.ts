// Browser-side replicas of the pipeline's holdout metrics, so that filters recompute real numbers
// from exported per-customer rows. tests/metrics.test.ts checks these against the Python values.

export interface Metric { value: number | null; reason: string | null }
const undef = (reason: string): Metric => ({ value: null, reason });
const ok = (value: number): Metric => ({ value, reason: null });
const sum = (a: number[]) => a.reduce((s, v) => s + v, 0);

export function mae(y: number[], p: number[]): Metric {
  return y.length ? ok(sum(y.map((v, i) => Math.abs(v - p[i]))) / y.length) : undef('no rows');
}
export function rmse(y: number[], p: number[]): Metric {
  return y.length ? ok(Math.sqrt(sum(y.map((v, i) => (v - p[i]) ** 2)) / y.length)) : undef('no rows');
}
export function wape(y: number[], p: number[]): Metric {
  const d = sum(y.map(Math.abs));
  return d === 0 ? undef('sum(|y|) is zero') : ok(sum(y.map((v, i) => Math.abs(v - p[i]))) / d);
}
export function aggregateBias(y: number[], p: number[]): Metric {
  const d = sum(y.map(Math.abs));
  return d === 0 ? undef('sum(|y|) is zero') : ok(sum(y.map((v, i) => p[i] - v)) / d);
}

/** Outcomes ordered by descending prediction; groups of tied predictions are replaced by their mean. */
export function tieAveraged(y: number[], p: number[]): number[] {
  const order = y.map((_, i) => i).sort((a, b) => p[b] - p[a] || a - b);
  const out: number[] = new Array(y.length);
  let i = 0;
  while (i < order.length) {
    let j = i;
    let s = 0;
    while (j < order.length && p[order[j]] === p[order[i]]) { s += y[order[j]]; j++; }
    for (let k = i; k < j; k++) out[k] = s / (j - i);
    i = j;
  }
  return out;
}

export function topCapture(y: number[], p: number[], fraction = 0.1): Metric {
  if (!y.length) return undef('no rows');
  const total = sum(y);
  if (total === 0) return undef('realized value sums to zero');
  const k = Math.ceil(fraction * y.length);
  return ok(sum(tieAveraged(y, p).slice(0, k)) / total);
}

function gini(y: number[], p: number[]): number {
  const ys = tieAveraged(y, p);
  const n = ys.length;
  let cum = 0;
  let acc = 0;
  for (const v of ys) { cum += v; acc += cum; }
  return acc / cum / n - (n + 1) / (2 * n);
}
export function normalizedGini(y: number[], p: number[]): Metric {
  if (!y.length) return undef('no rows');
  if (sum(y) === 0) return undef('realized value sums to zero');
  const oracle = gini(y, y);
  return oracle === 0 ? undef('all outcomes are equal; oracle Gini is zero') : ok(gini(y, p) / oracle);
}

export interface PointMetrics {
  mae: Metric; rmse: Metric; wape: Metric; aggregate_bias: Metric; top10_capture: Metric; normalized_gini: Metric;
}
export function pointMetrics(y: number[], p: number[]): PointMetrics {
  return {
    mae: mae(y, p), rmse: rmse(y, p), wape: wape(y, p), aggregate_bias: aggregateBias(y, p),
    top10_capture: topCapture(y, p, 0.1), normalized_gini: normalizedGini(y, p),
  };
}

export interface Decile { bin: number; n: number; mean_predicted: number; mean_observed: number }
/** Equal-count bins by ascending prediction; ties ordered by entity id (random by construction). */
export function deciles(y: number[], p: number[], ids: string[], nBins = 10): Decile[] {
  const n = y.length;
  const order = y.map((_, i) => i).sort((a, b) => p[a] - p[b] || (ids[a] < ids[b] ? -1 : ids[a] > ids[b] ? 1 : 0));
  const out: Decile[] = [];
  for (let b = 0; b < nBins; b++) {
    const rows = order.filter((_, i) => Math.floor((i * nBins) / n) === b);
    if (!rows.length) continue;
    out.push({
      bin: b + 1, n: rows.length,
      mean_predicted: sum(rows.map((r) => p[r])) / rows.length,
      mean_observed: sum(rows.map((r) => y[r])) / rows.length,
    });
  }
  return out;
}

export interface GainPoint { share: number; captured: number }
/** Cumulative share of realized value captured when taking the top `share` of customers by prediction. */
export function gainCurve(y: number[], p: number[], steps = 20): GainPoint[] {
  const total = sum(y);
  if (!y.length || total === 0) return [];
  const ys = tieAveraged(y, p);
  const cum: number[] = [];
  let c = 0;
  for (const v of ys) { c += v; cum.push(c); }
  const out: GainPoint[] = [{ share: 0, captured: 0 }];
  for (let s = 1; s <= steps; s++) {
    const k = Math.ceil((s / steps) * y.length);
    out.push({ share: s / steps, captured: cum[k - 1] / total });
  }
  return out;
}

export interface ReliabilityBin { bin: number; lower: number; upper: number; n: number; mean_predicted: number | null; observed_rate: number | null }
export function reliability(positive: number[], p: number[], nBins = 10): ReliabilityBin[] {
  return Array.from({ length: nBins }, (_, b) => {
    const rows = p.map((v, i) => i).filter((i) => Math.min(Math.floor(p[i] * nBins), nBins - 1) === b);
    return {
      bin: b, lower: b / nBins, upper: (b + 1) / nBins, n: rows.length,
      mean_predicted: rows.length ? sum(rows.map((i) => p[i])) / rows.length : null,
      observed_rate: rows.length ? sum(rows.map((i) => positive[i])) / rows.length : null,
    };
  });
}
export function brier(positive: number[], p: number[]): Metric {
  return p.length ? ok(sum(p.map((v, i) => (v - positive[i]) ** 2)) / p.length) : undef('no rows');
}
