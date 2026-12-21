"""Loopback v1 HTTP surface. Health never touches an evidence source."""

from contextlib import contextmanager
import json
import re
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, FastAPI, Header, Path, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.security import HTTPBearer
import psycopg
from starlette.exceptions import HTTPException
from starlette.concurrency import run_in_threadpool

from rp_analyzer_agent.adapters.reportportal.access import unique_fields
from rp_analyzer_agent.recovery.database import Stop
from .config import Alias, Identifier, load_settings
from .messages import Error, Health, History, Lookup, Number, Report, Revision, Revise, Status, Submit
from .operations import Access, Refusal, admit, status, visible_job
from .projection import read_report
from .storage import connect, healthy, verify_binding

app = FastAPI(title="RP Analyzer Service", version="0.1.0", redoc_url=None, redirect_slashes=False)
bearer = HTTPBearer(scheme_name="ServiceCaller", auto_error=False)
Key = Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[a-zA-Z0-9._:-]{1,128}$")]
ProjectHeader = Annotated[Alias, Header(alias="X-Analyzer-Project")]
Job = Annotated[Identifier, Path()]
BUSINESS = "/api/v1/investigations"


def errors(*codes):
    return {code: {"model": Error} for code in codes}


MUTATION = {**errors(409, 429), 202: {"model": Status, "content": {"application/json": {
    "schema": {"allOf": [{"type": "object", "properties": {"status": {"const": "QUEUED"}}}]}
}}}}


def validate_wire(request: Request, query: set[str]) -> None:
    for name in ("authorization", "idempotency-key", "x-analyzer-project", "content-type"):
        if len(request.headers.getlist(name)) > 1:
            raise ValueError()
    params = request.query_params
    if set(params) - query or len(params.multi_items()) != len(params):
        raise ValueError()
    for name, value in (*params.items(), *request.path_params.items()):
        if name in {"revision", "after", "limit", "launch_id", "failed_item_id"}:
            if not re.fullmatch(r"[0-9]{1,19}", value):
                raise ValueError()


class BusinessRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()
        query = {param.alias for param in self.dependant.query_params}

        async def checked(request: Request):
            request.state.access = Access(uuid4().hex, self.operation_id)
            try:
                validate_wire(request, query)
                raw = await request.body()
                if request.method == "POST":
                    media = request.headers.get("content-type", "").split(";")[0].strip().lower()
                    if media != "application/json" or len(raw) > 4096:
                        raise ValueError()
                    json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
                elif raw:
                    raise ValueError()
            except (ValueError, RecursionError):
                raise Refusal(422, "INVALID_REQUEST") from None
            return await handler(request)
        return checked


routes = APIRouter(route_class=BusinessRoute, dependencies=[Depends(bearer)],
                   responses=errors(401, 403, 422, 500, 503))


def settings_now():
    try:
        return load_settings()
    except (ValueError, KeyError, OSError):
        raise Refusal(503, "UNAVAILABLE") from None


@contextmanager
def authorized(request: Request, alias: str):
    access = request.state.access
    settings = settings_now()
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    project = access.authorize(settings, token if scheme.lower() == "bearer" else "", alias)
    with connect() as db:
        verify_binding(db, project)
        request.state.storage_available = True
        yield db, access, project, settings
        if access.operation == "report":
            # A slow authorization round trip can straddle a service grant change.
            current = Access(access.request_id, access.operation)
            binding = current.authorize(settings_now(), token, alias)
            if binding.scope() != project.scope() or current.caller_id != access.caller_id:
                raise Refusal(403, "FORBIDDEN")
        access.audit(db, "ok")


def audit_failure(access, code):
    try:
        with connect() as db:
            access.audit(db, code)
    except (Stop, psycopg.Error):
        pass


@app.exception_handler(Refusal)
@app.exception_handler(RequestValidationError)
@app.exception_handler(HTTPException)
@app.exception_handler(Stop)
@app.exception_handler(psycopg.Error)
async def error_response(request: Request, exc):
    if isinstance(exc, Refusal):
        failure = exc
    elif isinstance(exc, (Stop, psycopg.Error)):
        failure = Refusal(503, "UNAVAILABLE")
    elif isinstance(exc, HTTPException) and exc.status_code in (404, 405):
        failure = Refusal(404, "NOT_FOUND")
    else:
        failure = Refusal(422, "INVALID_REQUEST")
    access = getattr(request.state, "access", None)
    if access and (failure.status != 503 or getattr(request.state, "storage_available", False)):
        await run_in_threadpool(audit_failure, access, failure.code)
    body = Error(code=failure.code, request_id=access.request_id if access else uuid4().hex)
    return JSONResponse(body.model_dump(), status_code=failure.status)


