import { describe, expect, it } from 'vitest';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
// @ts-expect-error plain ESM helper shared with the build gate
import { validateArtifacts } from '../scripts/validate.mjs';

const real = fileURLToPath(new URL('../../artifacts/web', import.meta.url));
const fixture = fileURLToPath(new URL('./fixtures/web', import.meta.url));

describe('publishable-artifact gate', () => {
  it('accepts the real exported experiment artifacts', () => {
    expect(validateArtifacts(real)).toEqual([]);
  });
  it('rejects UI fixtures', () => {
    const problems: string[] = validateArtifacts(fixture);
    expect(problems.join('\n')).toMatch(/UI test fixture/);
  });
  it('rejects a missing directory with an actionable message', () => {
    const problems: string[] = validateArtifacts(join(tmpdir(), 'clv-does-not-exist'));
    expect(problems[0]).toMatch(/not found/);
    expect(problems[0]).toMatch(/uv run clv demo/);
  });
  it('rejects placeholder or schema-invalid content', () => {
    const dir = mkdtempSync(join(tmpdir(), 'clv-art-'));
    writeFileSync(join(dir, 'index.json'), JSON.stringify({ schema_version: '1.0.0', runs: 'TODO' }));
    expect((validateArtifacts(dir) as string[])[0]).toMatch(/schema violation/);
    writeFileSync(join(dir, 'index.json'), '{ not json');
    expect((validateArtifacts(dir) as string[])[0]).toMatch(/not valid JSON/);
  });
});
