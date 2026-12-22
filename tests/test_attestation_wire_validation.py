"""Strict malformed-wire tests for the DPK-BINARY-V1 attestation document."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

pytest.importorskip("cryptography")

from dprovenancekit.attestation import (  # noqa: E402
    TraceAttestationDocument,
    TraceAttestationVerificationFailure,
)
from dprovenancekit.cli import main  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "attestation-v1.json"


@pytest.fixture
def wire():
    return copy.deepcopy(TraceAttestationDocument.decode_json(FIXTURE.read_bytes()).to_wire())


@pytest.mark.parametrize("edges", [None, "[]", {}])
def test_edges_must_be_present_as_array(wire, edges):
    wire["trace"]["edges"] = edges
    with pytest.raises((KeyError, ValueError, TypeError)):
        TraceAttestationDocument.from_wire(wire)


def test_missing_edges_is_rejected(wire):
    del wire["trace"]["edges"]
    with pytest.raises(KeyError):
        TraceAttestationDocument.from_wire(wire)


@pytest.mark.parametrize(
    ("section", "field"),
    [
        ("trace", "events.0.schemaVersion"),
        ("trace", "events.0.sequence"),
        ("trace", "events.0.priority"),
        ("trace", "events.0.timestampUnixMicroseconds"),
        ("attestation", "version"),
        ("attestation", "eventCount"),
        ("attestation", "edgeCount"),
        ("attestation", "issuedAtUnixMicroseconds"),
    ],
)
@pytest.mark.parametrize("bad_value", [True, "1"])
def test_integer_fields_reject_boolean_and_numeric_string(wire, section, field, bad_value):
    target = wire[section]
    for part in field.split("."):
        if part.isdigit():
            target = target[int(part)]
        elif part != field.split(".")[-1]:
            target = target[part]
        else:
            target[part] = bad_value
    with pytest.raises(ValueError, match="must be an integer"):
        TraceAttestationDocument.from_wire(wire)


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_document_json_rejects_nonstandard_numeric_constants(constant):
    data = ('{"unexpected":' + constant + '}').encode()
    with pytest.raises(ValueError, match="non-standard JSON numeric constant"):
        TraceAttestationDocument.decode_json(data)


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_payload_validation_rejects_nonstandard_numeric_constants(wire, constant):
    wire["trace"]["events"][0]["payloadJSON"] = '{"value":' + constant + '}'
    result = TraceAttestationDocument.from_wire(wire).verify()
    assert not result.is_valid
    assert result.failure == TraceAttestationVerificationFailure.INVALID_PAYLOAD_JSON


def test_trace_digest_requires_lowercase_hex(wire):
    wire["attestation"]["traceDigest"] = wire["attestation"]["traceDigest"].upper()
    result = TraceAttestationDocument.from_wire(wire).verify()
    assert not result.is_valid
    assert result.failure == TraceAttestationVerificationFailure.MALFORMED_DIGEST


TEXT_FIELDS = [
    ("trace", "contextID"),
    ("trace", "events", 0, "contextID"),
    ("trace", "events", 0, "engineName"),
    ("trace", "events", 0, "spanID"),
    ("trace", "events", 0, "parentSpanID"),
    ("trace", "events", 0, "typeIdentifier"),
    ("trace", "events", 0, "payloadJSON"),
    ("attestation", "algorithm"),
    ("attestation", "canonicalization"),
    ("attestation", "contextID"),
    ("attestation", "traceDigest"),
    ("attestation", "keyID"),
    ("attestation", "publicKeyBase64"),
    ("attestation", "signatureBase64"),
]


def _set(wire, path, value):
    target = wire
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value


@pytest.mark.parametrize("path", TEXT_FIELDS, ids=lambda path: ".".join(map(str, path)))
@pytest.mark.parametrize("bad_value", [5, True, ["text"], {"a": "text"}])
def test_text_fields_reject_other_json_types(wire, path, bad_value):
    _set(wire, path, bad_value)
    with pytest.raises(ValueError, match=f"{path[-1]} must be"):
        TraceAttestationDocument.from_wire(wire)


@pytest.mark.parametrize("path", TEXT_FIELDS, ids=lambda path: ".".join(map(str, path)))
def test_text_fields_reject_unpaired_surrogates(wire, path):
    """JSON can escape a lone surrogate, but the canonical bytes are UTF-8 and cannot hold one."""
    _set(wire, path, "\ud800")
    with pytest.raises(ValueError, match=f"{path[-1]} must be"):
        TraceAttestationDocument.decode_json(json.dumps(wire))


@pytest.mark.parametrize("field", ["spanID", "parentSpanID"])
def test_optional_span_ids_may_be_null(wire, field):
    wire["trace"]["events"][0][field] = None
    event = TraceAttestationDocument.from_wire(wire).trace.events[0]
    assert (event.span_id if field == "spanID" else event.parent_span_id) is None


@pytest.mark.parametrize("bad_value", [5, "\ud800"])
def test_cli_reports_malformed_text_without_a_traceback(wire, tmp_path, capsys, bad_value):
    _set(wire, ("trace", "events", 0, "engineName"), bad_value)
    path = tmp_path / "malformed.json"
    path.write_text(json.dumps(wire), encoding="utf-8")

    assert main(["attest", "verify", "--in", str(path)]) == 2
    assert "failed to decode attestation: engineName must be" in capsys.readouterr().err

    out = tmp_path / "signed.json"
    assert main(["attest", "sign", "--in", str(path), "--out", str(out)]) == 2
    assert "invalid trace: engineName must be" in capsys.readouterr().err
    assert not out.exists()
