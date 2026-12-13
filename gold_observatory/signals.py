"""Autonomous, explicitly experimental paper hypotheses; never broker orders.

Decisions use the current closed-bar feature revision. Backfill and corrections
cannot retroactively create decisions. Fresh same-instrument quotes are required
for paper entry/exit, and no probability or validated status is manufactured.
"""
import math

from .instruments import INSTRUMENTS
from .models import Book, Candle, Quote, FRAMES, digest, now_us

VERSION = "paper-hypotheses-v1"
HOLD_BARS = {"1m": 20, "5m": 12, "15m": 16, "1h": 12, "4h": 12, "1d": 10}
ACTIVE = {"pending", "active"}


def hypothesis(feature, candle, strategy=None, tick=0.01):
    """Frozen rules. Returns a plan, not a prediction. No external/context levels."""
    o, patterns = feature["observation"], feature["interpretation"]["patterns"]
    atr = o["prior_atr14"]
    if not feature["quality"]["ready"] or not atr or o["range_to_prior_atr"] > 3:
        return None
    side, rule = 0, None
    if strategy == "momentum_baseline":
        side = 1 if o["momentum20_bps"] > 0 else -1 if o["momentum20_bps"] < 0 else 0
        rule = strategy
    elif strategy in (None, "range_rejection"):
        if "lower_range_rejection" in patterns and o["close_location"] >= 0.6:
            side, rule = 1, "range_rejection"
        elif "upper_range_rejection" in patterns and o["close_location"] <= 0.4:
            side, rule = -1, "range_rejection"
    if side == 0 and strategy in (None, "range_breakout") and o["efficiency20"] >= 0.4:
        if "close_above_prior_range" in patterns:
            side, rule = 1, "range_breakout"
        elif "close_below_prior_range" in patterns:
            side, rule = -1, "range_breakout"
    if not side:
        return None
    entry = candle.close
    stop = min(candle.low - 0.15 * atr, entry - atr) if side == 1 else max(candle.high + 0.15 * atr, entry + atr)
    stop = (math.floor(stop / tick) if side == 1 else math.ceil(stop / tick)) * tick
    risk = abs(entry - stop)
    if risk < 2 * tick or risk > 4 * atr or stop <= 0:
        return None
    target = entry + side * 2 * risk
    target = (math.ceil(target / tick) if side == 1 else math.floor(target / tick)) * tick
    if target <= 0:
        return None
    return {"strategy": rule, "direction": "long" if side == 1 else "short", "side": side,
            "reference_entry": entry, "stop": round(stop, 8), "target": round(target, 8),
            "risk": risk, "planned_reward_risk": abs(target - entry) / risk,
            "entry_lower": entry - 0.25 * risk, "entry_upper": entry + 0.25 * risk,
            "hold_bars": HOLD_BARS[candle.timeframe], "version": VERSION,
            "reasons": patterns, "feature_id": feature["id"], "probability": None,
            "validation": "experimental_unvalidated"}


