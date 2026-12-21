"""Render only observed fields. Keep source paths and deletion membership private."""
from __future__ import annotations

from recipes import Record

PUBLIC_WORDING = {
    "give": (
        "{time} IF give-up {request} leg {leg} | {sender} to {to}, {qty} lots. "
        "Submit accepted for processing, {status}."
    ),
    "take": "{time} GIVE_RECEIPT for {request} — receiver {to} returned {status}.",
    "expiry": "{time} 收市后 {request} 的期末查询返回 {status}。",
    "poll": "{time} {scope} check #{attempt} returned {status}.",
    "blockers": "{cycle} / {scope} check #{attempt} — blockers: {blockers}",
    "assertion": "{time} {label} {result} — expected {expected}, actual {actual}.",
}


class TestLog:
    """One Cucumber step. The replay uses these same fields after shutdown."""

    def __init__(self, receipt: Record) -> None:
        self.receipt = receipt
        self.params = receipt["parameters"]
        self.target = self.params["target"]
        self.stops = receipt["stops"]
        self.wording = PUBLIC_WORDING | self.params.get("templates", {})
        self.fragments: list[Record] = []

    def emit(self, text: str, paths: list[str], remove: bool = False) -> None:
        ref = f"s{len(self.receipt['sources']) + 1}"
        self.fragments.append({"ref": ref, "text": text})
        self.receipt["sources"][ref] = paths
        if remove:
            self.receipt["removed_refs"].append(ref)

    def context(self, state: Record, path: str) -> None:
        if self.params["family"] == "J03":
            text = f"业务日 {state['day']} HKT | IF 成交转出 Trade Give-Up | 成交 M6"
            self.emit(text, [path + ".day", path + ".trades.M6"])
        else:
            text = f"业务日 {state['day']} HKT | CCD {self.params['cycle']} revision {state['revision']} | 目标 IF"
            self.emit(text, [path + ".day", path + ".revision", "parameters.cycle", "parameters.target"])

    def transfer(self, seq: int, state: Record, path: str, command: Record) -> None:
        time = state["at"][:5]
        if command["op"] == "close":
            row = state["gives"][self.target]
            if row["status"] == "EXPIRED":
                text = self.wording["expiry"].format(time=time, request=self.target, status=row["status"])
                self.emit(text, [path + ".at", path + ".gives." + self.target], remove=True)
            return
        request = command["request"]
        row = state["gives"][request]
        if self.receipt["responses"][seq - 1]["result"] != row:
            raise ValueError("reply and ledger disagree")
        fields = [path + ".at", path + ".gives." + request, f"responses.{seq-1}.result"]
        if command["op"] == "give":
            leg = row["leg"]
            fields.append(path + ".legs." + leg)
            qty = state["legs"][leg]["lots"]
            text = self.wording["give"].format(
                time=time, request=request, leg=leg, sender=row["sender"],
                to=row["to"], qty=qty, status=row["status"],
            )
            self.emit(text, fields)
        else:
            text = self.wording["take"].format(
                time=time, request=request, to=row["to"], status=row["status"],
            )
            self.emit(text, fields, remove=request == self.target)

    def batch(self, seq: int, state: Record, path: str, command: Record) -> None:
        scope = command["scope"]
        row = state["tasks"][scope]
        if self.receipt["responses"][seq - 1]["result"] != row:
            raise ValueError("task response drift")
        key = path + ".tasks." + scope
        text = self.wording["poll"].format(
            time=state["at"][:5], scope=scope, attempt=row["attempt"], status=row["status"],
        )
        self.emit(text, [path + ".at", key, f"responses.{seq-1}.result"])
        if scope == self.target:
            text = self.wording["blockers"].format(
                cycle=self.params["cycle"], scope=scope, attempt=row["attempt"],
                blockers=", ".join(row["blockers"]) or "none",
            )
            self.emit(text, [key + ".blockers", key + ".attempt", "parameters.cycle"],
                      remove=seq == self.stops[2])

    def compare(self, control: bool) -> None:
        seq = self.stops[2]
        state = self.receipt["snapshots"][str(seq)]
        table = "gives" if self.params["family"] == "J03" else "tasks"
        row = state[table][self.target]
        actual = row["status"]
        expected = self.params["control" if control else "expected"]
        if actual != self.params["control"] or actual == self.params["expected"]:
            raise ValueError("control does not match observation or failure is not reproduced")
        key = f"snapshots.{seq}.{table}.{self.target}"
        self.receipt["assertion"] = dict(
            seq=seq, target=self.target, actual=actual, expected=expected, unit="status", source=key+".status",
        )
        label = f"{self.target} check"
        if table == "tasks":
            label += f" #{row['attempt']}"
        text = self.wording["assertion"].format(
            time=state["at"][:5], label=label, result="passed" if control else "failed",
            expected=expected, actual=actual,
        )
        self.emit(text, [key, f"snapshots.{seq}.at", "parameters.control" if control else "parameters.expected"])


def observations(receipt: Record, step: int, control: bool) -> list[Record]:
    log = TestLog(receipt)
    first = log.stops[step - 2] + 1 if step > 1 else log.stops[0]
    for seq in range(first, log.stops[step - 1] + 1):
        command = receipt["commands"][seq - 1]
        state = receipt["snapshots"][str(seq)]
        path = f"snapshots.{seq}"
        if seq == log.stops[0]:
            log.context(state, path)
        elif command["op"] in ("give", "take", "close"):
            log.transfer(seq, state, path, command)
        elif command["op"] == "check":
            log.batch(seq, state, path, command)
    if step == (3 if log.params["family"] == "J03" else 4):
        log.compare(control)
    return log.fragments
