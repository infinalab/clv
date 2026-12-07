# Decision log

| # | Decision | Why | Revisit when |
|---|---|---|---|
| 1 | Python 3.13 pinned; `uv.lock` | wheels for all dependencies; system 3.14 avoided | a dependency drops 3.13 |
| 2 | DuckDB + Parquet + NumPy/pandas + scikit-learn; no extra GBM library | sufficient at this size; fewer moving parts | a model needs monotone constraints or custom objectives |
| 3 | `torch`, `bayes`, `spark` declared as optional extras, unused | later tracks get a home without bloating the default install | ZILN / BG-NBD / Spark work starts |
| 4 | Target = gross recorded spend, 12 calendar months, undiscounted | matches the confirmed one-year-spend framing; gross vs net is unknown, so it is labelled a demo assumption | the real recognition basis is confirmed |
| 5 | Revisions **replace** (same `event_id`, higher `revision_id`); refunds are separate debit events | exactly one convention; never replace *and* reverse | an offsetting-entry ledger must be modelled |
| 6 | Ingest dedupes on the primary key; same key with different content is an error | retries are idempotent; silent overwrites are impossible | — |
| 7 | Write-once, content-hashed snapshots per knowledge cutoff | a restatement cannot change a published experiment's inputs | storage grows (snapshots are full copies today) |
| 8 | Training labels read as known at `fit_at`; holdout labels from the watermark snapshot | no label enters fitting that did not exist at deployment time | — |
| 9 | Folds derived by a feasibility rule; infeasible configs raise | no empty or mislabeled metrics | — |
| 10 | Quarterly origins, two test origins a year apart | 12-month labels overlap heavily; denser origins add rows, not information | more history is generated |
| 11 | Amount model uses Gamma deviance, not log-target MSE | estimates the original-scale mean directly | tails prove too heavy for Gamma |
| 12 | Stage-wise hyperparameter selection with proper scores | selecting on MAE would favour median-like forecasts for a mean target | — |
| 13 | Four demo cohorts by precedence: new, never purchased, high frequency, low frequency | exclusive and exhaustive from as-of data; explicitly not a reproduction of any real definitions | real routing rules are supplied |
| 14 | Ranking metrics tie-average | constant or zero-heavy forecasts would otherwise score by row order | — |
| 15 | Default 20,000 customers (raised from the brief's 2,000 at the owner's request) | at 2,000 the MAE intervals (±20 USD) hid a real fold-to-fold disagreement; 20,000 runs in ~37 s / 2 GB | per-row web exports (~1.7 MB per fold) become too large |
| 16 | Second run uses a `drift` regime | checks conclusions are not an artefact of one generating process | — |
| 17 | DuckDB single-threaded; money rounded to cents in features | parallel summation order broke bit-for-bit reproducibility of tree fits | data outgrows one thread |
| 18 | Pydantic models → JSON Schema → generated TS types + Ajv validation | one schema source for Python and the browser | — |
| 19 | Static, artifact-backed web app; build gate rejects missing/fixture/invalid artifacts | no backend; no dashboard without an experiment behind it | live scoring is needed (Scenario Lab) |
| 20 | Browser recomputes metrics from exported holdout rows; a test pins them to the pipeline's values | filters change real numbers without a second, drifting implementation | row counts make shipping per-row predictions too large |
| 21 | Customer sample chosen by fixed error quantiles per cohort plus seeded random picks | shows good and bad forecasts by rule, not by taste | — |
| 22 | Production scale appears only in a labelled owner-reported block; no historical effectiveness figures anywhere; the private metrics file is never read | publication permission covers scale only | permission changes |
| 23 | No git repository initialised, nothing committed or published | not requested | the owner asks |
