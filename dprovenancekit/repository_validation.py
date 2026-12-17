"""Validate repository objects, graph integrity and bundle structure."""

from __future__ import annotations

import hashlib
import json
import re
import struct
from decimal import Decimal
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set

from .repository_codec import MAX_OBJECT_BYTES, RepositoryFormatError

MAX_BUNDLE_OBJECTS = 10000
_ID = re.compile(r"^[0-9a-f]{64}$")


def _is_id(value: Any) -> bool:
    return isinstance(value, str) and bool(_ID.fullmatch(value))


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RepositoryFormatError(message)


def _json_object_pairs(pairs: Sequence[Any]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise RepositoryFormatError("duplicate JSON key")
        result[key] = value
    return result


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def _validate_zip_layout(raw: bytes) -> None:
    """Accept the small stored-ZIP subset independently readable by every SDK."""
    if len(raw) < 22:
        raise RepositoryFormatError("truncated ZIP")
    end = struct.unpack("<4s4H2IH", raw[-22:])
    if end[0] != b"PK\x05\x06" or end[1] or end[2] or end[3] != end[4] or end[7]:
        raise RepositoryFormatError("ZIP comments, spanning and ZIP64 are unsupported")
    count, central_size, central_start = end[4], end[5], end[6]
    if count > MAX_BUNDLE_OBJECTS + 1 or central_start + central_size != len(raw) - 22:
        raise RepositoryFormatError("invalid ZIP central directory")
    local = {}
    position = 0
    while position < central_start:
        if position + 30 > central_start:
            raise RepositoryFormatError("truncated ZIP local header")
        h = struct.unpack("<4s5H3I2H", raw[position:position + 30])
        if h[0] != b"PK\x03\x04" or h[1] > 20 or h[2] & ~0x800 or h[3] or h[10] or h[7] != h[8]:
            raise RepositoryFormatError("unsupported ZIP local feature")
        name_start = position + 30
        name_end = name_start + h[9]
        data_end = name_end + h[7]
        if data_end > central_start or h[7] > MAX_OBJECT_BYTES:
            raise RepositoryFormatError("invalid ZIP entry bounds")
        name = raw[name_start:name_end]
        if name in local:
            raise RepositoryFormatError("duplicate ZIP entry")
        local[name] = (position, h[2], h[6], h[7], h[8])
        position = data_end
    if position != central_start or len(local) != count:
        raise RepositoryFormatError("ZIP local entry count mismatch")
    seen = set()
    for _ in range(count):
        if position + 46 > len(raw) - 22:
            raise RepositoryFormatError("truncated ZIP central header")
        h = struct.unpack("<4s6H3I5H2I", raw[position:position + 46])
        if h[0] != b"PK\x01\x02" or h[2] > 20 or h[3] & ~0x800 or h[4] or h[11] or h[12] or h[13]:
            raise RepositoryFormatError("unsupported ZIP central feature")
        name = raw[position + 46:position + 46 + h[10]]
        if name in seen or local.get(name) != (h[16], h[3], h[7], h[8], h[9]):
            raise RepositoryFormatError("ZIP local/central entry mismatch")
        seen.add(name)
        position += 46 + h[10]
    if position != len(raw) - 22:
        raise RepositoryFormatError("trailing ZIP directory bytes")


def _verify_signature_payload(payload: Mapping[str, Any]) -> bool:
    from .attestation import _require_crypto

    _require_crypto()
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec

    try:
        key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), payload["public_key"])
        key.verify(payload["signature"], b"DPK-REPOSITORY-SIGNATURE-V1\x00" + bytes.fromhex(payload["subject"]),
                   ec.ECDSA(hashes.SHA256()))
        return True
    except (ValueError, InvalidSignature):
        return False


