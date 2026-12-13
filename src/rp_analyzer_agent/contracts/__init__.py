"""Public m1.v1 wire types. No adapter, client or grading material enters state."""

from typing import Literal, NotRequired, Protocol, TypedDict


VERSION = "m1.v1"
AMOUNT_RULE = "synthetic-amount-v1"
# Only a calculation's read step reports coverage. A returned batch has one shape.
CALCULATION_BATCH_FIELDS = {
    "id", "source", "version", "scope", "attemptId", "itemId", "eventTime", "capturedAt",
    "complete", "redacted", "outcome", "rows",
}
CALCULATION_ROW_FIELDS = (
    "id", "attemptId", "assertionId", "time", "currency", "snapshot", "source", "version",
    "rule", "quantity", "unit", "validFrom", "validUntil", "side",
)
type Operation = Literal["items", "logs", "reference", "trace"]
type Outcome = Literal["complete", "empty", "partial", "denied", "unavailable", "timeout", "invalid"]


class Scope(TypedDict):
    instance: str
    project: str
    environment: str
    launchId: int


class Request(Scope):
    investigationId: str
    attemptId: int
    cutoff: str
    authority: str
    profile: str
    goal: str
    assertionId: NotRequired[str]
    rule: NotRequired[str]


class Budget(TypedDict):
    actions: int
    reads: int


class Limits(Budget):
    seconds: float


class EvidenceSource(Protocol):
    """A single scoped reader. Permissions may change during a run."""

    def permitted(self, operation: Operation) -> bool: ...

    def read(self, operation: Operation, item_id: int) -> dict: ...


class Coverage(TypedDict):
    total: int | None
    pages: list[int]
    pageSize: int | None
    returned: int


class Evidence(TypedDict):
    id: str
    source: Operation
    version: str
    scope: Scope
    attemptId: int
    itemId: int
    eventTime: str | None
    capturedAt: str
    complete: bool
    redacted: bool
    # Different sources expose only fields used by their checks.
    uuid: NotRequired[str]
    launchId: NotRequired[int]
    testCaseId: NotRequired[str]
    type: NotRequired[str]
    parent: NotRequired[int]
    status: NotRequired[str]
    hasChildren: NotRequired[bool]
    rawType: NotRequired[str]
    hasNestedSteps: NotRequired[bool]
    hasStats: NotRequired[bool]
    endTime: NotRequired[str]
    mapping: NotRequired[str]
    page: NotRequired[int]
    retries: NotRequired[list[dict]]
    sameName: NotRequired[bool]
    outcome: NotRequired[Outcome]
    coverage: NotRequired[Coverage]
    assertion: NotRequired[dict]
    rows: NotRequired[list[dict]]


class Route(TypedDict):
    action: Literal["run", "stop"]
    mode: Literal["deterministic"]
    policy: str
    skill: str | None
    version: str
    reason: str
    missing: list[str]
    operation: NotRequired[Operation]
    itemId: NotRequired[int]


class Step(Route):
    step: int
    charged: Budget
    remaining: Budget
    refs: list[str]
    requestId: NotRequired[str]
    outcome: NotRequired[Outcome]
    coverage: NotRequired[Coverage]


class Claim(TypedDict):
    id: str
    kind: str
    attemptId: int
    values: dict[str, str | int | list[int]]
    support: list[str]
    oppose: list[str]
    rule: str
    versions: dict[str, str]


class Decision(TypedDict):
    claimId: str
    disposition: Literal["verified", "open", "rejected"]
    reason: str
    checked: list[str]
    missing: list[str]
    published: bool


class Report(TypedDict):
    attemptId: int
    cutoff: str
    facts: list[str]
    hypotheses: list[str]
    limitations: list[str]
    nextCheck: str | None
    stopReason: str


class Feedback(TypedDict):
    reference: str
    source: str
    status: str
    time: str


class Investigation(TypedDict):
    """The ordered record also serves as minimal experience for this run only."""

    version: str
    request: Request
    limits: Limits
    remaining: Budget
    skills: dict[str, str]
    steps: list[Step]
    evidence: list[Evidence]
    claims: list[Claim]
    decisions: list[Decision]
    report: NotRequired[Report]
    feedback: NotRequired[Feedback]
