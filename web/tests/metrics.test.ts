// The browser recomputes metrics from exported holdout rows. With no filter applied those numbers
// must equal what the Python pipeline computed, for every run, fold and model.
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { brier, deciles, normalizedGini, pointMetrics, reliability, topCapture } from '../src/lib/metrics';
import type { RunArtifact } from '../src/schema/run';
import type { PredictionsArtifact } from '../src/schema/predictions';
import type { WebIndex } from '../src/schema/index';

const root = fileURLToPath(new URL('../../artifacts/web/', import.meta.url));
const read = <T,>(rel: string): T => JSON.parse(readFileSync(root + rel, 'utf8')) as T;
const index = read<WebIndex>('index.json');

describe('browser metrics equal pipeline metrics', () => {
  for (const entry of index.runs) {
    const run = read<RunArtifact>(`${entry.path}/run.json`);
    for (const fold of run.folds) {
      it(`${entry.name} ${fold.fold_id}`, () => {
        const { columns: c } = read<PredictionsArtifact>(`${entry.path}/${fold.predictions_file}`);
        expect(c.y.length).toBe(fold.n_test);
        for (const model of fold.models.map((m) => m.name)) {
          const mine = pointMetrics(c.y, c.pred[model]);
          for (const [key, expected] of Object.entries(fold.metrics[model])) {
            expect(mine[key as keyof typeof mine].value, `${model}.${key}`).toBeCloseTo(expected.value as number, 5);
          }
          const d = deciles(c.y, c.pred[model], c.entity_id);
          fold.deciles[model].forEach((row, i) => {
            expect(d[i].n).toBe(row.n);
            expect(d[i].mean_predicted).toBeCloseTo(row.mean_predicted, 3);
            expect(d[i].mean_observed).toBeCloseTo(row.mean_observed, 3);
          });
        }
        const positive = c.y.map((v) => (v > 0 ? 1 : 0));
        expect(brier(positive, c.p_positive).value).toBeCloseTo(fold.probability.brier.value as number, 5);
        reliability(positive, c.p_positive).forEach((b, i) => {
          expect(b.n).toBe(fold.probability.reliability[i].n);
          if (b.n) expect(b.observed_rate).toBeCloseTo(fold.probability.reliability[i].observed_rate as number, 5);
        });
        // Pipeline-exported rescale demo agrees with the in-browser transformation.
        const scaled = pointMetrics(c.y, c.pred.two_stage.map((v) => v * fold.rescale_demo.factor));
        expect(scaled.aggregate_bias.value).toBeCloseTo(fold.rescale_demo.rescaled.aggregate_bias.value as number, 5);
        expect(scaled.normalized_gini.value).toBeCloseTo(pointMetrics(c.y, c.pred.two_stage).normalized_gini.value as number, 12);
        expect(scaled.normalized_gini.value).toBeCloseTo(fold.rescale_demo.rescaled.normalized_gini.value as number, 5);
      });
    }
  }
});

describe('metric edge cases', () => {
  it('undefined instead of NaN on zero denominators', () => {
    const m = pointMetrics([0, 0, 0], [1, 2, 3]);
    expect(m.wape).toEqual({ value: null, reason: 'sum(|y|) is zero' });
    expect(m.top10_capture.value).toBeNull();
    expect(m.normalized_gini.value).toBeNull();
    expect(pointMetrics([], []).mae.value).toBeNull();
  });
  it('hand-computed ranking cases and tie averaging', () => {
    const y = [10, 0, 30, 0];
    expect(normalizedGini(y, [3, 0, 2, 1]).value).toBeCloseTo(0.6, 12);
    expect(normalizedGini(y, [1, 1, 1, 1]).value).toBeCloseTo(0, 12);
    expect(topCapture(y, [1, 1, 1, 1], 0.25).value).toBeCloseTo(0.25, 12);
    expect(topCapture(y, [3, 0, 2, 1], 0.5).value).toBeCloseTo(1, 12);
  });
});
