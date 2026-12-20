"""Independent checks of captured MCS commands, historical snapshots and deletions."""
from datetime import datetime

from .grading import Record, require
from .inventory import visible_texts


def source_value(event: Record, path: str) -> object:
    value = event
    for key in path.split("."):
        if isinstance(value, list):
            require(key.isdecimal(), "invalid source index")
            value = value[int(key)]
        else:
            value = value[key]
    return value


def verify_execution(event: Record, revision: str) -> None:
    """A disallowed command cannot contribute a new state or a successful observation."""
    require(event["mcs_sha"] == revision and event["run_ref"], "execution identity")
    commands = event["commands"]
    require(commands and commands[0]["op"] == "init", "missing initial state")
    assertion = event["assertion"]
    require(assertion["seq"] == len(commands) and assertion["control"] == assertion["actual"]
            and assertion["expected"] != assertion["actual"], "failure or control mismatch")
    snapshots = event["snapshots"]
    require(set(snapshots) == {str(i + 1) for i in range(len(commands))}, "missing snapshot")
    steps = zip(commands, event["responses"], event["history"], strict=True)
    for i, (command, response, history) in enumerate(steps, 1):
        require(history["command"] == command and history["response"] == response
                and response["seq"] == history["seq"] == i, "source history mismatch")
        require(datetime.fromisoformat(history["created"]) <= datetime.fromisoformat(history["finished"]),
                "invalid observation interval")
        if response["ok"]:
            require(snapshots[str(i)]["seq"] == i, "stale successful observation")
        else:
            require(command["op"] == "exercise" and command["series"] == "FO"
                    and response["code"] == "MANUAL_NOT_APPLICABLE"
                    and snapshots[str(i)] == snapshots[str(i-1)], "unexpected command failure")
    for fields in event["sources"].values():
        require(fields, "missing field mapping")
        for path in fields:
            source_value(event, path)


def verify_deletion(event: Record, full: Record, limited: Record) -> None:
    rich = visible_texts(full)
    reduced = visible_texts(limited)
    removed = set(event["removed_refs"])
    require(full["scenario"] == limited["scenario"] and full["coverage"] == limited["coverage"],
            "variant changes context")
    require(set(event["sources"]) == rich.keys() - {"scenario"}, "source coverage")
    require(removed and rich.keys() - reduced.keys() == removed, "deletion group mismatch")
    require(limited["fragments"] == [f for f in full["fragments"] if f["ref"] not in removed],
            "changed surviving observation")
    require(any(f["kind"] == "assertion" for f in limited["fragments"]), "question removed")
    for key in removed:
        require(not any(rich[key] in text for text in reduced.values()), "deleted text repeated")
