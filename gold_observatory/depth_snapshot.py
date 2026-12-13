"""Bounded display copy of a validated engine book; never changes capture."""
def snapshot(runtime, instrument, now):
    event=runtime.engine.latest.get((instrument,'book'))
    if event is None:return {'instrument':instrument,'server_us':now,'book':None}
    p=event.payload
    mid=(p.bids[0].price+p.asks[0].price)/2
    bids=[x.model_dump() for x in p.bids if x.price>=mid*.98][:600]
    asks=[x.model_dump() for x in p.asks if x.price<=mid*1.02][:600]
    b=sum(x.size for x in p.bids[:5]);a=sum(x.size for x in p.asks[:5])
    return {'instrument':instrument,'server_us':now,'book':{
        **p.model_dump(exclude={'bids','asks'}),'bids':bids,'asks':asks,
        'event_us':event.event_us,'received_us':event.received_us,
        'age_s':(now-event.event_us)/1e6,'receipt_age_s':(now-event.received_us)/1e6,
        'spread':p.asks[0].price-p.bids[0].price,'top5_imbalance':(b-a)/(b+a) if b+a else None,
        'bid_depth5':b,'ask_depth5':a,'source':instrument,
        'total_bid_levels':len(p.bids),'total_ask_levels':len(p.asks),
        'display_window_bps':200,'display_price_min':mid*.98,'display_price_max':mid*1.02}}