class PaperEngine:
    def __init__(self, store, tick_resolver=None):
        self.tick_resolver = tick_resolver
        self.store = store
        self.items = store.signals()
        self.seen = {(x["instrument"], x["timeframe"], x["bar_end_us"]) for x in self.items}
        self.blocks = {}
        # An interrupted process cannot know whether a stop/target was crossed.
        for item in self.items:
            if item["status"] in ACTIVE:
                item.update(status="suspended", reason="Process restarted; unobserved execution path. No outcome assumed.")
                self.store.save_signal(item)

    def on_candle(self, event, feature, now=None):
        now = now or now_us()
        c = event.payload
        if not isinstance(c, Candle):
            return
        key = (event.instrument, c.timeframe)
        if not INSTRUMENTS[event.instrument]["paper_enabled"]:
            self.blocks[key] = "Observation only; market-specific paper rules and costs need evaluation"
            return
        self.blocks[key] = "No qualifying closed-bar setup"
        if not feature["quality"]["ready"]:
            self.blocks[key] = "Insufficient contiguous candles; analytical warmup incomplete"
            return
        if event.historical or event.ingest_revision or now - c.end_us > 120_000_000 or now < c.end_us:
            self.blocks[key] = "Waiting for a fresh live close; history/corrections do not issue signals"
            return
        identity = (*key, c.end_us)
        if identity in self.seen:
            return
        self.seen.add(identity)
        if any(x["instrument"] == key[0] and x["timeframe"] == key[1] and x["status"] in ACTIVE for x in self.items):
            self.blocks[key] = "A paper plan is already pending or active on this timeframe"
            return
        if feature["available_us"] > now or feature["event_us"] != event.event_us:
            return
        tick = self.tick_resolver(event.instrument) if self.tick_resolver else .01
        if INSTRUMENTS[event.instrument]["source"] == "delta" and not tick:
            self.blocks[key] = "Waiting for verified venue tick specification"
            return
        plan = hypothesis(feature, c, tick=float(tick or .01))
        if not plan:
            return
        item = {**plan, "id": digest([VERSION, *identity]), "instrument": event.instrument,
                "timeframe": c.timeframe, "bar_end_us": c.end_us, "created_us": now,
                "available_us": feature["available_us"], "input_event_ids": feature["input_event_ids"],
                "status": "pending", "reason": "Waiting for a fresh post-decision bid/ask inside entry band",
                "entry_deadline_us": now + min(FRAMES[c.timeframe], 120) * 1_000_000,
                "expires_us": now + HOLD_BARS[c.timeframe] * FRAMES[c.timeframe] * 1_000_000,
                "entry": None, "exit": None, "last_quote_us": None}
        self.items.insert(0, item)
        self.store.save_signal(item)
        self.blocks[key] = "Experimental paper plan created; validation gate remains closed"

    def on_quote(self, event, now=None):
        now = now or now_us()
        if isinstance(event.payload, Quote):
            bid, ask = event.payload.bid, event.payload.ask
        elif isinstance(event.payload, Book):
            bid, ask = event.payload.bids[0].price, event.payload.asks[0].price
        else:
            return
        if now - event.event_us > 15_000_000 or event.event_us > now or event.historical:
            return
        for x in self.items:
            if x["instrument"] != event.instrument or x["status"] not in ACTIVE or event.event_us <= max(x["created_us"], x["last_quote_us"] or 0):
                continue
            if x["status"] == "pending":
                if now > x["entry_deadline_us"]:
                    x.update(status="expired", reason="Entry window elapsed")
                elif ask - bid > x["risk"] * 0.1:
                    message = "Displayed spread exceeds 10% of planned risk; entry withheld"
                    if x["reason"] != message:
                        x["reason"] = message
                        self.store.save_signal(x)
                    continue
                else:
                    price = ask if x["side"] == 1 else bid
                    if not x["entry_lower"] <= price <= x["entry_upper"]:
                        x.update(status="cancelled", reason="Price moved outside entry band; no chase")
                    else:
                        x.update(status="active", entry=price, entry_us=now,
                                 entry_quote_us=event.event_us, reason="Paper entry at displayed ask/bid; no order sent")
            else:
                if x["last_quote_us"] and event.event_us - x["last_quote_us"] > 45_000_000:
                    x.update(status="suspended", reason="Quote gap exceeds 45s; stop/target path unknown")
                else:
                    price = bid if x["side"] == 1 else ask
                    stop = x["side"] * (price - x["stop"]) <= 0
                    target = x["side"] * (price - x["target"]) >= 0
                    if stop or target or now >= x["expires_us"]:
                        x.update(status="stopped" if stop else "target_reached" if target else "time_exit",
                                 exit=price, exit_us=now, reason="Observed paper exit; no fill guarantee",
                                 gross_r=x["side"] * (price - x["entry"]) / abs(x["entry"] - x["stop"]))
            x["last_quote_us"] = event.event_us
            # Archive transitions, not every quote. Active quote time is memory-only.
            if x["status"] != "active" or x.get("entry_us") == now:
                self.store.save_signal(x)

    def tick(self, now=None):
        now = now or now_us()
        for x in self.items:
            if x["status"] == "pending" and now > x["entry_deadline_us"]:
                x.update(status="expired", reason="No eligible quote during entry window")
                self.store.save_signal(x)
            elif x["status"] == "active" and now - (x["last_quote_us"] or x["created_us"]) > 45_000_000:
                x.update(status="suspended", reason="Quote outage; path unknown, outcome withheld")
                self.store.save_signal(x)

    def snapshot(self, instrument):
        return {"enabled": INSTRUMENTS[instrument]["paper_enabled"], "version": VERSION, "validation": "experimental_unvalidated", "probability": None,
                "promotion": "blocked: independent historical, execution-cost and forward validation required",
                "items": [x for x in self.items if x["instrument"] == instrument and x["status"] in ACTIVE],
                "status": {f: self.blocks.get((instrument, f), "Waiting for a fresh live close" if INSTRUMENTS[instrument]["paper_enabled"] else "Observation only; market-specific paper rules and costs need evaluation") for f in FRAMES},
                "costs": "Live paper ledger uses displayed bid/ask, excludes fees, financing and fill slippage; gross R only."}
