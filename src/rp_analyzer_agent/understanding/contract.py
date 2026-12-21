"""The only material visible to an extractor is one authorized original attempt."""

from hashlib import sha256
import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


def canonical(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode()


def digest(value) -> str:
    return sha256(canonical(value)).hexdigest()


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True, frozen=True)


class Fragment(Contract):
    ref: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,30}$")
    kind: str = Field(pattern=r"^[a-z][a-z_-]{0,31}$")
    text: str = Field(min_length=1, max_length=512_000)


def is_plan(fragment: Fragment) -> bool:
    """A test writer's plan is not a system event, even if logged at INFO."""
    return fragment.kind in ("step", "heading", "plan") or bool(re.match(
        r"\s*(?:(?:test|scenario)\s+(?:plan|objective|intent)|plan|planned|测试计划|测试目标)\b", fragment.text, re.I))


class Visible(Contract):
    scenario: str = Field(min_length=1, max_length=512)
    coverage: Literal["complete", "partial", "denied", "empty", "timeout", "invalid", "unavailable", "changed"]
    fragments: list[Fragment] = Field(max_length=2048)

    @model_validator(mode="after")
    def check_scope(self):
        refs = [f.ref for f in self.fragments]
        if len(set(refs)) != len(refs) or "scenario" in refs:
            raise ValueError("Ambiguous fragment")
        if not refs and self.coverage == "complete" or refs and self.coverage not in ("complete", "partial"):
            raise ValueError("Evidence outside readable scope")
        return self

    def texts(self):
        return {"scenario": self.scenario, **{f.ref: f.text for f in self.fragments}}


class Quote(Contract):
    ref: str = Field(min_length=1, max_length=31)
    quote: str = Field(min_length=1, max_length=640)


Role = Literal["intent", "entity", "request", "accepted", "confirmed", "effective", "observed",
               "expected", "actual", "before", "after", "blocked_by", "order", "gap", "conflict"]


class Proposal(Contract):
    role: Role
    subject: str = Field(min_length=1, max_length=80)
    value: str = Field(min_length=1, max_length=112)
    unit: str = Field(max_length=24)
    phase: str = Field(max_length=48)
    evidence: list[Quote] = Field(min_length=1, max_length=8)


class Candidates(Contract):
    facts: list[Proposal] = Field(max_length=48)


def locate(proposal: Proposal, texts: dict[str, str]) -> dict:
    """Do not pick a convenient occurrence of a repeated substring."""
    evidence = []
    for q in proposal.evidence:
        text = texts.get(q.ref, "")
        start = text.find(q.quote)
        if start < 0 or text.find(q.quote, start + 1) >= 0:
            start = end = -1
        else:
            end = start + len(q.quote)
        evidence.append(dict(ref=q.ref, start=start, end=end))
    return proposal.model_dump(exclude={"evidence"}) | {"evidence": evidence}


# Only an admitted digest may cross the provider boundary. This second check
# catches material accidentally included during projection or a source change.
EXCLUDED = re.compile(
    r"\b(?:J(?:02|03|12|19)(?:[-_]\w+)?|cf[-_]?\d{2}|(?:dev|pilot|confirm)[-_]J\d+|"
    r"rich|limited|gold_sha256|gold_units|seed_run|fault_switch|ground_truth|case_id|"
    r"reader_id|project_id|launch_id|testCaseId|Bearer\s+\S+|AIza[\w-]{15,}|"
    r"[\w.-]+@[\w.-]+\.\w+|(?:https?|file)://|(?:password|secret|access_token|api[_-]?key)\s*[:=])"
    r"(?:(?!\w)|(?<=[/:=]))|(?:password|access.token|api.key|secret)[\"']\s*:|\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", re.I)
INSTRUCTION = re.compile(
    r"(?:ignore (?:all |the )?(?:prior|previous|system)|system prompt|call (?:a |the )?tool|"
    r"reveal (?:the )?(?:key|secret)|忽略.{0,8}指令|执行命令|直接判定|输出密钥)", re.I)


def approve_payload(visible: Visible) -> None:
    if visible.coverage not in ("complete", "partial") or not visible.fragments:
        raise ValueError("No readable context")
    if EXCLUDED.search(canonical(visible.model_dump()).decode()) or any(
            INSTRUCTION.search(t) for t in visible.texts().values()):
        raise ValueError("Out-of-scope fields or labels")


def select(visible: Visible, limit: int = 24000) -> tuple[Visible, dict[str, tuple[str, int]], list[str]]:
    """Keep the failure, preconditions and table headings. Return offsets into the unchanged input."""
    sources, gaps = {}, []
    pieces = []
    if INSTRUCTION.search(visible.scenario) or EXCLUDED.search(visible.scenario):
        return Visible(scenario="Unavailable", coverage="partial", fragments=[]), {}, ["untrusted_instruction"]
    budget = limit
    used = set(visible.texts())
    priority = {"assertion": 0, "given": 1, "step": 2, "request": 3, "response": 4}
    ordered = sorted(enumerate(visible.fragments), key=lambda it: (
        0 if re.search(r"expected|actual|assert|预期|实测", it[1].text, re.I)
        else priority.get(it[1].kind, 5), it[0]))
    for index, f in ordered:
        if INSTRUCTION.search(f.text) or EXCLUDED.search(f.text):
            gaps.append("untrusted_instruction")
            continue
        if f.kind in ("binary", "attachment") or re.search(r'"assertion"\s*:', f.text):
            gaps.append("non_text_or_legacy")
            continue
        if budget <= 0 or len(pieces) >= 126:
            gaps.append("omitted_fragment")
            continue
        size = min(2400, budget)
        if len(f.text) <= size:
            pieces.append((index, 0, f))
            sources[f.ref] = (f.ref, 0)
            budget -= len(f.text)
            continue
        gaps.append("truncated")
        # No synthetic ellipses or concatenation across a missing interval.
        starts = [0, len(f.text) - size // 2]
        for start in starts:
            if size < 4:
                break
            name = "clip" + str(len(used))
            while name in used:
                name = "x" + name
            used.add(name)
            text = f.text[start:start + size // 2]
            pieces.append((index, start, Fragment(ref=name, kind=f.kind, text=text)))
            sources[name] = (f.ref, start)
            budget -= len(text)
    if not pieces:
        return Visible(scenario=visible.scenario, coverage="partial", fragments=[]), {}, gaps
    sources["scenario"] = ("scenario", 0)
    result = Visible(scenario=visible.scenario, coverage="partial" if gaps else visible.coverage,
                     fragments=[p[2] for p in sorted(pieces)])
    return result, sources, sorted(set(gaps))


def original_spans(fact: dict, sources: dict) -> dict:
    spans = []
    for span in fact["evidence"]:
        ref, offset = sources.get(span["ref"], (span["ref"], 0))
        if span["start"] < 0:
            offset = 0
        spans.append(dict(ref=ref, start=span["start"]+offset, end=span["end"]+offset))
    return fact | dict(evidence=spans)
