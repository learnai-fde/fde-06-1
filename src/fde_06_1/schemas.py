"""Strict, time-bounded adoption and rollout-governance schemas."""

from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CohortStage = Literal["champion", "general_ops"]
DraftOutcome = Literal["accepted_as_is", "light_edit", "heavy_rewrite", "abstained"]
FeedbackCategory = Literal[
    "missing_citation", "stale_policy", "wrong_hold_code", "workflow_friction"
]
FeedbackSeverity = Literal["low", "medium", "high", "critical"]
FeedbackStatus = Literal["open", "in_progress", "resolved"]


def _non_blank(value: str, name: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError(f"{name} must not be blank")
    return value


def _aware_utc(value: datetime, name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must include a timezone")
    return value.astimezone(timezone.utc)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class RolloutCohort(StrictModel):
    """Cohort roster, observation window, and explicit champion approval."""

    cohort_id: str = Field(min_length=1)
    stage: CohortStage
    hub_name: str = Field(min_length=1)
    operator_ids: frozenset[str] = Field(min_length=1)
    trained_operator_ids: frozenset[str]
    observation_start: datetime
    observation_end: datetime
    champion_signoff_by: str | None = None
    champion_signoff_at: datetime | None = None

    @field_validator("cohort_id", "hub_name")
    @classmethod
    def clean_names(cls, value: str, info):
        return _non_blank(value, info.field_name)

    @field_validator("operator_ids", "trained_operator_ids")
    @classmethod
    def clean_roster(cls, value: frozenset[str], info):
        cleaned = frozenset(_non_blank(item, info.field_name) for item in value)
        if len(cleaned) != len(value):
            raise ValueError(f"{info.field_name} contains duplicate IDs")
        return cleaned

    @field_validator("observation_start", "observation_end", "champion_signoff_at")
    @classmethod
    def normalize_dates(cls, value, info):
        return None if value is None else _aware_utc(value, info.field_name)

    @field_validator("champion_signoff_by")
    @classmethod
    def clean_signer(cls, value):
        return None if value is None else _non_blank(value, "champion_signoff_by")

    @model_validator(mode="after")
    def validate_cohort(self):
        duration_seconds = (self.observation_end - self.observation_start).total_seconds()
        if duration_seconds <= 0:
            raise ValueError("observation_end must be after observation_start")
        if duration_seconds % (7 * 24 * 60 * 60) != 0:
            raise ValueError("observation window must contain complete seven-day weeks")
        if not self.trained_operator_ids.issubset(self.operator_ids):
            raise ValueError("trained operators must belong to the cohort roster")
        if (self.champion_signoff_by is None) != (self.champion_signoff_at is None):
            raise ValueError("champion sign-off requires both signer and timestamp")
        if self.stage == "general_ops" and self.champion_signoff_by is not None:
            raise ValueError("champion sign-off is only recorded on champion cohorts")
        if self.champion_signoff_at and self.champion_signoff_at < self.observation_end:
            raise ValueError("champion sign-off must occur after the observation window")
        return self


class OperatorUsageEvent(StrictModel):
    """One deduplicated UI run; timestamps are event time in UTC."""

    event_id: str = Field(min_length=1)
    cohort_id: str = Field(min_length=1)
    operator_id: str = Field(min_length=1)
    ticket_id: str = Field(min_length=1)
    occurred_at: datetime
    outcome: DraftOutcome
    citations_available: bool = False
    citation_clicked: bool = False

    @field_validator("event_id", "cohort_id", "operator_id", "ticket_id")
    @classmethod
    def clean_ids(cls, value: str, info):
        return _non_blank(value, info.field_name)

    @field_validator("occurred_at")
    @classmethod
    def normalize_time(cls, value):
        return _aware_utc(value, "occurred_at")

    @model_validator(mode="after")
    def validate_citation(self):
        if self.citation_clicked and not self.citations_available:
            raise ValueError("citation_clicked requires citations_available=True")
        return self


class FeedbackItem(StrictModel):
    feedback_id: str = Field(min_length=1)
    cohort_id: str = Field(min_length=1)
    category: FeedbackCategory
    severity: FeedbackSeverity
    status: FeedbackStatus
    summary: str = Field(min_length=1)
    created_at: datetime
    resolved_at: datetime | None = None
    owner: str | None = None
    ticket_id: str | None = None

    @field_validator("feedback_id", "cohort_id", "summary")
    @classmethod
    def clean_text(cls, value: str, info):
        return _non_blank(value, info.field_name)

    @field_validator("owner", "ticket_id")
    @classmethod
    def clean_optional_text(cls, value):
        return None if value is None else _non_blank(value, "optional field")

    @field_validator("created_at", "resolved_at")
    @classmethod
    def normalize_time(cls, value, info):
        return None if value is None else _aware_utc(value, info.field_name)

    @model_validator(mode="after")
    def validate_resolution(self):
        if self.status == "resolved" and self.resolved_at is None:
            raise ValueError("resolved feedback requires resolved_at")
        if self.status != "resolved" and self.resolved_at is not None:
            raise ValueError("unresolved feedback cannot have resolved_at")
        if self.resolved_at and self.resolved_at < self.created_at:
            raise ValueError("resolved_at cannot precede created_at")
        return self


class AdoptionRolloutReport(StrictModel):
    cohort_id: str = Field(min_length=1)
    stage: CohortStage
    observation_days: int = Field(ge=1)
    event_count: int = Field(ge=0)
    non_abstained_event_count: int = Field(ge=0)
    citation_eligible_event_count: int = Field(ge=0)
    weekly_active_operator_rate: float
    training_completion_rate: float
    draft_acceptance_rate: float
    heavy_rewrite_rate: float
    abstention_rate: float
    citation_click_rate: float
    unresolved_blocking_feedback: int = Field(ge=0)
    champion_signoff_present: bool
    ready_to_expand: bool
    blockers: list[str] = Field(default_factory=list)

    @field_validator("cohort_id")
    @classmethod
    def clean_report_cohort_id(cls, value: str):
        return _non_blank(value, "cohort_id")

    @field_validator(
        "weekly_active_operator_rate",
        "training_completion_rate",
        "draft_acceptance_rate",
        "heavy_rewrite_rate",
        "abstention_rate",
        "citation_click_rate",
    )
    @classmethod
    def validate_rates(cls, value: float, info):
        if isinstance(value, bool) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError(f"{info.field_name} must be finite and between 0 and 1")
        return value

    @model_validator(mode="after")
    def consistent_decision(self):
        if self.non_abstained_event_count > self.event_count:
            raise ValueError("non-abstained event count cannot exceed total event count")
        if self.citation_eligible_event_count > self.event_count:
            raise ValueError("citation-eligible event count cannot exceed total event count")
        if self.ready_to_expand and self.blockers:
            raise ValueError("ready report cannot contain blockers")
        if not self.ready_to_expand and not self.blockers:
            raise ValueError("blocked report must explain blockers")
        if self.stage != "champion" and self.ready_to_expand:
            raise ValueError("only champion cohorts can authorize expansion")
        if self.stage != "champion" and self.champion_signoff_present:
            raise ValueError("only champion reports can record champion sign-off")
        if self.ready_to_expand and self.unresolved_blocking_feedback:
            raise ValueError("ready report cannot contain unresolved blocking feedback")
        if self.ready_to_expand and not self.champion_signoff_present:
            raise ValueError("ready report requires champion sign-off")
        return self
