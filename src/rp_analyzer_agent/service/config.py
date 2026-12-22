"""Resolve current service grants and dedicated project readers from local settings."""

import json
import os
from pathlib import Path
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from rp_analyzer_agent.adapters.reportportal.access import unique_fields
from rp_analyzer_agent.m32r.contracts import StudyArm

Alias = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,62}$")]
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")]
Operation = Literal["submit", "lookup", "status", "history", "report", "revise"]


class Identity(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)
    credential_ref: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{0,79}$")]
    enabled: bool = True

    def secret(self) -> str:
        token = os.environ[self.credential_ref]
        if not re.fullmatch(r"[A-Za-z0-9._~-]{16,512}", token):
            raise ValueError("Invalid local credential")
        return token


class Caller(Identity):
    caller_id: Identifier
    grants: dict[Alias, list[Operation]]


class LocalS1(BaseModel):
    """Explicit single-target exception for the authorized local synthetic drill."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    launch_id: int = Field(ge=1, le=2**63-1)
    failed_item_id: int = Field(ge=1, le=2**63-1)
    launch_uuid: Identifier
    item_uuid: Identifier


class Project(Identity):
    project: Alias
    binding_id: Identifier
    reader_id: Identifier
    instance: Identifier
    environment: Identifier
    rp_project: Identifier
    origin: str
    local_admin_sample: LocalS1 | None = None
    log_profile: Literal["off", "A", "B", "C"] = "off"
    lab_mode: Literal["live_service", "replay_service"] | None = None
    fixture_mode: bool = False
    domain_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    approved_study: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    m32r_arm: StudyArm | None = None

    @model_validator(mode="after")
    def check_analysis(self):
        if self.m32r_arm is not None and (self.environment != "m32r" or not self.lab_mode):
            raise ValueError("m32r_arm requires m32r LAB scope")
        if self.fixture_mode and (not self.domain_digest or self.lab_mode != "replay_service"):
            raise ValueError("Fixtures require isolated, domain-enabled replay")
        if self.lab_mode:
            if (self.environment not in ("m32", "m32r") or self.local_admin_sample or self.log_profile != "A"
                    or self.approved_study or not self.origin.startswith("http://127.0.0.1:")):
                raise ValueError("LAB requires an ordinary local model-free project")
            return self
        if self.domain_digest:
            raise ValueError("Missing LAB scope")
        if self.log_profile != "off" and (self.local_admin_sample or self.environment != "m31"):
            raise ValueError("Log analysis needs an ordinary synthetic project")
        if (self.log_profile in ("B", "C")) != bool(self.approved_study):
            raise ValueError("Bind the exact approved study")
        return self

    @field_validator("origin")
    @classmethod
    def loopback_only(cls, value: str) -> str:
        if value != "http://rp-2607.localhost:18080":
            match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})", value)
            if not match or int(match[1]) > 65535:
                raise ValueError("Expected local RP")
        return value

    def scope(self) -> dict:
        exclude = {"credential_ref", "enabled", "project"}
        if not self.fixture_mode:
            exclude.add("fixture_mode")
        if not self.lab_mode:
            exclude.update(("lab_mode", "domain_digest"))
        if self.m32r_arm is None:
            exclude.add("m32r_arm")
        if self.log_profile == "off":
            exclude.update(("log_profile", "approved_study"))
        fields = self.model_dump(exclude=exclude)
        if self.log_profile != "off":
            if self.environment == "m32r" and self.lab_mode:
                fields["interpretation_version"] = "m32r-v1"
            else:
                fields["interpretation_version"] = "scoped-lab-v1" if self.lab_mode else "original-log-v2"
        return fields


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)
    projects: list[Project] = Field(min_length=1)
    callers: list[Caller] = Field(min_length=1)
    lease_seconds: int = Field(default=10, ge=1, le=120)
    heartbeat_seconds: int = Field(default=5, ge=2, le=60)
    seconds: int = Field(default=120, ge=1, le=3600)
    http_limit: int = Field(default=96, ge=1, le=256)
    capacity: int = Field(default=16, ge=1, le=1024)
    project_capacity: int = Field(default=8, ge=1, le=1024)

    @model_validator(mode="after")
    def unambiguous(self):
        def unique(values):
            values = list(values)
            if len(values) != len(set(values)):
                raise ValueError("Ambiguous binding or identity")

        for project in self.projects:
            if project.local_admin_sample and not (
                len(self.projects) == 1 and project.origin == "http://rp-2607.localhost:18080"
                and project.instance == "local-rp-2607" and project.environment == "sim"
                and project.rp_project == project.reader_id + "_personal"
            ):
                raise ValueError("Local S1 requires a dedicated personal project")
        names = [p.project for p in self.projects]
        unique(names)
        unique(p.binding_id for p in self.projects)
        unique((p.origin, p.rp_project, p.environment) for p in self.projects)
        unique((p.instance, p.rp_project, p.environment) for p in self.projects)
        unique([p.reader_id for p in self.projects] + [c.caller_id for c in self.callers])
        unique(x.credential_ref for x in self.projects + self.callers)
        unique(x.secret() for x in self.projects + self.callers if x.enabled)
        for caller in self.callers:
            if not set(caller.grants).issubset(names):
                raise ValueError("Unknown project")
            for grants in caller.grants.values():
                unique(grants)
        return self


def load_settings() -> Settings:
    path = Path(os.environ["ANALYZER_CONFIG"])
    return Settings.model_validate(json.loads(path.read_bytes(), object_pairs_hook=unique_fields))
