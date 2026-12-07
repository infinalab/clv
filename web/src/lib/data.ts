// Artifact loading with runtime schema validation. Every number the UI shows comes from here.
import Ajv, { type ValidateFunction } from 'ajv';
import indexSchema from '../schema/index.schema.json';
import runSchema from '../schema/run.schema.json';
import predictionsSchema from '../schema/predictions.schema.json';
import customersSchema from '../schema/customers.schema.json';
import runtimeSchema from '../schema/runtime.schema.json';
import type { WebIndex } from '../schema/index';
import type { RunArtifact } from '../schema/run';
import type { PredictionsArtifact } from '../schema/predictions';
import type { CustomersArtifact } from '../schema/customers';
import type { RuntimeArtifact } from '../schema/runtime';

export type { WebIndex, RunArtifact, PredictionsArtifact, CustomersArtifact, RuntimeArtifact };
export type Fold = RunArtifact['folds'][number];
export type Customer = CustomersArtifact['customers'][number];

const ajv = new Ajv({ strict: false });
const validators: Record<string, ValidateFunction> = {
  index: ajv.compile(indexSchema), run: ajv.compile(runSchema), predictions: ajv.compile(predictionsSchema),
  customers: ajv.compile(customersSchema), runtime: ajv.compile(runtimeSchema),
};

export class ArtifactError extends Error {}

export function validate<T>(kind: keyof typeof validators, doc: unknown, where: string): T {
  const v = validators[kind];
  if (!v(doc)) {
    const e = v.errors?.[0];
    throw new ArtifactError(`${where} does not match the ${kind} artifact schema (${e?.instancePath || '/'} ${e?.message}).`);
  }
  if ((doc as { fixture?: boolean }).fixture === true && !import.meta.env?.DEV) {
    throw new ArtifactError(`${where} is a UI test fixture and cannot be shown as an experiment result.`);
  }
  return doc as T;
}

const BASE = `${import.meta.env?.BASE_URL ?? './'}artifacts/`;
const cache = new Map<string, Promise<unknown>>();

function load<T>(kind: keyof typeof validators, rel: string): Promise<T> {
  const key = `${kind}:${rel}`;
  if (!cache.has(key)) {
    cache.set(key, fetch(BASE + rel).then(async (r) => {
      if (!r.ok) throw new ArtifactError(`Could not load ${rel} (HTTP ${r.status}). Run \`uv run clv demo\` and rebuild.`);
      return validate<T>(kind, await r.json(), rel);
    }).catch((e) => { cache.delete(key); throw e instanceof ArtifactError ? e : new ArtifactError(`Could not load ${rel}: ${String(e.message ?? e)}`); }));
  }
  return cache.get(key) as Promise<T>;
}

export const loadIndex = () => load<WebIndex>('index', 'index.json');
export const loadRuntime = (file: string) => load<RuntimeArtifact>('runtime', file);
export const loadRun = (path: string) => load<RunArtifact>('run', `${path}/run.json`);
export const loadPredictions = (path: string, file: string) => load<PredictionsArtifact>('predictions', `${path}/${file}`);
export const loadCustomers = (path: string, file: string) => load<CustomersArtifact>('customers', `${path}/${file}`);
