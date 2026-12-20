"""Compare external GETs, SQL, audit history, process exits and visible FIX-01 findings."""

from datetime import timedelta

from .audit import check_publication, check_views, verify_pin
from .fix01_admission import RESTARTS
from .fix01_grades import MEMBER, VALID_ROOTS, business_reads, expected_targets, verify_findings
from .grades import business_paths, check, digest, same, snapshot


def verify_suite(key: str, attempts: list[dict], case: dict) -> None:
    suite, = [row for row in attempts if row["operation"] == "suite"]
    body = case["responses"][business_paths(case)[2]]["body"]
    if key in ("legacy_null", "legacy_object"):
        same(suite["response"], body | dict(parent=None), "ambiguous old projection")
    elif key.startswith("parent_") and key not in VALID_ROOTS:
        same([suite["outcome"], suite["response"]], ["invalid_binding", None], "unsafe failure projection")
    elif key == "parent_null":
        same(suite["response"], body | dict(rootVerified=True), "explicit null")
    else:
        same(suite["response"], body, "missing parent")


def reconcile_worker(key: str, case: dict, observed: dict) -> dict:
    sql, prior = observed["sql"], observed["before"]
    job, attempts = sql["job"], sql["attempts"]
    reply, = observed["replies"]
    pids, journal = observed["pids"], observed["journal"]
    name = key.removeprefix("replay_")
    legacy = key in ("legacy_null", "legacy_object")
    view = key == "legacy_committed"
    fence = key in ("db_expired", "takeover")
    restart = key in RESTARTS or key.startswith("replay_")
    rejected = key == "uuid_mid"
    expected = ("incompatible" if legacy or rejected else "returned" if view else "expired" if key == "db_expired"
                else "stale" if key == "takeover" else "committed")
    same(reply["status"], expected, "worker status")
    exits = [0, -9] if key == "takeover" else [-9, 0] if restart or legacy or view else [0]
    same(observed["exits"], exits, "worker exits")
    check(len(set(pids.values())) == len(exits) == len(pids), "worker identities")
    check(all(pids[r["execution"]] == r["pid"] and r["job"] == job["job"] and r["revision"] == 1
              for r in journal + [reply]), "external source identity")
    check(job["snapshot"] == snapshot(case) and job["actor"] == case["target"]["reader"]
          and job["generation"] == 1 + int(restart or key == "takeover"), "source or generation")
    same(job["spec"], dict(instance="simulated-rp", target=case["target"], policy="rp-reader-1",
                           actions=3, reads=3, seconds=120, http_limit=24), "changed scope")
    original = prior["job"] if prior else job
    check(original["deadline"] - original["admitted_at"] == timedelta(seconds=120), "admission deadline")
    if prior:
        if key != "db_expired":
            verify_pin(job, original)
        check(original["used"] == len(prior["attempts"]) and len(prior["history"]) == len(prior["reports"])
              == int(view), "barrier accounting")
        for field in ("attempts", "actions", "history", "reports"):
            prefix = prior[field][:-1] if field == "attempts" and fence else prior[field]
            check(sql[field][:len(prefix)] == prefix, "rewritten " + field)
        if restart:
            first_new = attempts[original["used"]]
            check(first_new["execution"] == reply["execution"] and first_new["path"] == MEMBER
                  and first_new["outcome"] == "ok", "resume authorization")
        if legacy:
            check(sql == prior, "ambiguous progress reused or changed")

    published = expected in ("returned", "committed")
    check_publication(sql, [reply], published)
    check_views(sql["views"], [r for r in journal if not r["seq"]], [reply] if view else [])
    sends = sorted((r for r in journal if r["seq"]), key=lambda r: r["seq"])
    same([a["seq"] for a in attempts], list(range(1, job["used"]+1)), "budget counter")
    check(job["used"] <= 24, "physical limit")
    for event, row in zip(sends, attempts[:-1] if fence else attempts, strict=True):
        for field in ("seq", "path", "generation", "execution", "job", "revision"):
            same(event[field], row[field], "source vs SQL " + field)
        check(event["status"] == 200 and row["reserved_at"] <= row["saved_at"] <= original["deadline"],
              "delivery or save order")
        check(row["outcome"] == "ok" or row["operation"] == "suite", "delivery outcome")
        if event["path"] == MEMBER:
            check(row["operation"] == "identity" and row["response"] is None, "stored authorization body")

    paths = business_reads(case, name)
    if fence:
        same([s["path"] for s in sends], [MEMBER], "post-reservation send")
        check(len(attempts) == 2 and attempts[1]["path"] == paths[0] and attempts[1]["response"] is None,
              "refunded or invented launch")
        same([attempts[1]["outcome"], attempts[1]["saved_at"] is None],
             ["not_sent", False] if key == "db_expired" else ["unknown", True], "fenced settlement")
        if key == "db_expired":
            # The supervisor shortens the deadline after the launch reservation, before resume.
            launch = attempts[1]
            check(prior and job == original | dict(deadline=job["deadline"])
                  and job["deadline"] <= original["deadline"], "changed expiry job")
            check(prior["attempts"][1] == launch | dict(outcome="unknown", saved_at=None, checksum=None),
                  "changed expiry reservation")
            expected_owner = [original["job"], 1, original["execution"], 1]
            for row in (original, job, prior["attempts"][1], launch, reply):
                same([row["job"], row["revision"], row["execution"], row["generation"]],
                     expected_owner, "wrong expiry owner")
            check(attempts[0]["saved_at"] <= launch["reserved_at"] <= job["deadline"] <= launch["saved_at"],
                  "invalid expiry settlement order")
    else:
        verify_suite(name, attempts, case)
        if legacy:
            paths = paths[:3]
        expected_paths = [leg for path in paths for leg in (MEMBER, path)]
        if prior:
            count = (12 if key.endswith("_mid") else 6 if legacy or key.startswith("replay_")
                     else len(expected_paths)+1)
            same(original["used"], count, "incorrect kill boundary")
        if key in RESTARTS and not key.endswith("_mid"):
            expected_paths.append(MEMBER)  # The first worker already authorized the pending publication.
        if restart:
            expected_paths.insert(original["used"], MEMBER)
        if published:
            expected_paths.append(MEMBER)
        same([e["path"] for e in sends], expected_paths, "unexpected GET or identity overhead")

    if published:
        state = reply["result"]
        same(state["request"]["investigationId"], job["job"] + "-1", "report job")
        same([r["target"] for r in sql["actions"]], expected_targets(case, name), "missing paid action")
        same([[r["step"], r["operation"], r["target"]] for r in sql["actions"]],
             [[r["step"], r["operation"], r["itemId"]] for r in state["steps"][:-1]], "logical charges")
        check(attempts[-1]["path"] == MEMBER and attempts[-1]["execution"] == job["execution"],
              "publication authority")
        linked = sql["checkpoint"]["metadata"]
        same([linked[field] for field in ("job", "revision", "generation", "snapshot", "policy")],
             [job["job"], 1, job["generation"], job["snapshot"], digest(job["spec"])], "native pointer")
        verify_findings(state, case, "complete" if view else name)
    business = sum(s["path"] != MEMBER for s in sends)
    return dict(job=job["job"], workers=len(pids), kills=exits.count(-9), business=business,
                identity=len(sends)-business, occupied=job["used"], remaining=24-job["used"],
                logical=len(sql["actions"]), views=len(sql["views"]), inserts=len(sql["history"]),
                stop=reply["result"]["report"]["stopReason"] if published else reply["status"])
