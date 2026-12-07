// Generate TypeScript types from the JSON Schemas exported by `clv export-schema`.
import { compileFromFile } from 'json-schema-to-typescript';
import { writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const dir = fileURLToPath(new URL('../src/schema/', import.meta.url));
for (const name of ['index', 'run', 'predictions', 'customers', 'runtime']) {
  const ts = await compileFromFile(`${dir}${name}.schema.json`, {
    bannerComment: '/* Generated from the pipeline\'s pydantic models. Do not edit; run `npm run gen:types`. */',
    additionalProperties: false,
  });
  writeFileSync(`${dir}${name}.ts`, ts);
  console.log(`wrote src/schema/${name}.ts`);
}
