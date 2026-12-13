# Shared signal execution review · 2 November 2026

Implemented the useful workflow ideas from the trader-skill review within
Candlex's existing entry/account path. No third-party skill was installed or
executed, and no brokerage execution was enabled. Forecasting models, charts
unrelated to entry review and the frozen research producers were not changed.

## New operational entry checks

`signal_execution.py` maintains two small public Delta India product observations
for BTCUSD and PAXGUSD. Refresh runs away from the market actor every fifteen
minutes. An observation is usable for at most one hour; failed refreshes do not
extend its age. Only supported operational perpetual contracts with finite,
valid fee/tick/contract values are accepted. The local JSON cache is bounded and
atomically replaced; it contains public metadata only.

For the exact assessed entry, both entry-plus-stop and entry-plus-target taker
fee scenarios are calculated, with an 18% GST multiplier. The declared round-trip
allowance must cover the larger estimate. No extra spread is charged here:
existing admission already uses ask/bid. Slippage, funding, account discounts
and actual fills remain distinct and unverified. This is a standard-fee scenario,
not a guarantee of the account's final bill or a worst-case loss bound.

Missing, expired or contract-mismatched observations block new Delta entry
notifications. Broker-demo sources retain explicitly declared costs; Delta fees
are never substituted for XM fees. No account settings are silently changed.

The check runs inside `SignalPolicyStore.evaluate`, **before** account risk can
be reserved. Existing owner-scoped, serialized reservations still cap a batch,
and repeat admission remains idempotent. Delivery rechecks the current fee
observation, quote, source lifecycle and account state. A fee increase or expiry
after enqueue can cancel a formerly eligible entry. Existing reservations are
not optimistically released as free capital.

References: [Delta products/API](https://docs.delta.exchange/),
[standard fee and GST explanation](https://prod-landing-page.delta.exchange/fees).
Actual public responses used at rollout are frozen under
`artifacts/signal-review-20261102` with their raw SHA-256 hashes.

## One entry brief for chart and Telegram

`SignalReview` extends the existing shared decision coordinator rather than
creating a second independent strategy or account gate. The operational code
identity includes the new review/cost modules. The decision key binds the old
source, frozen plan, assessed quote, confirmation evidence and account revision
to the exact fee review observation.

The chart's existing setup-details section and new outgoing Telegram entries
show the fee estimate, declared cost budget and a compact review identifier.
The break-even win rate is derived from the payoff/cost scenario; it is clearly
labelled a **required threshold, not a predicted probability of success**.
This does not improve or rebrand a model hit rate.

The brief also includes up to three already observed official macro/policy
publications, with publication and first-observation timestamps. Future-received
items are excluded. Admission-time timeframe observations remain labelled as
setup context, not fresh independent confirmation votes. The existing scheduled
news and post-release reaction protections remain authoritative; headlines are
not assigned an invented directional score. No new private/news subscription
or API key is required.

No bulk historical message edits or real Telegram test messages are performed.
The current message format version is retained; the extra fields apply to new
messages with a shared review attached.

## Evidence and limits

- 74 affected Python cases passed across the new fee/review checks, shared
  decisions, account limits, API access, Telegram formatting and the unchanged
  candidate. The existing multipart deprecation warning remains.
- Three Node check files passed for trade-ticket rendering/escaping, assessment
  expiry and signal-notification deduplication. New content is escaped and the
  existing chart/evidence actions remain available.
- The bounded journal diagnostic read at most 2,000 recent transitions and
  deduplicated 100 setups. Seventy-five had reviewable geometry and all covered
  the current standard fee estimate. Twenty-five cancelled/crossed geometries
  could not be assessed. **Zero numeric under-budget cases were found.** This
  supports closing a correctness loophole, not claiming an observed profit gain.
- An initial diagnostic incorrectly counted all unreviewable geometries as
  insufficient budgets. Its original report is preserved alongside the corrected
  report and explicit amendment. No strategy settings or outcome selection were
  changed to improve results. Corrected report checksum:
  `09693178f860945bce7904b695d4c93736f08cca4f92014e89b5b32eb42cd362`.
- Before rollout, the small workspace/account database was backed up and passed
  integrity checking; source rollback files and a byte-verified release archive
  are in `backups/signal-review-20261102`. This is not a full market-journal
  recovery backup. No journal/history was removed.
- Frozen PAXG candidate and original reference producer hashes still match their
  registered protocols. The new operational overlay does not generate or
  retroactively relabel those benchmark paper fills or returns. Existing paper
  paths interrupted by a restart retain unknown/suspended handling.

Reliable profitable signal performance is still unestablished. Earlier model
and portfolio failures remain in the research reports; none was promoted by
this release. Future entry improvements must demonstrate positive after-cost
expectancy, drawdown and cost/delay robustness on separately frozen evaluations.
This release improves cost correctness, traceability and consistent review.
