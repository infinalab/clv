import type { ViewProps } from '../App';
import { DataTable } from '../components/ui';
import { loadRuntime } from '../lib/data';
import { COHORT_LABEL, fmtDate, fmtInt, fmtUsd } from '../lib/format';
import { useAsync } from '../lib/hooks';

const DAY = 86400000;
const t = (iso: string) => Date.parse(iso);

/** Temporal split drawn to scale from the manifest dates. The table below it is the exact, accessible form. */
function SplitDiagram({ fold }: { fold: ViewProps['fold'] }) {
  const s = fold.split;
  const t0 = t(s.event_time_min), t1 = Math.max(t(s.label_snapshot_at), t(s.test_maturity)) + 20 * DAY;
  const W = 1000, L = 150, R = 16;
  const x = (iso: string) => L + ((t(iso) - t0) / (t1 - t0)) * (W - L - R);
  const lanes = [
    { label: 'Events in dataset', from: s.event_time_min, to: s.event_time_max, color: 'var(--history)' },
    { label: 'Train feature origins', ticks: s.train_origins, color: 'var(--series-1)' },
    { label: 'Train label windows', from: s.train_origins[0], to: s.last_train_label_end, color: 'var(--series-1)', opacity: 0.35 },
    { label: 'Test features (lookback)', from: s.lookback_start < s.event_time_min ? s.event_time_min : s.lookback_start, to: s.test_origin, color: 'var(--series-2)', opacity: 0.45 },
    { label: 'Holdout label window', from: s.test_origin, to: s.test_label_end, color: 'var(--observed)' },
  ];
  const marks = [
    { iso: s.train_label_maturity_boundary, text: 'last train label mature', row: 0 },
    { iso: s.fit_at, text: 'fit_at = test origin', row: 1 },
    { iso: s.test_maturity, text: 'holdout mature', row: 0 },
  ];
  const years: string[] = [];
  for (let y = new Date(t0).getUTCFullYear(); y <= new Date(t1).getUTCFullYear(); y++) years.push(`${y}-01-01T00:00:00Z`);
  const top = 44, lane = 26, H = top + lanes.length * lane + 30;
  return (
    <svg className="timeline-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Temporal split for fold ${fold.fold_id}. Exact dates are in the table that follows.`}>
      {years.filter((y) => t(y) >= t0).map((y) => (
        <g key={y}><line x1={x(y)} x2={x(y)} y1={top - 6} y2={H - 24} stroke="var(--grid)" /><text x={x(y)} y={H - 8} textAnchor="middle">{y.slice(0, 4)}</text></g>
      ))}
      {lanes.map((ln, i) => {
        const y = top + i * lane;
        return (
          <g key={ln.label}>
            <text x={L - 10} y={y + 13} textAnchor="end">{ln.label}</text>
            {ln.from && ln.to && <rect x={x(ln.from)} y={y + 3} width={Math.max(2, x(ln.to) - x(ln.from))} height={14} rx={3} fill={ln.color} opacity={ln.opacity ?? 1} />}
            {ln.ticks?.map((k) => <circle key={k} cx={x(k)} cy={y + 10} r={4.5} fill={ln.color} stroke="var(--surface)" strokeWidth={2} />)}
          </g>
        );
      })}
      {marks.map((m) => (
        <g key={m.text}>
          <line x1={x(m.iso)} x2={x(m.iso)} y1={m.row ? 26 : 12} y2={H - 24} stroke="var(--ink)" strokeWidth={1} />
          <text x={x(m.iso) - 4} y={m.row ? 24 : 10} textAnchor="end" style={{ fill: 'var(--ink)' }}>{m.text} {fmtDate(m.iso)}</text>
        </g>
      ))}
    </svg>
  );
}

