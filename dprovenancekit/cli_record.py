"""Implementation of the record command."""

from __future__ import annotations

import sys

from .cli_storage import _DEFAULT_BASELINE_DB, _DEFAULT_TRACE_DB, _select_run_id


def run_record(argv) -> int:
    """``dpk record`` — pin the newest recorded run as the local golden baseline."""
    import argparse
    import os
    import sqlite3
    import tempfile
    from pathlib import Path

    from .event import AnyTraceableEvent
    from .sqlite_store import SQLiteTraceStore

    ap = argparse.ArgumentParser(
        prog="dpk record",
        description="Pin the newest recorded agent run as a local golden baseline.",
    )
    ap.add_argument(
        "--db",
        default=os.environ.get("DPROV_DB") or _DEFAULT_TRACE_DB,
        help=f"recorded-run database (default: {_DEFAULT_TRACE_DB})",
    )
    ap.add_argument(
        "--baseline",
        default=_DEFAULT_BASELINE_DB,
        help=f"baseline file to create or replace (default: {_DEFAULT_BASELINE_DB})",
    )
    selector = ap.add_mutually_exclusive_group()
    selector.add_argument("--run", help="specific known-good run id to pin")
    selector.add_argument(
        "--context", help="pin the newest run with this context id"
    )
    args = ap.parse_args(argv)

    source_path = Path(args.db)
    baseline_path = Path(args.baseline)
    if not source_path.exists():
        print(
            f"error: no recorded runs found at {source_path}. "
            "Run code inside traced_run(...) first.",
            file=sys.stderr,
        )
        return 2
    if source_path.resolve() == baseline_path.resolve():
        print("error: --baseline must be different from --db", file=sys.stderr)
        return 2

    try:
        store = SQLiteTraceStore(AnyTraceableEvent, str(source_path), start_writer=False)
    except (sqlite3.Error, OSError) as exc:
        print(f"error: could not open database {source_path}: {exc}", file=sys.stderr)
        return 2
    try:
        run_id = _select_run_id(
            store, args.run, args.context, "run", str(source_path)
        )
        run = store.get_run(run_id) if run_id is not None else None
    finally:
        store.close()
    if run_id is None:
        return 2
    if run is None:
        print(f"error: run not found in {source_path}: {run_id}", file=sys.stderr)
        return 2

    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{baseline_path.name}.", suffix=".tmp", dir=str(baseline_path.parent)
    )
    os.close(fd)
    temporary_path = Path(temporary_name)

    source_conn = None
    baseline_conn = None
    try:
        source_uri = source_path.resolve().as_uri() + "?mode=ro"
        source_conn = sqlite3.connect(source_uri, uri=True)
        baseline_conn = sqlite3.connect(str(temporary_path))
        source_conn.backup(baseline_conn)
        # Keep the atomically-replaced baseline self-contained in its main file. A later
        # SQLiteTraceStore open switches it back to WAL mode as usual.
        baseline_conn.execute("PRAGMA journal_mode=DELETE;")
        with baseline_conn:
            baseline_conn.execute(
                "DELETE FROM trace_events WHERE run_id != ? OR run_id IS NULL",
                (str(run_id),),
            )
            baseline_conn.execute(
                "DELETE FROM runs WHERE run_id != ? OR run_id IS NULL",
                (str(run_id),),
            )
            baseline_conn.execute(
                "DELETE FROM trace_edges "
                "WHERE source_id NOT IN (SELECT id FROM trace_events) "
                "OR target_id NOT IN (SELECT id FROM trace_events)"
            )
        baseline_conn.execute("VACUUM;")
        baseline_conn.close()
        baseline_conn = None
        source_conn.close()
        source_conn = None

        for suffix in ("-wal", "-shm"):
            stale = Path(str(baseline_path) + suffix)
            if stale.exists():
                stale.unlink()
        os.replace(str(temporary_path), str(baseline_path))
    except (sqlite3.Error, OSError) as exc:
        print(f"error: could not write baseline {baseline_path}: {exc}", file=sys.stderr)
        return 2
    finally:
        if baseline_conn is not None:
            baseline_conn.close()
        if source_conn is not None:
            source_conn.close()
        if temporary_path.exists():
            temporary_path.unlink()

    print(
        f"Recorded baseline: {baseline_path}\n"
        f"  context={run.context_id}  run={run.run_id}  events={len(run.events)}\n"
        "Run the agent again, then inspect with 'dpk compare' or enforce with 'dpk gate'."
    )
    return 0
