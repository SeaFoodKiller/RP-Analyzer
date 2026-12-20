"""Test-side language and assertion construction from point-in-time observations."""

from __future__ import annotations

import json
from decimal import Decimal

from capture import Execution
from recipes import Record


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def number(value: Decimal | str) -> str:
    return format(Decimal(value).normalize(), "f")


def describe(style: str, label: str, prose: str, fields: Record, templates: Record) -> str:
    if style == "json":
        return label + " " + json.dumps(fields, ensure_ascii=False)
    if style == "table":
        return label + "\n" + " | ".join(fields) + "\n" + " | ".join(map(str, fields.values()))
    if style == "dsl":
        return label + " :: " + " / ".join(f"{key}={value}" for key, value in fields.items())
    if style == "narrative":
        return prose.format(**fields)
    return templates[style][label].format(**fields)


class TestLog:
    def __init__(self, run: Execution, control: bool, templates: Record):
        self.run = run
        self.r = run.receipt
        self.control = control
        self.p = self.r["parameters"]
        self.templates = templates
        self.fragments = []

    def write(
        self,
        kind: str,
        label: str,
        prose: str,
        paths: list[str],
        *,
        removable: bool = False,
        **fields: str | int,
    ) -> None:
        ref = "s" + str(len(self.fragments) + 1)
        text = describe(self.r["style"], label, prose, fields, self.templates)
        self.fragments.append({"ref": ref, "kind": kind, "text": text})
        self.r["sources"][ref] = paths
        if removable:
            self.r["removed_refs"].append(ref)

    def compare(
        self, subject: str, expected: str, actual: str, unit: str, control: str, source: str
    ) -> None:
        require(control == actual and expected != actual, "invalid comparison or control")
        if self.control:
            expected = control
        values = {"subject": subject, "expected": expected, "actual": actual, "unit": unit}
        self.r["assertion"] = dict(**values, control=control, seq=self.run.end)
        text = "{subject}. Expected {expected} {unit}, actual {actual} {unit}."
        if unit == "status":
            text = "{subject}. Expected {expected}, actual {actual}."
        self.write("assertion", "Check", text, [source, "assertion"], **values)

    def quote(self, step: int, state: Record) -> None:
        sid = "SIM-HSI-202610"
        if step == 1:
            carry = state["opening"]["A-HOUSE"][sid]
            night = state["trades"]["M02"]
            new = night["input"]["lots"]
            require(
                (carry, new) == (self.p["carry"], self.p["new"])
                and night["status"] == "EFFECTIVE"
                and night["clearing_day"] == state["day"],
                "carried and night positions",
            )
            self.write(
                "log",
                "Book",
                "Business date {day}. {account} opened with a long position of {carry} in {series} and added {new} overnight (lots).",
                ["snapshots.12.opening", "snapshots.12.trades.M02", "snapshots.12.day"],
                day=state["day"],
                account="A-HOUSE",
                series=sid,
                carry=carry,
                new=new,
                unit="lots",
            )
            return
        quotes = {q["id"]: q for q in state["quotes"]}
        selected = "V1" if self.p["lag"] == "none" and not self.p.get("counterfactual") else "V2"
        applied = "V2" if selected == "V1" else "V1"
        test_quote = applied if self.control else selected
        if step == 2:
            self.write(
                "request",
                "Reconcile",
                "Requested a closing VA check for {account}, {currency} account total.",
                ["commands.15", "snapshots.15.accounts.A-HOUSE"],
                account="A-HOUSE",
                currency="HKD",
            )
            self.write(
                "log",
                "Test basis",
                "For that check the test used quote {quote} at {price} points.",
                ["snapshots.15.quotes", "construction.test_quote"],
                removable=not self.p.get("applied"),
                quote=test_quote,
                price=quotes[test_quote]["value"],
                unit="points",
            )
            return
        version = self.p["version"]
        (report,) = [
            r
            for r in state["reports"]
            if r["id"] == version
            and r["revision"] == version
            and r["status"] == "PUBLISHED"
            and r["day"] == state["day"]
        ]
        path = f"snapshots.{self.run.end}.reports.{version - 1}"
        total = number(report["totals"]["A-HOUSE"]["HKD"])
        component = number(report["components"]["A-HOUSE"][sid]["HKD"])
        (used,) = [
            row for row in state["applied_inputs"] if row["series"] == sid and row["day"] == report["day"]
        ]
        require(used["quote"] == applied and total == component, "unexpected valuation")
        if step == 3:
            self.write(
                "response",
                "Published VA",
                "Report R{report} revision {revision}, {day}. {account} VA total {total} HKD. The {series} component is {component} HKD.",
                [path + ".totals", path + ".components", path],
                report=version,
                revision=version,
                day=report["day"],
                account="A-HOUSE",
                total=total,
                series=sid,
                component=component,
                currency="HKD",
            )
            if self.p.get("applied"):
                self.write(
                    "response",
                    "Valuation",
                    "The valuation applied {quote} at {price} points to {series}.",
                    [f"snapshots.{self.run.end}.applied_inputs"],
                    removable=True,
                    series=sid,
                    quote=used["quote"],
                    price=used["price"],
                    role="applied",
                    unit="points",
                )
            return

        # Compute both operands from submitted instructions, independently of the published amount.
        def va(quote: str) -> str:
            price = Decimal(quotes[quote]["value"])
            unit = Decimal(state["series"][sid]["multiplier"])
            carried = (price - Decimal(quotes["V0"]["value"])) * self.p["carry"]
            added = (price - Decimal(state["trades"]["M02"]["input"]["price"])) * self.p["new"]
            return number((carried + added) * unit)

        self.r["construction"] = {
            "test_quote": test_quote,
            "control_quote": applied,
            "basis": ["quotes.V0", "trades.M02.input.price"],
        }
        self.compare(
            f"A-HOUSE VA account total R{version} revision {version}",
            va(selected),
            total,
            "HKD",
            va(applied),
            path + ".totals.A-HOUSE.HKD",
        )

    def transfer(self, step: int, state: Record) -> None:
        parts, replies = self.p["parts"], self.p["replies"]
        before = sum(parts)
        requests = self.p["request"]
        if step == 1:
            require(
                state["positions"]["A"]["IF"] == before
                and [state["legs"][f"M6:B:{i}"]["lots"] for i in range(1, len(parts) + 1)] == parts,
                "source allocation drift",
            )
            self.write(
                "log",
                "Split",
                "On {day} we split {account}'s {lots} long lots of {series} into {parts}.",
                ["snapshots.7.positions.A.IF", "snapshots.7.legs", "snapshots.7.day"],
                day=state["day"],
                account="A",
                series="IF",
                lots=before,
                parts=" + ".join(map(str, parts)),
            )
        elif step == 2:
            for i in requests:
                g = f"G{i}"
                grant = state["gives"][g]
                require(
                    grant["status"] == "PENDING" and grant["sender"] == "A" and grant["to"] == "C",
                    "unexpected acknowledgement",
                )
                path = f"snapshots.{self.run.when}.gives.{g}"
                self.write(
                    "request",
                    "Give-Up",
                    "{request}. Requested transfer of {lots} lots from {source} to {destination}.",
                    [path, f"snapshots.{self.run.when}.legs.{grant['leg']}"],
                    request=g,
                    source=grant["sender"],
                    destination=grant["to"],
                    lots=parts[i - 1],
                )
                self.write(
                    "response",
                    "Ack",
                    "{request} accepted for processing at {time} HKT. Status {status}.",
                    [path, f"snapshots.{self.run.when}.at"],
                    request=g,
                    time=state["at"],
                    status=grant["status"],
                )
        elif step == 3:
            for offset, reply in enumerate(replies, 1):
                seq = self.run.when + offset
                response = self.r["responses"][seq - 1]["result"]
                require(
                    response["status"] == ("ACCEPTED" if reply > 0 else "REJECTED"), "unexpected decision"
                )
                self.write(
                    "response",
                    "Take-Up",
                    "Next, {account} replied to {request} with {decision}.",
                    [f"responses.{seq - 1}.result"],
                    removable=True,
                    account=response["to"],
                    request=response["request"],
                    decision=response["status"],
                )
            for i in requests:
                g = f"G{i}"
                observed = state["gives"][g]["status"]
                expected = "ACCEPTED" if i in replies else "REJECTED" if -i in replies else "EXPIRED"
                require(observed == expected, "cutoff status")
                self.write(
                    "response",
                    "Close",
                    "At {time} HKT after cutoff, {request} read {status}.",
                    [f"snapshots.{self.run.end}.gives.{g}", f"snapshots.{self.run.end}.at"],
                    removable=True,
                    request=g,
                    time=state["at"],
                    status=observed,
                )
            self.write(
                "log",
                "Position query",
                "Read {account}'s {series} position at close, business day {day}.",
                [f"snapshots.{self.run.end}.day", f"snapshots.{self.run.end}.positions.A.IF"],
                account="A",
                series="IF",
                day=state["day"],
            )
        else:
            actual = state["positions"]["A"]["IF"]
            correct = before - sum(parts[i - 1] for i in replies if i > 0)
            premature = before - sum(parts[i - 1] for i in requests)
            expected = before if premature == correct else premature
            self.compare(
                "Source A / IF long lots at close",
                str(expected),
                str(actual),
                "lots",
                str(correct),
                f"snapshots.{self.run.end}.positions.A.IF",
            )

    def batch(self, step: int, state: Record) -> None:
        if step == 1:
            self.write(
                "log",
                "CCD",
                "Business day {day}, CCD cycle {revision}. Checking {series} readiness.",
                ["snapshots.17.day", "snapshots.17.revision", "snapshots.17.series.IF"],
                day=state["day"],
                revision=state["revision"],
                series="IF",
            )
            return
        if step in (2, 3):
            first = self.run.given + 1 if step == 2 else self.run.end
            last = self.run.when if step == 2 else self.run.end
            for seq in range(first, last + 1):
                c = self.r["commands"][seq - 1]
                if c["op"] != "check":
                    continue
                snap = self.r["snapshots"][str(seq)]
                task = snap["tasks"][c["scope"]]
                require(task == self.r["responses"][seq - 1]["result"], "CCD response drift")
                path = f"snapshots.{seq}.tasks." + c["scope"]
                self.write(
                    "response",
                    "Poll",
                    "{time} HKT. {scope} check #{attempt} returned {status}.",
                    [path, f"snapshots.{seq}.at"],
                    time=snap["at"],
                    scope=c["scope"],
                    attempt=task["attempt"],
                    status=task["status"],
                )
                if c["scope"] == "IF":
                    self.write(
                        "response",
                        "Waiting on",
                        "Blockers for {scope} check #{attempt} were {blockers}.",
                        [path + ".blockers"],
                        removable=True,
                        scope=c["scope"],
                        attempt=task["attempt"],
                        blockers=", ".join(task["blockers"]) or "none",
                    )
            if step == 2 and self.p.get("noise"):
                noise = "\n".join(f"printer {n} heartbeat ok" for n in range(self.p["noise"]))
                ref = "s" + str(len(self.fragments) + 1)
                self.fragments.append({"ref": ref, "kind": "log", "text": noise})
                self.r["sources"][ref] = ["parameters.noise"]
            return
        task = state["tasks"]["IF"]
        checks = self.p["checks"]
        require(checks[-1] == "IF" and task["attempt"] == checks.count("IF"), "IF checkpoint mismatch")
        waiting = "release" not in checks or state["at"] < task["gate"]
        expected, correct = ("COMPLETED", "WAITING") if waiting else ("WAITING", "COMPLETED")
        self.compare(
            f"IF CCD check #{task['attempt']}",
            expected,
            task["status"],
            "status",
            correct,
            f"snapshots.{self.run.end}.tasks.IF.status",
        )

    def exercise(self, step: int, state: Record) -> None:
        qty = self.p["exercised"]
        if step == 1:
            held = state["positions"]["A"]["SO"]
            require(held == self.p["held"] and state["series"]["SO"]["adjusted"], "adjusted SO position")
            self.write(
                "log",
                "Contract",
                "On {day}, {account} held {held} adjusted {series} contracts, {size} shares per contract.",
                ["snapshots.5.positions.A.SO", "snapshots.5.series.SO", "snapshots.5.day"],
                day=state["day"],
                account="A",
                series="SO",
                held=held,
                size=state["series"]["SO"]["multiplier"],
                adjusted="yes",
                unit="shares/contract",
            )
            return
        delivery = state["deliveries"]["9:1"]
        stock = delivery["legs"]["stock"]
        fraction = delivery["legs"]["fraction"]
        if step == 2:
            require(
                delivery["qty"] == qty and state["positions"]["A"]["SO"] == self.p["held"] - qty,
                "early exercise allocation",
            )
            self.write(
                "request",
                "Exercise",
                "{account} requested early exercise of {contracts} of those contracts.",
                ["commands.5"],
                account="A",
                contracts=qty,
                timing="early",
            )
            self.write(
                "response",
                "Allocation",
                "Early delivery {delivery} covers {contracts} contracts. {remaining} left for expiry.",
                ["snapshots.10.deliveries.9:1", "snapshots.10.positions.A.SO"],
                delivery=delivery["id"],
                contracts=delivery["qty"],
                remaining=state["positions"]["A"]["SO"],
            )
            self.write(
                "response",
                "Residual",
                "Fractional cash for {delivery} is {amount} HKD from {payer} to {payee}.",
                ["snapshots.10.deliveries.9:1.legs.fraction"],
                delivery=delivery["id"],
                leg="fraction",
                amount=fraction["amount"],
                currency=fraction["asset"],
                payer=fraction["payer"],
                payee=fraction["payee"],
            )
        elif step == 3:
            path = f"snapshots.{self.run.end}.deliveries.9:1.legs"
            require(
                stock["status"] == "SETTLED"
                and state["deliveries"]["18:1"]["qty"] == self.p["held"] - qty,
                "expiry and delivery identity",
            )
            self.write(
                "response",
                "Stock",
                "{day}. Stock leg {delivery} to {account} is {status}.",
                [path + ".stock", f"snapshots.{self.run.end}.day"],
                day=state["day"],
                delivery=delivery["id"],
                account=stock["payee"],
                status=stock["status"],
            )
            expected = {"OK": "SETTLED", "DELAY": "DELAY", "LOST": "UNKNOWN", "REJECT": "REJECT"}
            status = "SETTLED" if self.p.get("confirm") else expected[self.p["receipt"]]
            require(fraction["status"] == status, "fractional cash receipt")
            self.write(
                "response",
                "Receipt",
                "As of {day} the fractional cash leg for {delivery} reads {status}.",
                [path + ".fraction", f"snapshots.{self.run.end}.day"],
                removable=True,
                day=state["day"],
                delivery=delivery["id"],
                leg="fraction",
                status=fraction["status"],
            )
        else:
            size = Decimal(state["series"]["SO"]["multiplier"])
            expected = int((qty * size).to_integral_value(rounding="ROUND_CEILING"))
            self.compare(
                "SO early delivery 9:1 to A",
                str(expected),
                stock["amount"],
                "shares",
                str(qty * int(size)),
                f"snapshots.{self.run.end}.deliveries.9:1.legs.stock.amount",
            )