@app.middleware("http")
async def controlled_failure(request: Request, call_next):
    try:
        response = await call_next(request)
    except Exception:
        response = await error_response(request, Refusal(500, "INTERNAL_ERROR"))
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health/live", operation_id="live")
def live() -> Health:
    return Health(status="ok")


@app.get("/health/ready", operation_id="ready", responses={503: {"model": Health}})
def ready(response: Response) -> Health:
    try:
        settings = settings_now()
        with connect() as db:
            for project in settings.projects:
                verify_binding(db, project)
            if healthy(db, settings):
                return Health(status="ok")
    except (Stop, psycopg.Error, Refusal):
        pass
    response.status_code = 503
    return Health(status="unavailable")


@routes.post(BUSINESS, operation_id="submit", responses=MUTATION)
def submit(request: Request, response: Response, body: Submit, key: Key) -> Status:
    with authorized(request, body.project) as auth:
        response.status_code, result = admit(*auth, key, body)
        return result


@routes.get(BUSINESS, operation_id="lookup")
def lookup(request: Request, project: Alias, launch_id: Number, failed_item_id: Number) -> Lookup:
    with authorized(request, project) as (db, access, binding, _):
        series = db.execute("""
            SELECT job FROM investigations WHERE binding_id=%s AND launch_id=%s AND failed_item_id=%s
        """, (access.binding_id, launch_id, failed_item_id)).fetchone()
        return Lookup(items=[status(visible_job(db, access, series["job"]), binding)] if series else [])


BY_ID = BUSINESS + "/{investigation_id}"


@routes.get(BY_ID, operation_id="status", responses=errors(404))
def current(request: Request, investigation_id: Job, project: ProjectHeader, revision: Revision = None) -> Status:
    with authorized(request, project) as (db, access, binding, _):
        return status(visible_job(db, access, investigation_id, revision), binding)


@routes.get(BY_ID + "/revisions", operation_id="history", responses=errors(404))
def history(request: Request, investigation_id: Job, project: ProjectHeader,
            after: Annotated[int, Query(ge=0, le=2**31-1)] = 0,
            limit: Annotated[int, Query(ge=1, le=100)] = 20) -> History:
    with authorized(request, project) as (db, access, binding, _):
        visible_job(db, access, investigation_id)
        rows = db.execute("""
            SELECT j.*, r.report_id IS NOT NULL AS has_report FROM jobs j LEFT JOIN reports r USING(job,revision)
            WHERE j.job=%s AND j.binding_id=%s AND j.revision>%s ORDER BY j.revision LIMIT %s
        """, (investigation_id, access.binding_id, after, limit+1)).fetchall()
        page = [status(row, binding) for row in rows[:limit]]
        return History(items=page, next_after=page[-1].revision if len(rows) > limit else None)


@routes.post(BY_ID + "/revisions", operation_id="revise", responses={**MUTATION, **errors(404)})
def revise(request: Request, response: Response, investigation_id: Job, project: ProjectHeader,
           body: Revise, key: Key) -> Status:
    with authorized(request, project) as auth:
        response.status_code, result = admit(*auth, key, body, investigation_id)
        return result


@routes.get(BY_ID + "/revisions/{revision}/report", operation_id="report", responses=errors(404, 409))
def report(request: Request, investigation_id: Job, project: ProjectHeader, revision: Revision) -> Report:
    with authorized(request, project) as (db, access, binding, _):
        from .trace import span, annotate
        row = visible_job(db, access, investigation_id, revision)
        with span("authorized_readback", investigation=investigation_id, revision=revision,
                  execution=row["execution"], mode=binding.lab_mode):
            report = read_report(db, row, binding)
            annotate(decision="ACCEPT", report_version=report.report_id, projection=report.model_dump(mode="json"))
            return report


app.include_router(routes)
