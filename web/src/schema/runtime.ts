/* Generated from the pipeline's pydantic models. Do not edit; run `npm run gen:types`. */

export type GeneratedAt = string;
export type Note = string;
export type Machine = string;
export type Platform = string;
export type ProcessPeakRssMb = number;
export type Python = string;
export type Rows = {
  [k: string]: unknown;
} | null;
export type Stage = string;
export type WallSeconds = number;
export type SchemaVersion = string;

export interface RuntimeArtifact {
  generated_at: GeneratedAt;
  note: Note;
  runs: Runs;
  schema_version: SchemaVersion;
}
export interface Runs {
  [k: string]: StageRuntime[];
}
export interface StageRuntime {
  machine: Machine;
  platform: Platform;
  process_peak_rss_mb: ProcessPeakRssMb;
  python: Python;
  rows?: Rows;
  stage: Stage;
  wall_seconds: WallSeconds;
}
