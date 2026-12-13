"""Pin a native checkpoint only while its writer still owns this revision."""

from langgraph.checkpoint.postgres import PostgresSaver

from rp_analyzer_agent.investigation import revalidate_progress

from .database import VERSION, digest, ensure


class Progress(PostgresSaver):
    def __init__(self, conn, ledger):
        super().__init__(conn)
        self.ledger = ledger
        self.thread = self.thread_for(ledger.generation)
        self.config = {"configurable": {"thread_id": self.thread, "checkpoint_ns": ""}}

    def thread_for(self, generation):
        job, revision = self.ledger.ids
        return f"{job}:{revision}:{generation}"

    def binding(self, generation):
        job, revision = self.ledger.ids
        return dict(job=job, revision=revision, generation=generation, version=VERSION,
                    snapshot=self.ledger.snapshot, policy=digest(self.ledger.spec))

    def put(self, config, checkpoint, metadata, new_versions):
        binding = self.binding(self.ledger.generation)
        ensure(config["configurable"]["thread_id"] == self.thread)
        persisted = super().put(config, checkpoint, metadata | binding, new_versions)
        # Native writes may outlive ownership. Only this fenced pointer is resumable.
        checksum = digest([binding, metadata["step"], checkpoint])
        with self.ledger.owned() as row:
            self.ledger.db.execute("""
                UPDATE jobs SET thread_id=%s,checkpoint_id=%s,checkpoint_hash=%s
                WHERE job=%s AND revision=%s
            """, (self.thread, checkpoint["id"], checksum, *self.ledger.ids))
        state = checkpoint["channel_values"]
        if "branch:to:review_findings" in state:
            step = state["steps"][-1]
            self.ledger.event("checkpoint", operation=step["operation"], target=step["itemId"],
                              remaining=self.ledger.spec["http_limit"] - row["used"])
        return persisted

    def read(self, row):
        thread = row["thread_id"]
        if not thread:
            ensure(not row["checkpoint_id"] and not row["checkpoint_hash"])
            # A takeover can itself die after reauthorization but before the first graph save.
            business = self.ledger.db.execute("""
                SELECT 1 FROM attempts WHERE job=%s AND revision=%s AND operation <> 'identity'
                UNION ALL SELECT 1 FROM actions WHERE job=%s AND revision=%s
            """, self.ledger.ids * 2).fetchone()
            ensure(not business)
            return None
        saved = self.get_tuple({"configurable": dict(thread_id=thread, checkpoint_ns="",
                                                     checkpoint_id=row["checkpoint_id"])})
        ensure(saved and saved.checkpoint["id"] == row["checkpoint_id"])
        generation = saved.metadata.get("generation")
        ensure(type(generation) is int and 1 <= generation <= row["generation"]
               and thread == self.thread_for(generation))
        binding = self.binding(generation)
        ensure(all(saved.metadata.get(k) == v for k, v in binding.items()))
        ensure(digest([binding, saved.metadata["step"], saved.checkpoint]) == row["checkpoint_hash"])
        return saved

    def resume(self, row, source):
        saved = self.read(row)
        prior = saved.checkpoint if saved else None
        if prior:
            values = prior["channel_values"]
            # Before the first read there is no source state to restore.
            ensure("reader_state" in values or not (values.get("steps") or values.get("evidence")))
            if "reader_state" in values:
                source.restore(values["reader_state"])
                if "report" not in values:
                    revalidate_progress(values, source=source)
            # Fork only the verified committed state. Drop pending writes of the previous
            # generation. A completed page ahead of the graph is replayed by the ledger.
            self.put(self.config, prior, saved.metadata, prior["channel_versions"])
        self.ledger.event("restored", hit=bool(prior), remaining=self.ledger.left()[0])
        return prior
