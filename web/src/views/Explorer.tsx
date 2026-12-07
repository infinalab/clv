import { useEffect, useMemo, useState } from 'react';
import { Bar, BarChart, CartesianGrid, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { ViewProps } from '../App';
import { DataTable, Empty, ErrorState, Figure, Legend, Loading, TipBox, axisProps } from '../components/ui';
import { loadCustomers, type Customer } from '../lib/data';
import { COHORT_LABEL, MODEL_COLORS, fmtCompactUsd, fmtDate, fmtPct, fmtUsd } from '../lib/format';
import { useAsync } from '../lib/hooks';

const KEY_FEATURES = ['tenure_days', 'recency_days', 'orders_365d', 'spend_365d', 'aov_365d', 'category_breadth_365d', 'coupon_order_ratio_365d', 'active_days_90d'];

function months(fromIso: string, toIso: string): string[] {
  const out: string[] = [];
  const d = new Date(`${fromIso.slice(0, 7)}-01T00:00:00Z`);
  const end = toIso.slice(0, 7);
  while (d.toISOString().slice(0, 7) <= end) { out.push(d.toISOString().slice(0, 7)); d.setUTCMonth(d.getUTCMonth() + 1); }
  return out;
}

export function Explorer({ entry, run, fold }: ViewProps) {
  const data = useAsync(() => loadCustomers(entry.path, fold.customers_file), [entry.path, fold.customers_file]);
  const [selected, setSelected] = useState<string | null>(null);
  const [revealed, setRevealed] = useState(false);
  const [allFeatures, setAllFeatures] = useState(false);
  // A new customer or prediction date always starts with the future hidden.
  useEffect(() => { setRevealed(false); }, [selected, fold.fold_id, entry.run_id]);
  useEffect(() => { setSelected(null); }, [fold.fold_id, entry.run_id]);

  if (data.status === 'loading') return <Loading what="customer sample" />;
  if (data.status === 'error') return <ErrorState message={data.error} />;
  const { customers, as_of, label_end, selection_method } = data.data;
  if (customers.length === 0) return <Empty>No customers were exported for this fold.</Empty>;
  const customer = customers.find((c) => c.entity_id === selected) ?? customers[0];
  const cohorts = [...new Set(customers.map((c) => c.cohort))];
  const featureDocs = Object.fromEntries(run.features.map((f) => [f.name, f]));
  const shown = allFeatures ? run.features.map((f) => f.name) : KEY_FEATURES;

  return (
    <>
      <section>
        <h1>Customer Explorer</h1>
        <p className="lede">
          Stand on {fmtDate(as_of)}. Everything on the left of the line was known that day. The forecast was produced by a model
          fit on labels known that day. Then reveal what followed.
        </p>
      </section>
      <section className="explorer">
        <div className="card">
          <h3>Sample customers</h3>
          <p className="muted small">{selection_method}</p>
          <div className="cust-list" role="group" aria-label="Sample customers">
            {cohorts.map((cohort) => (
              <div key={cohort} style={{ display: 'contents' }}>
                <h4>{COHORT_LABEL[cohort] ?? cohort}</h4>
                {customers.filter((c) => c.cohort === cohort).map((c) => (
                  <button key={c.entity_id} type="button" aria-pressed={c.entity_id === customer.entity_id} onClick={() => setSelected(c.entity_id)}>
                    <span className="mono">{c.entity_id}</span>
                    <span className="muted">{c.selection_rule.split(': ')[1]}</span>
                  </button>
                ))}
              </div>
            ))}
          </div>
        </div>
        <CustomerDetail key={customer.entity_id} customer={customer} asOf={as_of} labelEnd={label_end} revealed={revealed}
          onReveal={() => setRevealed((r) => !r)} runId={entry.run_id} foldId={fold.fold_id} maturity={fold.split.test_maturity}
          lookbackStart={fold.split.lookback_start} models={fold.models} featureDocs={featureDocs} shown={shown}
          allFeatures={allFeatures} toggleFeatures={() => setAllFeatures((v) => !v)}
          horizonLabel={`over the next ${run.target.horizon} ${run.target.horizon_unit === 'calendar_month' ? 'months' : 'days'}`} />
      </section>
    </>
  );
}

function CustomerDetail({ customer: c, asOf, labelEnd, revealed, onReveal, runId, foldId, maturity, lookbackStart, models, featureDocs, shown, allFeatures, toggleFeatures, horizonLabel }: {
  customer: Customer; asOf: string; labelEnd: string; revealed: boolean; onReveal: () => void; runId: string; foldId: string; maturity: string;
  lookbackStart: string; models: ViewProps['fold']['models']; featureDocs: Record<string, { unit: string; description: string }>;
  shown: string[]; allFeatures: boolean; toggleFeatures: () => void; horizonLabel: string;
}) {
  const series = useMemo(() => {
    const ms = months(lookbackStart, labelEnd);
    const hist = new Map<string, number>();
    const fut = new Map<string, number>();
    for (const o of c.history_orders) hist.set(o.t.slice(0, 7), (hist.get(o.t.slice(0, 7)) ?? 0) + o.amount);
    for (const o of c.outcome.orders) fut.set(o.t.slice(0, 7), (fut.get(o.t.slice(0, 7)) ?? 0) + o.amount);
    return ms.map((m) => ({ month: m, history: hist.get(m) ?? 0, future: revealed ? fut.get(m) ?? 0 : 0 }));
  }, [c, lookbackStart, labelEnd, revealed]);
  const asOfMonth = asOf.slice(0, 7);
  const lastMonth = series[series.length - 1].month;
  const observed = c.outcome.gross_recorded_spend;
  const scaleMax = Math.max(1, ...Object.values(c.predictions), revealed ? observed : 0);
  const fmtFeature = (name: string) => {
    const v = c.features[name];
    if (v === null || v === undefined) return 'none';
    if (typeof v === 'string') return COHORT_LABEL[v] ?? v;
    const unit = featureDocs[name]?.unit;
    if (unit === 'USD' || unit === 'USD/order') return fmtUsd(v);
    if (unit === 'share') return fmtPct(v, 0);
    return Number.isInteger(v) ? String(v) : v.toFixed(1);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16, minWidth: 0 }}>
      <div className="card">
        <span className="tag">Forecast made on {fmtDate(asOf)}</span>
        <h3><span className="mono">{c.entity_id}</span> · {COHORT_LABEL[c.cohort] ?? c.cohort}</h3>
        <p className="muted small" style={{ marginBottom: 12 }}>Chosen because: {c.selection_rule}. First seen {fmtDate(c.observed_first_seen)}.</p>
        <div className="equation" aria-label="Two-stage forecast decomposition">
          <span><span className="num big">{fmtPct(c.p_positive, 0)}</span> chance of any spend</span>
          <span>×</span>
          <span><span className="num big">{fmtUsd(c.cond_amount)}</span> expected if they spend</span>
          <span>=</span>
          <span><span className="num big" data-testid="forecast-value">{fmtUsd(c.predictions.two_stage)}</span> expected {horizonLabel}</span>
        </div>
        <p className="muted small" style={{ margin: '6px 0 14px' }}>
          A point forecast of the mean. No predictive interval is shown because this model does not estimate one.
        </p>
        <div className="hbars" role="table" aria-label="Forecasts and outcome">
          {models.map((m) => (
            <div key={m.name} role="row" style={{ display: 'contents' }}>
              <span role="rowheader"><span className="swatch" style={{ background: MODEL_COLORS[m.name] }} />{m.label}</span>
              <span className="track" role="presentation"><span className="bar" style={{ display: 'block', width: `${(c.predictions[m.name] / scaleMax) * 100}%`, background: MODEL_COLORS[m.name] }} /></span>
              <span role="cell" className="num">{fmtUsd(c.predictions[m.name])}</span>
            </div>
          ))}
          {revealed && (
            <div role="row" style={{ display: 'contents' }}>
              <span role="rowheader"><span className="swatch" style={{ background: 'var(--observed)' }} /><strong>Observed gross spend</strong></span>
              <span className="track" role="presentation"><span className="bar" style={{ display: 'block', width: `${(observed / scaleMax) * 100}%`, background: 'var(--observed)' }} /></span>
              <span role="cell" className="num" data-testid="observed-value"><strong>{fmtUsd(observed)}</strong></span>
            </div>
          )}
        </div>
        <div style={{ marginTop: 14, display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center' }}>
          <button type="button" className="primary" aria-pressed={revealed} onClick={onReveal} data-testid="reveal">
            {revealed ? 'Hide future' : 'Reveal future'}
          </button>
          <span className="muted small" aria-live="polite" data-testid="reveal-status">
            {revealed
              ? `Outcome window (${fmtDate(asOf)}, ${fmtDate(labelEnd)}] shown. Label matured ${fmtDate(maturity)}. Two-stage error: ${fmtUsd(c.predictions.two_stage - observed)}. Refunds in window: ${fmtUsd(c.outcome.refund_component)}; signed net ${fmtUsd(c.outcome.net_recorded_value)}.`
              : 'The outcome is hidden. It matured after this model was fit and was never available to it.'}
          </span>
        </div>
      </div>

      <Figure
        title="Monthly gross spend: known history, then the label window"
        units={`USD per calendar month · history as known on ${fmtDate(asOf)} · lookback from ${fmtDate(lookbackStart)}`}
        legend={<Legend items={[{ label: 'Known at prediction date', color: 'var(--history)' }, { label: 'Realized afterwards (revealed)', color: 'var(--observed)' }]} />}
        interpretation={revealed
          ? <>The dark bars are the {c.outcome.orders.length} order(s) placed in the label window, totalling {fmtUsd(observed)}. None of them existed when the forecast was made.</>
          : <>The shaded region is the label window. It stays empty until you reveal it, because none of it was observable on {fmtDate(asOf)}.</>}
        provenance={`run ${runId} · fold ${foldId} · customer ${c.entity_id} · history from snapshot as-known ${fmtDate(asOf)}`}
        table={<DataTable caption="Monthly gross spend, USD" rowKey={(r) => r.month}
          rows={series.filter((s) => s.history > 0 || s.future > 0)}
          columns={[{ key: 'm', header: 'Month', render: (r) => r.month }, { key: 'h', header: 'Known history', numeric: true, render: (r) => fmtUsd(r.history) },
            { key: 'f', header: 'Realized afterwards', numeric: true, render: (r) => (revealed ? fmtUsd(r.future) : 'hidden') }]} />}
      >
        <div className="chart">
          <ResponsiveContainer>
            <BarChart data={series} margin={{ top: 16, right: 12, bottom: 0, left: 4 }} barCategoryGap={2} accessibilityLayer>
              <CartesianGrid stroke="var(--grid)" vertical={false} />
              <XAxis dataKey="month" {...axisProps} interval="preserveStartEnd" minTickGap={28} />
              <YAxis {...axisProps} tickFormatter={fmtCompactUsd} width={48} />
              <ReferenceArea x1={asOfMonth} x2={lastMonth} fill="var(--surface-2)" fillOpacity={revealed ? 0.4 : 1} ifOverflow="visible"
                label={revealed ? undefined : { value: 'hidden', position: 'center', fill: 'var(--ink-2)', fontSize: 11 }} />
              <ReferenceLine x={asOfMonth} stroke="var(--ink)" label={{ value: 'prediction date', position: 'insideTopRight', fill: 'var(--ink)', fontSize: 11 }} />
              <Tooltip cursor={{ fill: 'var(--surface-2)' }} isAnimationActive={false} content={({ active, payload, label }) => active && payload?.length
                ? <TipBox title={String(label)} rows={[['Known history', fmtUsd(payload[0].payload.history)], ['Realized afterwards', revealed ? fmtUsd(payload[0].payload.future) : 'hidden']]} /> : null} />
              <Bar dataKey="history" stackId="a" fill="var(--history)" maxBarSize={24} radius={[3, 3, 0, 0]} isAnimationActive={false} />
              <Bar dataKey="future" stackId="a" fill="var(--observed)" maxBarSize={24} radius={[3, 3, 0, 0]} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Figure>

      <div className="grid two">
        <div className="card">
          <h3>Predictors available on {fmtDate(asOf)}</h3>
          <dl className="kv">
            {shown.map((name) => (<div key={name} style={{ display: 'contents' }}><dt title={featureDocs[name]?.description}><code>{name}</code></dt><dd className="num">{fmtFeature(name)}</dd></div>))}
          </dl>
          <button type="button" onClick={toggleFeatures} style={{ marginTop: 10 }} aria-expanded={allFeatures}>{allFeatures ? 'Show key predictors only' : `Show all ${Object.keys(featureDocs).length} model inputs`}</button>
          {c.hidden_at_as_of.n_ledger_rows > 0 && (
            <p className="note" style={{ marginTop: 12 }}>
              {c.hidden_at_as_of.n_ledger_rows} ledger row(s) dated before the prediction date were not yet recorded, or were later revised
              (gross {fmtUsd(c.hidden_at_as_of.gross_amount)} in the final ledger). They are excluded from these predictors and from the chart.
            </p>
          )}
        </div>
        <div className="card">
          <h3>{revealed ? 'Orders in the label window' : 'Most recent known orders'}</h3>
          {(() => {
            const rows = revealed ? c.outcome.orders : c.history_orders.slice(-8).reverse();
            if (rows.length === 0) return <p className="muted">{revealed ? 'No orders: realized spend was zero.' : 'No known orders in the lookback window.'}</p>;
            return <DataTable rowKey={(r, i) => `${r.t}-${i}`} rows={rows.slice(0, 12)}
              caption={revealed && rows.length > 12 ? `First 12 of ${rows.length} orders` : undefined}
              columns={[{ key: 't', header: 'Date', render: (r) => fmtDate(r.t) }, { key: 'a', header: 'Gross', numeric: true, render: (r) => fmtUsd(r.amount) },
                { key: 'c', header: 'Categories', render: (r) => r.categories.join(', ') }, { key: 'k', header: 'Coupon', render: (r) => (r.coupon ? 'yes' : 'no') }]} />;
          })()}
          {c.history_truncated && <p className="muted small">History list truncated to the most recent orders.</p>}
        </div>
      </div>
    </div>
  );
}
