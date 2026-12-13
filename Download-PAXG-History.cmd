@echo off
cd /d "%~dp0"
echo Download available Delta PAXG OHLC and total contract volume.
echo This is a separate CSV download cache, not a complete buy/sell trade tape.
echo Completed pages are retained. Rerun this file to resume after interruption.
python -m gold_observatory download-candles --instrument delta:PAXGUSD --frame all --start 2026-02-19 --destination data/candle-downloads
pause
