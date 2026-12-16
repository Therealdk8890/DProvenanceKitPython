"""Headless CLI: gate runs in CI, inspect databases, and run the benchmark corpus.

Mirrors the Swift ``DProvenanceKitCLI``. Usage::

    dpk <init|record|compare|gate|demo|anomalies|runs|ui|ingest|export|sync|attest>
"""

from __future__ import annotations

import sys


_USAGE = (
    "Usage: dprovenancekit <repo|init|record|compare|gate|demo|anomalies|runs|ui|ingest|export|sync"
    "|attest|evaluate|diagnose|stability>"
)

_HELP = """DProvenanceKit — record, diff, and gate AI agent runs.

{usage}

Commands:
  repo       opt-in immutable reasoning history, branches, bundles, and verified gates
  init       scaffold a minimal local-first project, or bootstrap a golden
             baseline from existing traces (--from-otel / --from-langsmith)
  record     pin the latest recorded run as the local golden baseline
  compare    inspect the latest run against the baseline; always exit 0 on a diff
  gate       compare the latest run against the baseline; exit 1 on regression
  demo       run the installed end-to-end regression demo
  anomalies  run anomaly rules over recorded runs
  runs       list runs in a trace database
  ui         serve the local trace viewer (binds 127.0.0.1)
  ingest     import OpenTelemetry (OTLP JSON) traces as runs
  export     export runs as JSON
  sync       upload runs to DProvenanceKit Cloud
  attest     sign or verify a DPK-BINARY-V1 attestation JSON document
  evaluate   run the bundled benchmark corpus (default)
  diagnose   causal ranking of benchmark failure modes
  stability  benchmark determinism boundary check

Options:
  -h, --help       show this help
  -V, --version    show the installed package version

Run 'dprovenancekit <command> --help' for command options.""".format(usage=_USAGE)


def main(argv=None) -> int:
    if argv is None:
        argv = sys.argv[1:]

    if argv and argv[0] in ("--help", "-h", "help"):
        print(_HELP)
        return 0
    if argv and argv[0] in ("--version", "-V"):
        from . import __version__

        print(__version__)
        return 0

    if argv:
        command, args = argv[0], argv[1:]
        if command == "repo":
            from .repository_cli import main as repository_main

            return repository_main(args)
        if command == "demo":
            from .demo import main as demo_main

            return demo_main(args)
        if command in ("gate", "compare"):
            from .cli_gate import run_gate

            return run_gate(args, fail_on_regression=command == "gate")
        if command == "init":
            from .cli_init import run_init

            return run_init(args)
        if command == "record":
            from .cli_record import run_record

            return run_record(args)
        if command == "anomalies":
            from .cli_anomalies import run_anomalies

            return run_anomalies(args)
        if command == "runs":
            from .cli_runs import run_runs

            return run_runs(args)
        if command == "ui":
            from .cli_ui import run_ui

            return run_ui(args)
        if command == "ingest":
            from .cli_ingest import run_ingest

            return run_ingest(args)
        if command == "sync":
            from .cli_sync import run_sync

            return run_sync(args)
        if command == "export":
            from .cli_export import run_export

            return run_export(args)
        if command == "attest":
            from .cli_attest import run_attest

            return run_attest(args)

    mode = argv[0] if argv else "evaluate"
    if mode not in ("evaluate", "diagnose", "stability"):
        # A mistyped subcommand must fail loudly: this CLI gates CI builds, and a
        # typo that exits 0 would silently pass the pipeline forever.
        print(f"dprovenancekit: unknown command '{mode}'", file=sys.stderr)
        print(_USAGE, file=sys.stderr)
        return 2

    from .cli_benchmark import run_benchmark

    return run_benchmark(mode)


if __name__ == "__main__":
    raise SystemExit(main())