def _payload_signature(raw: bytes) -> str:
    """JSON value equality with exact decimal numbers and duplicate-key rejection."""
    def invalid(value: str) -> Any:
        raise RepositoryFormatError("non-finite JSON number")

    parsed = json.loads(raw.decode("utf-8"), parse_float=Decimal, parse_int=Decimal,
                        parse_constant=invalid, object_pairs_hook=_json_object_pairs)

    def render(value: Any, depth: int = 0) -> str:
        if depth > 64:
            raise RepositoryFormatError("payload nesting limit exceeded")
        if value is None:
            return "null"
        if type(value) is bool:
            return "true" if value else "false"
        if isinstance(value, Decimal):
            if not value.is_finite() or abs(value.adjusted()) > 1000:
                raise RepositoryFormatError("payload number outside normalizer limits")
            if not value:
                return "0"
            text = format(value, "f")
            return text.rstrip("0").rstrip(".") if "." in text else text
        if isinstance(value, str):
            return json.dumps(value, ensure_ascii=False)
        if isinstance(value, list):
            return "[" + ",".join(render(v, depth + 1) for v in value) + "]"
        if isinstance(value, dict):
            return "{" + ",".join(
                json.dumps(k, ensure_ascii=False) + ":" + render(value[k], depth + 1)
                for k in sorted(value, key=lambda x: x.encode("utf-8"))
            ) + "}"
        raise RepositoryFormatError("unsupported JSON payload")

    return hashlib.sha256(render(parsed).encode("utf-8")).hexdigest()


def _graph_health(events: Sequence[Mapping[str, Any]], edges: Sequence[Mapping[str, Any]],
                  run_id: str) -> Dict[str, Any]:
    reasons: Set[str] = set()
    ids = [str(event.get("id", "")) for event in events]
    sequences = [event.get("sequence") for event in events]
    if len(set(ids)) != len(ids):
        reasons.add("DUPLICATE_EVENT_ID")
    if sequences != list(range(len(events))):
        reasons.add("SEQUENCE_GAP_OR_DUPLICATE")
    if any(event.get("run_id") != run_id for event in events):
        reasons.add("MIXED_RUN_EVENTS")
    parents: Dict[str, Optional[str]] = {}
    for event in events:
        span, parent = event.get("span_id"), event.get("parent_span_id")
        if span is not None:
            if span in parents and parents[span] != parent:
                reasons.add("INCONSISTENT_SPAN_PARENT")
            parents[span] = parent
        elif parent is not None:
            reasons.add("PARENT_WITHOUT_SPAN")
    resolved_spans: Set[str] = set()
    for span in parents:
        if span in resolved_spans:
            continue
        seen: Set[str] = set()
        current: Optional[str] = span
        while current is not None and current not in resolved_spans:
            if current in seen:
                reasons.add("SPAN_CYCLE")
                break
            seen.add(current)
            if current not in parents:
                reasons.add("MISSING_PARENT_SPAN")
                break
            current = parents[current]
        resolved_spans.update(seen)
    id_set = set(ids)
    adjacency: Dict[str, List[str]] = {}
    seen_edges: Set[Any] = set()
    for edge in edges:
        source, target, kind = str(edge.get("source_id", "")), str(edge.get("target_id", "")), edge.get("type")
        key = (source, target, kind)
        if key in seen_edges:
            reasons.add("DUPLICATE_EDGE")
        seen_edges.add(key)
        if source not in id_set or target not in id_set:
            reasons.add("EXTERNAL_OR_MISSING_EDGE_ENDPOINT")
        if source == target:
            reasons.add("SELF_EDGE")
        adjacency.setdefault(source, []).append(target)
    # Iterative DFS avoids Python recursion dependence on trace size.
    visited: Set[str] = set()
    active: Set[str] = set()
    for start in id_set:
        if start in visited:
            continue
        stack = [(start, False)]
        while stack:
            node, exiting = stack.pop()
            if exiting:
                active.discard(node)
                visited.add(node)
            elif node in active:
                reasons.add("PROVENANCE_CYCLE")
            elif node not in visited:
                active.add(node)
                stack.append((node, True))
                stack.extend((child, False) for child in adjacency.get(node, []))
    return {"valid": not reasons, "reasons": sorted(reasons),
            "event_count": len(events), "edge_count": len(edges)}


