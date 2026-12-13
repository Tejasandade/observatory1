"""Bounded live validation against public market-data endpoints; no secrets printed."""
import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gold_observatory.runtime import Runtime


async def run(seconds):
    rt = Runtime("data/live-smoke.sqlite3", offline=False)
    await rt.start()
    try:
        await asyncio.sleep(seconds)
        snapshot = rt.snapshot("delta:PAXGUSD", "1m")
        report = {"capture": rt.store.stats(), "candles": len(snapshot["candles"]), "book": snapshot["book"] is not None,
                  "trade_receipts": len(snapshot["trades"]), "fatal": rt.fatal,
                  "feeds": [{"source": h["source"], "channel": h["channel"], "status": h["status"], "error": h["error"]} for h in snapshot["health"]]}
        print(json.dumps(report, indent=2))
        if rt.fatal or not snapshot["candles"] or not snapshot["book"]:
            raise SystemExit("Live smoke failed: candles and book required")
    finally:
        await rt.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=int, default=20)
    asyncio.run(run(parser.parse_args().seconds))
