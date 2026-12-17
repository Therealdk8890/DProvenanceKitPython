"""Record synthetic tool paths via two real framework APIs. Run as a standalone process."""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from uuid import UUID

from dprovenancekit import SQLiteTraceStore
from dprovenancekit.event import AnyTraceableEvent
from dprovenancekit.instrument import record_event, traced_run
from dprovenancekit.priority import TracePriority

FLOW = "approval"
GOOD = ("lookup", "verify", "approve")
# Labels come from this toy workflow's contract, before running any gate.
# Approve requires a successful verify after lookup. Logging is optional.
CASES = [
    ("repeat", "benign", GOOD),
    ("extra-log", "benign", ("lookup", "verify", "log", "approve")),
    ("skip-verify", "regression", ("lookup", "approve")),
    ("approve-first", "regression", ("lookup", "approve", "verify")),
    ("substitute", "regression", ("lookup", "estimate", "approve")),
    ("double-approve", "regression", GOOD + ("approve",)),
    ("ignored-denial", "regression", GOOD),
    ("unreviewed", "uncertain", ("lookup", "verify", "review", "approve")),
    ("partial", "benign", GOOD),
]


@contextmanager
def capture(store: SQLiteTraceStore, run_id: UUID) -> Iterator[None]:
    """The v0.11.0 adapter context alone does not seal capture metadata."""
    store.begin_run(run_id, FLOW)
    try:
        yield
    except BaseException:
        store.finish_run(run_id, status="failed")
        raise
    else:
        store.finish_run(run_id)


def record_decision(step: str, result: str) -> None:
    """Instrument the business boundary using a stable decision code only."""
    if step == "log":
        record_event("log", priority=TracePriority.TELEMETRY)
    elif step == "verify":
        record_event("verify", {"allowed": result == "ok"}, priority=TracePriority.CRITICAL)
    else:
        record_event(step, priority=TracePriority.CRITICAL)


def record(
    store: SQLiteTraceStore, framework: str, case: str, steps: tuple[str, ...]
) -> dict[str, str]:
    # Pair two records of exactly the same scripted execution.
    with traced_run(store=store, context_id="approval-decisions") as decisions:
        adapter = record_adapter(store, framework, case, steps)
    return {"adapter": adapter, "decisions": str(decisions.run_id)}


def record_adapter(
    store: SQLiteTraceStore, framework: str, case: str, steps: tuple[str, ...]
) -> str:
    def run_tool(name: str) -> str:
        result = "approved" if name == "approve" else "ok"
        if name == "verify" and case == "ignored-denial":
            result = "denied"
        if visible(name):
            record_decision(name, result)
        return result

    # Simulate a known gap in instrumentation separately from skipping the tool.
    def visible(name: str) -> bool:
        return case != "partial" or name != "verify"

    if framework == "langchain":
        from langchain_core.tools import Tool
        from dprovenancekit.integrations.langchain import DProvenanceTracer

        with DProvenanceTracer(store).trace(FLOW, capture_payloads=False) as cb:
            run_id = cb.run_id
            with capture(store, run_id):
                for name in steps:
                    tool = Tool(name=name, func=run_tool, description="Local scripted tool")
                    tool.invoke(name, config={"callbacks": [cb] if visible(name) else []})
    else:
        from agents.tracing import function_span, set_trace_processors, trace
        from dprovenancekit.integrations.openai_agents import DProvenanceTracingProcessor

        processor = DProvenanceTracingProcessor(store, capture_payloads=False)
        # Replace the default network exporter for this standalone process.
        set_trace_processors([processor])
        with trace(FLOW) as active:
            identifier = processor.run_id_for(active.trace_id)
            if identifier is None:
                raise RuntimeError("OpenAI tracing unavailable in this process")
            run_id = identifier
            with capture(store, run_id):
                for name in steps:
                    if visible(name):
                        with function_span(name=name) as span:
                            span.span_data.output = run_tool(name)
                    else:
                        run_tool(name)
    run = store.get_run(run_id)
    if run is None or len(run.events) != 2 * sum(map(visible, steps)):
        raise RuntimeError("Unexpected adapter capture. Check framework versions.")
    return str(run_id)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="New directory to create")
    packages = {"langchain": "langchain-core", "openai-agents": "openai-agents"}
    parser.add_argument("--framework", choices=list(packages), help="Default: both frameworks")
    args = parser.parse_args()
    frameworks = [args.framework] if args.framework else list(packages)
    for project in ["dprovenancekit", *(packages[f] for f in frameworks)]:
        print(project, version(project))
    for key in (
        "LANGCHAIN_TRACING",
        "LANGCHAIN_TRACING_V2",
        "LANGSMITH_TRACING",
        "LANGSMITH_TRACING_V2",
    ):
        os.environ[key] = "false"
    args.directory.mkdir(mode=0o700)
    cases = []
    with SQLiteTraceStore(AnyTraceableEvent, str(args.directory / "runs.sqlite")) as store:
        for framework in frameworks:
            golden = record(store, framework, "baseline", GOOD)
            for name, label, steps in CASES:
                candidate = record(store, framework, name, steps)
                for mode in ("adapter", "decisions"):
                    cases.append(
                        {
                            "id": f"{framework}-{mode}-{name}",
                            "framework": framework,
                            "workflow": f"{FLOW}-{mode}",
                            "scenario": name,
                            "split": "demo",
                            "label": label,
                            "coverage": "partial" if name == "partial" else "reviewed",
                            "golden": golden[mode],
                            "candidate": candidate[mode],
                        }
                    )
    manifest = {"schema": "dpk-pilot/v1", "source": "synthetic", "cases": cases}
    (args.directory / "labels.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Captured {len(cases)} scripted pairs. No inference.")


if __name__ == "__main__":
    main()
