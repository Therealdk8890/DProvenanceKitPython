"""Implementation of the sync command."""

from __future__ import annotations

def run_sync(argv) -> int:
    """``dprovenancekit sync`` — push/pull traces to/from the hosted DProvenance service."""
    import argparse
    import os
    import sqlite3
    import uuid
    import sys

    try:
        # The sync client is the hosted/premium connector, shipped in the separate
        # `dprovenancekit-cloud` distribution — not in this open-source package.
        from dprovenancekit_cloud.sync_client import CloudSyncClient
    except ImportError:
        print(
            "dprovenancekit sync requires the hosted DProvenance service client,\n"
            "which is not part of the open-source package. Everything else —\n"
            "recording, diffing, and the CI gate — works fully offline without it.\n"
            "Install the connector with `pip install dprovenancekit-cloud` (early\n"
            "access); for the hosted dashboard and cloud sync, see https://dprovenance.dev",
            file=sys.stderr,
        )
        return 2

    from .sqlite_store import SQLiteTraceStore
    from .event import AnyTraceableEvent

    ap = argparse.ArgumentParser(
        prog="dprovenancekit sync", description="Sync traces with the DProvenance SaaS."
    )
    ap.add_argument("action", choices=["push", "pull"], help="Sync action")
    ap.add_argument("--run", required=True, help="run ID to sync")
    ap.add_argument("--db", required=True, help="path to local SQLite trace database")
    args = ap.parse_args(argv)

    try:
        run_id = uuid.UUID(args.run)
    except ValueError:
        print("error: --run must be a valid run id (UUID)", file=sys.stderr)
        return 2

    # sqlite3.connect() would silently CREATE an empty db from a typo'd path; guard first so
    # a bad --db errors cleanly instead of leaving a stray empty file behind.
    if not os.path.exists(args.db):
        print(f"error: no such database: {args.db}", file=sys.stderr)
        return 2

    # Mirror the sibling subcommands (runs/anomalies/gate): a bad --db path reports a clean
    # exit-2 error instead of surfacing a raw sqlite3 traceback.
    try:
        store = SQLiteTraceStore(AnyTraceableEvent, args.db, start_writer=False)
    except (sqlite3.Error, OSError) as exc:
        print(f"error: could not open database {args.db}: {exc}", file=sys.stderr)
        return 2
    client = CloudSyncClient()

    try:
        if args.action == "push":
            print(f"Pushing run {run_id} to cloud...")
            client.push_run(run_id, store)
            print("Push complete.")
        else:
            print(f"Pulling run {run_id} from cloud...")
            client.pull_run(run_id, store)
            print("Pull complete.")
    except Exception as e:
        print(f"Sync failed: {e}", file=sys.stderr)
        return 1
    finally:
        store.close()

    return 0
