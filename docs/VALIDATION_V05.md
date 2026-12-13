# Workstation v0.5 validation

Pre-change recovery snapshot: `backups/observatory-20261003T215000Z`.
Completed source/data recovery snapshot: `backups/observatory-20261003T222502Z`.
Both backup commands reported verified checksums and consistent database copies.
Secrets remain excluded from these source/data backups.

The full Python suite passed 57 tests. A subsequent focused run passed all 5
editing/methodology tests, including the added incomplete origin-path assertion.
Node chart math checks cover custom EMA causality/gap resets, bounded history,
position plans, Fibonacci anchor direction and segment hit geometry. Both browser
scripts passed Node syntax checks, Python compilation passed, and 38 source/docs/
test files passed UTF-8 validation. An existing installed multipart dependency
emits a PendingDeprecationWarning; no test failure remains.

Actual in-app browser checks covered:

- Drawing creation during live polling, direct line selection, body translation,
  endpoint resize, lock behavior, property edits and Delete-key removal.
- Fibonacci custom ratios, an extension, B-handle resizing and removal.
- Activity pane off/on/off, no residual empty pane, and preferences after reload.
- EMA 9/34 with custom color, persistence after reload, then restoration to
  default 20/50 colors with EMA display off.
- Client MTL zone selection, FVG/C1/C2/origin state values, A/B handles, frame
  settings below the chart and separated labels. Current client leg was preserved.
- Optional origin-zone display and continued live quote updates.
- Desktop viewport validation and return to the normal narrow browser viewport
  without horizontal content overflow. Temporary test drawings were archived.

Preview: `artifacts/chart-workstation-v05.png`. Live capture was restarted with
v0.5. There is no broker execution or new validated signal model. Pine runtime
parity and predictive value are not established by these engineering checks.

Delta India's public BTCUSD product API was checked read-only: symbol BTCUSD,
state live, trading status operational, perpetual_futures, tick_size 0.5,
contract_value 0.001. This confirms feasibility, not implemented multi-symbol
capture. A future instrument registry must preserve per-symbol units, tick sizes,
subscriptions, freshness, history, costs and independently tested signal rules.
