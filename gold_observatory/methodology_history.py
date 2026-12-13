"""Bounded archive projection for visual methodology; never feeds live decisions."""
from types import SimpleNamespace

from .chart_history import archive_page
from .methodology import PINE_FRAMES, selected_leg
from .models import now_us
from .timeframes import base_frame

ROW_LIMIT = 10_000  # Per native frame, per archive; only enabled bases are read.


def archive_leg(databases, instrument, drawing):
    cutoff = now_us()
    enabled = drawing.get('mtl_frames')
    frames = enabled if enabled is not None else PINE_FRAMES
    bases = {base_frame(instrument,f) for f in [*frames,drawing['timeframe']]}
    series, sources, reads = {}, set(), {}
    for base in sorted(bases):
        merged = {}
        for label,path in databases:
            rows = archive_page(path,instrument,base,cutoff,ROW_LIMIT)
            if rows:
                sources.add(label)
            for e in rows:
                old = merged.get(e.payload.start_us)
                if old is None or (e.received_us,e.ingest_revision)>(old.received_us,old.ingest_revision):
                    merged[e.payload.start_us] = e
        rows = sorted(merged.values(),key=lambda e:e.payload.start_us)[-ROW_LIMIT:]
        reads[base] = len(rows)
        series[(instrument,base)] = rows
    result = selected_leg(SimpleNamespace(series=series),instrument,drawing)
    result.update(leg_id=drawing['id'],leg_label=drawing['label'],drawing_revision_us=drawing['created_us'],
                  analysed_us=cutoff,sources=sorted(sources),native_rows_read=reads,native_row_limit=ROW_LIMIT,
                  history_basis='Latest stored revisions, not point-in-time replay. Bounded archive initialization may differ from a longer Pine chart history. Missing intervals are not filled.')
    return result
