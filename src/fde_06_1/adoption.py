"""Adoption telemetry aggregation, trust-gap analysis, and rollout expansion gates."""

from __future__ import annotations

from fde_06_1.schemas import (
    AdoptionRolloutReport,
    FeedbackItem,
    OperatorUsageEvent,
    RolloutCohort,
)


def evaluate_expansion_readiness(
    cohort: RolloutCohort,
    usage_events: list[OperatorUsageEvent],
    feedback_items: list[FeedbackItem],
    min_training_rate: float = 0.85,
    min_active_operator_rate: float = 0.75,
    min_draft_acceptance_rate: float = 0.70,
    max_heavy_rewrite_rate: float = 0.25,
) -> AdoptionRolloutReport:
    """Compute cohort adoption metrics and decide whether rollout can expand."""
    cohort_events = [e for e in usage_events if e.cohort_id == cohort.cohort_id]
    cohort_feedback = [f for f in feedback_items if f.cohort_id == cohort.cohort_id]

    training_rate = cohort.trained_operators / cohort.total_operators
    active_ops = {e.operator_id for e in cohort_events}
    active_rate = min(1.0, len(active_ops) / cohort.total_operators)

    total_events = len(cohort_events)
    abstained = sum(1 for e in cohort_events if e.outcome == "abstained")
    non_abstained = total_events - abstained
    accepted = sum(1 for e in cohort_events if e.outcome in ("accepted_as_is", "light_edit"))
    heavy_rewrites = sum(1 for e in cohort_events if e.outcome == "heavy_rewrite")
    citation_clicks = sum(1 for e in cohort_events if e.citation_clicked)

    acceptance_rate = (accepted / non_abstained) if non_abstained > 0 else 0.0
    rewrite_rate = (heavy_rewrites / non_abstained) if non_abstained > 0 else 0.0
    abstention_rate = (abstained / total_events) if total_events > 0 else 0.0
    citation_click_rate = (citation_clicks / total_events) if total_events > 0 else 0.0

    open_high = sum(
        1
        for f in cohort_feedback
        if f.severity == "high" and f.status != "resolved"
    )

    blockers: list[str] = []
    if training_rate < min_training_rate:
        blockers.append(
            f"Training completion {training_rate:.2f} is below required {min_training_rate:.2f}"
        )
    if active_rate < min_active_operator_rate:
        blockers.append(
            f"Active operator rate {active_rate:.2f} is below required {min_active_operator_rate:.2f}"
        )
    if non_abstained == 0 or acceptance_rate < min_draft_acceptance_rate:
        blockers.append(
            f"Draft acceptance rate {acceptance_rate:.2f} is below required {min_draft_acceptance_rate:.2f}"
        )
    if rewrite_rate > max_heavy_rewrite_rate:
        blockers.append(
            f"Heavy rewrite rate {rewrite_rate:.2f} exceeds max allowed {max_heavy_rewrite_rate:.2f}"
        )
    if open_high > 0:
        blockers.append(
            f"{open_high} unresolved high-severity operator feedback item(s) must be closed"
        )

    return AdoptionRolloutReport(
        cohort_id=cohort.cohort_id,
        stage=cohort.stage,
        training_completion_rate=training_rate,
        active_operator_rate=active_rate,
        draft_acceptance_rate=acceptance_rate,
        heavy_rewrite_rate=rewrite_rate,
        abstention_rate=abstention_rate,
        citation_click_rate=citation_click_rate,
        unresolved_high_severity_feedback=open_high,
        ready_to_expand=len(blockers) == 0,
        blockers=blockers,
    )
