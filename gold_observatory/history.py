"""Bounded, paginated public Delta candle importer into a separate research DB."""
import asyncio

import httpx

from .instruments import INSTRUMENTS
from .features import MarketEngine
from .models import FRAMES, now_us
from .providers import DELTA_REST, Packet, get_json, normalize
from .storage import Store


async def import_history(database, days_by_frame, instrument="delta:PAXGUSD"):
    if instrument not in INSTRUMENTS or INSTRUMENTS[instrument]["source"] != "delta":
        raise ValueError("History importer requires a registered Delta instrument")
    symbol = INSTRUMENTS[instrument]["symbol"]
    store, engine = Store(database), MarketEngine()
    result = {}
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            for frame, days in days_by_frame.items():
                duration = FRAMES[frame]
                end = (now_us() // 1_000_000 // duration) * duration
                cursor = ((end-int(days)*86400)//duration)*duration
                count, pages, empty = 0, 0, 0
                while cursor < end:
                    page_end = min(end, cursor + 400 * duration)
                    body = await get_json(client, f"{DELTA_REST}/history/candles", {"symbol":symbol, "resolution":frame,"start":cursor,"end":page_end})
                    receipt = now_us()
                    raw = store.raw("delta", f"candles:{frame}", receipt, body, instrument)
                    events = normalize(Packet("delta", f"candles:{frame}", body, receipt, historical=True, instrument=instrument))
                    if not events:
                        empty += 1
                    for event in events:
                        if cursor*1_000_000 <= event.payload.start_us < page_end*1_000_000:
                            count += store.ingest(event, raw, engine)
                    pages += 1
                    cursor = page_end
                    await asyncio.sleep(0.35)
                result[frame] = {"new_events": count, "pages": pages, "empty_pages": empty, "requested_days": days}
    finally:
        store.close()
    return result
