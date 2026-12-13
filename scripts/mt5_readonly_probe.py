"""Run beside a dedicated, locally logged-in investor MT5 terminal."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gold_observatory.mt5_probe import probe

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--terminal', required=True, help='Absolute path to the intended terminal64.exe; initialize may launch it')
    parser.add_argument('--server', required=True, help='Exact server shown in this execution account')
    parser.add_argument('--symbol', required=True, help='Exact Market Watch gold symbol, including suffix')
    args = parser.parse_args()
    if not Path(args.terminal).is_absolute() or not Path(args.terminal).is_file():
        parser.error('Use an existing absolute terminal executable path')
    # Login is an identifier, not a password; pin locally and never print/export it.
    try:
        login = int(input('Expected MT5 account number (local verification only): ').strip())
        import MetaTrader5 as mt5
        result = probe(mt5, args.terminal, args.server, args.symbol, login)
        print(json.dumps(result, indent=2, allow_nan=False))
    except ImportError:
        sys.exit('Optional MetaTrader5 package missing. Follow docs/MT5_CONNECTION.md on the collector Windows host.')
    except (ValueError, TypeError):
        sys.exit('Probe stopped. Check dedicated investor login, exact terminal/server/symbol and Market Watch. No credentials or account details are exported.')
