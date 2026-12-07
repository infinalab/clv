import { useEffect, useState, useSyncExternalStore } from 'react';

export type Async<T> = { status: 'loading' } | { status: 'error'; error: string } | { status: 'ready'; data: T };

export function useAsync<T>(fn: (() => Promise<T>) | null, deps: unknown[]): Async<T> {
  const [state, setState] = useState<Async<T>>({ status: 'loading' });
  useEffect(() => {
    if (!fn) return;
    let live = true;
    setState({ status: 'loading' });
    fn().then((data) => live && setState({ status: 'ready', data }), (e) => live && setState({ status: 'error', error: String(e?.message ?? e) }));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return state;
}

// ---- hash router: #/<view>?run=<id>&fold=<id> ----------------------------------------------------
export const VIEWS = ['overview', 'explorer', 'model-lab', 'methodology'] as const;
export type View = (typeof VIEWS)[number];
export interface Route { view: View; run: string | null; fold: string | null }

function parse(hash: string): Route {
  const [path, query = ''] = hash.replace(/^#\/?/, '').split('?');
  const params = new URLSearchParams(query);
  const view = (VIEWS as readonly string[]).includes(path) ? (path as View) : 'overview';
  return { view, run: params.get('run'), fold: params.get('fold') };
}
const subscribe = (cb: () => void) => { window.addEventListener('hashchange', cb); return () => window.removeEventListener('hashchange', cb); };

export function useRoute(): [Route, (next: Partial<Route>) => void] {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  const route = parse(hash);
  const navigate = (next: Partial<Route>) => {
    const r = { ...route, ...next };
    const params = new URLSearchParams();
    if (r.run) params.set('run', r.run);
    if (r.fold) params.set('fold', r.fold);
    const q = params.toString();
    window.location.hash = `/${r.view}${q ? `?${q}` : ''}`;
  };
  return [route, navigate];
}
export const hrefFor = (route: Route, view: View) => {
  const params = new URLSearchParams();
  if (route.run) params.set('run', route.run);
  if (route.fold) params.set('fold', route.fold);
  const q = params.toString();
  return `#/${view}${q ? `?${q}` : ''}`;
};
