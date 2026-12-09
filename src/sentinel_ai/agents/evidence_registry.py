import hashlib
import json
from typing import Any

from langchain_core.messages import AnyMessage, ToolMessage

from sentinel_ai.schemas.grounding import TrustedEvidenceRecord


def _canonical_json(payload: dict[str, Any]) -> str:
    """Serialize a dictionary canonically for deterministic content hashing."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def _compute_content_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def _infer_source(tool_name: str, parsed: dict[str, Any]) -> str:
    if isinstance(parsed.get("source"), str):
        return parsed["source"]
    lowered = tool_name.lower()
    if "jaeger" in lowered or "trace" in lowered:
        return "jaeger"
    if "loki" in lowered or "log" in lowered:
        return "loki"
    if "github" in lowered or "commit" in lowered:
        return "github"
    if "prometheus" in lowered or "metric" in lowered or "payment" in lowered:
        return "prometheus"
    return "mcp"


def _parse_tool_content(content: Any) -> tuple[str, dict[str, Any]]:
    if isinstance(content, list) and len(content) == 1:
        block = content[0]
        if isinstance(block, dict) and block.get("type") == "text":
            return _parse_tool_content(block.get("text"))
    if isinstance(content, dict):
        return _canonical_json(content), content
    if isinstance(content, str):
        try:
            loaded = json.loads(content)
            if isinstance(loaded, dict):
                return content, loaded
        except json.JSONDecodeError:
            pass
        return content, {}
    return str(content), {}


def build_evidence_registry(
    messages: list[AnyMessage],
) -> list[TrustedEvidenceRecord]:
    """Build a deduplicated, content-hashed evidence registry from ToolMessages only."""
    by_hash: dict[str, TrustedEvidenceRecord] = {}

    for msg in messages:
        if not isinstance(msg, ToolMessage):
            continue
        if getattr(msg, "status", "success") == "error":
            continue

        tool_name = msg.name or "unknown_tool"
        tool_call_id = msg.tool_call_id or ""
        observation, parsed = _parse_tool_content(msg.content)

        if parsed.get("status") == "no_evidence":
            continue

        source = _infer_source(tool_name, parsed)
        canonical_payload = {
            "source": source,
            "service": parsed.get("service"),
            "observation": observation,
            "metric_name": parsed.get("metric_name"),
            "numeric_value": parsed.get("numeric_value"),
            "unit": parsed.get("unit"),
            "measurement_window": parsed.get("measurement_window"),
        }
        content_hash = _compute_content_hash(canonical_payload)

        if content_hash in by_hash:
            existing = by_hash[content_hash]
            call_ids = list(
                existing.metadata.get("tool_call_ids", [existing.tool_call_id])
            )
            if tool_call_id and tool_call_id not in call_ids:
                call_ids.append(tool_call_id)
            existing.metadata["tool_call_ids"] = call_ids
            continue

        numeric_val = parsed.get("numeric_value")
        if not isinstance(numeric_val, (int, float)) or isinstance(numeric_val, bool):
            numeric_val = None

        record = TrustedEvidenceRecord(
            evidence_id=f"ev_{content_hash[:12]}",
            source=source,
            service=parsed.get("service")
            if isinstance(parsed.get("service"), str)
            else None,
            observation=observation,
            metric_name=(
                parsed.get("metric_name")
                if isinstance(parsed.get("metric_name"), str)
                else None
            ),
            numeric_value=float(numeric_val) if numeric_val is not None else None,
            unit=parsed.get("unit") if isinstance(parsed.get("unit"), str) else None,
            measurement_window=(
                parsed.get("measurement_window")
                if isinstance(parsed.get("measurement_window"), str)
                else None
            ),
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            metadata={"tool_call_ids": [tool_call_id] if tool_call_id else []},
            content_hash=content_hash,
        )
        by_hash[content_hash] = record

    return list(by_hash.values())
