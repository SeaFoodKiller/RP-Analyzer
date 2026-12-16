"""Freeze the two application arms' shared public inputs. No trial IDs or grades."""

from hashlib import sha256
import json

from ..shared import make_attempts

ATTEMPTS_SHA256 = "968772c597b365326a57d68bb360f342934f29e5cc032a22d99fae04e07e8825"


def attempts() -> dict[str, dict]:
    """Keep C02/C03 byte-compatible with the public starter pack before removing case IDs."""
    rows = make_attempts.build()
    raw = (json.dumps(rows, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()
    if sha256(raw).hexdigest() != ATTEMPTS_SHA256:
        raise ValueError("changed attempts-v1 inputs")
    return {row["case_id"]: dict(request=row["request"], evidence=row["evidence"])
            for row in rows if row["case_id"] in ("C02", "C03")}


def pairs(native: list[dict]) -> list[dict]:
    """Reuse the six selected recovery scripts exactly, including their restart points."""
    by_key = {script["key"]: script for script in native}
    shared = ("review1_intact", "review1_wrong", "review2_intact", "review2_wrong",
              "retry_passed_early", "page2_missing_stats")
    return [
        dict(key="C02", source="C02", checkpoint="none", change="intact"),
        dict(key="C03", source="C03", checkpoint="none", change="intact"),
        dict(key="B1_complete", source="complete", checkpoint="b1", change="intact"),
        dict(key="B1_timeout", source="page2_timeout", checkpoint="b1", change="intact"),
        *(by_key[key].copy() for key in shared),
    ]
