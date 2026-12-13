"""Bounded, read-only final receipt samples for chart replay."""
import sqlite3
from pathlib import Path
from .trade_flow import TradeFlow


def recorded_flow(database, instrument, frame, start, end, limit, tick_size):
    db=sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro',uri=True,timeout=5)
    db.row_factory=sqlite3.Row
    try:
        db.execute('BEGIN')  # One consistent archived receipt view, no live writer lock.
        reader=TradeFlow.__new__(TradeFlow)
        reader.db=db
        result=reader.wide_snapshot(instrument,frame,float(tick_size),end,limit,end,start_us=start)
        result['gaps']=[g for g in result['gaps'] if start<=g['received_us']<end]
        result['note']='Final saved executions; missing collection cannot be reconstructed. Not receipt-time playback.'
        return result
    finally:
        db.close()
