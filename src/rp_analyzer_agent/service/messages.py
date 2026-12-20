"""Closed API v1 messages. HTTP path integers also require lexical checks in the router."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .config import Alias, Identifier

Number = Annotated[int, Field(ge=1, le=2**63 - 1)]
Revision = Annotated[int, Field(ge=1, le=2**31 - 1)]
Code = Annotated[str, Field(pattern=r"^[a-z0-9_]{1,80}$")]
Reference = Annotated[str, Field(pattern=r"^[A-Za-z0-9._:-]{1,128}$")]


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Submit(Message):
    project: Alias
    launch_id: Number
    failed_item_id: Number


class Revise(Message):
    parent_revision: Revision
    reason: Literal["NEW_EVIDENCE", "MANUAL_REVIEW", "RETRY_AFTER_STOP"]


class Subject(Submit):
    investigation_id: Identifier
    revision: Revision


STOPS = ["NOT_READY", "INVALID_TARGET", "SOURCE_CHANGED", "ACCESS_REVOKED", "INCOMPATIBLE",
         "BUDGET_EXHAUSTED", "CLOCK_UNCERTAIN"]
FAILURES = ["UPSTREAM_ERROR", "STORAGE_ERROR", "INTERNAL_ERROR"]
ACTIVE = ["QUEUED", "RUNNING", "RECOVERING"]
REASONS = {"STOPPED": STOPS, "FAILED": FAILURES, "EXPIRED": ["DEADLINE_EXCEEDED"]}


class Status(Subject):
    status: Literal["QUEUED", "RUNNING", "RECOVERING", "COMPLETED", "STOPPED", "EXPIRED", "FAILED"]
    reason: Literal[*STOPS, *FAILURES, "DEADLINE_EXCEEDED"] | None
    report_available: bool
    admitted_at: datetime
    deadline: datetime
    model_config = ConfigDict(json_schema_extra={"oneOf": [
        {"properties": {"status": {"enum": states}, "report_available": {"const": states == ["COMPLETED"]},
                        "reason": {"enum": reasons} if reasons else {"type": "null"}}}
        for states, reasons in [(ACTIVE, []), (["COMPLETED"], []), *[([k], v) for k, v in REASONS.items()]]
    ]})

    @model_validator(mode="after")
    def terminal_consistency(self):
        if self.reason not in REASONS.get(self.status, [None]) or self.report_available != (self.status == "COMPLETED"):
            raise ValueError("Inconsistent revision")
        return self


class Lookup(Message):
    items: list[Status] = Field(max_length=1)


class History(Message):
    items: list[Status] = Field(max_length=100)
    next_after: Revision | None


class Claim(Message):
    claim_id: Reference
    kind: Code
    summary: str = Field(min_length=1, max_length=512)
    evidence_refs: list[Reference] = Field(min_length=1, json_schema_extra={"uniqueItems": True})


class Report(Subject):
    report_id: Identifier
    cutoff: datetime
    committed_at: datetime
    outcome: Literal["COMPLETE", "EVIDENCE_GAP", "DENIED", "UNAVAILABLE", "TIMEOUT", "INVALID",
                     "INVALID_BINDING", "INVALID_SCOPE", "BUDGET_EXHAUSTED", "PARTIAL", "CONFLICT",
                     "REPEATED_CHECK", "NO_SKILL", "NOT_FOUND"]
    facts: list[Claim]
    hypotheses: list[Claim]
    limitations: list[Code]
    next_check: Annotated[str, Field(max_length=512)] | None


class Error(Message):
    code: Literal["UNAUTHENTICATED", "FORBIDDEN", "NOT_FOUND", "IDEMPOTENCY_CONFLICT", "PARENT_CONFLICT",
                  "REPORT_PENDING", "NO_REPORT", "INVALID_REQUEST", "CAPACITY", "UNAVAILABLE", "INTERNAL_ERROR"]
    request_id: Identifier


class Health(Message):
    status: Literal["ok", "unavailable"]
