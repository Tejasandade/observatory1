"""Delta's OI candle feed: provider units, never spot volume or directional flow."""
import math

from .models import FRAMES, digest
from .instruments import INSTRUMENTS, packet_instrument

VERSION = "oi-provider-units-v1"


def normalize_oi(packet):
    instrument = packet_instrument(packet)
    symbol = INSTRUMENTS[instrument]["symbol"]
    frame = packet.channel.split(":")[1]
    duration = FRAMES[frame]*1_000_000
    if packet.source!="delta" or not isinstance(packet.body["result"],list):
        raise ValueError("Invalid OI source or result")
    result = []
    for row in packet.body["result"]:
        timestamp = float(row["time"])
        if not math.isfinite(timestamp) or not timestamp.is_integer():
            raise ValueError("Invalid OI timestamp")
        start = int(timestamp)*1_000_000
        end = start+duration
        if end > packet.received_us-5_000_000:
            continue
        values = {k:float(row[k]) for k in ("open","high","low","close")}
        if start<=0 or start%duration or not all(math.isfinite(x) and x>=0 for x in values.values()):
            raise ValueError("Invalid OI values or alignment")
        if not values["low"]<=min(values["open"],values["close"])<=max(values["open"],values["close"])<=values["high"]:
            raise ValueError("Inconsistent OI OHLC")
        body = {**values,"instrument":instrument,"source_symbol":f"OI:{symbol}","timeframe":frame,
                "start_us":start,"end_us":end,"received_us":packet.received_us,"historical":packet.historical,
                "unit":"provider OI units","version":VERSION}
        body["id"] = digest({k:v for k,v in body.items() if k not in ("received_us","historical")})
        result.append(body)
    return sorted(result,key=lambda x:x["start_us"])