export function Methodology({ index, entry, run, fold }: ViewProps) {
  const runtime = useAsync(() => loadRuntime(index.runtime_file), [index.runtime_file]);
  const s = fold.split;
  const m = run.manifest;
  const rec = fold.reconciliation;
  const twoStage = fold.models.find((x) => x.name === 'two_stage');
  const splitRows: [string, string, string][] = [
    ['Event range in dataset', `${fmtDate(s.event_time_min)} → ${fmtDate(s.event_time_max)}`, 'event_time of the first and last ledger row'],
    ['Training origins', s.train_origins.map(fmtDate).join(', '), `each satisfies origin + horizon + ${s.settlement_lag_days}d ≤ fit_at`],
    ['Last training label ends', fmtDate(s.last_train_label_end), 'end of the latest training label window'],
    ['Training label maturity boundary', fmtDate(s.train_label_maturity_boundary), `last label end + ${s.settlement_lag_days}-day settlement lag; must be ≤ fit_at`],
    ['Hyperparameter selection', `fit on ${s.inner_train_origins.map(fmtDate).join(', ')}; validated on ${fmtDate(s.inner_val_origin)}`, 'inner split obeys the same maturity rule; the holdout is never used'],
    ['fit_at', fmtDate(s.fit_at), 'simulated deployment time; every training label was known by then'],
    ['Feature cutoff (test origin)', fmtDate(s.feature_cutoff), `history (${fmtDate(s.lookback_start)}, ${fmtDate(s.feature_cutoff)}], available_at ≤ cutoff`],
    ['Holdout label window', `(${fmtDate(s.test_origin)}, ${fmtDate(s.test_label_end)}]`, `${run.target.horizon} ${run.target.horizon_unit === 'calendar_month' ? 'calendar months' : 'days'}`],
    ['Holdout maturity', fmtDate(s.test_maturity), `label end + ${s.settlement_lag_days}d`],
    ['Holdout label snapshot', fmtDate(s.label_snapshot_at), 'ledger as known at this time; must be ≥ holdout maturity'],
  ];

  return (
    <>
      <section>
        <h1>Methodology & Data Audit</h1>
        <p className="lede">The exact dates, definitions and hashes behind every number in this app, for fold {fold.fold_id} of run <span className="mono">{entry.run_id}</span>.</p>
      </section>

      <section className="card">
        <h2>Temporal split</h2>
        <p className="muted small" style={{ margin: '4px 0 12px' }}>Drawn to scale from the run manifest. The model is fit only on labels that had matured by <code>fit_at</code>; the holdout outcome matures a year later.</p>
        <SplitDiagram fold={fold} />
        <DataTable caption="Exact boundaries (UTC dates)" rowKey={(r) => r[0]} rows={splitRows} columns={[
          { key: 'a', header: 'Boundary', render: (r) => r[0] }, { key: 'b', header: 'Value', render: (r) => <span className="num" data-testid={r[0] === 'fit_at' ? 'fit-at' : undefined}>{r[1]}</span> }, { key: 'c', header: 'Rule', render: (r) => r[2] }]} />
        <p className="muted small" style={{ marginTop: 10 }}>
          Training rows: {fmtInt(fold.n_train_rows)} ({fmtInt(fold.n_train_entities)} distinct customers recurring across origins; entity IDs are never features).
          Holdout rows: {fmtInt(fold.n_test)}.
        </p>
      </section>

      <section className="grid two">
        <div className="card">
          <h2>Target contract</h2>
          <dl className="kv" style={{ marginTop: 10 }}>
            {Object.entries(run.target).map(([k, v]) => (<div key={k} style={{ display: 'contents' }}><dt><code>{k}</code></dt><dd>{String(v)}</dd></div>))}
            <dt><code>as_of</code></dt><dd>{fmtDate(s.test_origin)} (this fold)</dd>
          </dl>
          <h3 style={{ margin: '16px 0 6px' }}>Value reconciliation on the holdout</h3>
          <dl className="kv">
            <dt>Gross recorded spend</dt><dd className="num">{fmtUsd(rec.gross_recorded_spend)} (the target)</dd>
            <dt>Refund component</dt><dd className="num">{fmtUsd(rec.refund_component)}</dd>
            <dt>Signed net recorded value</dt><dd className="num">{fmtUsd(rec.net_recorded_value)}</dd>
            <dt>Residual</dt><dd className="num">{fmtUsd(rec.residual)}</dd>
            <dt>Customers with negative net</dt><dd className="num">{rec.customers_with_negative_net}</dd>
          </dl>
          <p className="muted small" style={{ marginTop: 8 }}>Net value is tracked in a separate signed ledger component and reconciled here. The models are nonnegative-only and are not scored against it.</p>
        </div>
        <div className="card">
          <h2>Time and ledger conventions</h2>
          <ul className="plain" style={{ marginTop: 10 }}>{run.time_conventions.map((c) => <li key={c}>{c}</li>)}</ul>
          <h3 style={{ margin: '16px 0 6px' }}>Dataset audit</h3>
          <dl className="kv">
            <dt>Ledger rows · orders</dt><dd className="num">{fmtInt(run.dataset.row_counts.ledger_events)} · {fmtInt(run.dataset.n_orders)}</dd>
            <dt>Revision rows</dt><dd className="num">{fmtInt(run.dataset.n_revision_rows)} (replace earlier revisions)</dd>
            <dt>Rows recorded &gt; 4 days late</dt><dd className="num">{fmtInt(run.dataset.n_late_order_lines_over_4d)}</dd>
            <dt>Rows not yet known at watermark</dt><dd className="num">{fmtInt(run.dataset.ledger_rows_not_known_at_watermark)} (excluded from all labels)</dd>
            <dt>Currencies</dt><dd>{run.dataset.currencies.join(', ')}</dd>
            <dt>Generating regime</dt><dd>{run.dataset.regime_name}: campaign intensity {run.dataset.regime_campaign_intensity.join(' / ')} by year {run.dataset.regime_years[0]}–{run.dataset.regime_years.at(-1)}</dd>
          </dl>
        </div>
      </section>

      <section className="grid two">
        <div className="card">
          <h2>Demo cohorts</h2>
          <p className="muted small" style={{ margin: '4px 0 10px' }}>Illustrative as-of rules written for this project, evaluated in precedence order. Not any production system's definitions.</p>
          <DataTable rowKey={(r) => r.cohort} rows={run.cohort_rules} columns={[
            { key: 'p', header: '#', render: (r) => r.precedence }, { key: 'c', header: 'Cohort', render: (r) => COHORT_LABEL[r.cohort] ?? r.cohort },
            { key: 'r', header: 'Rule at as_of', render: (r) => <code>{r.rule}</code> }, { key: 'n', header: 'Holdout n', numeric: true, render: (r) => fmtInt(fold.cohort_counts[r.cohort] ?? 0) }]} />
        </div>
        <div className="card">
          <h2>Models</h2>
          <ul className="plain" style={{ marginTop: 10 }}>
            {fold.models.map((x) => <li key={x.name}><strong>{x.label}</strong> ({x.kind}, fit status <code>{x.status}</code>). {x.description}</li>)}
          </ul>
          <p className="muted small" style={{ marginTop: 10 }}>
            Selection: {fold.selection.criterion}. Chosen classifier <code>{JSON.stringify(fold.selection.classifier)}</code>, amount model <code>{JSON.stringify(fold.selection.amount)}</code>,
            from {fold.selection.candidates.length} candidates ({fmtInt(fold.selection.n_inner_train)} inner-train rows, {fmtInt(fold.selection.n_inner_val)} inner-validation rows).
          </p>
          {twoStage && <details style={{ marginTop: 8 }}><summary>Inner-validation scores for every candidate</summary>
            <DataTable rowKey={(_, i) => String(i)} rows={fold.selection.candidates} columns={[
              { key: 'p', header: 'max_depth / lr / iters', render: (r) => `${r.params.max_depth} / ${r.params.learning_rate} / ${r.params.max_iter}` },
              { key: 'c', header: 'Classifier log loss', numeric: true, render: (r) => r.classifier_log_loss?.toFixed(4) ?? 'n/a' },
              { key: 'a', header: 'Amount Gamma deviance', numeric: true, render: (r) => r.amount_gamma_deviance?.toFixed(4) ?? 'n/a' }]} /></details>}
        </div>
      </section>

      <section className="card">
        <h2>Model inputs</h2>
        <p className="muted small" style={{ margin: '4px 0 10px' }}>Feature set <code>{m.feature_set_version}</code>. Every input is observable at the prediction date; generator latents live in a separate namespace the feature code cannot read.</p>
        <DataTable rowKey={(r) => r.name} rows={run.features} columns={[
          { key: 'n', header: 'Feature', render: (r) => <code>{r.name}</code> }, { key: 'u', header: 'Unit', render: (r) => r.unit }, { key: 'd', header: 'Definition', render: (r) => r.description }]} />
      </section>

      <section className="grid two">
        <div className="card">
          <h2>Run provenance</h2>
          <dl className="kv" style={{ marginTop: 10 }}>
            <dt>Run ID</dt><dd className="mono">{m.run_id}</dd>
            <dt>Seeds</dt><dd className="num">data {m.seed} · model {m.model_seed}</dd>
            <dt>Code hash</dt><dd className="mono">{m.hashes.code.slice(0, 16)}…</dd>
            <dt>Config hash</dt><dd className="mono">{m.hashes.config.slice(0, 16)}…</dd>
            <dt>Data hash</dt><dd className="mono">{m.hashes.data.slice(0, 16)}…</dd>
            <dt>Model hash</dt><dd className="mono">{m.hashes.model.slice(0, 16)}…</dd>
            <dt>Feature snapshot</dt><dd className="mono">{s.feature_snapshot_id}</dd>
            <dt>Train label snapshot</dt><dd className="mono">{s.train_label_snapshot_id}</dd>
            <dt>Holdout label snapshot</dt><dd className="mono">{s.test_label_snapshot_id}</dd>
            <dt>Schema version</dt><dd>{m.schema_version}</dd>
          </dl>
          <p className="muted small" style={{ marginTop: 8 }}>Re-running the same code and config reproduces every hash. Runtime metadata is kept in a separate unhashed file.</p>
        </div>
        <div className="card">
          <h2>Measured runtime</h2>
          {runtime.status === 'ready' && runtime.data.runs[entry.run_id]?.length ? (
            <>
              <DataTable rowKey={(r) => r.stage} rows={runtime.data.runs[entry.run_id]} columns={[
                { key: 's', header: 'Stage', render: (r) => r.stage }, { key: 'w', header: 'Wall time', numeric: true, render: (r) => `${r.wall_seconds.toFixed(2)} s` },
                { key: 'm', header: 'Process peak RSS', numeric: true, render: (r) => `${Math.round(r.process_peak_rss_mb)} MB` }]} />
              <p className="muted small" style={{ marginTop: 8 }}>{runtime.data.note} Peak RSS is cumulative for the process, so later stages include earlier ones. Generated {runtime.data.generated_at}.</p>
            </>
          ) : <p className="muted">Runtime metadata was not recorded for this run.</p>}
        </div>
      </section>

      <section className="grid two">
        <div className="card">
          <h2>Limitations</h2>
          <ul className="plain" style={{ marginTop: 10 }}>{run.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
        </div>
        <div className="card">
          <h2>Reproduce</h2>
          <p className="muted small" style={{ margin: '4px 0 10px' }}>From the repository root. CPU only; no GPU, API key or running service is needed.</p>
          <pre className="cmd">{`uv sync
uv run clv demo          # generate, build-data, train, evaluate, export-web
uv run pytest            # semantic correctness checks
cd web && npm ci
npm run build            # refuses to build without valid artifacts
npm run preview`}</pre>
        </div>
      </section>
    </>
  );
}
