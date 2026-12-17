"""Implementation of the anomalies command."""

from __future__ import annotations

import sys


def run_anomalies(argv) -> int:
    """``dprovenancekit anomalies`` — run anomaly rules over recorded runs.

    Loads rules from a JSON config and evaluates them against a local SQLite database, either
    over a single run (``--run``) or every run in the store. Exit codes::

        0  no anomalies
        1  anomalies found
        2  usage / config / run-not-found error
    """
    import argparse
    import json
    import os
    import sqlite3
    import uuid

    from .anomaly import AnomalyDetector
    from .event import AnyTraceableEvent
    from .rules import build_rules
    from .sqlite_store import SQLiteTraceStore

    ap = argparse.ArgumentParser(
        prog="dprovenancekit anomalies",
        description="Run out-of-the-box anomaly rules over recorded runs.",
    )
    ap.add_argument("--db", required=True, help="path to the SQLite trace database")
    ap.add_argument("--rules", required=True, help="path to a JSON rules config")
    ap.add_argument(
        "--run", default=None, help="restrict to a single run id (default: all runs)"
    )
    ap.add_argument("--json", action="store_true", help="emit the findings as JSON")
    args = ap.parse_args(argv)

    try:
        if not os.path.exists(args.rules):
            from importlib.resources import files
            try:
                rules_path = files("dprovenancekit").joinpath(f"rulesets/{args.rules}.json")
                config = json.loads(rules_path.read_text(encoding="utf-8"))
            except Exception:
                raise OSError(f"No such file or preset: {args.rules}")
        else:
            with open(args.rules, encoding="utf-8") as fh:
                config = json.load(fh)
        specs = config["rules"] if isinstance(config, dict) else config
        rules = build_rules(specs)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"error: could not load rules from {args.rules}: {exc}", file=sys.stderr)
        return 2

    run_id = None
    if args.run is not None:
        try:
            run_id = uuid.UUID(args.run)
        except ValueError:
            print("error: --run must be a valid run id (UUID)", file=sys.stderr)
            return 2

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
        if run_id is not None:
            run = store.get_run(run_id)
            if run is None:
                print(f"error: run not found in {args.db}: {args.run}", file=sys.stderr)
                return 2
            # Mirror AnomalyDetector.detect_anomalies: the query is only a
            # pre-filter; is_anomalous() is the refinement. Rules whose
            # anomaly_query is a bare requiring_step() pre-filter
            # (unused_tool_result, unregistered_tool) would otherwise
            # false-positive on any run that merely contains the step.
            found = [
                r.make_anomaly(run)
                for r in rules
                if r.anomaly_query.ast.evaluate(run) and r.is_anomalous(run)
            ]
        else:
            found = AnomalyDetector(store).detect_anomalies(rules)
    finally:
        store.close()

    if args.json:
        print(
            json.dumps(
                {
                    "count": len(found),
                    "anomalies": [
                        {
                            "rule": a.rule_name,
                            "run_id": str(a.run_id),
                            "description": a.description,
                            "severity": a.severity,
                            "message": a.message,
                        }
                        for a in found
                    ],
                },
                indent=2,
            )
        )
    elif not found:
        print("No anomalies detected.")
    else:
        print(f"{len(found)} anomaly(ies) detected:")
        for anomaly in found:
            line = f"  [{anomaly.rule_name}] {anomaly.severity}: {anomaly.description}"
            if anomaly.message:
                line += f" ({anomaly.message})"
            print(line)

    return 1 if found else 0
