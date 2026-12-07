import { useMemo, useState } from 'react';
import { Bar, CartesianGrid, ComposedChart, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from 'recharts';
import type { ViewProps } from '../App';
import { DataTable, Empty, ErrorState, Figure, Legend, Loading, TipBox, axisProps } from '../components/ui';
import { loadPredictions } from '../lib/data';
import { COHORT_LABEL, METRIC_KEYS, METRIC_META, MODEL_COLORS, MODEL_SHORT, fmtCompactUsd, fmtInt, fmtMetric, fmtPct, fmtSignedPct, fmtUsd, type MetricKey } from '../lib/format';
import { brier, deciles, gainCurve, pointMetrics, reliability } from '../lib/metrics';
import { useAsync } from '../lib/hooks';

type Dim = 'all' | 'cohort' | 'tenure_bucket' | 'activity_bucket' | 'value_segment';

export function ModelLab({ entry, run, fold }: ViewProps) {
  const data = useAsync(() => loadPredictions(entry.path, fold.predictions_file), [entry.path, fold.predictions_file]);
  const [dim, setDim] = useState<Dim>('all');
  const [segment, setSegment] = useState<string>('');
  const [visible, setVisible] = useState<Record<string, boolean>>({ two_stage: true, naive_run_rate: true, naive_cohort_mean: true });
  const [factor, setFactor] = useState(2);
  const [sliceDim, setSliceDim] = useState<Exclude<Dim, 'all'>>('cohort');

  const cols = data.status === 'ready' ? data.data.columns : null;
  const segments = useMemo(() => (cols && dim !== 'all' ? [...new Set(cols[dim])].sort() : []), [cols, dim]);
  const activeSegment = dim === 'all' ? '' : segments.includes(segment) ? segment : segments[0] ?? '';
  const subset = useMemo(() => {
    if (!cols) return null;
    const idx = cols.y.map((_, i) => i).filter((i) => dim === 'all' || cols[dim][i] === activeSegment);
    const pick = <T,>(a: T[]) => idx.map((i) => a[i]);
    return { n: idx.length, y: pick(cols.y), ids: pick(cols.entity_id), p: pick(cols.p_positive),
      pred: Object.fromEntries(Object.entries(cols.pred).map(([m, v]) => [m, pick(v)])) as Record<string, number[]> };
  }, [cols, dim, activeSegment]);

  if (data.status === 'loading') return <Loading what="holdout predictions" />;
  if (data.status === 'error') return <ErrorState message={data.error} />;
  if (!subset) return null;

  const modelNames = fold.models.map((m) => m.name);
  const shownModels = modelNames.filter((m) => visible[m]);
  const label = (m: string) => fold.models.find((x) => x.name === m)?.label ?? m;
  const segLabel = (s: string) => COHORT_LABEL[s] ?? s;
  const filterText = dim === 'all' ? 'all holdout customers' : `${run.slice_dimensions[dim]} = ${segLabel(activeSegment)}`;
  const prov = `run ${entry.run_id} · fold ${fold.fold_id} · ${filterText} · n=${subset.n} · computed in-browser from exported holdout rows`;
  const metrics = Object.fromEntries(modelNames.map((m) => [m, pointMetrics(subset.y, subset.pred[m])]));
  const positive = subset.y.map((v) => (v > 0 ? 1 : 0));

  const gains = Object.fromEntries([...modelNames, 'oracle'].map((m) => [m, gainCurve(subset.y, m === 'oracle' ? subset.y : subset.pred[m])]));
  const gainRows = (gains.oracle ?? []).map((pt, i) => ({ share: pt.share, random: pt.share, oracle: pt.captured,
    ...Object.fromEntries(modelNames.map((m) => [m, gains[m][i]?.captured])) })) as Record<string, number>[];
  const rel = reliability(positive, subset.p).filter((b) => b.n > 0);
  const scaled = pointMetrics(subset.y, subset.pred.two_stage.map((v) => v * factor));
  const base = metrics.two_stage;
  const sliceRows = fold.slices.filter((s) => s.dimension === sliceDim);

  return (
    <>
      <section>
        <h1>Model Lab</h1>
        <p className="lede">
          Two naive baselines against a two-stage model, on outcomes none of them saw. Filters recompute every number below from the
          exported holdout rows: this is interactive exploration of one finished experiment, not live inference.
        </p>
      </section>

      <div className="filters" role="group" aria-label="Filters">
        <label className="field">Slice by
          <select value={dim} onChange={(e) => setDim(e.target.value as Dim)} data-testid="dim-select">
            <option value="all">All holdout customers</option>
            {Object.entries(run.slice_dimensions).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        {dim !== 'all' && (
          <label className="field">Segment
            <select value={activeSegment} onChange={(e) => setSegment(e.target.value)} data-testid="segment-select">
              {segments.map((s) => <option key={s} value={s}>{segLabel(s)}</option>)}
            </select>
          </label>
        )}
        <fieldset>
          <legend>Models shown</legend>
          {modelNames.map((m) => (
            <label key={m}><input type="checkbox" checked={visible[m]} onChange={(e) => setVisible({ ...visible, [m]: e.target.checked })} />{' '}
              <span className="swatch" style={{ background: MODEL_COLORS[m] }} />{MODEL_SHORT[m]}</label>
          ))}
        </fieldset>
        <span className="count" aria-live="polite" data-testid="row-count">{fmtInt(subset.n)} of {fmtInt(fold.n_test)} customers</span>
      </div>

      {subset.n === 0 ? <Empty>No holdout customers match this filter.</Empty> : (
        <>
          <section className="card">
            <h3>Holdout metrics — {filterText}</h3>
            <div className="table-wrap">
              <table data-testid="lab-metrics">
                <caption>MAE and RMSE in USD per customer; other columns are ratios. “n/a” means the metric is undefined for this subset (hover for the reason).</caption>
                <thead><tr><th scope="col">Model</th>{METRIC_KEYS.map((k) => <th key={k} scope="col" className="num" title={METRIC_META[k].hint}>{METRIC_META[k].label}</th>)}</tr></thead>
                <tbody>
                  {modelNames.map((m) => (
                    <tr key={m}>
                      <th scope="row"><span className="swatch" style={{ background: MODEL_COLORS[m] }} />{label(m)}</th>
                      {METRIC_KEYS.map((k) => <td key={k} className="num" title={metrics[m][k].reason ?? undefined}>{fmtMetric(k, metrics[m][k])}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="prov muted small mono" style={{ marginTop: 8 }}>{prov}</p>
          </section>

          <section>
            <h2>Calibration by forecast decile</h2>
            <p className="sub">Customers are sorted by each model's own forecast and cut into ten equal groups. A calibrated model's line sits on top of its bars.</p>
            {shownModels.length === 0 ? <Empty>Select at least one model.</Empty> : (
              <div className={`grid ${shownModels.length >= 3 ? 'three' : shownModels.length === 2 ? 'two' : ''}`}>
                {shownModels.map((m) => {
                  const rows = deciles(subset.y, subset.pred[m], subset.ids);
                  const worst = rows.reduce((a, b) => (Math.abs(b.mean_predicted - b.mean_observed) > Math.abs(a.mean_predicted - a.mean_observed) ? b : a), rows[0]);
                  return (
                    <Figure key={m} title={label(m)} units="Mean USD per customer in each decile · square-root axis"
                      legend={<Legend items={[{ label: 'Observed mean', color: 'var(--observed)' }, { label: 'Forecast mean', color: MODEL_COLORS[m], line: true }]} />}
                      interpretation={<>Largest gap in decile {worst.bin}: forecast {fmtUsd(worst.mean_predicted)} vs observed {fmtUsd(worst.mean_observed)}. Total bias {metrics[m].aggregate_bias.value === null ? 'n/a' : fmtSignedPct(metrics[m].aggregate_bias.value)}.</>}
                      provenance={prov}
                      table={<DataTable rowKey={(r) => String(r.bin)} rows={rows} columns={[
                        { key: 'b', header: 'Decile', render: (r) => r.bin }, { key: 'n', header: 'n', numeric: true, render: (r) => r.n },
                        { key: 'p', header: 'Forecast mean', numeric: true, render: (r) => fmtUsd(r.mean_predicted) },
                        { key: 'o', header: 'Observed mean', numeric: true, render: (r) => fmtUsd(r.mean_observed) }]} />}>
                      <div className="chart short">
                        <ResponsiveContainer>
                          <ComposedChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 4 }} accessibilityLayer>
                            <CartesianGrid stroke="var(--grid)" vertical={false} />
                            <XAxis dataKey="bin" {...axisProps} />
                            <YAxis scale="sqrt" domain={[0, (max: number) => Math.ceil((max * 1.15) / 50) * 50]} {...axisProps} tickFormatter={fmtCompactUsd} width={46} />
                            <Tooltip cursor={{ fill: 'var(--surface-2)' }} isAnimationActive={false} content={({ active, payload }) => active && payload?.length
                              ? <TipBox title={`Decile ${payload[0].payload.bin} (n=${payload[0].payload.n})`} rows={[['Forecast mean', fmtUsd(payload[0].payload.mean_predicted)], ['Observed mean', fmtUsd(payload[0].payload.mean_observed)]]} /> : null} />
                            <Bar dataKey="mean_observed" fill="var(--observed)" maxBarSize={22} radius={[4, 4, 0, 0]} isAnimationActive={false} />
                            <Line dataKey="mean_predicted" stroke={MODEL_COLORS[m]} strokeWidth={2} dot={{ r: 4, fill: MODEL_COLORS[m], stroke: 'var(--surface)', strokeWidth: 2 }} isAnimationActive={false} />
                          </ComposedChart>
                        </ResponsiveContainer>
                      </div>
                    </Figure>
                  );
                })}
              </div>
            )}
          </section>

          <section className="grid two">
            <Figure title="Captured value: who holds the spend?" units="Cumulative share of realized spend (y) captured by the top share of customers ranked by forecast (x)"
              legend={<Legend items={[...shownModels.map((m) => ({ label: MODEL_SHORT[m], color: MODEL_COLORS[m], line: true })), { label: 'Perfect ranking', color: 'var(--observed)', line: true }, { label: 'Random', color: 'var(--axis)', line: true }]} />}
              interpretation={gainRows.length === 0 ? <>Realized spend is zero in this subset; captured value is undefined.</> : <>
                At the top 10% of customers: {shownModels.map((m) => `${MODEL_SHORT[m]} ${fmtMetric('top10_capture', metrics[m].top10_capture)}`).join(', ')}
                {' '}(perfect ranking {fmtPct(gains.oracle[2]?.captured ?? 0)}). Ranking uses the forecast only; tied forecasts share value equally.</>}
              provenance={prov}
              table={<DataTable rowKey={(r) => String(r.share)} rows={gainRows.filter((r) => r.share > 0)} columns={[
                { key: 's', header: 'Top share', render: (r) => fmtPct(r.share, 0) },
                ...modelNames.map((m) => ({ key: m, header: MODEL_SHORT[m], numeric: true, render: (r: Record<string, number>) => fmtPct(r[m]) })),
                { key: 'o', header: 'Perfect', numeric: true, render: (r) => fmtPct(r.oracle) }]} />}>
              <div className="chart">
                {gainRows.length === 0 ? <Empty>Undefined: realized spend sums to zero.</Empty> : (
                  <ResponsiveContainer>
                    <LineChart data={gainRows} margin={{ top: 8, right: 12, bottom: 0, left: 4 }} accessibilityLayer>
                      <CartesianGrid stroke="var(--grid)" vertical={false} />
                      <XAxis dataKey="share" type="number" domain={[0, 1]} ticks={[0, 0.1, 0.25, 0.5, 0.75, 1]} tickFormatter={(v) => fmtPct(v, 0)} {...axisProps} />
                      <YAxis domain={[0, 1]} ticks={[0, 0.25, 0.5, 0.75, 1]} tickFormatter={(v) => fmtPct(v, 0)} {...axisProps} width={40} />
                      <ReferenceLine x={0.1} stroke="var(--axis)" />
                      <Tooltip isAnimationActive={false} content={({ active, payload }) => active && payload?.length
                        ? <TipBox title={`Top ${fmtPct(payload[0].payload.share, 0)} of customers`} rows={[...shownModels.map((m) => [MODEL_SHORT[m], fmtPct(payload[0].payload[m])] as [string, string]), ['Perfect ranking', fmtPct(payload[0].payload.oracle)], ['Random', fmtPct(payload[0].payload.random)]]} /> : null} />
                      <Line dataKey="random" stroke="var(--axis)" strokeWidth={1} dot={false} isAnimationActive={false} />
                      <Line dataKey="oracle" stroke="var(--observed)" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                      {shownModels.map((m) => <Line key={m} dataKey={m} stroke={MODEL_COLORS[m]} strokeWidth={2} dot={false} isAnimationActive={false} />)}
                    </LineChart>
                  </ResponsiveContainer>
                )}
              </div>
            </Figure>

            <Figure title="Is P(any spend) believable?" units="Two-stage classifier · observed share of customers with spend > 0 (y) vs mean predicted probability (x), ten equal-width bins"
              interpretation={<>Points on the diagonal are calibrated. Brier score {fmtMetric('normalized_gini', brier(positive, subset.p))} on this subset
                {dim === 'all' && <> (predicting the base rate for everyone scores {fmtMetric('normalized_gini', fold.probability.base_rate_brier)})</>}.
                This is the probability of positive spend within the horizon, not a retention or churn probability.</>}
              provenance={prov}
              table={<DataTable rowKey={(r) => String(r.bin)} rows={rel} columns={[
                { key: 'b', header: 'Probability bin', render: (r) => `${fmtPct(r.lower, 0)}–${fmtPct(r.upper, 0)}` }, { key: 'n', header: 'n', numeric: true, render: (r) => r.n },
                { key: 'p', header: 'Mean predicted', numeric: true, render: (r) => fmtPct(r.mean_predicted ?? 0) }, { key: 'o', header: 'Observed rate', numeric: true, render: (r) => fmtPct(r.observed_rate ?? 0) }]} />}>
              <div className="chart">
                <ResponsiveContainer>
                  <ScatterChart margin={{ top: 8, right: 12, bottom: 0, left: 4 }} accessibilityLayer>
                    <CartesianGrid stroke="var(--grid)" />
                    <XAxis dataKey="mean_predicted" type="number" domain={[0, 1]} ticks={[0, 0.25, 0.5, 0.75, 1]} tickFormatter={(v) => fmtPct(v, 0)} {...axisProps} />
                    <YAxis dataKey="observed_rate" type="number" domain={[0, 1]} ticks={[0, 0.25, 0.5, 0.75, 1]} tickFormatter={(v) => fmtPct(v, 0)} {...axisProps} width={40} />
                    <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]} stroke="var(--axis)" />
                    <Tooltip isAnimationActive={false} cursor={false} content={({ active, payload }) => active && payload?.length
                      ? <TipBox title={`Bin ${fmtPct(payload[0].payload.lower, 0)}–${fmtPct(payload[0].payload.upper, 0)} (n=${payload[0].payload.n})`} rows={[['Mean predicted', fmtPct(payload[0].payload.mean_predicted)], ['Observed rate', fmtPct(payload[0].payload.observed_rate)]]} /> : null} />
                    <Scatter data={rel} fill={MODEL_COLORS.two_stage} stroke="var(--surface)" strokeWidth={2} isAnimationActive={false} />
                  </ScatterChart>
                </ResponsiveContainer>
              </div>
            </Figure>
          </section>

          <section className="card" data-testid="rescale">
            <span className="tag">Educational transformation · not a trained model</span>
            <h3>Ranking is not calibration: multiply every two-stage forecast by a constant</h3>
            <p className="muted small" style={{ margin: '4px 0 12px' }}>
              An analytic rescaling of existing predictions. A positive constant cannot change who is ranked above whom, so ranking
              metrics stay put while every amount-based metric moves.
            </p>
            <label className="field" style={{ maxWidth: 360 }}>Scale factor: <strong className="num" data-testid="factor">{factor.toFixed(2)}×</strong>
              <input type="range" min={0.25} max={3} step={0.05} value={factor} onChange={(e) => setFactor(Number(e.target.value))} aria-label="Scale factor applied to two-stage forecasts" />
            </label>
            <div className="table-wrap" style={{ marginTop: 10 }}>
              <table>
                <thead><tr><th scope="col">Metric</th><th scope="col">Measures</th><th scope="col" className="num">Original</th><th scope="col" className="num">× {factor.toFixed(2)}</th><th scope="col">Changed?</th></tr></thead>
                <tbody>
                  {METRIC_KEYS.map((k) => {
                    const a = base[k].value, b = scaled[k].value;
                    const same = a !== null && b !== null && Math.abs(a - b) < 1e-9;
                    return (<tr key={k}><th scope="row">{METRIC_META[k].label}</th><td>{METRIC_META[k].kind}</td>
                      <td className="num">{fmtMetric(k, base[k])}</td><td className="num" data-testid={`scaled-${k}`}>{fmtMetric(k, scaled[k])}</td>
                      <td>{a === null || b === null ? 'undefined' : same ? 'unchanged' : 'changed'}</td></tr>);
                  })}
                </tbody>
              </table>
            </div>
            <p className="prov muted small mono" style={{ marginTop: 8 }}>{prov} · base model two_stage</p>
          </section>

          <section className="card">
            <h3>Where each model is wrong: pipeline-computed slices</h3>
            <p className="muted small" style={{ margin: '4px 0 10px' }}>Slices use only predictors available at the prediction date. Small groups are noisy; read n first.</p>
            <label className="field" style={{ maxWidth: 420, marginBottom: 10 }}>Dimension
              <select value={sliceDim} onChange={(e) => setSliceDim(e.target.value as Exclude<Dim, 'all'>)}>
                {Object.entries(run.slice_dimensions).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th scope="col">Segment</th><th scope="col" className="num">n</th><th scope="col" className="num">Spent &gt; 0</th><th scope="col" className="num">Observed mean</th>
                    {modelNames.map((m) => <th key={m} scope="col" className="num"><span className="swatch" style={{ background: MODEL_COLORS[m] }} />{MODEL_SHORT[m]} forecast (bias)</th>)}</tr>
                </thead>
                <tbody>
                  {sliceRows.map((s) => (
                    <tr key={s.segment}><th scope="row">{segLabel(s.segment)}</th><td className="num">{fmtInt(s.n)}</td><td className="num">{fmtPct(s.positive_rate, 0)}</td><td className="num">{fmtUsd(s.mean_observed)}</td>
                      {modelNames.map((m) => <td key={m} className="num">{fmtUsd(s.models[m].mean_predicted)} ({s.models[m].aggregate_bias.value === null ? 'n/a' : fmtSignedPct(s.models[m].aggregate_bias.value, 0)})</td>)}</tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="prov muted small mono" style={{ marginTop: 8 }}>run {entry.run_id} · fold {fold.fold_id} · computed by the pipeline's evaluate stage</p>
          </section>
        </>
      )}
    </>
  );
}
