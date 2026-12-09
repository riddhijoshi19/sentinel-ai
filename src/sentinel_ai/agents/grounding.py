import math

from sentinel_ai.schemas.grounding import (
    InvestigationReport,
    TrustedEvidenceRecord,
)


def validate_report_deterministically(
    report: InvestigationReport,
    registry: dict[str, TrustedEvidenceRecord],
    expected_service: str | None = None,
) -> list[str]:
    """Validate an InvestigationReport against the trusted evidence registry."""
    errors: list[str] = []
    seen_claim_ids: set[str] = set()

    if not report.claims:
        errors.append("Report must contain at least one evidence-linked claim.")
        return errors

    for claim in report.claims:
        if claim.claim_id in seen_claim_ids:
            errors.append(f"Duplicate claim_id: {claim.claim_id}")
        seen_claim_ids.add(claim.claim_id)

        if not claim.evidence_ids:
            errors.append(f"Claim {claim.claim_id} has no evidence citations.")
            continue

        if claim.numeric_value is not None and not math.isfinite(claim.numeric_value):
            errors.append(f"Claim {claim.claim_id} has non-finite numeric_value.")

        if claim.numeric_value is not None and (
            not claim.metric_name or not claim.unit
        ):
            errors.append(
                f"Claim {claim.claim_id} has numeric_value without metric_name or unit."
            )

        if expected_service and claim.service and claim.service != expected_service:
            errors.append(
                f"Claim {claim.claim_id} service '{claim.service}' "
                f"mismatches incident service '{expected_service}'."
            )

        for ev_id in claim.evidence_ids:
            ev = registry.get(ev_id)
            if ev is None:
                errors.append(
                    f"Claim {claim.claim_id} cites unknown evidence_id: {ev_id}"
                )
                continue

            if claim.service and ev.service and claim.service != ev.service:
                errors.append(
                    f"Claim {claim.claim_id} service '{claim.service}' "
                    f"mismatches evidence {ev_id} service '{ev.service}'."
                )

            if (
                claim.metric_name
                and ev.metric_name
                and claim.metric_name != ev.metric_name
            ):
                errors.append(
                    f"Claim {claim.claim_id} metric '{claim.metric_name}' "
                    f"mismatches evidence {ev_id} metric '{ev.metric_name}'."
                )

            if claim.unit and ev.unit and claim.unit != ev.unit:
                errors.append(
                    f"Claim {claim.claim_id} unit '{claim.unit}' "
                    f"mismatches evidence {ev_id} unit '{ev.unit}'."
                )

            if (
                claim.measurement_window
                and ev.measurement_window
                and claim.measurement_window != ev.measurement_window
            ):
                errors.append(
                    f"Claim {claim.claim_id} window '{claim.measurement_window}' "
                    f"mismatches evidence {ev_id} window '{ev.measurement_window}'."
                )

            if (
                claim.numeric_value is not None
                and ev.numeric_value is not None
                and not math.isclose(
                    claim.numeric_value, ev.numeric_value, rel_tol=1e-4, abs_tol=1e-6
                )
            ):
                errors.append(
                    f"Claim {claim.claim_id} numeric_value {claim.numeric_value} "
                    f"mismatches evidence {ev_id} value {ev.numeric_value}."
                )

    return errors


def render_factual_summary(
    report: InvestigationReport,
    registry: dict[str, TrustedEvidenceRecord],
) -> str:
    """Construct a factual summary from validated claims and trusted evidence."""
    observations: list[str] = []
    hypotheses: list[str] = []

    for claim in report.claims:
        citations = ", ".join(claim.evidence_ids)
        ev = registry.get(claim.evidence_ids[0]) if claim.evidence_ids else None
        if ev and ev.numeric_value is not None and ev.metric_name and ev.unit:
            rendered = (
                f"[{claim.claim_id}] {ev.metric_name} = {ev.numeric_value} {ev.unit}"
                f" (evidence: {citations})"
            )
        else:
            rendered = f"[{claim.claim_id}] {claim.statement} (evidence: {citations})"

        if claim.claim_type == "observation":
            observations.append(rendered)
        else:
            hypotheses.append(f"Hypothesis: {rendered}")

    sections: list[str] = []
    if observations:
        sections.append("Observed Facts:\n- " + "\n- ".join(observations))
    if hypotheses:
        sections.append("Hypotheses (Unconfirmed):\n- " + "\n- ".join(hypotheses))
    if report.missing_information:
        sections.append(
            "Missing Information:\n- " + "\n- ".join(report.missing_information)
        )
    if report.recommended_actions:
        sections.append(
            "Advisory Recommendations:\n- " + "\n- ".join(report.recommended_actions)
        )
    return "\n\n".join(sections) if sections else report.summary
