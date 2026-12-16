"""Shared comparison and regression gate commands."""

from __future__ import annotations

import sys

from .alignment_config import AlignmentProfile
from .cli_storage import _DEFAULT_BASELINE_DB, _DEFAULT_TRACE_DB, _select_run_id


def run_gate(argv, fail_on_regression=True) -> int:
    """Compare a candidate run with a golden run; optionally fail on regression.

    The explicit database/run-id interface remains available for CI. With no arguments,
    the quick workflow reads ``.dprovenance/baseline.sqlite`` and the newest run in
    ``.dprovenance/traces.sqlite``.
    """
    import argparse
    import json
    import os
    import sqlite3

    from .alignment_models import RegressionLevel
    from .event import AnyTraceableEvent
    from .sqlite_store import SQLiteTraceStore
    from .testing import RegressionGate

    command = "gate" if fail_on_regression else "compare"
    description = (
        "Fail the build when a candidate run regresses against a golden run."
        if fail_on_regression
        else "Compare the latest agent run against the local golden baseline."
    )
    ap = argparse.ArgumentParser(
        prog=f"dprovenancekit {command}", description=description
    )
    ap.add_argument(
        "--db",
        help="SQLite db holding both runs (shorthand for --golden-db/--candidate-db)",
    )
    ap.add_argument(
        "--golden-db",
        "--baseline",
        dest="golden_db",
        help=f"SQLite db holding the golden run (quick default: {_DEFAULT_BASELINE_DB})",
    )
    ap.add_argument(
        "--candidate-db",
        help=f"SQLite db holding the candidate run (quick default: {_DEFAULT_TRACE_DB})",
    )
    ap.add_argument(
        "--context",
        help="quick-workflow context id to select from both baseline and candidate files",
    )
    ap.add_argument("--golden", help="golden (known-good) run id")
    ap.add_argument(
        "--golden-context",
        help="instead of --golden: use the newest run with this context id as the golden",
    )
    ap.add_argument("--candidate", help="candidate run id to gate")
    ap.add_argument(
        "--candidate-context",
        help="instead of --candidate: use the newest run with this context id as the candidate",
    )
    ap.add_argument(
        "--max-level",
        default="none",
        choices=["none", "low", "medium", "high"],
        help=(
            "worst severity that still passes (default: none = strict). The engine "
            "currently assigns only 'none' or 'high', so 'low' and 'medium' behave "
            "like 'none' today"
        ),
    )
    ap.add_argument(
        "--profile",
        default="strict_audit_v1",
        choices=["strict_audit_v1", "developer_debug_v1"],
        help=(
            "alignment profile (default: strict_audit_v1). strict_audit_v1 aligns "
            "linearly, so a pure reorder of the same steps reads as matching; use "
            "the span-aware developer_debug_v1 to detect reordered steps (reordered "
            "CRITICAL steps are a high-severity regression)"
        ),
    )
    ap.add_argument(
        "--allow-divergent",
        action="store_true",
        help="tolerate per-step changes; gate only on severity",
    )
    ap.add_argument("--json", action="store_true", help="emit the report as JSON")
    ap.add_argument(
        "--otlp-out",
        metavar="PATH",
        help=(
            "also write the verdict as an OTLP/HTTP JSON trace (one 'dpk.gate' span with "
            "dpk.* attributes) for any OpenTelemetry backend; see dprovenancekit.exporters"
        ),
    )
    args = ap.parse_args(argv)

    if args.context and (args.golden_context or args.candidate_context):
        print(
            "error: --context cannot be combined with --golden-context or "
            "--candidate-context",
            file=sys.stderr,
        )
        return 2

    if args.max_level in ("low", "medium"):
        print(
            f"warning: --max-level {args.max_level} currently behaves like 'none': "
            "the alignment engine assigns only 'none' or 'high' severities.",
            file=sys.stderr,
        )

    if args.golden and args.golden_context:
        print(
            "error: provide exactly one of --golden or --golden-context",
            file=sys.stderr,
        )
        return 2
    if args.candidate and args.candidate_context:
        print(
            "error: provide exactly one of --candidate or --candidate-context",
            file=sys.stderr,
        )
        return 2

    legacy_selector = any(
        (
            args.golden,
            args.golden_context,
            args.candidate,
            args.candidate_context,
        )
    )
    if legacy_selector and not any((args.db, args.golden_db, args.candidate_db)):
        print(
            "error: provide --db (or both --golden-db and --candidate-db)",
            file=sys.stderr,
        )
        return 2

    golden_db = args.golden_db or args.db or _DEFAULT_BASELINE_DB
    candidate_db = args.candidate_db or args.db or (
        os.environ.get("DPROV_DB") or _DEFAULT_TRACE_DB
    )
    same_database = os.path.abspath(golden_db) == os.path.abspath(candidate_db)
    if args.otlp_out and _aliases_any(args.otlp_out, (golden_db, candidate_db)):
        print(
            f"error: --otlp-out {args.otlp_out!r} is one of the input trace databases",
            file=sys.stderr,
        )
        return 2
    golden_context = args.golden_context or args.context
    candidate_context = args.candidate_context or args.context

    if same_database and not (args.golden or golden_context):
        print(
            "error: provide exactly one of --golden or --golden-context",
            file=sys.stderr,
        )
        return 2
    if same_database and not (args.candidate or candidate_context):
        print(
            "error: provide exactly one of --candidate or --candidate-context",
            file=sys.stderr,
        )
        return 2
    if same_database and args.context:
        print(
            "error: --context requires separate baseline and candidate databases; "
            "use --golden-context/--candidate-context for one shared --db",
            file=sys.stderr,
        )
        return 2

    for path in {golden_db, candidate_db}:
        if not os.path.exists(path):
            hint = (
                " Run 'dpk record' after recording a known-good run first."
                if path == golden_db
                else " Run code inside traced_run(...) first."
            )
            print(f"error: no such database: {path}.{hint}", file=sys.stderr)
            return 2

    opened = {}
    golden = None
    candidate = None
    try:
        for path in {golden_db, candidate_db}:
            try:
                opened[path] = SQLiteTraceStore(
                    AnyTraceableEvent, path, start_writer=False
                )
            except (sqlite3.Error, OSError) as exc:
                print(f"error: could not open database {path}: {exc}", file=sys.stderr)
                return 2
        golden_id = _select_run_id(
            opened[golden_db], args.golden, golden_context, "golden", golden_db
        )
        candidate_id = _select_run_id(
            opened[candidate_db],
            args.candidate,
            candidate_context,
            "candidate",
            candidate_db,
        )
        if golden_id is None or candidate_id is None:
            return 2
        golden = opened[golden_db].get_run(golden_id)
        candidate = opened[candidate_db].get_run(candidate_id)
    finally:
        for store in opened.values():
            store.close()

    not_found = []
    if golden is None:
        not_found.append(f"golden ({golden_db})")
    if candidate is None:
        not_found.append(f"candidate ({candidate_db})")
    if not_found:
        print(f"error: run not found: {', '.join(not_found)}", file=sys.stderr)
        return 2
    # Both are non-None here (each None appended to not_found above and returned). The
    # assert makes that invariant explicit so the gate never receives a None run.
    assert golden is not None and candidate is not None

    report = RegressionGate(
        profile=getattr(AlignmentProfile, args.profile),
        max_regression_level=RegressionLevel(args.max_level),
        allow_divergent_steps=args.allow_divergent,
    ).check(golden, candidate)

    if args.json:
        print(
            json.dumps(
                {
                    "passed": report.passed,
                    "regression_level": report.regression_level.value,
                    "strength": report.strength,
                    "max_regression_level": report.max_regression_level.value,
                    "allow_divergent_steps": report.allow_divergent_steps,
                    "fingerprint_match": report.fingerprint_match,
                    "golden_fingerprint": report.golden_fingerprint,
                    "candidate_fingerprint": report.candidate_fingerprint,
                    "steps_by_change": report.steps_by_change,
                    "reasoning": report.reasoning,
                    "summary": report.summary(),
                    "golden_run_id": str(golden.run_id),
                    "candidate_run_id": str(candidate.run_id),
                    "profile": args.profile,
                },
                indent=2,
            )
        )
    else:
        print(report.summary())

    if args.otlp_out:
        from .exporters import GateVerdict, verdict_to_otlp_json

        verdict = GateVerdict.from_report(
            report,
            golden_run_id=golden.run_id,
            candidate_run_id=candidate.run_id,
            profile=args.profile,
        )
        try:
            _write_text_atomic(
                args.otlp_out, json.dumps(verdict_to_otlp_json(verdict), indent=2) + "\n"
            )
        except OSError as exc:
            print(f"error: could not write {args.otlp_out}: {exc}", file=sys.stderr)
            return 2

    if not fail_on_regression:
        return 0
    return 0 if report.passed else 1


def _aliases_any(path, others) -> bool:
    """Whether ``path`` names the same file as any of ``others`` (symlinks, hard links)."""
    import os

    real = os.path.realpath(path)
    for other in others:
        if real == os.path.realpath(other):
            return True
        try:
            if os.path.exists(path) and os.path.exists(other) and os.path.samefile(
                path, other
            ):
                return True
        except OSError:
            continue
    return False


def _write_text_atomic(path, text) -> None:
    """Write ``text`` to ``path`` via a temporary file and an atomic rename."""
    import os
    import tempfile

    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".dpk-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
