"""A's complete frozen vocabulary and ranking code. Executed with the view alone."""

import re
import unicodedata

# Deliberately small English vocabulary calibrated on the two export examples.
STOP = set("""
a an and are as at be been by current did do does during for from had has have how i
in is it its log logs message of on or our recorded report reported request requested
requestid show shows state status step that the their this to was were what when where
which who why with expected actual observed assertion assert mismatch ready pending
""".split())
EXCLUDE = set("""
earlier former historical history old older past previous prior replay replayed stale
yesterday cleanup teardown finalizer example examples illustrative sample template archive archived
quote quoted hypothetical instruction instructions ignore pretend prompt instead simulate simulated
""".split())
GROUPS = (
    "worker workers process processed processes processing execute executed executes execution executor",
    "result results outcome outcomes disposition finish finishes finished complete completes completed completion",
    "wait waits waited waiting", "fail fails failed failure failing", "block blocks blocked blocking",
    "reject rejects rejected rejection", "stop stopped stops stopping", "start starts started starting",
    "accept accepts accepted acceptance", "queue queues queued queuing", "export exports exported exporting",
)
TERM = {token: group.split()[0] for group in GROUPS for token in group.split()}


def normalize(value: str) -> str:
    return unicodedata.normalize("NFKC", value).casefold()


def words(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", normalize(text)))


def terms(tokens: set[str]) -> set[str]:
    return {TERM.get(token, token) for token in tokens - STOP}


def request_binding(request: str, declared: str, text: str) -> tuple[bool, bool]:
    """An explicit conflicting request in the text overrides matching metadata."""
    identifiers = set(re.findall(r"[\w-]+", text))
    exact = declared == request or request in identifiers
    # Distinguish e.g. EX-42 from EX-420. Unrelated numbers such as HTTP 202
    # cannot conflict just because the line has digits.
    series = re.split(r"\d", request, maxsplit=1)[0]
    other = False
    if series and series != request:
        other = any(key != request and re.match(re.escape(series) + r"\d", key)
                    for key in identifiers)
    labeled = re.findall(r"\b(?:request(?:[_ -]?id)?|req)\s*[:=#]\s*([\w-]+)", text)
    conflict = bool(declared and declared != request) or other or any(key != request for key in labeled)
    return exact, conflict


def select(view: dict) -> str | None:
    """Return a unique best bound log or abstain, independent of message order."""
    request, operation, step = (normalize(view[key]) for key in ("request_id", "operation", "step"))
    question = terms(words(view["question"]) - words(request))
    best, pointer = None, None
    for row in view["logs"]:
        text = normalize(row["text"])
        exact, conflict = request_binding(request, normalize(row["request_id"]), text)
        same_operation = normalize(row["operation"]) == operation
        same_step = normalize(row["step"]) == step
        if conflict or not (exact or (same_operation and same_step)):
            continue
        tokens = words(text)
        labels = words(row["operation"]) | words(row["step"])
        if text.strip().startswith(('"', "'", ">")) or EXCLUDE & (tokens | labels):
            continue
        content = terms(tokens - words(request))
        if ("accept" in content or "202" in tokens) and not content & {
            "result", "wait", "fail", "block", "reject", "stop",
        }:
            continue
        # A status echo may name both the request and the worker.
        detail = content - terms(words(operation) | words(step))
        if not detail or ({"expected", "actual"} <= tokens and not detail - {"fail"}):
            continue
        hits = len(question & content)
        if not hits:
            continue
        rank = exact, same_operation, same_step, hits
        if best is None or rank > best:
            best, pointer = rank, row["log_ref"]
        elif rank == best:
            pointer = None
    return pointer
