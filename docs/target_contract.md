# Target contract

Two numbers may be compared only if every field of their target identity matches. The identity is
defined in `src/clv_observatory/contracts.py::TargetIdentity`, set in each config's `[target]`
table and exported in every run artifact and manifest.

## Default identity (annual main experiment)

| Field | Value | Notes |
|---|---|---|
| domain | `commerce` | |
| entity_type | `customer` | |
| as_of | per fold | 2022-12-01 (F1), 2023-12-01 (F2), 00:00 UTC |
| horizon / unit | `12` / `calendar_month` | label window `(as_of, as_of + 12 months]` |
| currency | `USD` | synthetic; never mixed with another currency |
| target_basis | `gross_recorded_spend` | sum of `order_gross` ledger amounts; nonnegative |
| recognition_policy | `order_event_time` | an order counts in the period of its event time |
| refund_policy | `excluded_from_target_tracked_in_ledger` | refunds are separate debit events |
| discount_policy | `none` | undiscounted |
| population | `customers_known_at_or_before_as_of` | `entities.known_at <= as_of` |

**Assumption, stated plainly:** whether a real system would recognise gross or net value is not
something this project knows. Gross is a demo choice.

The estimand is `E[ gross spend in (as_of, as_of + 12 months] | information available at as_of ]`.
It is a finite-horizon future value. It is not lifetime value, and it is not profit: no costs exist
in the data.

## Signed net value

`net_recorded_value = order_gross + refund` is computed for every label row from the same ledger
and reconciled (`gross + refund_component == net`, residual reported per fold). It can be negative
when a refund of an earlier order lands in the window. The Phase 1 models are nonnegative-only and
are **not** evaluated against it; ranking metrics raise on signed targets.

## Other identities

`configs/smoke.toml` uses a 90-**day** horizon. That is a different identity (`90day` vs
`12calendar_month`); `export-web` refuses to place runs with different identities side by side.

## Time conventions

- UTC everywhere; timestamps are stored naive and mean UTC.
- History: `(as_of − lookback, as_of]`. Label: `(as_of, label_end]`. An event exactly at `as_of`
  is history; one exactly at `label_end` is in the label.
- Known ⇔ `available_at <= knowledge_cutoff`, independent of `event_time`.
- Mature ⇔ `label_end + settlement_lag (30 d) <= label_snapshot_at`. The completeness watermark of
  each component is modelled as snapshot time minus that lag (one lag for both components here).
  Immature labels have a null value and are excluded, never zero-filled.
- Calendar months use calendar arithmetic with end-of-month clamping; fixed days do not.
