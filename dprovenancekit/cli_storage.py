"""Shared trace selection, baseline paths and import consistency checks."""

from __future__ import annotations

import sys


_DEFAULT_TRACE_DB = ".dprovenance/traces.sqlite"
_DEFAULT_BASELINE_DB = ".dprovenance/baseline.sqlite"


def _select_run_id(store, run_id_text, context_id, role, db_path):
    """Resolve an explicit id, newest context match, or newest run in a store."""
    import uuid

    if run_id_text:
        try:
            return uuid.UUID(run_id_text)
        except ValueError:
            print(f"error: --{role} must be a valid run id (UUID)", file=sys.stderr)
            return None

    for row in store.list_run_metadata():
        if context_id is not None and row.context_id != context_id:
            continue
        try:
            return uuid.UUID(row.run_id)
        except ValueError:
            continue  # malformed row (foreign/corrupted db) — skip it

    if context_id is None:
        print(f"error: no runs found in {db_path} ({role})", file=sys.stderr)
    else:
        print(
            f"error: no run with context id '{context_id}' in {db_path} ({role})",
            file=sys.stderr,
        )
    return None


def _event_signature(run) -> list:
    """The content of a run that a baseline depends on (ids/timestamps excluded)."""
    if run is None:
        return []
    return [
        (event.sequence, event.engine_name, event.span_id, event.parent_span_id, event.payload)
        for event in sorted(run.events, key=lambda event: event.sequence)
    ]


def _changed_stored_runs(db_path, fresh_store, run_ids) -> list:
    """Run ids already in ``db_path`` whose stored events differ from ``fresh_store``.

    Re-importing identical traces is a no-op, but a re-import that *completes* a trace
    (a later file adds spans, an unfinished run has finished) is not: the stored copy
    would be kept silently and a baseline pinned from it would miss steps.
    """
    from .otel_ingest import OTelSpanEvent
    from .sqlite_store import SQLiteTraceStore

    if not run_ids:
        return []
    stored = SQLiteTraceStore(OTelSpanEvent, str(db_path), start_writer=False)
    try:
        return [
            run_id
            for run_id in run_ids
            if _event_signature(stored.get_run(run_id))
            != _event_signature(fresh_store.get_run(run_id))
        ]
    finally:
        stored.close()


def _existing_run_ids(db_path) -> set:
    """Run ids already present in a trace database (empty for a missing/new file)."""
    import sqlite3
    import uuid

    from pathlib import Path

    existing = set()
    try:
        # A file: URI built by pathlib escapes '#', '?' and '%' in the path.
        uri = Path(db_path).resolve().as_uri() + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        try:
            for (run_id_text,) in conn.execute("SELECT run_id FROM runs"):
                try:
                    existing.add(uuid.UUID(str(run_id_text)))
                except ValueError:
                    continue
        finally:
            conn.close()
    except sqlite3.Error:
        pass  # missing/new database — nothing to skip
    return existing
