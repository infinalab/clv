/* Generated from the pipeline's pydantic models. Do not edit; run `npm run gen:types`. */

export type DataOrigin = "synthetic";
export type Fixture = boolean;
export type ResultOrigin = "measured";
export type Description = string;
export type Folds = string[];
export type NEntities = number;
export type Name = string;
export type Path = string;
export type Regime = string;
export type RunFileSha256 = string;
export type RunId = string;
export type Runs = RunIndexEntry[];
export type RuntimeFile = string;
export type SchemaVersion = string;

export interface WebIndex {
  data_origin: DataOrigin;
  fixture: Fixture;
  result_origin: ResultOrigin;
  runs: Runs;
  runtime_file: RuntimeFile;
  schema_version: SchemaVersion;
}
export interface RunIndexEntry {
  description: Description;
  folds: Folds;
  n_entities: NEntities;
  name: Name;
  path: Path;
  regime: Regime;
  run_file_sha256: RunFileSha256;
  run_id: RunId;
}
