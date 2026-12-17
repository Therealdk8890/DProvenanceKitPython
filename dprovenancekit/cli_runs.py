"""Implementation of the runs command."""

from __future__ import annotations

import sys


def run_runs(argv) -> int:
    """``dprovenancekit runs`` — list or select recorded runs (for baseline selection).

    Resolves "which run is the golden baseline?" without hardcoding an id — e.g.
    ``--context my-agent --latest --format id`` prints the most recent run id for a context,
    ready to capture in a CI step. Exit codes::

        0  listed / selected successfully
        1  --latest requested but no run matched
        2  usage / database error
    """
    import argparse
    import json
    import os
    import sqlite3

    from .event import AnyTraceableEvent
    from .sqlite_store import SQLiteTraceStore

    ap = argparse.ArgumentParser(
        prog="dprovenancekit runs", description="List or select recorded runs."
    )
    ap.add_argument("--db", required=True, help="path to the SQLite trace database")
    ap.add_argument("--context", default=None, help="only runs with this context_id")
    ap.add_argument(
        "--latest", action="store_true", help="select only the most recent matching run"
    )
    fmt = ap.add_mutually_exclusive_group()
    fmt.add_argument("--json", action="store_true", help="emit as JSON")
    fmt.add_argument(
        "--format", choices=["id"], help="print only run ids, one per line"
    )
    args = ap.parse_args(argv)

    # sqlite3.connect() would silently CREATE an empty db from a typo'd path; guard first so
    # this read-only command errors cleanly instead of leaving a stray empty file behind.
    if not os.path.exists(args.db):
        print(f"error: no such database: {args.db}", file=sys.stderr)
        return 2

    try:
        store = SQLiteTraceStore(AnyTraceableEvent, args.db, start_writer=False)
    except (sqlite3.Error, OSError) as exc:
        print(f"error: could not open database {args.db}: {exc}", file=sys.stderr)
        return 2
    try:
        runs = store.list_run_metadata()
    finally:
        store.close()

    if args.context is not None:
        runs = [r for r in runs if r.context_id == args.context]
    if args.latest:
        runs = runs[:1]
        if not runs:
            where = f" for context {args.context!r}" if args.context is not None else ""
            print(f"error: no run found{where} in {args.db}", file=sys.stderr)
            return 1

    if args.format == "id":
        for run in runs:
            print(run.run_id)
    elif args.json:
        print(
            json.dumps(
                [
                    {
                        "run_id": r.run_id,
                        "context_id": r.context_id,
                        "start_time": r.start_time,
                        "event_count": r.event_count,
                        "fingerprint": r.fingerprint,
                    }
                    for r in runs
                ],
                indent=2,
            )
        )
    elif not runs:
        print("No runs found.")
    else:
        for run in runs:
            print(f"{run.run_id}  context={run.context_id}  events={run.event_count}")
    return 0
