import argparse
import json
import os


def main():
    parser = argparse.ArgumentParser(description="Gold Observatory local capture and research tools")
    sub = parser.add_subparsers(dest="command")
    serve = sub.add_parser("serve", help="Start local market capture and workstation")
    serve.add_argument("--offline", action="store_true")
    serve.add_argument("--port", type=int, default=int(os.getenv("GOLD_PORT", "8765")))
    export = sub.add_parser("export", help="Export a consistent research dataset")
    export.add_argument("destination")
    export.add_argument("--database", default=os.getenv("GOLD_DB", "data/observatory.sqlite3"))
    verify = sub.add_parser("verify", help="Verify export hashes and deterministic feature replay")
    verify.add_argument("directory")
    evaluate = sub.add_parser("evaluate", help="Run fixed-rule chronological diagnostics; does not promote models")
    evaluate.add_argument("--database", default="data/research.sqlite3")
    evaluate.add_argument("--destination", default="artifacts/research")
    history = sub.add_parser("history", help="Import bounded public Delta history into a separate research database")
    history.add_argument("--instrument", default="delta:PAXGUSD", help="Registered Delta instrument, e.g. delta:BTCUSD")
    history.add_argument("--database", default="data/research.sqlite3")
    history.add_argument("--frame", choices=("1m","5m","15m","1h","4h","1d"), required=True)
    history.add_argument("--days", type=int, required=True, choices=range(1, 366))
    download = sub.add_parser("download-candles", help="Resume paginated Delta OHLC/total-volume downloads and export CSVs")
    download.add_argument("--instrument", default="delta:PAXGUSD")
    download.add_argument("--destination", default="data/candle-downloads")
    download.add_argument("--frame", choices=("all","1m","5m","15m","1h","4h","1d"), default="all")
    download.add_argument("--start", required=True, help="First requested date/time in UTC, e.g. 2026-02-19")
    download.add_argument("--end", help="Exclusive end date/time in UTC; default latest closed data")
    access = sub.add_parser("access", help="Manage owner-granted private workspace access on the server")
    access.add_argument("action", choices=("grant", "reset", "disable", "revoke", "list"))
    access.add_argument("username", nargs="?")
    access.add_argument("--role", choices=("owner", "trader", "viewer"), default="trader")
    access.add_argument("--database", default=os.getenv("GOLD_ACCESS_DB", ".secrets/access.sqlite3"))
    args = parser.parse_args()
    if args.command in (None, "serve"):
        import logging
        import time
        logging.Formatter.converter = time.gmtime
        logging.basicConfig(level=logging.WARNING,format='%(asctime)sZ %(levelname)s %(name)s %(message)s',datefmt='%Y-%m-%dT%H:%M:%S')
        import uvicorn
        if getattr(args, "offline", False):
            os.environ["GOLD_OFFLINE"] = "1"
        uvicorn.run("gold_observatory.app:app", host="127.0.0.1", port=getattr(args, "port", 8765), log_level="warning", proxy_headers=False)
    elif args.command == "access":
        import getpass
        from .access import AccessStore
        if args.action != "list" and not args.username:
            parser.error("An explicit username is required")
        store = AccessStore(args.database)
        try:
            if args.action == "list":
                print(json.dumps({"workspace_users":store.users()}, indent=2))
            elif args.action in ("grant", "reset"):
                password = getpass.getpass("New private workspace passphrase (15–128 characters): ")
                if password != getpass.getpass("Repeat passphrase: "):
                    raise ValueError("Passphrases do not match")
                store.grant(args.username, password, args.role, replace=args.action == "reset")
                print("Access updated. Existing sessions for this user were revoked.")
            else:
                store.revoke(args.username, disable=args.action == "disable")
                print("User disabled and sessions revoked." if args.action == "disable" else "Sessions revoked; the user may sign in again.")
        except ValueError as error:
            parser.exit(2, str(error) + "\n")
        finally:
            store.close()
    elif args.command == "export":
        from .research import export_dataset
        print(json.dumps(export_dataset(args.database, args.destination), indent=2))
    elif args.command == "evaluate":
        from .evaluation import evaluate as run_evaluation
        report = run_evaluation(args.database, args.destination)
        print(json.dumps({"status": report["status"], "coverage": report["coverage"], "result_rows":len(report["results"])}))
    elif args.command == "download-candles":
        import asyncio
        from .candle_download import download_candles, utc_seconds
        from .models import FRAMES
        from .providers import FeedError
        import httpx
        try:
            report = asyncio.run(download_candles(args.destination, args.instrument, list(FRAMES) if args.frame == "all" else [args.frame], utc_seconds(args.start), utc_seconds(args.end) if args.end else None, progress=lambda value:print(json.dumps(value), flush=True)))
            print(json.dumps(report, indent=2))
        except KeyboardInterrupt:
            parser.exit(130, "Download stopped. Saved pages are retained; rerun the same command to resume.\n")
        except (ValueError, OSError, FeedError, httpx.HTTPError) as error:
            parser.exit(2, str(error)+"\nSaved pages are retained; rerun the same command to resume.\n")
    elif args.command == "history":
        import asyncio
        from .history import import_history
        print(json.dumps(asyncio.run(import_history(args.database, {args.frame:args.days}, args.instrument))))
    else:
        from .research import verify_export
        print(json.dumps(verify_export(args.directory), indent=2))


if __name__ == "__main__":
    main()
