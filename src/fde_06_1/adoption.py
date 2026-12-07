"""Time-bounded adoption metrics and fail-closed champion expansion gates."""

from __future__ import annotations

from datetime import datetime, timedelta
import math

from fde_06_1.schemas import (
    AdoptionRolloutReport,
    FeedbackItem,
    OperatorUsageEvent,
    RolloutCohort,
)


def _rate(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    value = float(value)
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"{name} must be between 0 and 1")
    return value


def evaluate_expansion_readiness(
    cohort: RolloutCohort,
    usage_events: list[OperatorUsageEvent],
    feedback_items: list[FeedbackItem],
    *,
    as_of: datetime,
    min_observation_days: int = 14,
    min_training_rate: float = 0.85,
    min_active_operator_rate: float = 0.75,
    min_draft_acceptance_rate: float = 0.70,
    max_heavy_rewrite_rate: float = 0.25,
    min_total_events: int = 16,
    min_non_abstained_events: int = 12,
) -> AdoptionRolloutReport:
    """Evaluate a champion cohort over its declared window; never infer missing evidence."""
    if (
        isinstance(min_observation_days, bool)
        or not isinstance(min_observation_days, int)
        or min_observation_days < 1
    ):
        raise ValueError("min_observation_days must be a positive integer")
    for name, value in (
        ("min_total_events", min_total_events),
        ("min_non_abstained_events", min_non_abstained_events),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be a positive integer")
    if min_non_abstained_events > min_total_events:
        raise ValueError("min_non_abstained_events cannot exceed min_total_events")

    min_training_rate = _rate(min_training_rate, "min_training_rate")
    min_active_operator_rate = _rate(min_active_operator_rate, "min_active_operator_rate")
    min_draft_acceptance_rate = _rate(min_draft_acceptance_rate, "min_draft_acceptance_rate")
    max_heavy_rewrite_rate = _rate(max_heavy_rewrite_rate, "max_heavy_rewrite_rate")

    if not isinstance(as_of, datetime):
        raise ValueError("as_of must be a datetime")
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    as_of = as_of.astimezone(cohort.observation_end.tzinfo)
    if as_of < cohort.observation_end:
        raise ValueError("as_of cannot precede the end of the observation window")

    cohort_events = [e for e in usage_events if e.cohort_id == cohort.cohort_id]
    cohort_feedback = [f for f in feedback_items if f.cohort_id == cohort.cohort_id]
    if len({e.event_id for e in cohort_events}) != len(cohort_events):
        raise ValueError("duplicate event_id detected within cohort")
    if len({f.feedback_id for f in cohort_feedback}) != len(cohort_feedback):
        raise ValueError("duplicate feedback_id detected within cohort")
    for event in cohort_events:
        if event.operator_id not in cohort.operator_ids:
            raise ValueError(f"unknown operator_id in cohort events: {event.operator_id}")
        if not cohort.observation_start <= event.occurred_at < cohort.observation_end:
            raise ValueError(f"event {event.event_id} is outside the observation window")
    for item in cohort_feedback:
        if item.created_at > as_of or (item.resolved_at and item.resolved_at > as_of):
            raise ValueError(f"feedback {item.feedback_id} has a timestamp after as_of")

    days = (cohort.observation_end - cohort.observation_start).days
    training_rate = len(cohort.trained_operator_ids) / len(cohort.operator_ids)
    week_count = days // 7
    weekly_rates = []
    for week_index in range(week_count):
        week_start = cohort.observation_start + timedelta(days=7 * week_index)
        week_end = week_start + timedelta(days=7)
        weekly_ids = {
            e.operator_id
            for e in cohort_events
            if week_start <= e.occurred_at < week_end
        }
        weekly_rates.append(len(weekly_ids) / len(cohort.operator_ids))
    active_rate = min(weekly_rates, default=0.0)
    total = len(cohort_events)
    non_abstained = [e for e in cohort_events if e.outcome != "abstained"]
    accepted = sum(e.outcome in ("accepted_as_is", "light_edit") for e in non_abstained)
    rewrites = sum(e.outcome == "heavy_rewrite" for e in non_abstained)
    abstentions = sum(e.outcome == "abstained" for e in cohort_events)
    citation_eligible = [e for e in cohort_events if e.citations_available]
    citation_clicks = sum(e.citation_clicked for e in citation_eligible)

    acceptance_rate = accepted / len(non_abstained) if non_abstained else 0.0
    rewrite_rate = rewrites / len(non_abstained) if non_abstained else 0.0
    abstention_rate = abstentions / total if total else 0.0
    citation_rate = citation_clicks / len(citation_eligible) if citation_eligible else 0.0

    blockers: list[str] = []
    if cohort.stage != "champion":
        blockers.append("Only a champion cohort can authorize expansion to general operations")
    if days < min_observation_days:
        blockers.append(
            f"Observation period is {days} days; {min_observation_days} days required"
        )
    if as_of < cohort.observation_end:
        blockers.append("Observation window has not completed")
    if training_rate < min_training_rate:
        blockers.append(
            f"Training completion {training_rate:.2f} is below {min_training_rate:.2f}"
        )
    if active_rate < min_active_operator_rate:
        blockers.append(
            f"Weekly active operator coverage {active_rate:.2f} is below {min_active_operator_rate:.2f}"
        )
    if total < min_total_events:
        blockers.append(f"Only {total} usage events; at least {min_total_events} are required")
    if len(non_abstained) < min_non_abstained_events:
        blockers.append(
            f"Only {len(non_abstained)} non-abstained runs; at least {min_non_abstained_events} are required"
        )
    if len(non_abstained) >= min_non_abstained_events and acceptance_rate < min_draft_acceptance_rate:
        blockers.append(
            f"Draft acceptance {acceptance_rate:.2f} is below {min_draft_acceptance_rate:.2f}"
        )
    if rewrite_rate > max_heavy_rewrite_rate:
        blockers.append(
            f"Heavy rewrite rate {rewrite_rate:.2f} exceeds {max_heavy_rewrite_rate:.2f}"
        )

    unresolved = sum(
        f.severity in ("high", "critical") and f.status != "resolved"
        for f in cohort_feedback
    )
    if unresolved:
        blockers.append(f"{unresolved} unresolved high/critical feedback item(s) block expansion")
    signed_off = (
        cohort.champion_signoff_by is not None
        and cohort.champion_signoff_at is not None
        and cohort.champion_signoff_at <= as_of
    )
    if not signed_off:
        blockers.append(
            "Named champion sign-off after the observation window is required before expansion"
        )

    return AdoptionRolloutReport(
        cohort_id=cohort.cohort_id,
        stage=cohort.stage,
        observation_days=days,
        event_count=total,
        non_abstained_event_count=len(non_abstained),
        citation_eligible_event_count=len(citation_eligible),
        weekly_active_operator_rate=active_rate,
        training_completion_rate=training_rate,
        draft_acceptance_rate=acceptance_rate,
        heavy_rewrite_rate=rewrite_rate,
        abstention_rate=abstention_rate,
        citation_click_rate=citation_rate,
        unresolved_blocking_feedback=unresolved,
        champion_signoff_present=signed_off,
        ready_to_expand=not blockers,
        blockers=blockers,
    )
