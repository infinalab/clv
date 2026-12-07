import type { ViewProps } from '../App';
import { loadRuntime } from '../lib/data';
import { METRIC_KEYS, METRIC_META, MODEL_COLORS, fmtDate, fmtInt, fmtMetric, fmtPct, fmtUsd, type MetricKey } from '../lib/format';
import { hrefFor, useAsync } from '../lib/hooks';

const LOWER_IS_BETTER: Record<string, boolean> = { mae: true, wape: true, top10_capture: false };

/** Plain-language reading of a bootstrap interval. Generated from the numbers, never hand-written. */
function verdict(metric: string, diff: number | null, lo: number | null, hi: number | null): string {
  if (diff === null || lo === null || hi === null) return 'not estimable';
  if (lo <= 0 && hi >= 0) return 'interval includes zero: not distinguishable at this sample size';
  const better = LOWER_IS_BETTER[metric] ? hi < 0 : lo > 0;
  return better ? 'two-stage better' : 'two-stage worse';
}

export function Overview({ index, entry, run, fold, route }: ViewProps) {
  const runtime = useAsync(() => loadRuntime(index.runtime_file), [index.runtime_file]);
  const t = run.target;
  const stages = runtime.status === 'ready' ? runtime.data.runs[entry.run_id] ?? [] : [];
  const wall = stages.reduce((s, r) => s + r.wall_seconds, 0);
  const peak = Math.max(0, ...stages.map((r) => r.process_peak_rss_mb));
  const fmtDiff = (metric: string, v: number) => (metric === 'mae' ? fmtUsd(v) : `${(v * 100).toFixed(1)} pts`);

  return (
    <>
      <section>
        <h1>From customer value prediction to long-term growth</h1>
        <p className="lede">
          A forecast you can inspect: what was known on the prediction date, what was predicted, what actually happened,
          and how data timing and modelling decisions change the answer.
        </p>
      </section>

      <section className="grid two">
        <div className="card">
          <span className="tag">What is predicted</span>
          <h3>Future {t.horizon} {t.horizon_unit === 'calendar_month' ? 'calendar months' : 'days'} of gross recorded spend</h3>
          <dl className="kv">
            <dt>Estimand</dt><dd>E[ spend in (as_of, as_of + {t.horizon} {t.horizon_unit === 'calendar_month' ? 'months' : 'days'}] | information available at as_of ]</dd>
            <dt>Entity · domain</dt><dd>{t.entity_type} · {t.domain}</dd>
            <dt>Basis</dt><dd><code>{t.target_basis}</code>, nonnegative, {t.currency} (synthetic)</dd>
            <dt>Recognition</dt><dd><code>{t.recognition_policy}</code></dd>
            <dt>Refunds</dt><dd><code>{t.refund_policy}</code></dd>
            <dt>Discounting</dt><dd>{t.discount_policy}</dd>
            <dt>Population</dt><dd><code>{t.population}</code></dd>
          </dl>
          <p className="note" style={{ marginTop: 12 }}>
            This is a finite-horizon value forecast. It is not lifetime value and not profit: no costs are observed.
            Gross (rather than net) recognition is an assumption of this demo.
          </p>
        </div>
        <div className="card">
          <span className="tag">This run</span>
          <h3>{run.name} · {run.dataset.regime_name} generating regime</h3>
          <p className="muted small" style={{ marginBottom: 10 }}>{run.description}</p>
          <dl className="kv">
            <dt>Customers</dt><dd className="num">{fmtInt(run.dataset.n_entities)}</dd>
            <dt>Orders · ledger rows</dt><dd className="num">{fmtInt(run.dataset.n_orders)} · {fmtInt(run.dataset.row_counts.ledger_events)}</dd>
            <dt>Event range</dt><dd>{fmtDate(run.dataset.event_time_min)} → {fmtDate(run.dataset.event_time_max)}</dd>
            <dt>Prediction date</dt><dd>{fmtDate(fold.split.test_origin)} ({fold.fold_id}), model fit on labels known that day</dd>
            <dt>Holdout</dt><dd>{fmtInt(fold.n_test)} customers; outcome window ends {fmtDate(fold.split.test_label_end)}, matured {fmtDate(fold.split.test_maturity)}</dd>
            <dt>Training rows</dt><dd className="num">{fmtInt(fold.n_train_rows)} from {fold.split.train_origins.length} earlier origins</dd>
            <dt>Zero-spend share</dt><dd className="num">{fmtPct(1 - fold.test_positive_rate)} of holdout customers spent nothing</dd>
          </dl>
        </div>
      </section>

      <section>
        <h2>Holdout result for this run and prediction date</h2>
        <p className="sub">
          Three forecasts scored against outcomes that matured after the models were fit. Error, total calibration and ranking are
          different questions and can disagree.
        </p>
        <div className="card">
          <div className="table-wrap">
            <table data-testid="headline-metrics">
              <caption>Out-of-time holdout, n = {fmtInt(fold.n_test)} customers. Units: MAE and RMSE in USD per customer; others are ratios.</caption>
              <thead>
                <tr><th scope="col">Model</th>{METRIC_KEYS.map((k) => <th key={k} scope="col" className="num" title={METRIC_META[k].hint}>{METRIC_META[k].label}</th>)}</tr>
              </thead>
              <tbody>
                {fold.models.map((m) => (
                  <tr key={m.name}>
                    <th scope="row"><span className="swatch" style={{ background: MODEL_COLORS[m.name] }} />{m.label}</th>
                    {METRIC_KEYS.map((k) => <td key={k} className="num">{fmtMetric(k, fold.metrics[m.name][k as MetricKey])}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h3 style={{ margin: '16px 0 6px' }}>Is the trained model actually better than the run-rate baseline?</h3>
          <ul className="plain">
            {fold.bootstrap.filter((b) => b.baseline === 'naive_run_rate').map((b) => (
              <li key={b.metric}>
                <strong>{METRIC_META[b.metric as MetricKey].label}</strong>: two-stage minus run rate ={' '}
                <span className="num">{b.difference === null ? 'n/a' : fmtDiff(b.metric, b.difference)}</span>
                {b.ci_low !== null && b.ci_high !== null && <> (95% bootstrap interval <span className="num">{fmtDiff(b.metric, b.ci_low)}</span> to <span className="num">{fmtDiff(b.metric, b.ci_high)}</span>)</>}
                {' '}— {verdict(b.metric, b.difference, b.ci_low, b.ci_high)}.
              </li>
            ))}
          </ul>
          <p className="muted small" style={{ marginTop: 10 }}>
            Intervals resample holdout customers within this one prediction date ({fold.bootstrap[0]?.n_resamples} resamples). They do not
            describe variation across time periods. See <a href={hrefFor(route, 'model-lab')}>Model Lab</a> for calibration and ranking detail.
          </p>
        </div>
      </section>

      <section>
        <h2>Two different scales, kept apart</h2>
        <p className="sub">Professional experience and this demo are separate things. Nothing measured here describes a production system.</p>
        <div className="grid two">
          <div className="card" data-testid="production-experience">
            <span className="tag">Production experience · owner-reported · not measured here</span>
            <h3>CLV system at JD.com (team-built)</h3>
            <ul className="plain">
              <li>Daily prediction at a scale of approximately <strong>500 million customers</strong> (the owner's account of the system).</li>
              <li>Built from zero to production by a team: data pipelines, features, modelling, evaluation, testing and upgrades.</li>
              <li>Target: future one-year spend, using two-stage classification / regression across four customer cohorts.</li>
              <li>Site-wide, category-level and brand-level predictions.</li>
              <li>Used for advertising and recommendations, value tiers, trend analysis, event scenarios and long-term-value coupon uplift.</li>
            </ul>
            <p className="muted small" style={{ marginTop: 10 }}>
              Historical effectiveness figures are intentionally not published. Exact algorithms, cohort routing and the split between
              individual and team contributions are not described here.
            </p>
          </div>
          <div className="card" data-testid="demo-scale">
            <span className="tag">This demo · measured</span>
            <h3>Independent implementation on synthetic data</h3>
            <dl className="kv">
              <dt>Customers</dt><dd className="num">{fmtInt(run.dataset.n_entities)}</dd>
              <dt>Ledger rows</dt><dd className="num">{fmtInt(run.dataset.row_counts.ledger_events)}</dd>
              <dt>Activity rows</dt><dd className="num">{fmtInt(run.dataset.row_counts.activity_daily)}</dd>
              <dt>Pipeline wall time</dt><dd className="num">{stages.length ? `${wall.toFixed(1)} s (generate → evaluate)` : 'not recorded'}</dd>
              <dt>Process peak memory</dt><dd className="num">{stages.length ? `${Math.round(peak)} MB` : 'not recorded'}</dd>
              <dt>Machine</dt><dd>{stages[0] ? `${stages[0].machine}, Python ${stages[0].python}, CPU only` : 'not recorded'}</dd>
            </dl>
            <p className="muted small" style={{ marginTop: 10 }}>
              Runtime and memory are single measurements on the machine that produced these artifacts, not benchmarks.
            </p>
          </div>
        </div>
      </section>

      <section className="grid three">
        <a className="card" href={hrefFor(route, 'explorer')} style={{ textDecoration: 'none', color: 'inherit' }}>
          <h3>Customer Explorer →</h3>
          <p className="muted small">Stop at the prediction date for one customer, read the forecast, then reveal what happened.</p>
        </a>
        <a className="card" href={hrefFor(route, 'model-lab')} style={{ textDecoration: 'none', color: 'inherit' }}>
          <h3>Model Lab →</h3>
          <p className="muted small">Naive versus two-stage: error, decile calibration, captured value, and why ranking is not calibration.</p>
        </a>
        <a className="card" href={hrefFor(route, 'methodology')} style={{ textDecoration: 'none', color: 'inherit' }}>
          <h3>Methodology & Data Audit →</h3>
          <p className="muted small">Exact temporal split, target contract, provenance hashes, limitations and reproduction commands.</p>
        </a>
      </section>
    </>
  );
}