def _capture_complete(run: Mapping[str, Any]) -> bool:
    quality = run["capture_quality"]
    return (
        run.get("workflow_binding") == "prebound"
        and quality.get("workflow_id") == run["workflow"]
        and quality.get("lifecycle") == "completed" and quality.get("sealed") is True
        and type(quality.get("attempted_events")) is int
        and type(quality.get("attempted_edges")) is int
        and quality["attempted_events"] == len(run["events"])
        and quality["attempted_edges"] == len(run["edges"])
        and quality.get("dropped_events", 0) == 0
        and quality.get("dropped_edges", 0) == 0
        and quality.get("undecoded_events", 0) == 0
        and quality.get("schema_provenance") == "recorded"
        and all(e["schema_provenance"] == "recorded" for e in run["events"])
        and run["graph_health"]["valid"] is True and bool(run["events"])
    )


def _references(kind: str, payload: Mapping[str, Any]) -> Dict[str, str]:
    if kind == "workflow":
        return {v: "blob" for v in payload["assets"].values()}
    if kind == "run":
        result = {payload["workflow"]: "workflow"}
        result.update({e["payload"]: "blob" for e in payload["events"]})
        return result
    if kind == "commit":
        result = {v: "commit" for v in payload["parents"]}
        result[payload["workflow"]] = "workflow"
        result[payload["run"]] = "run"
        return result
    if kind == "evaluation":
        return {payload["base"]: "commit", payload["candidate"]: "commit"}
    if kind == "signature":
        return {payload["subject"]: "commit"}
    return {}


