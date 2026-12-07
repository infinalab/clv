import { loadIndex, loadRun, type Fold, type RunArtifact, type WebIndex } from './lib/data';
import { fmtDate } from './lib/format';
import { hrefFor, useAsync, useRoute, type Route, type View } from './lib/hooks';
import { ErrorState, Loading } from './components/ui';
import { Overview } from './views/Overview';
import { Explorer } from './views/Explorer';
import { ModelLab } from './views/ModelLab';
import { Methodology } from './views/Methodology';

const NAV: { view: View; label: string }[] = [
  { view: 'overview', label: 'Overview' },
  { view: 'explorer', label: 'Customer Explorer' },
  { view: 'model-lab', label: 'Model Lab' },
  { view: 'methodology', label: 'Methodology & Data Audit' },
];

export interface ViewProps { index: WebIndex; entry: WebIndex['runs'][number]; run: RunArtifact; fold: Fold; route: Route }

export function App() {
  const index = useAsync(loadIndex, []);
  if (index.status === 'loading') return <Loading what="experiment index" />;
  if (index.status === 'error') return <ErrorState message={index.error} />;
  if (index.data.runs.length === 0) return <ErrorState message="index.json lists no runs. Run `uv run clv demo`." />;
  return <Shell index={index.data} />;
}

function Shell({ index }: { index: WebIndex }) {
  const [route, navigate] = useRoute();
  const entry = index.runs.find((r) => r.run_id === route.run) ?? index.runs[0];
  const run = useAsync(() => loadRun(entry.path), [entry.path]);
  const fold = run.status === 'ready' ? run.data.folds.find((f) => f.fold_id === route.fold) ?? run.data.folds[run.data.folds.length - 1] : null;
  const current = { ...route, run: entry.run_id, fold: fold?.fold_id ?? route.fold };

  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <header className="topbar">
        <div className="topbar-inner">
          <a className="brand" href={hrefFor(current, 'overview')}>CLV Observatory<span>Commerce · 12-month value</span></a>
          <nav className="tabs" aria-label="Views">
            {NAV.map((n) => <a key={n.view} href={hrefFor(current, n.view)} aria-current={route.view === n.view ? 'page' : undefined}>{n.label}</a>)}
          </nav>
          <div className="controls">
            <label className="field">Dataset run
              <select value={entry.run_id} onChange={(e) => navigate({ run: e.target.value })} data-testid="run-select">
                {index.runs.map((r) => <option key={r.run_id} value={r.run_id}>{r.name} · {r.regime} regime</option>)}
              </select>
            </label>
            {run.status === 'ready' && fold && (
              <label className="field">Prediction date (fold)
                <select value={fold.fold_id} onChange={(e) => navigate({ fold: e.target.value })} data-testid="fold-select">
                  {run.data.folds.map((f) => <option key={f.fold_id} value={f.fold_id}>{fmtDate(f.split.test_origin)} · {f.fold_id}</option>)}
                </select>
              </label>
            )}
          </div>
        </div>
      </header>
      <div className="origin-strip" aria-label="Provenance of everything on this page">
        <div>
          <span>Data: <strong>synthetic</strong></span>
          <span>Results: <strong>measured on this run</strong></span>
          <span>Run <strong className="mono" data-testid="run-id">{entry.run_id}</strong></span>
          {fold && <span>Model fit at <strong>{fmtDate(fold.split.fit_at)}</strong>, scored on outcomes matured <strong>{fmtDate(fold.split.test_maturity)}</strong></span>}
        </div>
      </div>
      <main id="main" tabIndex={-1}>
        {run.status === 'loading' && <Loading what="run" />}
        {run.status === 'error' && <ErrorState message={run.error} />}
        {run.status === 'ready' && fold && (() => {
          const props: ViewProps = { index, entry, run: run.data, fold, route: current };
          switch (route.view) {
            case 'explorer': return <Explorer {...props} />;
            case 'model-lab': return <ModelLab {...props} />;
            case 'methodology': return <Methodology {...props} />;
            default: return <Overview {...props} />;
          }
        })()}
      </main>
      <footer>
        Independent portfolio project. Synthetic data; not a reproduction of, and not evidence about, any employer's production system.
        Artifact schema {index.schema_version}.
      </footer>
    </>
  );
}
