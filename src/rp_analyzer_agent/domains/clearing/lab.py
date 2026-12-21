"""Read-only MCS LAB rule selection and evidence checks.

The service binds the authorized original attempt and verifies source spans.
These functions constrain the business conclusions from those observations.
They never turn a candidate topic or model assertion into evidence.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from pathlib import Path
import re
import tomllib

from .lab_review import LAB_REVIEWS


MCS_REVISION = "3e7fe9fe614fe2e626ae763e67066646aaaccd67"
PACK_VERSION = "0.1.2"
PACK_DIGEST = "bc20ab469f90252ce3b9a481e13dd8cf9161f60d4a16f279573d6d340a46ec2b"
MANIFEST = Path(__file__).with_name("mcs_lab.py")


@dataclass(frozen=True)
class LabProfile:
    project: str
    digest: str
    enabled: bool = False
    version: str = PACK_VERSION


@dataclass(frozen=True)
class LabScope:
    """Trusted run identity comes from the service, never from an event ID."""

    project: str
    attempt: str
    run: str
    product: str
    operation: str
    business_date: str = ""
    environment: str = "MCS_LAB"
    revision: str = MCS_REVISION
    authorized: bool = False


@dataclass(frozen=True)
class Rule:
    id: str
    version: str
    meaning: str
    evidence: str
    sources: tuple[str, ...]


@dataclass(frozen=True)
class Selection:
    event: str
    reason: str
    rules: tuple[Rule, ...] = ()


def _known(*values: object) -> bool:
    return all(isinstance(value, str) and value.strip() for value in values)


def _business_day(day: str) -> bool:
    try:
        return date.fromisoformat(day).isoformat() == day
    except (TypeError, ValueError):
        return False


def _scope_gap(scope: LabScope) -> str:
    if scope.authorized is not True:
        return "ACCESS_DENIED"
    if not _known(scope.project, scope.attempt, scope.run):
        return "RUN_UNPROVEN"
    if scope.environment != "MCS_LAB" or scope.revision != MCS_REVISION:
        return "OTHER_LAB_REVISION"
    if scope.product != "IF" or scope.operation not in ("trade_give_up", "ccd"):
        return "OUT_OF_SCOPE"
    if (scope.operation == "ccd" or scope.business_date != "") and not _business_day(scope.business_date):
        return "BUSINESS_DAY_UNPROVEN"
    return ""


def _source_locator(manifest: dict, key: str) -> str:
    source = manifest["sources"][key]
    path, _, lines = source["locator"].partition("#")
    if (not _known(source["kind"], source["summary"])
            or not re.fullmatch(r"L\d+(-L\d+)?", lines)
            or not re.fullmatch("[0-9a-f]{64}", manifest["files"][path])):
        raise ValueError("Invalid source")
    return source["locator"]


def _select_reviewed(manifest: dict, scope: LabScope, event: str) -> Selection:
    pack = manifest["pack"]
    if (pack["id"] != "mcs_lab.clearing" or pack["version"] != PACK_VERSION
            or pack["revision"] != scope.revision or pack["environment"] != scope.environment):
        return Selection(event, "PACK_MISMATCH")
    ids = [row["id"] for row in manifest["rules"]]
    if len(set(ids)) != len(ids):
        return Selection(event, "DUPLICATE_RULE")

    # A missing or disputed prerequisite blocks that event. Independent events
    # can still be checked. Never resolve a conflict by taking the first rule.
    reviews = LAB_REVIEWS.get(PACK_DIGEST, {})
    selected = []
    for row in manifest["rules"]:
        if (row["operation"] != scope.operation or row["product"] != scope.product
                or event not in row["events"]):
            continue
        reviewer, decision = reviews.get(row["id"], ("", "DRAFT"))
        if row["status"] in ("DISPUTED", "WITHDRAWN"):
            return Selection(event, row["status"])
        if decision in ("DISPUTED", "WITHDRAWN"):
            return Selection(event, decision)
        if (decision != "LAB_REVIEWED" or not _known(reviewer)
                or reviewer.strip().casefold() == pack["author"].casefold()):
            return Selection(event, "REVIEW_REQUIRED")
        if not row["sources"]:
            return Selection(event, "SOURCE_MISSING")
        locations = tuple(_source_locator(manifest, key) for key in row["sources"])
        selected.append(Rule(row["id"], row["version"], row["meaning"], row["evidence"], locations))
    return Selection(event, "SELECTED" if selected else "NO_APPLICABLE_RULE", tuple(selected))


def manifest_bytes() -> bytes:
    """Read the exact TOML without importing or executing a data file.

    The package inventory accepts Python files only. The literal is a container,
    not part of the reviewed bytes. Re-read it even when a worker resumes.
    """
    raw = MANIFEST.read_bytes()
    if not raw.startswith(b"TOML = r\'\'\'") or not raw.endswith(b"\'\'\'\n"):
        return b""
    return raw[len(b"TOML = r\'\'\'"):-4]


def select_rules(profile: LabProfile, scope: LabScope, event: str) -> Selection:
    """Recheck the original pin and current authorization before each use."""
    if profile.enabled is not True:
        return Selection(event, "DISABLED")
    if gap := _scope_gap(scope):
        return Selection(event, gap)
    if profile.project != scope.project:
        return Selection(event, "OTHER_PROJECT")
    if profile.digest != PACK_DIGEST or profile.version != PACK_VERSION:
        return Selection(event, "PACK_MISMATCH")
    try:
        content = manifest_bytes()
        if sha256(content).hexdigest() != profile.digest:
            return Selection(event, "PACK_MISMATCH")
        return _select_reviewed(tomllib.loads(content.decode()), scope, event)
    except (OSError, KeyError, TypeError, ValueError):
        return Selection(event, "PACK_INVALID")


_TERMINAL = frozenset({"ACCEPTED", "REJECTED", "EXPIRED"})
_BATCH = frozenset({"SCHEDULED", "WAITING", "CHECKING_FAILED", "PROCESSING",
                    "SUSPENDED", "FAILED", "CANCELLED", "COMPLETED"})


def _blocker(value: str) -> bool:
    dependency, _, status = value.partition(":")
    return value == "TIME" or (dependency == "FO" and status in _BATCH)


def supports_fact(selection: Selection, fact: Mapping[str, object]) -> bool:
    """Check role and value after grounding subject, phase and evidence in the log.

    A successful check admits one observation only. Further checks are required
    to link two observations, publish a difference or explain a dependency.
    """
    if not selection.rules or selection.reason != "SELECTED" or not fact.get("evidence"):
        return False
    subject, value, role = fact.get("subject"), fact.get("value"), fact.get("role")
    if not _known(subject, value, role):
        return False
    event = selection.event
    if event == "POSITION":
        return (role in ("before", "after", "actual", "expected", "observed")
                and fact.get("unit") in ("lot", "lots", "张")
                and re.fullmatch(r"[+-]?[0-9]{1,24}", value) is not None)
    if fact.get("unit", ""):
        return False
    if event == "GIVE_REQUEST":
        if role == "request":
            return value.casefold() in ("accepted for processing", "request accepted",
                                        "registered", "已登记", "已受理", "give_request")
        return role == "observed" and value == "PENDING"
    if event == "GIVE_RECEIPT":
        return role in ("confirmed", "observed") and value in ("ACCEPTED", "REJECTED")
    if event == "GIVE_EXPIRED":
        return role == "observed" and value == "EXPIRED"
    if event == "REQUEST_STATUS":
        return role in ("expected", "actual", "observed") and (value in _TERMINAL or value == "PENDING")
    if not _known(fact.get("phase")):
        return False
    if event == "CCD_STATUS":
        return (subject in ("IF", "FO") and role in ("expected", "actual", "observed")
                and value in _BATCH)
    if event == "CCD_BLOCKERS":
        return subject == "IF" and role == "blocked_by" and (value == "none" or _blocker(value))
    return False


@dataclass(frozen=True)
class GiveRequest:
    scope: LabScope
    request: str
    leg: str = ""
    series: str = ""
    sender: str = ""
    receiver: str = ""


def match_receipt(receipt: GiveRequest, registrations: Iterable[GiveRequest]) -> GiveRequest | None:
    """Bind a short receipt to the only compatible registration in this run.

    Repeated identical rows are one observation. A reused ID with different
    registration data cannot be resolved by proximity or by choosing a leg.
    """
    scope = receipt.scope
    if _scope_gap(scope) or scope.operation != "trade_give_up" or not _known(receipt.request):
        return None
    candidates = {
        row for row in registrations
        if row.request == receipt.request and row.scope.project == scope.project
        and row.scope.attempt == scope.attempt and row.scope.run == scope.run
        and row.scope.authorized is True
    }
    if len(candidates) != 1:
        return None
    request = candidates.pop()
    if request.scope != scope:
        return None
    for field in ("leg", "series", "sender", "receiver"):
        left, right = getattr(request, field), getattr(receipt, field)
        if left and right and left != right:
            return None
    return request


@dataclass(frozen=True)
class TerminalOutcome:
    status: str | None
    conflict: bool


def terminal_outcome(request: str, facts: Iterable[Mapping[str, object]]) -> TerminalOutcome:
    """Use only previously bound facts of one lifecycle. Keep all input citations."""
    if not _known(request):
        return TerminalOutcome(None, False)
    seen = {
        fact["value"] for fact in facts
        if fact.get("subject") == request and fact.get("role") in ("actual", "observed", "confirmed")
        and fact.get("evidence") and fact.get("value") in _TERMINAL
    }
    return TerminalOutcome(next(iter(seen)) if len(seen) == 1 else None, len(seen) > 1)


@dataclass(frozen=True)
class Holding:
    scope: LabScope
    account: str
    series: str
    direction: str
    unit: str
    basis: str
    observed_at: str
    lots: int
    role: str
    reference: str


def position_difference(expected: Holding, readings: Iterable[Holding]) -> int | None:
    """Compare a cited expectation with one unambiguous independent holding."""
    if (_scope_gap(expected.scope) or expected.scope.operation != "trade_give_up"
            or expected.role != "expected" or type(expected.lots) is not int
            or not _known(expected.account, expected.series, expected.observed_at, expected.reference)
            or expected.unit not in ("lot", "lots", "张")
            or (expected.basis, expected.direction) not in (
                ("gross", "long"), ("gross", "short"), ("positions", "net"))):
        return None
    keys = ("scope", "account", "series", "direction", "unit", "basis", "observed_at")
    actual = {
        row.lots for row in readings
        if row.role == "readback" and _known(row.reference) and row.reference != expected.reference
        and type(row.lots) is int and all(getattr(row, k) == getattr(expected, k) for k in keys)
    }
    if expected.basis == "gross" and any(n < 0 for n in actual | {expected.lots}):
        return None
    return actual.pop() - expected.lots if len(actual) == 1 else None


@dataclass(frozen=True)
class Check:
    scope: LabScope
    cycle: str
    revision: str
    target: str
    number: int


@dataclass(frozen=True)
class TaskStatus:
    check: Check
    status: str
    reference: str


@dataclass(frozen=True)
class BlockerRead:
    check: Check
    coverage: str
    items: tuple[str, ...] = ()
    reference: str = ""


@dataclass(frozen=True)
class CheckOutcome:
    status: str | None
    coverage: str
    listed: frozenset[str] = frozenset()
    waiting_on: frozenset[str] = frozenset()


def _target_check(check: Check) -> bool:
    return (not _scope_gap(check.scope) and check.scope.operation == "ccd"
            and _known(check.cycle, check.revision) and check.target == "IF"
            and type(check.number) is int and check.number > 0)


def explain_check(target: Check, states: Iterable[TaskStatus], details: Iterable[BlockerRead]) -> CheckOutcome:
    """Distinguish a list entry from the reason a particular target is waiting.

    Callers retain the original rows and their citations, including incompatible
    observations. A conflict withholds the affected interpretation.
    """
    if not _target_check(target):
        return CheckOutcome(None, "UNBOUND")
    observed = {row.status for row in states if row.check == target
                and row.status in _BATCH and _known(row.reference)}
    status = next(iter(observed)) if len(observed) == 1 else None
    rows = [row for row in details if row.check == target]
    if any(row.coverage == "denied" for row in rows):
        return CheckOutcome(status, "DENIED")
    if len(observed) > 1:
        return CheckOutcome(None, "STATUS_CONFLICT")
    visible = [row for row in rows if row.coverage in ("complete", "partial") and _known(row.reference)]
    if not visible:
        return CheckOutcome(status, "MISSING")
    if any(not _blocker(item) for row in visible for item in row.items):
        return CheckOutcome(status, "UNRECOGNIZED_BLOCKER")
    complete = {frozenset(row.items) for row in visible if row.coverage == "complete"}
    listed = frozenset(item for row in visible for item in row.items)
    if any(items != listed for items in complete) or len(listed - {"TIME"}) > 1:
        return CheckOutcome(status, "LIST_CONFLICT")
    if not complete:
        coverage = "PARTIAL"
    elif listed:
        coverage = "COMPLETE"
    else:
        coverage = "EMPTY_WHILE_WAITING" if status == "WAITING" else "EMPTY"
    return CheckOutcome(status, coverage, listed, listed if status == "WAITING" else frozenset())


def dependency_revision(target: Check, upstream: TaskStatus) -> str:
    """Compare an independent FO observation. A blocker string is never a readback."""
    other = upstream.check
    if (not _target_check(target) or other.target != "FO" or other.scope != target.scope
            or other.cycle != target.cycle or not _known(upstream.reference)
            or upstream.status not in _BATCH):
        return "UNBOUND"
    if not _known(other.revision):
        return "REVISION_UNPROVEN"
    return "SAME_REVISION" if target.revision == other.revision else "OTHER_REVISION"
