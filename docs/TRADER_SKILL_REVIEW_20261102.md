# trader-skill review · 2 November 2026

**Useful as a workflow reference; it does not supply a validated forecasting or
profitable entry model for Candlex.** No package was installed, external code
executed, brokerage connected or trading permission changed during this review.

Reviewed upstream commit
[`5189e79b9a480755a3733ac9713f5353981dbe18`](https://github.com/Jakeschincariol/trader-skill/commit/5189e79b9a480755a3733ac9713f5353981dbe18).
The repository contains eleven Claude skill descriptions with standard-library
Python helpers. Its MIT license permits adaptation subject to retaining its
license notice when copying substantial code. Public endpoint access is not a
blanket redistribution or commercial data license.

## What could help Candlex

| Component | Observed behavior | Fit for Candlex |
| --- | --- | --- |
| News brief | Yahoo ticker RSS and SEC company filings, source links, entity/keyword tags, deduplication and retained seen-item state | Adapt the position-aware explanation idea for BTC/PAXG and official macro events. Headlines or keyword tags are not calibrated direction probabilities. |
| Risk check | Simulates a batch in order so individually acceptable orders cannot jointly consume the cash buffer; position/order limits and duplicate checks | Useful reference for regression cases. Candlex already has shared account admission, reservations and delivery rechecks; preserve those rather than adding a parallel gate. |
| Broker ticket | Matches the exact order fingerprint to a risk pass, records an explicit approval and subsequent result | Useful pattern for a future broker boundary. It needs short-lived account/quote-bound authorization, broker reconciliation and venue-specific contracts before perpetual execution. |
| Budget/rebalance | Position caps, cash reserve, quantity rounding and a drift band | Helpful for portfolio workflows; not an alpha source. Cash-stock arithmetic is not a perpetual margin model. |

Primary source files:
[news.py](https://github.com/Jakeschincariol/trader-skill/blob/5189e79b9a480755a3733ac9713f5353981dbe18/trader-news/news.py),
[check.py](https://github.com/Jakeschincariol/trader-skill/blob/5189e79b9a480755a3733ac9713f5353981dbe18/trader-risk/check.py),
[ticket.py](https://github.com/Jakeschincariol/trader-skill/blob/5189e79b9a480755a3733ac9713f5353981dbe18/trader-broker/ticket.py),
[size.py](https://github.com/Jakeschincariol/trader-skill/blob/5189e79b9a480755a3733ac9713f5353981dbe18/trader-budget/size.py),
[rebalance.py](https://github.com/Jakeschincariol/trader-skill/blob/5189e79b9a480755a3733ac9713f5353981dbe18/trader-rebalance/rebalance.py).

## What it does not demonstrate

- Its principal universe is US cash stocks and ETFs. `check.py` rejects crypto
  symbols; broker tickets target Alpaca stock-order arguments, with an IBKR
  connector workflow documented separately. It is not a Delta adapter.
- The inspected repository has no trained candle/path forecasting model,
  chronological strategy-performance study, after-cost return evidence or
  calibrated next-candle hit-rate result. Existing tests cover parsing,
  arithmetic, risk rules and ticket state transitions. Software tests do not
  establish profitable predictions. Upstream tests were read, not run here.
- `trader-news/SKILL.md` explicitly specifies reporting without predictions.
  The helper tags topics such as earnings/legal/risk; it does not estimate an
  event surprise or its price impact.
- 13F and Congressional disclosures are delayed historical holdings/trade
  reports. The repository acknowledges the delays. They are a weak fit for
  intraday BTC/PAXG timing, and are not contemporaneous institutional order flow.
- A same-day order fingerprint is not proof that current quotes, available
  margin, open broker orders, account rules or market state remain eligible.
  The inspected risk helper has no perpetual funding/liquidation model. The
  alert calendar's fixed 2026/2027 NYSE dates are not a replacement for Candlex's
  timezone-aware market/session handling.

Evidence:
[README limitations](https://github.com/Jakeschincariol/trader-skill/blob/5189e79b9a480755a3733ac9713f5353981dbe18/README.md#fine-print),
[news specification](https://github.com/Jakeschincariol/trader-skill/blob/5189e79b9a480755a3733ac9713f5353981dbe18/trader-news/SKILL.md),
[risk tests](https://github.com/Jakeschincariol/trader-skill/blob/5189e79b9a480755a3733ac9713f5353981dbe18/tests/test_risk.py),
[broker tests](https://github.com/Jakeschincariol/trader-skill/blob/5189e79b9a480755a3733ac9713f5353981dbe18/tests/test_broker.py).

## Recommended use

Do not replace Candlex's signal engine or add these helpers as a second live
risk system. The useful next adaptation is a read-only, position-aware market
brief: what changed, source/publication/first-observed timestamps, affected
instruments and why a signal is allowed, blocked or awaiting evidence. It can
explain the existing shared decision without inventing a news-driven probability.
News-impact models would still require receipt-causal historical events, licensed
data where necessary and separate after-cost validation.

This is a scoped source review, not a complete security audit or certification
that upstream endpoints and brokerage integrations work today.
