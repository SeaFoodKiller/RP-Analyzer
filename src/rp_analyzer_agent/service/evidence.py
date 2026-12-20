"""Resolve one local RP failure and compare saved observations against fresh GETs."""

from dataclasses import asdict, dataclass
from functools import partial
import re
from time import monotonic
from uuid import NAMESPACE_URL, uuid4, uuid5

from rp_analyzer_agent.adapters.reportportal import RPSource
from rp_analyzer_agent.adapters.reportportal.access import LocalGET, Reader, Target, Unreadable, require
from rp_analyzer_agent.adapters.reportportal.durable import DurableReader, retain_response
from rp_analyzer_agent.adapters.reportportal.lineage import resolve_items
from rp_analyzer_agent.investigation.execution import unknown_coverage
from rp_analyzer_agent.recovery.database import Stop, digest, ensure
from .config import Project, Settings
from .storage import VERSION, verify_binding
from .worker_ledger import ServiceLedger, checked_attempts


@dataclass(frozen=True)
class ProjectScope:
    """Before discovery there is no trusted launch cutoff or UUID."""
    reader: str
    project: str


class ProjectGET(LocalGET):
    """Only the configured loopback origin. Retain M2's GET and response checks."""

    def __init__(self, project: Project):
        super().__init__(project.secret())
        self.project = project
        self.origin = project.origin
        self.host = self.origin.removeprefix("http://")
        self.port = int(self.host.rsplit(":", 1)[1])

    def __call__(self, path: str, timeout: float) -> dict:
        reply = super().__call__(path, min(timeout, 6.0 if self.project.log_profile != "off" else 2.0))
        sample = self.project.local_admin_sample
        if sample and reply.get("status") == 200:
            body = reply["body"]
            root = "/api/v1/" + self.project.rp_project
            if path == f"{root}/launch/{sample.launch_id}":
                markers = [a.get("value") for a in body.get("attributes", []) if a.get("key") == "pf.seed_run"]
                require(len(markers) == 1 and re.fullmatch("m20-s1-[0-9a-f]{32}", markers[0]))
                prefix = f"rp-analyzer-m20-s1/{self.project.rp_project}/{markers[0]}/"
                require(body.get("name") == "rp-analyzer-m20-s1" and body.get("mode") == "DEBUG"
                        and body.get("uuid") == sample.launch_uuid == str(uuid5(NAMESPACE_URL, prefix + "launch"))
                        and sample.item_uuid == str(uuid5(NAMESPACE_URL, prefix + "parent")))
            elif path == f"{root}/item/{sample.failed_item_id}":
                require(body.get("uuid") == sample.item_uuid)
        return reply


class ProjectReader(DurableReader):
    def __init__(self, target, transport, *args, **kwargs):
        super().__init__(target, transport, *args, **kwargs)
        ensure(type(transport) is ProjectGET)
        self.mode, self.instance = "http", transport.origin
        self.withheld = set()
        self.sample = transport.project.local_admin_sample
        self.text_enabled = transport.project.log_profile != "off"

    def project_response(self, operation, body):
        retained = super().project_response(operation, body)
        if self.text_enabled:
            from .log_context import capture
            capture(self.ledger.fragments, operation, body, retained)
        self.latest = retained
        return retained

    def verify_identity(self, body: dict) -> None:
        if getattr(self, "sample", None):
            # No ordinary-account fallback. This separate profile requires the M2 role pair.
            return Reader.verify_identity(self, body)
        projects = body.get("assignedProjects")
        require(body.get("userId") == self.target.reader and body.get("userRole") == "USER"
                and isinstance(projects, dict) and isinstance(projects.get(self.target.project), dict)
                and projects[self.target.project].get("projectRole") == "MEMBER", "denied")

    def get(self, operation, suffix, target, **kwargs):
        if operation == "logs" and target in self.withheld:
            self.denied_owners.add(target)
            raise Unreadable("denied")
        return super().get(operation, suffix, target, **kwargs)

    def fresh(self, entry: dict) -> dict:
        """Bypass the business cache while retaining the physical-attempt ledger."""
        ensure(entry["path"].startswith(self.root + "/"))
        size = 30 if entry["operation"] == "retries" else 20
        return Reader.get(self, entry["operation"], entry["path"][len(self.root):],
                          entry["target"], page=entry["page"], size=size)


