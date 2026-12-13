@echo off
cd /d "%~dp0"
echo Download available Delta BTC OHLC and total contract volume.
echo This larger download may take a while. Completed pages are retained.
echo This is a separate CSV download cache, not a complete buy/sell trade tape.
python -m gold_observatory download-candles --instrument delta:BTCUSD --frame all --start 2023-12-29 --destination data/candle-downloads
pause
