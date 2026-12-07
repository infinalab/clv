// Pre-build gate: the app may only be built or served with real, schema-valid experiment artifacts.
// On success the artifacts are copied into public/ so the static build is self-contained.
import { cpSync, rmSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { validateArtifacts } from './validate.mjs';

const source = process.env.CLV_ARTIFACTS_DIR ?? fileURLToPath(new URL('../../artifacts/web', import.meta.url));
const target = fileURLToPath(new URL('../public/artifacts', import.meta.url));
const problems = validateArtifacts(source);
if (problems.length) {
  console.error(`\nRefusing to build: experiment artifacts in ${source} are not publishable.\n`);
  for (const p of problems) console.error(`  - ${p}`);
  console.error('');
  process.exit(1);
}
rmSync(target, { recursive: true, force: true });
cpSync(source, target, { recursive: true });
console.log(`artifacts OK -> public/artifacts (source: ${source})`);
