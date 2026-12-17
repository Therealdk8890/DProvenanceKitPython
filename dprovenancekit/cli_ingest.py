"""Implementation of the ingest command."""

from __future__ import annotations

import sys

from .cli_storage import _changed_stored_runs, _existing_run_ids


def run_ingest(argv) -> int:
    """``dprovenancekit ingest`` — import OpenTelemetry (OTLP JSON) traces as runs.

    Ingests traces exported by any OTel-instrumented agent stack (official ``gen_ai.*``
    conventions, OpenInference, or OpenLLMetry) so they can be queried, diffed, and
    gated like natively recorded runs. Exit codes::

        0  ingested at least one run
        1  nothing ingested (no GenAI spans, or every trace already in the database)
        2  usage / unreadable input
    """
    import argparse
    import json
    import sqlite3

    from .event import AnyTraceableEvent  # noqa: F401 — parity with other subcommands
    from .otel_ingest import OTelSpanEvent, _parse_otlp_text, ingest_otlp
    from .sqlite_store import SQLiteTraceStore
    from .store import InMemoryTraceStore

    langsmith_runs: list = []

    ap = argparse.ArgumentParser(
        prog="dprovenancekit ingest",
        description="Import OpenTelemetry traces (OTLP/HTTP JSON) as DProvenanceKit runs.",
    )
    ap.add_argument(
        "files",
        nargs="+",
        help="OTLP JSON trace files (a request object, an array, or JSON-lines)",
    )
    ap.add_argument("--db", required=True, help="SQLite trace database to write into")
    ap.add_argument(
        "--context", help="override the context id for all ingested runs"
    )
    ap.add_argument(
        "--include-unclassified",
        action="store_true",
        help="also keep non-GenAI spans as telemetry events",
    )
    ap.add_argument(
        "--no-payloads",
        action="store_true",
        help="omit input/output previews from event attributes",
    )
    ap.add_argument(
        "--format",
        choices=("otlp", "langsmith"),
        default="otlp",
        help="input format: OTLP JSON (default) or LangSmith runs JSON / JSON-lines",
    )
    ap.add_argument("--json", action="store_true", help="emit ingested runs as JSON")
    args = ap.parse_args(argv)

    # Run ids derive deterministically from OTel trace ids, so traces already in the
    # database are detected up front and skipped instead of duplicated.
    existing = _existing_run_ids(args.db)

    try:
        store = SQLiteTraceStore(OTelSpanEvent, args.db)
    except sqlite3.DatabaseError as exc:
        print(f"error: --db {args.db!r} is not a usable SQLite database: {exc}", file=sys.stderr)
        return 2

    # Read every file first and ingest them as ONE batch: a trace can be split across
    # files (rotated collector output; a LangSmith root in one export and a child in
    # another), and completeness can only be judged on the whole batch. Repeated
    # spans (a file listed twice, overlapping globs) are de-duplicated by the importer.
    requests = []
    for path in args.files:
        try:
            if args.format == "langsmith":
                from .langsmith_import import read_langsmith_file

                langsmith_runs.extend(read_langsmith_file(path))
            else:
                with open(path, "r", encoding="utf-8") as fh:
                    requests.extend(_parse_otlp_text(fh.read()))
        except OSError as exc:
            store.close()
            print(f"error: {path}: cannot read: {exc}", file=sys.stderr)
            return 2
        except ValueError as exc:
            store.close()
            print(f"error: {path}: {exc}", file=sys.stderr)
            return 2
    if args.format == "langsmith":
        from .langsmith_import import langsmith_runs_to_otlp, unfinished_trace_ids

        # Unfinished traces are left out entirely (no partial candidate is stored), so
        # the completed export can be ingested later.
        for trace in unfinished_trace_ids(langsmith_runs):
            print(
                f"warning: skipped LangSmith trace {trace}: it has unfinished runs "
                "(no end_time); ingest it again once it completes",
                file=sys.stderr,
            )
        requests.append(
            langsmith_runs_to_otlp(langsmith_runs, capture_payloads=not args.no_payloads)
        )

    options = dict(
        context_id=args.context,
        include_unclassified=args.include_unclassified,
        capture_payloads=not args.no_payloads,
    )
    try:
        fresh = InMemoryTraceStore()
        seen = ingest_otlp(requests, fresh, **options)
        changed = _changed_stored_runs(
            args.db, fresh, [run.run_id for run in seen if run.run_id in existing]
        )
        for run_id in changed:
            print(
                f"warning: trace {run_id} is already in {args.db} with different content; "
                "the stored copy was kept (ingest into a fresh database to replace it)",
                file=sys.stderr,
            )
        ingested = ingest_otlp(
            requests, store, skip_run_ids=frozenset(existing), **options
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        store.close()

    if args.json:
        print(
            json.dumps(
                [
                    {
                        "run_id": str(run.run_id),
                        "trace_id": run.trace_id,
                        "context_id": run.context_id,
                        "event_count": run.event_count,
                    }
                    for run in ingested
                ],
                indent=2,
            )
        )
    else:
        for run in ingested:
            print(
                f"{run.run_id}  context='{run.context_id}'  "
                f"events={run.event_count}  (trace {run.trace_id})"
            )

    if not ingested:
        hint = (
            " (all traces already present in the database?)"
            if existing
            else " (no GenAI spans found — try --include-unclassified to inspect)"
        )
        print(f"error: nothing ingested{hint}", file=sys.stderr)
        return 1
    return 0
