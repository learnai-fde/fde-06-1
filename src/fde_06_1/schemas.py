"""Strict Pydantic v2 schemas for user adoption, training, and change management."""

from __future__ import annotations

import math
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CohortStage = Literal["champion", "general_ops"]
DraftOutcome = Literal["accepted_as_is", "light_edit", "heavy_rewrite", "abstained"]
FeedbackCategory = Literal[
    "missing_citation",
    "stale_policy",
    "wrong_hold_code",
    "workflow_friction",
]
FeedbackSeverity = Literal["low", "medium", "high"]
FeedbackStatus = Literal["open", "in_progress", "resolved"]


def _require_non_blank(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be blank")
    return cleaned


def _require_non_negative_int(value: int, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field_name} must be a non-negative integer")
    return value


def _require_rate(value: float, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} must be a finite number, not bool")
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < 0.0 or numeric > 1.0:
        raise ValueError(f"{field_name} must be between 0.0 and 1.0")
    return numeric


class RolloutCohort(BaseModel):
    """Target operator cohort and training completion counts."""

    model_config = ConfigDict(extra="forbid", strict=True)

    cohort_id: str = Field(min_length=1)
    stage: CohortStage
    hub_name: str = Field(min_length=1)
    total_operators: int = Field(ge=1)
    trained_operators: int = Field(ge=0)

    @field_validator("cohort_id", "hub_name")
    @classmethod
    def _validate_strings(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)

    @field_validator("total_operators", "trained_operators")
    @classmethod
    def _validate_ints(cls, value: int, info) -> int:
        return _require_non_negative_int(value, info.field_name)

    @model_validator(mode="after")
    def _validate_training_bounds(self):
        if self.total_operators < 1:
            raise ValueError("total_operators must be at least 1")
        if self.trained_operators > self.total_operators:
            raise ValueError("trained_operators cannot exceed total_operators")
        return self


class OperatorUsageEvent(BaseModel):
    """Single observed operator interaction on a triage ticket."""

    model_config = ConfigDict(extra="forbid", strict=True)

    event_id: str = Field(min_length=1)
    cohort_id: str = Field(min_length=1)
    operator_id: str = Field(min_length=1)
    ticket_id: str = Field(min_length=1)
    outcome: DraftOutcome
    citation_clicked: bool = False

    @field_validator("event_id", "cohort_id", "operator_id", "ticket_id")
    @classmethod
    def _validate_ids(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)


class FeedbackItem(BaseModel):
    """Structured frontline operator feedback item with triage status."""

    model_config = ConfigDict(extra="forbid", strict=True)

    feedback_id: str = Field(min_length=1)
    cohort_id: str = Field(min_length=1)
    category: FeedbackCategory
    severity: FeedbackSeverity
    status: FeedbackStatus
    summary: str = Field(min_length=1)

    @field_validator("feedback_id", "cohort_id", "summary")
    @classmethod
    def _validate_text(cls, value: str, info) -> str:
        return _require_non_blank(value, info.field_name)


class AdoptionRolloutReport(BaseModel):
    """Cohort adoption summary and rollout expansion readiness decision."""

    model_config = ConfigDict(extra="forbid", strict=True)

    cohort_id: str = Field(min_length=1)
    stage: CohortStage
    training_completion_rate: float
    active_operator_rate: float
    draft_acceptance_rate: float
    heavy_rewrite_rate: float
    abstention_rate: float
    citation_click_rate: float
    unresolved_high_severity_feedback: int = Field(ge=0)
    ready_to_expand: bool
    blockers: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_report_consistency(self):
        for name in (
            "training_completion_rate",
            "active_operator_rate",
            "draft_acceptance_rate",
            "heavy_rewrite_rate",
            "abstention_rate",
            "citation_click_rate",
        ):
            _require_rate(getattr(self, name), name)
        if self.ready_to_expand and self.blockers:
            raise ValueError("ready_to_expand cannot be True when blockers exist")
        if not self.ready_to_expand and not self.blockers:
            raise ValueError("blocked rollout report must list at least one blocker")
        return self
