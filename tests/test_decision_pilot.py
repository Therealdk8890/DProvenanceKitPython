"""The replay contract is testable without either optional framework."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import pytest

from dprovenancekit import AnyTraceableEvent, SQLiteTraceStore
from dprovenancekit.instrument import record_event, traced_run
from examples.decision_pilot import replay


@pytest.fixture
def dataset(tmp_path):
    db = tmp_path / "runs.sqlite"
    with SQLiteTraceStore(AnyTraceableEvent, str(db)) as store:
        ids = []
        for _ in range(3):
            with traced_run(store=store, context_id="sensitive-context") as run:
                record_event("private-step", {"value": "sensitive-data"})
                ids.append(str(run.run_id))
    cases = [
        {
            "id": f"pair-{i}",
            "framework": "manual",
            "workflow": "trial",
            "scenario": "repeat",
            "split": "dev",
            "label": "benign",
            "coverage": "reviewed",
            "golden": ids[0],
            "candidate": candidate,
        }
        for i, candidate in enumerate(ids[1:])
    ]
    labels = tmp_path / "labels.json"
    labels.write_text(
        json.dumps({"schema": "dpk-pilot/v1", "source": "consented", "cases": cases}),
        encoding="utf-8",
    )
    return db, labels


def test_repeatable_read_only_replay_without_trace_values(dataset):
    db, labels = dataset
    before = replay.digest(db)
    report = replay.benchmark(db, labels)
    assert report == replay.benchmark(db, labels)
    assert before == report["db_sha256"] == replay.digest(db)
    overall = report["groups"][0]["overall"]
    assert overall["strict"]["tn"] == 2
    assert overall["strict"]["fnr"] == {"n": 0, "of": 0, "rate": None}
    encoded = json.dumps(report)
    for private in (
        "private-step",
        "sensitive-context",
        "sensitive-data",
        json.loads(labels.read_bytes())["cases"][0]["candidate"],
    ):
        assert private not in encoded


@pytest.mark.parametrize("problem", ["duplicate", "leak", "reuse", "unexpected", "invalid"])
def test_bad_manifests_rejected(dataset, problem):
    _, labels = dataset
    data = json.loads(labels.read_bytes())
    first, second = data["cases"]
    if problem == "duplicate":
        second["candidate"] = first["candidate"]
    elif problem == "leak":
        second["split"] = "holdout"  # Same baseline in both sets.
    elif problem == "reuse":
        second["golden"] = first["candidate"]
    elif problem == "unexpected":
        second["prompt"] = "private"
    else:
        second["label"] = "pass"
    with pytest.raises(ValueError):
        replay.validate(data)


@pytest.mark.parametrize("damage", ["undecodable", "unsealed", "dropped", "gap", "missing"])
def test_incomplete_capture_never_counted_as_a_gate_result(dataset, damage):
    db, labels = dataset
    data = json.loads(labels.read_bytes())
    row = data["cases"][0]
    rid = row["candidate"]
    with closing(sqlite3.connect(db)) as connection, connection:
        if damage == "undecodable":
            connection.execute(
                "UPDATE trace_events SET payload=? WHERE run_id=?", (b"bad json", rid)
            )
        elif damage == "gap":
            connection.execute("UPDATE trace_events SET sequence=3 WHERE run_id=?", (rid,))
        elif damage == "missing":
            row["candidate"] = str(uuid4())
            labels.write_text(json.dumps(data), encoding="utf-8")
        else:
            raw = connection.execute(
                "SELECT quality_json FROM run_capture WHERE run_id=?", (rid,)
            ).fetchone()[0]
            quality = json.loads(raw)
            if damage == "unsealed":
                quality["sealed"] = False
            else:
                quality["dropped_events"] = 1
            connection.execute(
                "UPDATE run_capture SET quality_json=? WHERE run_id=?", (json.dumps(quality), rid)
            )
    report = replay.benchmark(db, labels)
    assert report["groups"][0]["overall"]["scored"] == 1
    excluded = report["cases"][0]
    assert excluded["excluded"]
    assert not (set(replay.POLICIES) & excluded.keys())


def test_reject_snapshot_with_outstanding_writes(dataset):
    db, labels = dataset
    Path(str(db) + "-wal").write_bytes(b"pending")
    with pytest.raises(ValueError, match="checkpointed"):
        replay.benchmark(db, labels)


def test_cli_reports_empty_group_and_refuses_overwrite(dataset, tmp_path, monkeypatch):
    db, labels = dataset
    data = json.loads(labels.read_bytes())
    data["cases"][0]["label"] = "uncertain"
    data["cases"][1]["coverage"] = "unknown"
    labels.write_text(json.dumps(data), encoding="utf-8")
    out = tmp_path / "report.json"
    monkeypatch.setattr(sys, "argv", ["replay", str(db), str(labels), str(out)])
    assert replay.main() == 3
    before = out.read_bytes()
    assert json.loads(before)["groups"][0]["overall"]["excluded"] == 2
    assert replay.main() == 2
    assert out.read_bytes() == before


def test_langchain_decision_pilot(tmp_path):
    pytest.importorskip("langchain_core")
    # Isolate the real framework's tracing configuration from the rest of pytest.
    directory = tmp_path / "pilot"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "examples.decision_pilot.capture",
            str(directory),
            "--framework",
            "langchain",
        ],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
        timeout=60,
    )
    report = replay.benchmark(directory / "runs.sqlite", directory / "labels.json")
    assert report["source"] == "synthetic"
    adapter, decisions = report["groups"]
    for group in report["groups"]:
        assert group["overall"]["scored"] == 7
        assert group["overall"]["excluded"] == 2
        assert group["by_scenario"]["partial"]["excluded"] == 1
        assert group["by_scenario"]["unreviewed"]["excluded"] == 1
    assert adapter["by_scenario"]["ignored-denial"]["strict"]["fn"] == 1
    assert adapter["by_scenario"]["extra-log"]["strict"]["fp"] == 1
    assert adapter["overall"]["severity_only"]["fn"] == 5
    assert decisions["overall"]["strict"]["tp"] == 5
    assert decisions["overall"]["strict"]["tn"] == 2
    assert decisions["by_scenario"]["double-approve"]["severity_only"]["fn"] == 1
