"""Regression tests for time windows, data integrity, trust blockers, and rollout gates."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from pydantic import ValidationError
import pytest

from fde_06_1.adoption import evaluate_expansion_readiness
from fde_06_1.schemas import (
    AdoptionRolloutReport,
    FeedbackItem,
    OperatorUsageEvent,
    RolloutCohort,
)

UTC = timezone.utc
START = datetime(2026, 1, 1, tzinfo=UTC)
END = START + timedelta(days=14)
AS_OF = END + timedelta(hours=1)


def cohort(**overrides):
    data = dict(
        cohort_id="champions",
        stage="champion",
        hub_name="Rotterdam",
        operator_ids=frozenset({"op-1", "op-2", "op-3", "op-4"}),
        trained_operator_ids=frozenset({"op-1", "op-2", "op-3", "op-4"}),
        observation_start=START,
        observation_end=END,
        champion_signoff_by="shift-lead-1",
        champion_signoff_at=AS_OF,
    )
    data.update(overrides)
    return RolloutCohort(**data)


def event(event_id, operator_id="op-1", outcome="accepted_as_is", **overrides):
    data = dict(
        event_id=event_id,
        cohort_id="champions",
        operator_id=operator_id,
        ticket_id=f"T-{event_id}",
        occurred_at=START + timedelta(days=7),
        outcome=outcome,
        citations_available=True,
        citation_clicked=True,
    )
    data.update(overrides)
    return OperatorUsageEvent(**data)


def feedback(**overrides):
    data = dict(
        feedback_id="fb-1",
        cohort_id="champions",
        category="missing_citation",
        severity="high",
        status="resolved",
        summary="Fixed SOP source",
        created_at=START + timedelta(days=2),
        resolved_at=START + timedelta(days=3),
    )
    data.update(overrides)
    return FeedbackItem(**data)


def healthy_events():
    events = []
    for week in range(2):
        for operator_number in range(1, 5):
            operator_id = f"op-{operator_number}"
            for run_number in range(2):
                index = week * 8 + (operator_number - 1) * 2 + run_number + 1
                occurred = START + timedelta(days=week * 7 + operator_number)
                outcome = (
                    "abstained"
                    if operator_number == 4 and run_number == 1
                    else ("light_edit" if operator_number == 2 else "accepted_as_is")
                )
                events.append(
                    event(
                        f"e{index}",
                        operator_id,
                        outcome,
                        occurred_at=occurred,
                        citations_available=operator_number != 4,
                        citation_clicked=operator_number != 4,
                    )
                )
    return events


def test_healthy_champion_cohort_passes():
    report = evaluate_expansion_readiness(
        cohort(), healthy_events(), [feedback()], as_of=AS_OF
    )
    assert report.ready_to_expand
    assert report.event_count == 16
    assert report.non_abstained_event_count == 14
    assert report.citation_eligible_event_count == 12
    assert report.weekly_active_operator_rate == 1.0
    assert report.draft_acceptance_rate == 1.0
    assert report.abstention_rate == 0.125
    assert report.citation_click_rate == 1.0


def test_duplicate_event_ids_are_rejected():
    events = healthy_events()
    events[1] = event("e1", "op-2")
    with pytest.raises(ValueError, match="duplicate event_id"):
        evaluate_expansion_readiness(cohort(), events, [], as_of=AS_OF)


def test_unknown_operator_is_rejected():
    with pytest.raises(ValueError, match="unknown operator_id"):
        evaluate_expansion_readiness(
            cohort(), [event("e1", "not-rostered")], [], as_of=AS_OF
        )


def test_out_of_window_event_is_rejected():
    with pytest.raises(ValueError, match="outside the observation window"):
        evaluate_expansion_readiness(
            cohort(),
            [event("e1", occurred_at=END + timedelta(seconds=1))],
            [],
            as_of=AS_OF,
        )


def test_short_observation_period_blocks_expansion():
    short = cohort(observation_end=START + timedelta(days=7))
    report = evaluate_expansion_readiness(short, [], [], as_of=AS_OF)
    assert not report.ready_to_expand
    assert any("Observation period" in item for item in report.blockers)


def test_missing_signoff_blocks_expansion():
    unsigned = cohort(champion_signoff_by=None, champion_signoff_at=None)
    report = evaluate_expansion_readiness(unsigned, healthy_events(), [], as_of=AS_OF)
    assert not report.ready_to_expand
    assert any("sign-off" in item for item in report.blockers)


def test_unresolved_critical_feedback_blocks_expansion():
    item = feedback(severity="critical", status="open", resolved_at=None)
    report = evaluate_expansion_readiness(
        cohort(), healthy_events(), [item], as_of=AS_OF
    )
    assert not report.ready_to_expand
    assert report.unresolved_blocking_feedback == 1


def test_general_ops_cohort_cannot_authorize_expansion():
    general = cohort(
        stage="general_ops", champion_signoff_by=None, champion_signoff_at=None
    )
    report = evaluate_expansion_readiness(general, healthy_events(), [], as_of=AS_OF)
    assert not report.ready_to_expand
    assert any("Only a champion" in item for item in report.blockers)


@pytest.mark.parametrize(
    "name,value",
    [
        ("min_training_rate", -0.1),
        ("min_active_operator_rate", 1.1),
        ("min_draft_acceptance_rate", float("nan")),
        ("max_heavy_rewrite_rate", float("inf")),
    ],
)
def test_invalid_thresholds_are_rejected(name, value):
    with pytest.raises(ValueError):
        evaluate_expansion_readiness(
            cohort(), healthy_events(), [], as_of=AS_OF, **{name: value}
        )


def test_citation_click_rate_denominator_excludes_runs_without_citations():
    events = healthy_events() + [
        event("e17", "op-1", citations_available=False, citation_clicked=False)
    ]
    report = evaluate_expansion_readiness(cohort(), events, [], as_of=AS_OF)
    assert report.citation_click_rate == 1.0


def test_click_without_available_citation_is_rejected():
    with pytest.raises(ValidationError):
        event("bad", citations_available=False, citation_clicked=True)


def test_feedback_resolved_state_requires_timestamp():
    with pytest.raises(ValidationError):
        feedback(resolved_at=None)


def test_training_roster_must_be_subset_of_operator_roster():
    with pytest.raises(ValidationError):
        cohort(trained_operator_ids=frozenset({"not-rostered"}))


def test_as_of_must_be_after_observation_window():
    with pytest.raises(ValueError, match="cannot precede"):
        evaluate_expansion_readiness(
            cohort(), [], [], as_of=END - timedelta(seconds=1)
        )


def test_operator_guide_defines_measurement_denominators():
    guide = Path(__file__).resolve().parents[1] / "docs" / "northwind_operator_guide.md"
    content = guide.read_text(encoding="utf-8")
    assert "non-abstained runs" in content
    assert "observation window" in content


def test_usage_in_only_one_week_does_not_count_as_sustained_adoption():
    events = [
        event("w1-1", "op-1", occurred_at=START + timedelta(days=1)),
        event("w1-2", "op-2", occurred_at=START + timedelta(days=2)),
        event("w1-3", "op-3", occurred_at=START + timedelta(days=3)),
        event("w1-4", "op-4", occurred_at=START + timedelta(days=4)),
    ]
    report = evaluate_expansion_readiness(cohort(), events, [], as_of=AS_OF)
    assert report.weekly_active_operator_rate == 0.0
    assert not report.ready_to_expand


def test_observation_window_must_contain_complete_weeks():
    with pytest.raises(ValidationError, match="complete seven-day weeks"):
        cohort(observation_end=END - timedelta(hours=1))


def test_champion_signoff_must_follow_observation_window():
    with pytest.raises(ValidationError, match="after the observation window"):
        cohort(champion_signoff_at=END - timedelta(seconds=1))


def test_insufficient_run_sample_blocks_expansion_even_with_full_operator_coverage():
    sparse = [
        event("s1", "op-1", occurred_at=START + timedelta(days=1)),
        event("s2", "op-2", occurred_at=START + timedelta(days=2)),
        event("s3", "op-3", occurred_at=START + timedelta(days=3)),
        event("s4", "op-4", occurred_at=START + timedelta(days=4)),
        event("s5", "op-1", occurred_at=START + timedelta(days=8)),
        event("s6", "op-2", occurred_at=START + timedelta(days=9)),
        event("s7", "op-3", occurred_at=START + timedelta(days=10)),
        event("s8", "op-4", occurred_at=START + timedelta(days=11)),
    ]
    report = evaluate_expansion_readiness(cohort(), sparse, [], as_of=AS_OF)
    assert report.weekly_active_operator_rate == 1.0
    assert not report.ready_to_expand
    assert any("usage events" in blocker for blocker in report.blockers)


def test_duplicate_feedback_ids_are_rejected():
    item = feedback()
    with pytest.raises(ValueError, match="duplicate feedback_id"):
        evaluate_expansion_readiness(
            cohort(), healthy_events(), [item, item], as_of=AS_OF
        )


def test_feedback_created_after_evaluation_time_is_rejected():
    item = feedback(
        status="open", resolved_at=None, created_at=AS_OF + timedelta(seconds=1)
    )
    with pytest.raises(ValueError, match="timestamp after as_of"):
        evaluate_expansion_readiness(
            cohort(), healthy_events(), [item], as_of=AS_OF
        )


@pytest.mark.parametrize(
    "name,value",
    [
        ("min_total_events", 0),
        ("min_total_events", True),
        ("min_non_abstained_events", 0),
        ("min_non_abstained_events", 17),
    ],
)
def test_invalid_sample_size_configuration_is_rejected(name, value):
    with pytest.raises(ValueError):
        evaluate_expansion_readiness(
            cohort(), healthy_events(), [], as_of=AS_OF, **{name: value}
        )


def test_duplicate_ids_in_other_cohorts_do_not_block_target_cohort():
    other_event = event("e1", cohort_id="other-cohort")
    other_feedback = feedback(feedback_id="fb-1", cohort_id="other-cohort")
    report = evaluate_expansion_readiness(
        cohort(),
        healthy_events() + [other_event],
        [feedback(), other_feedback],
        as_of=AS_OF,
    )
    assert report.ready_to_expand


def test_event_at_observation_end_is_rejected_by_end_exclusive_window():
    with pytest.raises(ValueError, match="outside the observation window"):
        evaluate_expansion_readiness(
            cohort(), [event("at-end", occurred_at=END)], [], as_of=AS_OF
        )


def test_as_of_must_be_a_datetime():
    with pytest.raises(ValueError, match="as_of must be a datetime"):
        evaluate_expansion_readiness(
            cohort(), [], [], as_of="2026-01-15T00:00:00Z"
        )


def test_report_rejects_counts_greater_than_total_events():
    report = evaluate_expansion_readiness(
        cohort(), healthy_events(), [feedback()], as_of=AS_OF
    )
    data = report.model_dump()
    data["non_abstained_event_count"] = data["event_count"] + 1
    with pytest.raises(ValidationError, match="non-abstained event count"):
        AdoptionRolloutReport(**data)


def test_report_rejects_more_citation_eligible_events_than_total():
    report = evaluate_expansion_readiness(
        cohort(), healthy_events(), [feedback()], as_of=AS_OF
    )
    data = report.model_dump()
    data["citation_eligible_event_count"] = data["event_count"] + 1
    with pytest.raises(ValidationError, match="citation-eligible event count"):
        AdoptionRolloutReport(**data)


def test_report_cannot_be_ready_with_unresolved_blocking_feedback():
    report = evaluate_expansion_readiness(
        cohort(), healthy_events(), [feedback()], as_of=AS_OF
    )
    data = report.model_dump()
    data["unresolved_blocking_feedback"] = 1
    with pytest.raises(ValidationError, match="unresolved blocking feedback"):
        AdoptionRolloutReport(**data)


def test_report_cannot_be_ready_without_champion_signoff():
    report = evaluate_expansion_readiness(
        cohort(), healthy_events(), [feedback()], as_of=AS_OF
    )
    data = report.model_dump()
    data["champion_signoff_present"] = False
    with pytest.raises(ValidationError, match="requires champion sign-off"):
        AdoptionRolloutReport(**data)


def test_general_ops_report_cannot_claim_champion_signoff():
    report = evaluate_expansion_readiness(
        cohort(
            stage="general_ops", champion_signoff_by=None, champion_signoff_at=None
        ),
        healthy_events(),
        [],
        as_of=AS_OF,
    )
    data = report.model_dump()
    data["champion_signoff_present"] = True
    with pytest.raises(ValidationError, match="only champion reports"):
        AdoptionRolloutReport(**data)
