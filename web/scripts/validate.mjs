// Shared artifact validation used by the pre-build gate and by tests.
import Ajv from 'ajv';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const schemaDir = fileURLToPath(new URL('../src/schema/', import.meta.url));
const ajv = new Ajv({ strict: false, allErrors: false });
const validators = Object.fromEntries(
  ['index', 'run', 'predictions', 'customers', 'runtime'].map((n) => [
    n, ajv.compile(JSON.parse(readFileSync(`${schemaDir}${n}.schema.json`, 'utf8'))),
  ]),
);

const HOW = 'Run `uv run clv demo` in the repository root to produce real experiment artifacts.';

function load(dir, rel, kind, problems) {
  const path = join(dir, rel);
  if (!existsSync(path)) { problems.push(`missing ${rel}`); return null; }
  let doc;
  try { doc = JSON.parse(readFileSync(path, 'utf8')); } catch (e) { problems.push(`${rel}: not valid JSON (${e.message})`); return null; }
  const validate = validators[kind];
  if (!validate(doc)) {
    const err = validate.errors[0];
    problems.push(`${rel}: schema violation at ${err.instancePath || '/'}: ${err.message}`);
    return null;
  }
  if (doc.fixture === true) { problems.push(`${rel}: is a UI test fixture, not a publishable experiment result`); return null; }
  return doc;
}

/** Returns a list of problems; empty means the directory is publishable. */
export function validateArtifacts(dir) {
  const problems = [];
  if (!existsSync(dir)) return [`artifact directory not found: ${dir}. ${HOW}`];
  const index = load(dir, 'index.json', 'index', problems);
  if (!index) return problems.map((p) => `${p}. ${HOW}`);
  if (index.runs.length === 0) problems.push('index.json lists no runs');
  load(dir, index.runtime_file, 'runtime', problems);
  for (const entry of index.runs) {
    const run = load(dir, `${entry.path}/run.json`, 'run', problems);
    if (!run) continue;
    if (run.run_id !== entry.run_id) problems.push(`${entry.path}/run.json: run_id does not match index`);
    for (const fold of run.folds) {
      const p = load(dir, `${entry.path}/${fold.predictions_file}`, 'predictions', problems);
      const c = load(dir, `${entry.path}/${fold.customers_file}`, 'customers', problems);
      if (p && (p.run_id !== run.run_id || p.n !== fold.n_test)) problems.push(`${fold.predictions_file}: does not belong to run ${run.run_id}`);
      if (c && c.run_id !== run.run_id) problems.push(`${fold.customers_file}: does not belong to run ${run.run_id}`);
    }
  }
  return problems.map((p) => `${p}. ${HOW}`);
}
