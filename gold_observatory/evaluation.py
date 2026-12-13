"""Fixed-rule historical diagnostics, separate from the live paper ledger.

Historical reconstruction uses final recorded candle revisions, NOT historical
receipt availability. Two-bar entry lag approximates a close plus collection
delay without claiming the just-closed price was executable. No model is fitted.
"""
import hashlib
import json
import math
import random
import sqlite3
from pathlib import Path
from statistics import fmean

from .features import analyze
from .models import Event, canonical, now_us
from .signals import VERSION, hypothesis


def simulate(events, index, plan, cost_bps, end_index):
    """Entry at bar i+2 open; conservative OHLC stop/target ambiguity handling."""
    entry_index = index + 2
    exit_limit = entry_index + plan["hold_bars"] - 1
    if exit_limit >= end_index:
        return None  # Purge forward horizons that cross the partition boundary.
    sample = events[index:entry_index + 1]
    if any(a.payload.end_us != b.payload.start_us for a, b in zip(sample, sample[1:])):
        return None
    entry = events[entry_index].payload.open
    if not plan["entry_lower"] <= entry <= plan["entry_upper"]:
        return None
    if plan["side"] * (entry - plan["stop"]) <= 0:
        return None
    outcome, exit_price, exit_index, ambiguous = "time_exit", None, exit_limit, False
    for k in range(entry_index, exit_limit + 1):
        bar = events[k].payload
        if events[k-1].payload.end_us != bar.start_us:
            return None  # Outcome is unknown across an unobserved interval.
        if plan["side"] == 1:
            stop_hit, target_hit = bar.low <= plan["stop"], bar.high >= plan["target"]
            stop_fill, target_fill = min(bar.open, plan["stop"]), plan["target"]
        else:
            stop_hit, target_hit = bar.high >= plan["stop"], bar.low <= plan["target"]
            stop_fill, target_fill = max(bar.open, plan["stop"]), plan["target"]
        if stop_hit or target_hit:
            ambiguous = stop_hit and target_hit
            outcome, exit_price, exit_index = ("stop", stop_fill, k) if stop_hit else ("target", target_fill, k)
            break
    if exit_price is None:
        exit_price = events[exit_limit].payload.close
    risk = abs(entry - plan["stop"])
    cost = (entry + exit_price) * 0.5 * cost_bps / 10000
    return {"signal_us": events[index].event_us, "entry_us": events[entry_index].payload.start_us,
            "exit_us": events[exit_index].payload.end_us, "entry": entry, "exit": exit_price,
            "stop": plan["stop"], "target": plan["target"], "exit_index": exit_index,
            "outcome": outcome, "ambiguous_stop_first": ambiguous,
            "gross_r": plan["side"] * (exit_price - entry) / risk,
            "net_r": (plan["side"] * (exit_price - entry) - cost) / risk}


def summarize(trades):
    rs = [t["net_r"] for t in trades]
    equity = peak = drawdown = 0.0
    for r in rs:
        equity += r
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    interval = None
    # Moving-block bootstrap retains short-range dependence; descriptive only.
    if len(rs) >= 30:
        rng, samples = random.Random(1729), []
        block = max(5, math.ceil(math.sqrt(len(rs))))
        for _ in range(500):
            draw = []
            while len(draw) < len(rs):
                start = rng.randrange(len(rs))
                draw.extend(rs[(start + j) % len(rs)] for j in range(block))
            samples.append(fmean(draw[:len(rs)]))
        samples.sort()
        interval = [samples[12], samples[487]]
    return {"trades": len(rs), "mean_net_r": fmean(rs) if rs else None,
            "win_rate": sum(r > 0 for r in rs) / len(rs) if rs else None,
            "net_r_sum": sum(rs), "max_drawdown_r": drawdown,
            "ambiguous_bars": sum(t["ambiguous_stop_first"] for t in trades),
            "mean_r_block_bootstrap_95": interval,
            "sample_gate": "insufficient" if len(rs) < 100 else "sample_count_only_not_validation"}


