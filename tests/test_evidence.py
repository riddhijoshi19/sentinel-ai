import pytest

from pydantic import ValidationError

from sentinel_ai.schemas.evidence import (
    SpanEvidence,
    TraceEvidence,
)


def test_negative_duration_is_rejected():

    with pytest.raises(ValidationError):

        SpanEvidence(
            span_id="123",
            operation="database.query",
            duration_ms=-10,
            failed=True,
        )


def test_invalid_source_is_rejected():

    with pytest.raises(ValidationError):

        TraceEvidence(
            source="unknown",
            trace_id="abc",
            service="payment-service",
            spans=[],
        )