class ProjectSource(RPSource):
    def bind_series(self, ledger: ServiceLedger) -> None:
        # Run the full hierarchy rules before pinning. The graph consumes these same reads.
        resolve_items(self._reader, self.request)
        ledger.pin(asdict(self._reader.target))

    def withdraw(self, state: dict, denied: set[int]) -> None:
        """A scoped 403 removes this query but preserves reservations against other owners."""
        self._reader.withheld.update(denied)
        lost = {step["itemId"] for step in state.get("steps", []) if step.get("operation") == "logs"
                and step["itemId"] in denied and step["outcome"] != "denied"}
        if not lost:
            return
        self._reader.denied_owners.update(lost)
        for owner in lost:
            self._queries.pop(owner, None)
            self._query_failures.pop(owner, None)
            self._digests.pop(str(owner), None)
        state["evidence"] = [e for e in state["evidence"] if e["source"] != "logs" or e["itemId"] not in lost]
        for step in state["steps"]:
            if step.get("operation") == "logs" and step["itemId"] in lost:
                step.update(outcome="denied", refs=[], coverage=unknown_coverage())
        state["reader_state"] = self.snapshot()
        # Preserve the graph's original approval of independent claims. Neither
        # earlier decisions nor references for a withdrawn owner may reappear.
        visible = {item["id"] for item in state["evidence"]}
        state["claims"] = [claim for claim in state["claims"]
                           if set(claim["support"] + claim["oppose"]) <= visible]
        retained = {claim["id"] for claim in state["claims"]}
        state["decisions"] = [d for d in state["decisions"] if d["claimId"] in retained]


def current_project(db, settings: Settings, row: dict) -> Project:
    project = next((p for p in settings.projects if p.binding_id == row["binding_id"]), None)
    ensure(project and project.enabled, "ACCESS_REVOKED")
    verify_binding(db, project)
    ensure(all(row["spec"].get(k) == v for k, v in project.scope().items()))
    ensure(row["spec"]["policy"] == "rp-service-1")
    if sample := project.local_admin_sample:
        ensure((sample.launch_id, sample.failed_item_id) == (row["launch_id"], row["failed_item_id"]),
               "INVALID_TARGET")
    return project


def require_finished(body: dict) -> None:
    if body.get("status") == "IN_PROGRESS" or "endTime" not in body or body["endTime"] is None:
        raise Stop("NOT_READY")
    ensure(body.get("status") == "FAILED", "INVALID_TARGET")


def locate(ledger: ServiceLedger, row: dict, project: Project, reader: ProjectReader) -> ProjectSource:
    launch, original = row["launch_id"], row["failed_item_id"]
    try:
        run = reader.get("launch", f"/launch/{launch}", launch)
        if not (reader.text_enabled and run.get("hasRetries") is True
                and run.get("status") == "PASSED" and run.get("endTime")):
            require_finished(run)
        item = reader.get("item", f"/item/{original}", original)
        require_finished(item)
        target = Target(project.reader_id, project.rp_project, project.environment, launch, run["uuid"],
                        original, item["uuid"], run["startTime"], run["endTime"])
        source = ProjectSource(
            asdict(target), transport=ProjectGET(project), reader_factory=partial(ProjectReader, ledger=ledger),
            investigation_id="{}-{}".format(*ledger.ids), http_limit=ledger.spec["http_limit"],
            seconds=min(30, ledger.spec["seconds"]),
        )
        ensure(source.request["instance"] == ledger.spec["origin"] == reader.instance)
        source.limits.update(actions=ledger.spec["actions"], reads=ledger.spec["reads"])
        source.bind_series(ledger)
        return source
    except Unreadable as error:
        if error.reason in ("denied", "timeout", "unavailable", "budget_exhausted"):
            raise
        raise Stop("INVALID_TARGET") from None
    except (KeyError, ValueError, TypeError, AttributeError, IndexError, OverflowError):
        raise Stop("INVALID_TARGET") from None


def observed(entries: list[dict]) -> list[dict]:
    return [e for e in entries if e["purpose"] == "observe" and e["outcome"] == "ok"
            and e["operation"] != "identity"]


