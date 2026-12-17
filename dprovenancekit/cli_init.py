"""Implementation of the init command."""

from __future__ import annotations

import sys

from .cli_record import run_record
from .cli_storage import _changed_stored_runs, _existing_run_ids


def run_init(argv) -> int:
    """``dpk init`` — scaffold a minimal local-first project stub.

    Creates ``.dprovenance/``, a tiny account-status agent stub, and a README
    that gets you to a CRITICAL-step regression in the first five minutes.
    Does not contact any network service.

    With ``--from-otel`` / ``--from-langsmith`` it instead bootstraps a golden baseline
    from traces the team already has, with no code change: the traces are imported into
    ``.dprovenance/traces.sqlite`` and one of them is pinned as
    ``.dprovenance/baseline.sqlite`` (see :func:`_init_from_traces`).
    """
    import argparse
    from pathlib import Path

    ap = argparse.ArgumentParser(
        prog="dpk init",
        description=(
            "Scaffold a minimal DProvenanceKit project (local-first, offline), or "
            "bootstrap a golden baseline from existing OpenTelemetry or LangSmith traces."
        ),
    )
    ap.add_argument(
        "directory",
        nargs="?",
        default=".",
        help="project directory to create or use (default: current directory)",
    )
    ap.add_argument(
        "--force",
        action="store_true",
        help="overwrite scaffold files if they already exist",
    )
    source = ap.add_argument_group(
        "bootstrap from existing traces (no code change; skips the scaffold)"
    )
    source.add_argument(
        "--from-otel",
        nargs="+",
        action="extend",
        default=[],
        metavar="FILE",
        help="OTLP/HTTP JSON trace files (GenAI, OpenInference or OpenLLMetry spans)",
    )
    source.add_argument(
        "--from-langsmith",
        nargs="+",
        action="extend",
        default=[],
        metavar="FILE",
        help="LangSmith runs exported as JSON / JSON-lines (see dprovenancekit.langsmith_import)",
    )
    source.add_argument(
        "--golden-trace",
        metavar="ID",
        help=(
            "trace id (32 hex), LangSmith trace id or DPK run id to pin as the golden "
            "baseline (default: the newest imported trace)"
        ),
    )
    source.add_argument(
        "--context", help="override the context id for every imported run"
    )
    source.add_argument(
        "--no-payloads",
        action="store_true",
        help="do not store input/output previews from the traces",
    )
    args = ap.parse_args(argv)

    if args.from_otel or args.from_langsmith:
        return _init_from_traces(args)
    if args.golden_trace or args.context or args.no_payloads:
        print(
            "error: --golden-trace, --context and --no-payloads require --from-otel "
            "or --from-langsmith",
            file=sys.stderr,
        )
        return 2

    root = Path(args.directory).resolve()
    root.mkdir(parents=True, exist_ok=True)
    dprov = root / ".dprovenance"
    dprov.mkdir(parents=True, exist_ok=True)
    (dprov / ".gitkeep").touch()

    agent = root / "agent_stub.py"
    readme = root / "DPK_QUICKSTART.md"
    if agent.exists() and not args.force:
        print(
            f"error: {agent} already exists (pass --force to overwrite)",
            file=sys.stderr,
        )
        return 2
    if readme.exists() and not args.force:
        print(
            f"error: {readme} already exists (pass --force to overwrite)",
            file=sys.stderr,
        )
        return 2

    agent.write_text(
'''"""Minimal account-status agent instrumented with DProvenanceKit."""

from dprovenancekit import TracePriority, record_event, traced, traced_run


@traced(capture_args=False, capture_result=False)
def retrieve_account_context():
    return {"account_id": "demo-001", "status": "active"}


@traced(
    priority=TracePriority.CRITICAL,
    capture_args=False,
    capture_result=False,
)
def verify_account_status(account):
    return account["status"] == "active"


@traced(capture_args=False, capture_result=False)
def decide_account_action(is_active):
    return "approved" if is_active else "manual_review"


def main() -> None:
    with traced_run(context_id="account-check") as run:
        account = retrieve_account_context()
        is_active = verify_account_status(account)
        decision = decide_account_action(is_active)
        record_event("decision_made", {"decision": decision})

    print("Decision: {}".format(decision))
    print("Recorded run: {}".format(run.run_id))
    print("Trace database: .dprovenance/traces.sqlite")


if __name__ == "__main__":
    main()
''',
        encoding="utf-8",
    )

    readme.write_text(
'''# DProvenanceKit — quickstart

This starter uses the public Python instrumentation API. It records locally; it does
not upload traces.

## 1. Run the agent

~~~bash
pip install dprovenancekit
python agent_stub.py
~~~

The run is stored in .dprovenance/traces.sqlite.

## 2. Pin a known-good baseline

~~~bash
dpk record
~~~

## 3. Check a later run

Run the agent again, then compare it with the baseline:

~~~bash
python agent_stub.py
dpk gate
~~~

To see the gate fail, edit main() in agent_stub.py and change

~~~python
is_active = verify_account_status(account)
~~~

to

~~~python
is_active = True
~~~

so the CRITICAL verification step is skipped but the agent still reaches a
decision. (Deleting the line instead leaves is_active undefined and the agent
crashes with a NameError before anything is recorded.) Then run the agent again
and gate it:

~~~bash
python agent_stub.py
dpk gate
~~~

dpk gate reports the missing CRITICAL step as a regression and exits 1. Change
the line back to restore a passing run.

## Data capture

The example disables argument and result capture. By default, @traced captures
summaries of function arguments and results. Review that behavior before enabling it
for functions that handle personal, confidential, or otherwise sensitive data.

For the API reference and advanced options, see the project README.
''',
        encoding="utf-8",
    )

    print(f"Initialized DProvenanceKit project at {root}")
    print(f"  {dprov}/")
    print(f"  {agent.name}")
    print(f"  {readme.name}")
    print("Next: python agent_stub.py")
    return 0



