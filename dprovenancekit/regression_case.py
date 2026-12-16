"""Pin and reproduce a recorded regression using the existing repository bundle format."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from .repository import ReasoningRepository

SCHEMA = "dpk.regression-case.v1"
ANSWER_SCHEMA = "dpk.regression-case.v2"
ANSWER_MODE = "exact-utf8-v1"
MAX_ANSWER_BYTES = 8_192
SHA256 = re.compile(r"[0-9a-f]{64}")


def _bounded_read(path: Path, limit: int, label: str) -> bytes:
    with path.open("rb") as handle:
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"{label} exceeds size limit")
    return raw


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()



def save_case(repo: ReasoningRepository, path: Path, baseline: str, failed: str,
              *, reviewed_export: bool, expected_answer: Path | None = None) -> dict:
    if not reviewed_export:
        raise ValueError("review the full export closure first and pass --reviewed-export")
    historical = repo.compare(baseline, failed, persist=False)
    if not _qualified(historical) or historical["outcome"] != "regressed":
        raise ValueError("a regression case requires a complete, valid, rejected comparison")
    if not historical["findings"]:
        raise ValueError("a regression case requires at least one finding")
    data = {
        "schema": SCHEMA,
        "baseline": historical["base"],
        "failed": historical["candidate"],
        "evaluation_id": historical["evaluation_id"],
        "policy": historical["policy"],
    }
    if expected_answer is not None:
        raw = _bounded_read(expected_answer, MAX_ANSWER_BYTES, "expected answer")
        raw.decode("utf-8")  # Do not silently accept another encoding.
        data["schema"] = ANSWER_SCHEMA
        data["answer_expectation"] = {"mode": ANSWER_MODE, "sha256": _digest(raw)}
    # Stage the potentially expensive export elsewhere. The destination must not exist.
    with TemporaryDirectory(prefix="dpk-case-") as tmp:
        bundle = Path(tmp) / "evidence.dpkbundle"
        repo.export_bundle(bundle, roots=[data["baseline"], data["failed"]], refs={})
        path.mkdir()
        try:
            with (path / "evidence.dpkbundle").open("xb") as handle:
                handle.write(bundle.read_bytes())
            # Write the manifest last; incomplete copies are not accepted by check.
            with (path / "case.json").open("x", encoding="utf-8") as handle:
                handle.write(json.dumps(data, indent=2, sort_keys=True) + "\n")
        except OSError as exc:
            raise ValueError(f"case export incomplete in {path}: {exc}") from exc
    return data


def _qualified(report: dict) -> bool:
    return (report["integrity_valid"] is True and report["capture_complete"] is True
            and report["evaluation_id"] is not None)


def _read_case(path: Path) -> dict:
    raw = _bounded_read(path / "case.json", 16_384, "case manifest")
    data = json.loads(raw, object_pairs_hook=_unique_pairs)
    common = {"schema", "baseline", "failed", "evaluation_id", "policy"}
    if not isinstance(data, dict) or not isinstance(data.get("policy"), dict):
        raise ValueError("invalid regression case manifest")
    if data.get("schema") == ANSWER_SCHEMA and set(data) == common | {"answer_expectation"}:
        rule = data["answer_expectation"]
        if (not isinstance(rule, dict) or set(rule) != {"mode", "sha256"}
                or rule["mode"] != ANSWER_MODE or not isinstance(rule["sha256"], str)
                or not SHA256.fullmatch(rule["sha256"])):
            raise ValueError("invalid regression case answer expectation")
    elif data.get("schema") != SCHEMA or set(data) != common:
        raise ValueError("invalid regression case manifest")
    for field in ("baseline", "failed", "evaluation_id"):
        if not isinstance(data[field], str) or not SHA256.fullmatch(data[field]):
            raise ValueError(f"invalid regression case {field}")
    return data


def check_case(path: Path) -> tuple[dict, dict]:
    data = _read_case(path)
    with TemporaryDirectory(prefix="dpk-case-") as tmp:
        with ReasoningRepository(Path(tmp) / "evidence.sqlite") as repo:
            repo.import_bundle(path / "evidence.dpkbundle")
            report = repo.compare(data["baseline"], data["failed"], policy=data["policy"], persist=False)
    if (not _qualified(report) or report["outcome"] != "regressed" or not report["findings"]
            or report["evaluation_id"] != data["evaluation_id"]):
        raise ValueError("saved regression did not reproduce the pinned evaluation")
    return data, report


def _answer_check(expectation: dict | None, path: Path | None, candidate_id: str) -> dict:
    if expectation is None:
        if path is None:
            return {"outcome": "not_configured"}
        return {"outcome": "invalid", "reason": "answer supplied but no expectation is pinned"}
    if path is None:
        return {"outcome": "invalid", "reason": "this case requires a candidate answer file"}
    try:
        raw = _bounded_read(path, 65_536, "candidate answer file")
        observation = json.loads(raw, object_pairs_hook=_unique_pairs)
        if (not isinstance(observation, dict) or set(observation) != {"candidate", "answer"}
                or not isinstance(observation["answer"], str)):
            raise ValueError("candidate answer file must contain candidate and answer strings")
        if observation["candidate"] != candidate_id:
            raise ValueError("answer file does not identify the gated candidate commit")
        answer = observation["answer"].encode("utf-8")
        if len(answer) > MAX_ANSWER_BYTES:
            raise ValueError("candidate answer exceeds size limit")
    except (OSError, ValueError, RecursionError) as exc:
        # JSON and filesystem exceptions can include content or local paths.
        if type(exc) is ValueError:
            return {"outcome": "invalid", "reason": str(exc)}
        return {"outcome": "invalid", "reason": "unreadable or malformed candidate answer file"}
    matches = _digest(answer) == expectation["sha256"]
    return {"outcome": "match" if matches else "mismatch", "mode": ANSWER_MODE}


def gate_case(repo: ReasoningRepository, path: Path, candidate: str,
              *, answer_file: Path | None = None) -> tuple[dict, int]:
    data, _ = check_case(path)
    report = repo.compare(data["baseline"], candidate, policy=data["policy"], persist=False)
    if not _qualified(report) or report["outcome"] not in ("accepted", "regressed"):
        return {**report, "case_outcome": "invalid", "answer_check": {"outcome": "not_evaluated"}}, 2
    answer = _answer_check(data.get("answer_expectation"), answer_file, report["candidate"])
    if answer["outcome"] == "invalid":
        outcome, code = "invalid", 2
    elif report["outcome"] == "regressed" or answer["outcome"] == "mismatch":
        outcome, code = "regressed", 1
    else:
        outcome, code = "accepted", 0
    return {**report, "case_outcome": outcome, "answer_check": answer}, code
