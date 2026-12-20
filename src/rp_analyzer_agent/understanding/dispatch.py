"""Persistent single-send keys for one local experiment or a pinned service revision."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from time import time
from uuid import uuid4

from .contract import canonical, digest
from .provider import MODEL, empty_receipt, generate, request_body


class Ineligible(Exception):
    """A caller may stop or record a gap, but cannot send on this path."""


def connect(path):
    db = sqlite3.connect(path, timeout=30, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS sends(
        proof TEXT PRIMARY KEY, config TEXT, input_digest TEXT, payload_digest TEXT, owner TEXT,
        state TEXT, receipt TEXT, stamp REAL, checksum TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS stops(config TEXT PRIMARY KEY, reason TEXT, stamp REAL)""")
    return db


def stopped(path, config):
    with closing(connect(path)) as db:
        return db.execute("SELECT reason FROM stops WHERE config=?", (config,)).fetchone() is not None


def extract(path: Path, proof: str, config: str, visible, arm: str, key: str, eligible, *, wire=None):
    """Re-read eligibility under the dispatch lock. A crash after the debit means unknown delivery."""
    if not key or not config or not proof or not eligible():
        raise Ineligible()
    source, payload = digest(visible.model_dump()), digest(request_body(arm, visible))
    owner = uuid4().hex
    with closing(connect(path)) as db:
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute("SELECT * FROM sends WHERE proof=?", (proof,)).fetchone()
        if prior:
            if (prior["config"], prior["input_digest"], prior["payload_digest"]) != (config, source, payload):
                raise Ineligible("identity_changed")
            if prior["state"] == "complete":
                receipt = json.loads(prior["receipt"])
                if digest([proof, config, source, payload, receipt]) != prior["checksum"]:
                    raise Ineligible("corrupt_receipt")
                if not eligible():
                    raise Ineligible()
                return receipt
            if prior["state"] == "sent":
                db.execute("INSERT OR IGNORE INTO stops VALUES (?,?,?)", (config, "delivery_unknown", time()))
                db.commit()
                return empty_receipt() | dict(calls=1, outcome="UNKNOWN", model_revision="UNOBSERVED",
                                               request_sha256=payload, http_status=None,
                                               reason="unconfirmed_dispatch", halt=True)
        if db.execute("SELECT 1 FROM stops WHERE config=?", (config,)).fetchone():
            raise Ineligible("paused")
        db.execute("INSERT OR REPLACE INTO sends VALUES (?,?,?,?,?,'reserved',NULL,?,NULL)",
                   (proof, config, source, payload, owner, time()))
        db.commit()

        def debit():
            db.execute("BEGIN IMMEDIATE")
            if (not eligible() or digest(visible.model_dump()) != source
                    or db.execute("SELECT 1 FROM stops WHERE config=?", (config,)).fetchone()):
                raise Ineligible()
            changed = db.execute("""UPDATE sends SET state='sent', stamp=?
                WHERE proof=? AND owner=? AND state='reserved'""", (time(), proof, owner))
            if changed.rowcount != 1:
                raise Ineligible()
            db.commit()

        receipt = generate(visible, arm, key, debit, wire=wire)
        if db.in_transaction:
            db.rollback()
        db.execute("BEGIN IMMEDIATE")
        if receipt["halt"] and receipt["calls"]:
            db.execute("INSERT OR IGNORE INTO stops VALUES (?,?,?)", (config, receipt["reason"], time()))
        if receipt["calls"]:
            signature = digest([proof, config, source, payload, receipt])
            changed = db.execute("""UPDATE sends SET state='complete', receipt=?, checksum=?, stamp=?
                WHERE proof=? AND owner=? AND state='sent'""",
                (canonical(receipt).decode(), signature, time(), proof, owner))
            if changed.rowcount != 1:
                raise Ineligible()
        db.commit()
        if not eligible():
            raise Ineligible()
        return receipt
