"""Tests for cohort adoption metrics, trust-gap blockers, and operator guide presence."""

from __future__ import annotations

from pathlib import Path
import pytest
from pydantic import ValidationError

from fde_06_1.adoption import evaluate_expansion_readiness
from fde_06_1.schemas import FeedbackItem, OperatorUsageEvent, RolloutCohort


def test_champion_cohort_passes_expansion_gate_when_healthy() -> None:
    cohort = RolloutCohort(
        cohort_id="eu-champions-w1",
        stage="champion",
        hub_name="Rotterdam",
        total_operators=4,
        trained_operators=4,
    )
    events = [
        OperatorUsageEvent(
            event_id="ev-1",
            cohort_id="eu-champions-w1",
            operator_id="op-1",
            ticket_id="TK-101",
            outcome="accepted_as_is",
            citation_clicked=True,
        ),
        OperatorUsageEvent(
            event_id="ev-2",
            cohort_id="eu-champions-w1",
            operator_id="op-2",
            ticket_id="TK-102",
            outcome="light_edit",
            citation_clicked=True,
        ),
        OperatorUsageEvent(
            event_id="ev-3",
            cohort_id="eu-champions-w1",
            operator_id="op-3",
            ticket_id="TK-103",
            outcome="accepted_as_is",
            citation_clicked=False,
        ),
        OperatorUsageEvent(
            event_id="ev-4",
            cohort_id="eu-champions-w1",
            operator_id="op-4",
            ticket_id="TK-104",
            outcome="abstained",
            citation_clicked=False,
        ),
    ]
    feedback = [
        FeedbackItem(
            feedback_id="fb-1",
            cohort_id="eu-champions-w1",
            category="missing_citation",
            severity="high",
            status="resolved",
            summary="Added customs tariff table v4 to index",
        )
    ]

    report = evaluate_expansion_readiness(cohort, events, feedback)
    assert report.ready_to_expand is True
    assert report.blockers == []
    assert report.draft_acceptance_rate == 1.0
    assert report.abstention_rate == 0.25


def test_blocks_expansion_on_heavy_rewrites_and_open_high_feedback() -> None:
    cohort = RolloutCohort(
        cohort_id="na-champions-w1",
        stage="champion",
        hub_name="Chicago",
        total_operators=4,
        trained_operators=3,
    )
    events = [
        OperatorUsageEvent(
            event_id="ev-10",
            cohort_id="na-champions-w1",
            operator_id="op-1",
            ticket_id="TK-201",
            outcome="heavy_rewrite",
        ),
        OperatorUsageEvent(
            event_id="ev-11",
            cohort_id="na-champions-w1",
            operator_id="op-2",
            ticket_id="TK-202",
            outcome="heavy_rewrite",
        ),
    ]
    feedback = [
        FeedbackItem(
            feedback_id="fb-10",
            cohort_id="na-champions-w1",
            category="wrong_hold_code",
            severity="high",
            status="open",
            summary="Legacy carrier code L9 mapped to wrong hold reason",
        )
    ]

    report = evaluate_expansion_readiness(cohort, events, feedback)
    assert report.ready_to_expand is False
    assert report.unresolved_high_severity_feedback == 1
    assert len(report.blockers) >= 4


def test_rejects_trained_exceeding_total_operators() -> None:
    with pytest.raises(ValidationError):
        RolloutCohort(
            cohort_id="bad",
            stage="champion",
            hub_name="Delhi",
            total_operators=5,
            trained_operators=6,
        )


def test_operator_guide_exists() -> None:
    guide = Path(__file__).resolve().parents[1] / "docs" / "northwind_operator_guide.md"
    assert guide.exists()
    content = guide.read_text(encoding="utf-8")
    assert "Insufficient evidence" in content