def _init_from_traces(args) -> int:
    """``dpk init --from-otel/--from-langsmith``: import traces and pin a golden run.

    Exit codes: 0 baseline pinned; 1 no usable GenAI trace in the inputs; 2 usage or
    unreadable input.
    """
    import sqlite3
    import uuid
    from pathlib import Path

    from .langsmith_import import (
        langsmith_runs_to_otlp,
        read_langsmith_file,
        unfinished_trace_ids,
    )
    from .otel_ingest import OTelSpanEvent, _parse_otlp_text, ingest_otlp
    from .sqlite_store import SQLiteTraceStore
    from .store import InMemoryTraceStore

    root = Path(args.directory).resolve()
    dprov = root / ".dprovenance"
    db_path = dprov / "traces.sqlite"
    baseline_path = dprov / "baseline.sqlite"

    # Normalize every input into OTLP request objects up front, so one unreadable file
    # fails the command before anything is written. All inputs are then ingested as ONE
    # batch: a collector that rotates or splits output can spread one trace over several
    # files, and LangSmith parents can live in another file than their children.
    requests = []
    for path in args.from_otel:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                requests.extend(_parse_otlp_text(fh.read()))
        except OSError as exc:
            print(f"error: {path}: cannot read: {exc}", file=sys.stderr)
            return 2
        except ValueError as exc:
            print(f"error: {path}: {exc}", file=sys.stderr)
            return 2
    if args.from_langsmith:
        runs = []
        for path in args.from_langsmith:
            try:
                runs.extend(read_langsmith_file(path))
            except ValueError as exc:
                print(f"error: {path}: {exc}", file=sys.stderr)
                return 2
        for trace in unfinished_trace_ids(runs):
            print(
                f"warning: skipped LangSmith trace {trace}: it has unfinished runs "
                "(no end_time); export it again once it completes",
                file=sys.stderr,
            )
        requests.append(
            langsmith_runs_to_otlp(runs, capture_payloads=not args.no_payloads)
        )

    # Pass 1 (in memory): which runs do the inputs contain, regardless of what the
    # database already holds? Re-running init on the same traces must still work.
    fresh = InMemoryTraceStore()
    try:
        found = ingest_otlp(
            requests,
            fresh,
            context_id=args.context,
            capture_payloads=not args.no_payloads,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not found:
        print(
            "error: no GenAI traces found in the inputs (nothing to use as a baseline). "
            "Check that the files hold agent/LLM/tool spans.",
            file=sys.stderr,
        )
        return 1

    # Pass 2: persist into the project's trace database, skipping traces already there.
    # A stored trace whose content differs from the inputs is never pinned silently.
    dprov.mkdir(parents=True, exist_ok=True)
    existing = _existing_run_ids(str(db_path))
    try:
        changed = _changed_stored_runs(
            db_path, fresh, [run.run_id for run in found if run.run_id in existing]
        )
    except sqlite3.DatabaseError as exc:
        print(f"error: {db_path} is not a usable SQLite database: {exc}", file=sys.stderr)
        return 2
    if changed:
        listed = ", ".join(str(run_id) for run_id in changed)
        print(
            f"error: {db_path} already holds a different copy of trace(s) {listed} "
            "(an earlier import was partial, or the trace changed). Nothing was written. "
            "Run init in a fresh directory, or remove that database to re-import.",
            file=sys.stderr,
        )
        return 2
    try:
        store = SQLiteTraceStore(OTelSpanEvent, str(db_path))
    except sqlite3.DatabaseError as exc:
        print(f"error: {db_path} is not a usable SQLite database: {exc}", file=sys.stderr)
        return 2
    try:
        ingest_otlp(
            requests,
            store,
            context_id=args.context,
            capture_payloads=not args.no_payloads,
            skip_run_ids=frozenset(existing),
        )
        # Newest first by start time, the same ordering 'dpk record' and 'dpk gate' use.
        newest_first = [row.run_id for row in store.list_run_metadata()]
    finally:
        store.close()

    by_run = {str(run.run_id): run for run in found}
    if args.golden_trace:
        wanted = args.golden_trace.strip().lower()
        try:
            wanted = str(uuid.UUID(wanted))
        except ValueError:
            pass
        chosen = next(
            (r for r in found if str(r.run_id) == wanted or r.trace_id.lower() == wanted),
            None,
        )
        if chosen is None:
            print(
                f"error: --golden-trace {args.golden_trace!r} is not among the imported "
                "traces",
                file=sys.stderr,
            )
            return 2
    else:
        chosen = next(
            (by_run[run_id] for run_id in newest_first if run_id in by_run), found[-1]
        )

    print(f"Imported {len(found)} trace(s) into {db_path}:")
    for run in found:
        marker = "*" if run is chosen else " "
        print(
            f" {marker} {run.run_id}  context='{run.context_id}'  "
            f"events={run.event_count}  (trace {run.trace_id})"
        )
    code = run_record(
        ["--db", str(db_path), "--baseline", str(baseline_path), "--run", str(chosen.run_id)]
    )
    if code != 0:
        return code
    fmt = " --format langsmith" if args.from_langsmith and not args.from_otel else ""
    print(
        "\nNext: import a new trace and gate it against this baseline, e.g.\n"
        f"  dpk ingest new-trace.json --db {db_path}{fmt}\n"
        f"  dpk gate --baseline {baseline_path} --candidate-db {db_path}\n"
        "In CI, the same two commands (or Therealdk8890/dprovenancekit-action) fail the\n"
        "pull request when the agent's path drifts from the golden trace."
    )
    return 0