def compare_sources(ledger: ServiceLedger, reader: ProjectReader, purpose: str) -> set[int]:
    """Check all successful observations, even a prefix ahead of graph progress."""
    ledger.purpose = purpose
    if purpose == "resume":
        reader.check_membership()
    entries = ledger.journal()
    denied = {e["target"] for e in entries if e["operation"] == "logs" and e["outcome"] == "denied"
              and e["response"] == {"status": 403}}
    # A worker may have died between persisting a changed response and
    # retiring the revision. Later matching GETs cannot erase that conflict.
    originals = observed(entries)
    if purpose == "resume":
        pinned = {e["path"]: digest(e["response"]) for e in originals}
        for entry in entries:
            if entry["purpose"] in ("resume", "publish") and entry["operation"] != "identity":
                if entry["outcome"] == "ok":
                    ensure(pinned.get(entry["path"]) == digest(entry["response"]), "SOURCE_CHANGED")
                elif entry["outcome"] in ("not_found", "invalid", "invalid_binding"):
                    raise Stop("SOURCE_CHANGED")
    for entry in originals:
        operation = entry["operation"]
        if operation == "logs" and entry["target"] in denied:
            continue
        try:
            fresh = reader.fresh(entry)
        except Unreadable as error:
            if operation == "logs" and entry["target"] in reader.denied_owners and not reader.revoked:
                denied.add(entry["target"])
                continue
            if not reader.revoked and error.reason in ("invalid", "invalid_binding", "not_found"):
                raise Stop("SOURCE_CHANGED") from None
            raise
        # fresh() returns the stored projection replay. Consult this GET's
        # independently acquired projection, including text fingerprints.
        projection = reader.latest if getattr(reader, "text_enabled", False) else retain_response(operation, fresh)
        ensure(digest(projection) == digest(entry["response"]), "SOURCE_CHANGED")
    ledger.purpose = "observe"
    return denied


class ViewAccess:
    """A separate audit receipt per GET. A view cannot mutate a job or its budget."""

    def __init__(self, db, row):
        self.db = db
        self.ids = row["job"], row["revision"]
        self.fragments = {}
        self.remaining = row["spec"]["http_limit"] + 1
        self.deadline = monotonic() + 30

    def left(self):
        return self.remaining, self.deadline - monotonic()

    def reserve(self, operation, path, target, page):
        self.execution = uuid4().hex
        self.db.execute("""
            INSERT INTO views(job,revision,execution,path,operation) VALUES(%s,%s,%s,%s,%s)
        """, (*self.ids, self.execution, path, operation))
        self.remaining -= 1

    def sent(self):
        pass

    def save(self, outcome, response=None):
        self.db.execute("UPDATE views SET outcome=%s,saved_at=clock_timestamp() WHERE execution=%s",
                        (outcome, self.execution))


def authorize_view(db, row: dict, project: Project) -> None:
    """Check the exact published identity and access to each disclosed range afresh."""
    ensure(row["state"] == "committed" and row["version"] == VERSION and row["target"])
    if sample := project.local_admin_sample:
        ensure((sample.launch_id, sample.failed_item_id) == (row["launch_id"], row["failed_item_id"]), "denied")
    ensure(project.enabled and all(row["spec"].get(k) == v for k, v in project.scope().items()), "denied")
    verify_binding(db, project)
    ids = row["job"], row["revision"]
    saved = db.execute("SELECT * FROM reports WHERE job=%s AND revision=%s", ids).fetchone()
    ensure(saved and saved["checksum"] == digest(
        [*ids, row["spec"], row["snapshot"], saved["report_id"], saved["result"]]))
    disclosed = {e["itemId"] for e in saved["result"]["evidence"] if e["source"] == "logs"}
    reader = ProjectReader(Target(**row["target"]), ProjectGET(project), 1, 30, ledger=ViewAccess(db, row))
    try:
        for entry in observed(checked_attempts(db, row)):
            if entry["operation"] == "logs" and entry["target"] not in disclosed:
                continue
            current = reader.fresh(entry)
            if reader.text_enabled:
                ensure(digest(reader.latest) == digest(entry["response"]), "unavailable")
            if entry["operation"] in ("launch", "item", "suite"):
                ensure(current.get("id") == entry["target"]
                       and current.get("uuid") == entry["response"].get("uuid"), "unavailable")
        reader.check_membership()
    except Unreadable as error:
        raise Stop("denied" if error.reason == "denied" else "unavailable") from None
