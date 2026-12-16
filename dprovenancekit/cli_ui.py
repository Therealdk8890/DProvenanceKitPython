"""Implementation of the ui command."""

from __future__ import annotations

def run_ui(argv) -> int:
    """``dprovenancekit ui`` — run local trace visualization."""
    import argparse
    from .ui_server import run_ui_server

    ap = argparse.ArgumentParser(
        prog="dprovenancekit ui", description="Start local trace visualization UI."
    )
    ap.add_argument("--db", help="path to one SQLite trace database (single-source mode)")
    ap.add_argument("--repo", help="path to an immutable reasoning repository (read-only history mode)")
    ap.add_argument(
        "--source",
        action="append",
        metavar="ID=LABEL=PATH",
        help=(
            "add a local trace database source; repeat for multiple sources, e.g. "
            "--source prod=Production=/data/prod.sqlite"
        ),
    )
    ap.add_argument(
        "--port", type=int, default=8080, help="port to listen on (default: 8080)"
    )
    ap.add_argument(
        "--allow-host",
        action="append",
        dest="allowed_hosts",
        help=(
            "explicitly allow a Host hostname (repeatable); useful with a container "
            "binding to 0.0.0.0 while the host port is published only on loopback"
        ),
    )
    ap.add_argument(
        "--host",
        default="127.0.0.1",
        help="interface to bind (default: 127.0.0.1; use 0.0.0.0 to expose on the "
        "network — trace databases hold prompts and outputs, so only do this "
        "deliberately)",
    )
    args = ap.parse_args(argv)

    if sum(bool(value) for value in (args.db, args.source, args.repo)) > 1:
        ap.error("--db, --source, and --repo cannot be combined")
    if not args.db and not args.source and not args.repo:
        ap.error("provide --db, --repo, or at least one --source")
    if args.repo:
        run_ui_server(None, args.port, host=args.host, allowed_hosts=args.allowed_hosts, repository_path=args.repo)
    elif args.source:
        sources = []
        for item in args.source:
            parts = item.split("=", 2)
            if len(parts) != 3:
                ap.error(f"invalid --source {item!r}; expected ID=LABEL=PATH")
            source_id, label, path = parts
            sources.append({"source_id": source_id, "label": label, "db_path": path})
        run_ui_server(None, args.port, host=args.host, sources=sources, allowed_hosts=args.allowed_hosts)
    else:
        run_ui_server(args.db, args.port, host=args.host, allowed_hosts=args.allowed_hosts)
    return 0
