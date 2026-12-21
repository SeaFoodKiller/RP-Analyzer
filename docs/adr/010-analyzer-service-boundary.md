# ADR-010 · Analyzer service boundary and revised M2 scope

**Status · Draft for review** · Owner scope direction recorded 2026-12-19 · [Roadmap](../phases/README.md) · [Carryover](../phases/TECHNICAL_DEBT.md#m2-carryover)

## Decision in scope

The Owner narrowed M2 to **Investigation Core & Evaluation Readiness**. Finish FIX-04 and two Analyzer-owned GitLab jobs. The target is an independently callable Analyzer Service. This record proposes the integration boundary. The Owner has not accepted a build or approved deployment.

An external caller decides when to request investigation, whether to wait for native classification, which candidate to submit and how to present results. Analyzer must validate the subject, evidence readiness, identity, effective scope and budget regardless of the caller. It owns request admission, duplicate prevention, recovery, evidence checks, report revisions and access on every read. A repeated request cannot silently become a new investigation.

## Alternatives and consequences

Embedding investigation in a test process couples its lifetime to the test runner. A dedicated business pipeline job still leaves a second access path for interactive review. A shared service lets both clients use the same contract and gives the team a single place to verify authorization. It adds operating and identity-management obligations. Neither a queue nor a separate worker fleet is selected here. Preserve the existing Python application and [runtime decisions](006-runtime.md).

## Evidence and next decision

Separate the two [quality jobs](../phases/M2_TASKS.md#m23-gitlab-and-pilot-exit) from all consumer pipelines. Record local, Runner, Phoenix and site evidence separately. Retain the original pilot requirements as [open obligations](../phases/TECHNICAL_DEBT.md#m2-carryover). M3.0 is the proposed integration milestone. It requires its own brief and start decision. Before a pilot, prove scoped access, a stable or safely limited live read across restart, one authorized report per revision and operational rollback. If these fail, keep the shared endpoint disabled and retain the reviewed core for isolated replay.

## Local decision · 20 December 2026

The Owner authorized [M3.0 only](../phases/M3_0_SERVICE.md). Select a local FastAPI process, an independent worker and one new PostgreSQL database for durable receipts, leases and native checkpoints. Project and operation grants replace creator-only sharing. The backend validates the current human on every request. The service validates its caller and binding, then checks current reader access for each disclosure. A project alias cannot override stored ownership. The operational cost is separate process supervision, version checks, isolation and recovery drills. The earlier pilot and deployment constraints remain.