def _shape(kind: str, p: Any) -> None:
    _require(isinstance(p, dict), "object payload must be a map")
    required = {
        "blob": {"data"},
        "workflow": {"assets", "config", "source", "capture_policy"},
        "run": {"run_id", "context_id", "workflow", "workflow_binding", "events", "edges",
                "capture_quality", "graph_health"},
        "commit": {"parents", "workflow", "run", "message", "author", "created_at_us"},
        "evaluation": {"base", "candidate", "policy", "policy_digest", "report"},
        "signature": {"subject", "algorithm", "key_id", "public_key", "signature"},
    }[kind]
    _require(set(p) == required, "unexpected or missing " + kind + " fields")
    if kind == "blob":
        _require(isinstance(p["data"], bytes), "blob data must be bytes")
    elif kind == "workflow":
        _require(all(isinstance(p[k], dict) for k in required), "workflow fields must be maps")
        _require(all(isinstance(k, str) and k and _is_id(v) for k, v in p["assets"].items()),
                 "invalid workflow assets")
    elif kind == "run":
        _require(_is_id(p["workflow"]), "invalid workflow ID")
        _require(isinstance(p["run_id"], str) and bool(p["run_id"])
                 and isinstance(p["context_id"], str), "invalid run identity")
        _require(p["workflow_binding"] in {"prebound", "post_hoc"}, "invalid workflow binding")
        _require(isinstance(p["events"], list) and isinstance(p["edges"], list), "invalid run arrays")
        _require(isinstance(p["capture_quality"], dict) and isinstance(p["graph_health"], dict),
                 "invalid capture quality")
        health = p["graph_health"]
        _require(set(health) == {"valid", "reasons", "event_count", "edge_count"}
                 and type(health["valid"]) is bool and isinstance(health["reasons"], list)
                 and all(isinstance(reason, str) for reason in health["reasons"])
                 and type(health["event_count"]) is int and type(health["edge_count"]) is int,
                 "invalid graph health fields")
        event_keys = {"id", "run_id", "context_id", "engine", "schema_version", "sequence",
                      "span_id", "parent_span_id", "type", "priority", "payload", "timestamp_us",
                      "schema_provenance"}
        for e in p["events"]:
            _require(isinstance(e, dict) and set(e) == event_keys, "invalid event fields")
            _require(all(isinstance(e[k], str) for k in ("id", "run_id", "context_id", "engine", "type")),
                     "invalid event strings")
            _require(bool(e["id"]) and bool(e["type"]) and _is_id(e["payload"]), "invalid event identity/payload")
            _require(all(type(e[k]) is int for k in ("schema_version", "sequence", "priority", "timestamp_us")),
                     "invalid event integer metadata")
            _require(e["schema_version"] >= 1 and e["sequence"] >= 0 and 0 <= e["priority"] <= 3,
                     "invalid event numeric range")
            _require(all(e[k] is None or isinstance(e[k], str) for k in ("span_id", "parent_span_id")),
                     "invalid span identity")
            _require(e["schema_provenance"] in {"recorded", "legacy_assumed_v1"}, "unknown schema provenance")
        for e in p["edges"]:
            _require(isinstance(e, dict) and set(e) == {"source_id", "target_id", "type"}, "invalid edge")
            _require(all(isinstance(v, str) for v in e.values()), "invalid edge strings")
            _require(e["type"] in {"derivedFrom", "influencedBy", "generatedFrom", "verifiedBy", "correctedBy", "informed"},
                     "unknown edge type")
        _require(p["graph_health"] == _graph_health(p["events"], p["edges"], p["run_id"]),
                 "graph health assertion does not match captured graph")
        q = p["capture_quality"]
        quality_keys = {"lifecycle", "attempted_events", "dropped_events", "attempted_edges",
                        "dropped_edges", "undecoded_events", "schema_provenance", "sealed"}
        _require(quality_keys <= set(q) <= quality_keys | {"workflow_id"}, "invalid capture quality fields")
        _require(q.get("lifecycle") in {"recording", "completed", "failed", "interrupted", "legacy_unknown"},
                 "unknown capture lifecycle")
        _require(type(q.get("sealed")) is bool, "sealed must be boolean")
        for key in ("attempted_events", "attempted_edges"):
            _require(q.get(key) is None or type(q[key]) is int and q[key] >= 0, "invalid capture count")
        for key in ("dropped_events", "dropped_edges", "undecoded_events"):
            _require(type(q.get(key)) is int and q[key] >= 0, "invalid drop count")
        _require(q.get("schema_provenance") in {"recorded", "legacy_assumed_v1"}, "invalid capture provenance")
        _require(q.get("workflow_id") is None or _is_id(q["workflow_id"]), "invalid captured workflow ID")
        _require(p["workflow_binding"] != "prebound" or q.get("workflow_id") == p["workflow"],
                 "prebound workflow must match the capture store binding")
        _require(q["lifecycle"] != "recording", "active runs cannot be sealed as evidence")
    elif kind == "commit":
        _require(isinstance(p["parents"], list) and len(p["parents"]) <= 1
                 and all(_is_id(v) for v in p["parents"]), "v1 supports at most one commit parent")
        _require(_is_id(p["workflow"]) and _is_id(p["run"]), "invalid commit references")
        _require(isinstance(p["message"], str) and isinstance(p["author"], str)
                 and type(p["created_at_us"]) is int, "invalid commit metadata")
    elif kind == "evaluation":
        _require(_is_id(p["base"]) and _is_id(p["candidate"]), "invalid evaluation input")
        _require(isinstance(p["policy"], dict) and isinstance(p["report"], dict), "invalid evaluation")
        try:
            digest = hashlib.sha256(_json_bytes(p["policy"])).hexdigest()
        except (TypeError, ValueError) as exc:
            raise RepositoryFormatError("policy must be canonical JSON metadata") from exc
        _require(p["policy_digest"] == digest, "policy digest mismatch")
    else:
        _require(_is_id(p["subject"]) and p["algorithm"] == "P256-SHA256", "invalid signature subject/algorithm")
        _require(isinstance(p["public_key"], bytes) and isinstance(p["signature"], bytes), "invalid signature bytes")
        _require(len(p["public_key"]) == 65 and p["public_key"][0] == 4,
                 "public key must be an uncompressed X9.63 P-256 point")
        _require(p["key_id"] == hashlib.sha256(p["public_key"]).hexdigest(), "signature key ID mismatch")
