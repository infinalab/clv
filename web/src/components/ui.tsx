import type { ReactNode } from 'react';

export interface Column<T> { key: string; header: string; numeric?: boolean; render: (row: T) => ReactNode }

export function DataTable<T>({ columns, rows, caption, rowKey }: { columns: Column<T>[]; rows: T[]; caption?: string; rowKey: (row: T, i: number) => string }) {
  return (
    <div className="table-wrap">
      <table>
        {caption && <caption>{caption}</caption>}
        <thead><tr>{columns.map((c) => <th key={c.key} scope="col" className={c.numeric ? 'num' : undefined}>{c.header}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={rowKey(r, i)}>
              {columns.map((c, j) => j === 0
                ? <th key={c.key} scope="row">{c.render(r)}</th>
                : <td key={c.key} className={c.numeric ? 'num' : undefined}>{c.render(r)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** A chart with everything it needs to be read on its own: units, interpretation, provenance, data table. */
export function Figure({ title, units, children, interpretation, provenance, table, legend }: {
  title: string; units: string; children: ReactNode; interpretation: ReactNode; provenance: string; table: ReactNode; legend?: ReactNode;
}) {
  return (
    <figure className="fig">
      <h3>{title}</h3>
      <p className="fig-sub">{units}</p>
      {legend}
      {children}
      <figcaption>{interpretation}</figcaption>
      <details><summary>Show data table</summary>{table}</details>
      <p className="prov">{provenance}</p>
    </figure>
  );
}

export function Legend({ items }: { items: { label: string; color: string; line?: boolean }[] }) {
  return (
    <div className="legend">
      {items.map((i) => <span key={i.label}><span className={`swatch${i.line ? ' line' : ''}`} style={{ background: i.color }} />{i.label}</span>)}
    </div>
  );
}

export function Loading({ what }: { what: string }) {
  return <div className="state" role="status">Loading {what}…</div>;
}
export function ErrorState({ message }: { message: string }) {
  return (
    <div className="state error" role="alert">
      <h2>Experiment artifacts are unavailable</h2>
      <p className="muted">This app only displays results exported by an actual pipeline run.</p>
      <pre>{message}</pre>
    </div>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="state" role="status">{children}</div>;
}

export function TipBox({ title, rows }: { title: string; rows: [string, string][] }) {
  return <div className="tip"><b>{title}</b>{rows.map(([k, v]) => <div key={k}>{k}: <span className="num">{v}</span></div>)}</div>;
}
export const axisProps = { stroke: 'var(--axis)', tick: { fill: 'var(--ink-2)', fontSize: 11 }, tickLine: false } as const;
