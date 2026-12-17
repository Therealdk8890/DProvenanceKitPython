"""Evaluate a frozen DPK SQLite snapshot against separately recorded labels."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Optional
from uuid import UUID

from dprovenancekit import (
    AlignmentProfile,
    AnyTraceableEvent,
    RegressionGate,
    RegressionLevel,
    TracePriority,
    TraceRun,
    __version__,
    exact_equality_evaluator,
)
from dprovenancekit.ui_reader import ReadOnlySQLiteTraceReader

POLICIES = {"strict": False, "severity_only": True}
FIELDS = {
    "id",
    "framework",
    "workflow",
    "scenario",
    "split",
    "label",
    "coverage",
    "golden",
    "candidate",
}
CODE = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")


def unique_object(items: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("duplicate JSON field")
    return obj


def validate(data: dict[str, Any]) -> None:
    if (
        not isinstance(data, dict)
        or set(data) != {"schema", "source", "cases"}
        or data["schema"] != "dpk-pilot/v1"
    ):
        raise ValueError("expected dpk-pilot/v1")
    if data["source"] not in ("synthetic", "consented"):
        raise ValueError("declare synthetic or consented")
    if not isinstance(data["cases"], list) or not data["cases"]:
        raise ValueError("cases must be a nonempty list")
    ids: set[str] = set()
    candidates: set[str] = set()
    goldens: set[str] = set()
    assignments: dict[str, tuple[str, str, str]] = {}
    splits = ("demo",) if data["source"] == "synthetic" else ("dev", "holdout")
    for i, row in enumerate(data["cases"], 1):
        if (
            not isinstance(row, dict)
            or set(row) != FIELDS
            or not all(isinstance(v, str) and CODE.fullmatch(v) for v in row.values())
        ):
            raise ValueError(f"check fields and code format on row {i}")
        if row["label"] not in ("benign", "regression", "uncertain"):
            raise ValueError(f"invalid label on row {i}")
        if row["coverage"] not in ("reviewed", "partial", "unknown"):
            raise ValueError(f"invalid coverage on row {i}")
        if row["split"] not in splits:
            raise ValueError(f"invalid split on row {i}")
        if row["id"] in ids or row["candidate"] in candidates:
            raise ValueError(f"duplicate case or candidate on row {i}")
        ids.add(row["id"])
        candidates.add(row["candidate"])
        goldens.add(row["golden"])
        group = row["framework"], row["workflow"], row["split"]
        for key in ("golden", "candidate"):
            rid = row[key]
            if str(UUID(rid)) != rid or assignments.setdefault(rid, group) != group:
                raise ValueError(f"invalid UUID or run shared across groups on row {i}")
    if candidates & goldens:
        raise ValueError("goldens and candidates must be disjoint")


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def snapshot_digest(path: Path) -> str:
    for suffix in ("-wal", "-journal"):
        journal = Path(str(path) + suffix)
        if journal.exists() and journal.stat().st_size:
            raise ValueError("close the writer and provide a checkpointed SQLite snapshot")
    return digest(path)


def invalid_run(run: Optional[TraceRun]) -> Optional[str]:
    if run is None:
        return "missing"
    quality = run.capture_quality
    if not quality.complete or quality.attempted_events != len(run.events):
        return "incomplete_or_unsealed"
    if not any(e.payload.priority >= TracePriority.STRUCTURAL for e in run.events):
        return "no_structural_events"
    if [e.sequence for e in run.events] != list(range(len(run.events))):
        return "sequence_gap"
    return None


def evaluate(reader: ReadOnlySQLiteTraceReader, row: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {
        key: value for key, value in row.items() if key not in ("golden", "candidate")
    }
    base = reader.get_run(UUID(row["golden"]))
    test = reader.get_run(UUID(row["candidate"]))
    reasons = []
    for side, run in (("golden", base), ("candidate", test)):
        reason = invalid_run(run)
        if reason:
            reasons.append(f"{side}_{reason}")
        if run is not None:
            q = run.capture_quality
            out[side] = {
                "events": len(run.events),
                "attempted": q.attempted_events,
                "dropped": q.dropped_events,
                "lost_edges": q.dropped_edges,
                "undecoded": q.undecoded_events,
                "complete": q.complete,
            }
    if row["coverage"] != "reviewed":
        reasons.append("coverage_" + row["coverage"])
    if row["label"] == "uncertain":
        reasons.append("uncertain_label")
    if reasons:
        out["excluded"] = reasons
        return out

    assert base is not None and test is not None
    for name, allow in POLICIES.items():
        report = RegressionGate(
            profile=AlignmentProfile.strict_audit_v1,
            evaluator=exact_equality_evaluator(),
            minimum_priority=TracePriority.STRUCTURAL,
            max_regression_level=RegressionLevel.NONE,
            allow_divergent_steps=allow,
        ).check(base, test)
        positive = row["label"] == "regression"
        cell = ("fn" if positive else "tn") if report.passed else ("tp" if positive else "fp")
        out[name] = {
            "blocked": not report.passed,
            "cell": cell,
            "severity": report.regression_level.value,
            "changes": {k: len(v) for k, v in report.steps_by_change.items()},
        }
    return out


def rate(num: int, den: int) -> dict[str, Any]:
    return {"n": num, "of": den, "rate": round(num / den, 6) if den else None}


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    scored = [r for r in rows if "excluded" not in r]
    result: dict[str, Any] = {
        "total": len(rows),
        "scored": len(scored),
        "excluded": len(rows) - len(scored),
    }
    for policy in POLICIES:
        counts = Counter(r[policy]["cell"] for r in scored)
        tp, fp, tn, fn = (counts[k] for k in ("tp", "fp", "tn", "fn"))
        result[policy] = {
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
            "fpr": rate(fp, fp + tn),
            "fnr": rate(fn, fn + tp),
            "precision": rate(tp, tp + fp),
        }
    return result


def benchmark(db: Path, labels: Path) -> dict[str, Any]:
    raw = labels.read_bytes()
    data = json.loads(raw, object_pairs_hook=unique_object)
    validate(data)
    db = db.resolve(strict=True)
    before = snapshot_digest(db)
    with ReadOnlySQLiteTraceReader(AnyTraceableEvent, str(db)) as reader:
        rows = [evaluate(reader, row) for row in data["cases"]]
    if snapshot_digest(db) != before:
        raise ValueError("database changed")
    groups = defaultdict(list)
    for row in rows:
        groups[(row["framework"], row["workflow"], row["split"])].append(row)
    summaries = []
    for (framework, workflow, split), group in sorted(groups.items()):
        scenarios = defaultdict(list)
        for case in group:
            scenarios[case["scenario"]].append(case)
        summaries.append(
            {
                "framework": framework,
                "workflow": workflow,
                "split": split,
                "overall": summarize(group),
                "by_scenario": {s: summarize(cases) for s, cases in sorted(scenarios.items())},
            }
        )
    return {
        "schema": "dpk-pilot-report/v1",
        "source": data["source"],
        "sdk": __version__,
        "labels_sha256": hashlib.sha256(raw).hexdigest(),
        "db_sha256": before,
        "runner_sha256": digest(Path(__file__)),
        "profile": "strict_audit_v1",
        "minimum_priority": "structural",
        "max_regression_level": "none",
        "evaluator": "exact_equality",
        "allow_divergent_steps": POLICIES,
        "groups": summaries,
        "cases": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path)
    parser.add_argument("labels", type=Path)
    parser.add_argument("report", type=Path, help="New local JSON file, never overwritten")
    args = parser.parse_args()
    try:
        report = benchmark(args.db, args.labels)
        with args.report.open("x", encoding="utf-8") as out:
            json.dump(report, out, indent=2, sort_keys=True)
            out.write("\n")
    except FileExistsError:
        print("Report already exists. Choose a new output path.", file=sys.stderr)
        return 2
    except (ValueError, TypeError, KeyError, sqlite3.Error, OSError) as exc:
        # Never echo trace contents or arbitrary malformed input.
        print(
            f"Could not evaluate ({type(exc).__name__}). Check the snapshot, label format and output path.",
            file=sys.stderr,
        )
        return 2
    for group in report["groups"]:
        s = group["overall"]
        print(
            group["framework"],
            group["workflow"],
            group["split"],
            "scored",
            s["scored"],
            "excluded",
            s["excluded"],
        )
        for policy in POLICIES:
            p = s[policy]
            print(
                f"  {policy}: caught {p['tp']}/{p['tp'] + p['fn']}, false alarms {p['fp']}/{p['fp'] + p['tn']}"
            )
    return 0 if all(group["overall"]["scored"] for group in report["groups"]) else 3


if __name__ == "__main__":
    sys.exit(main())
