"""Minimal loopback client. No redirects or ambient proxies."""

import argparse
from http.client import HTTPConnection
import json
import os
import re


def arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", default="clearing-lab")
    parser.add_argument("--launch", type=int, default=10562)
    parser.add_argument("--item", type=int, default=89731)
    return parser


def target(args):
    return dict(project=args.project, launch_id=args.launch, failed_item_id=args.item)


def request(credential, suffix="", *, body=None, key=None, project=None):
    url = os.environ["ANALYZER_URL"]
    match = re.fullmatch(r"http://127\.0\.0\.1:([0-9]{1,5})", url)
    if not match:
        raise ValueError("Local service required")
    headers = {"Authorization": "Bearer " + os.environ[credential]}
    if key:
        headers.update({"Idempotency-Key": key, "Content-Type": "application/json"})
    if project:
        headers["X-Analyzer-Project"] = project
    conn = HTTPConnection("127.0.0.1", int(match[1]), timeout=30)
    try:
        conn.request("POST" if body else "GET", "/api/v1/investigations" + suffix,
                     headers=headers, body=json.dumps(body) if body else None)
        with conn.getresponse() as reply:
            return {"http": reply.status, "body": json.load(reply)}
    finally:
        conn.close()