def evaluate(database, destination, tick_sizes=None):
    # Legacy gold diagnostics used this explicit price-grid assumption. Additional
    # markets require their own recorded tick specification; never inherit gold's.
    tick_sizes = tick_sizes or {"delta:PAXGUSD": .01, "tiingo:XAUUSD": .01}
    if any(not math.isfinite(v) or v <= 0 for v in tick_sizes.values()):
        raise ValueError("Evaluation tick sizes must be positive finite values")
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=True)
    stamp = now_us()
    db = sqlite3.connect(f"{Path(database).resolve().as_uri()}?mode=ro", uri=True)
    series = {}
    checksum = hashlib.sha256()
    try:
        db.execute("BEGIN")
        for (body,) in db.execute("SELECT body FROM events WHERE kind='candle' ORDER BY seq"):
            event = Event.model_validate_json(body)
            checksum.update((event.identity() + "\n").encode())
            series.setdefault((event.instrument, event.payload.timeframe), {})[event.event_us] = event
    finally:
        db.close()
    report = {"created_us": stamp, "version": VERSION, "mode": "Historical reconstruction / fixed-rule chronological diagnostics",
              "status": "NOT VALIDATED — promotion blocked", "event_revision_sha256": checksum.hexdigest(),
              "rules_sha256": hashlib.sha256(Path(__file__).with_name("signals.py").read_bytes()).hexdigest(),
              "evaluation_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "entry_delay_bars": 2, "cost_scenarios_round_trip_bps": [1, 3, 6], "coverage": [], "results": [],
              "tick_size_assumptions": tick_sizes, "skipped": [],
              "limitations": ["Final candle revisions; not as-observed historical execution.",
                  "Fixed rules, no fitted model or calibrated probability. Partitions are chronological diagnostics, not proof of edge.",
                  "Entries at the second following bar open; price-band filter; one position per rule/frame; stop-first ambiguity.",
                  "All-in cost scenarios are assumptions. Funding, borrow, news and actual broker fills are not modeled.",
                  "Frames, rules and instruments are separate experiments, not a combined portfolio. Dependence and multiple testing remain.",
                  "No automatic promotion; a separate untouched dataset and forward validation are required."]}
    all_trades = []
    for (instrument, frame), by_time in sorted(series.items()):
        events = sorted(by_time.values(), key=lambda e: e.event_us)
        report["coverage"].append({"instrument": instrument, "timeframe": frame, "bars": len(events),
                                   "start_us": events[0].payload.start_us, "end_us": events[-1].event_us,
                                   "gaps": sum(a.payload.end_us != b.payload.start_us for a, b in zip(events, events[1:]))})
        if any(e.payload.interval_basis != 'utc' for e in events):
            report["skipped"].append({"instrument":instrument,"timeframe":frame,
                "reason":"Estimated broker clock mapping is not verified for execution validation"})
            continue
        if instrument not in tick_sizes:
            report["skipped"].append({"instrument":instrument,"timeframe":frame,
                "reason":"Market-specific price grid not supplied; no gold tick assumption transferred"})
            continue
        features = [analyze(events[max(0, i-20):i+1]) for i in range(len(events))]
        bounds = [0, len(events)//2, len(events)*3//4, len(events)]
        for strategy in ("range_rejection", "range_breakout", "momentum_baseline"):
            plans = [hypothesis(f, e.payload, strategy, tick=tick_sizes[instrument]) for f, e in zip(features, events)]
            for cost in (1, 3, 6):
                for partition, lo, hi in zip(("development", "validation", "holdout_diagnostic"), bounds, bounds[1:]):
                    trades, index = [], max(20, lo)
                    while index < hi:
                        plan = plans[index]
                        trade = simulate(events, index, plan, cost, hi) if plan else None
                        if trade:
                            trade.update(instrument=instrument, timeframe=frame, strategy=strategy, partition=partition, cost_bps=cost)
                            trades.append(trade)
                            index = trade["exit_index"] + 1
                        else:
                            index += 1
                    report["results"].append({"instrument": instrument, "timeframe": frame, "strategy": strategy,
                                               "partition": partition, "cost_bps": cost, **summarize(trades)})
                    all_trades.extend(trades)
    run = root / str(stamp)
    run.mkdir(exist_ok=False)
    (run / "trades.jsonl").write_text("".join(canonical(t)+"\n" for t in all_trades), encoding="utf-8")
    report["trades_sha256"] = hashlib.sha256((run / "trades.jsonl").read_bytes()).hexdigest()
    (run / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    temp = root / "latest.tmp"
    temp.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    temp.replace(root / "latest.json")
    return report
