// M0-01. Run the pinned Dashboard method with synthetic upstream responses only.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const dashboard = path.resolve(process.argv[2]);
const ts = require(path.join(dashboard, "bff/node_modules/typescript"));
const fixture = require("../../test/rp_analyzer_quality/evals/datasets/dev/clearing/evidence/m0-v1.json");
const revision = "bfdc56bf98742b8db0dc898397c8cdbb9f0c4c69";

// Compile only the dependencies needed by the inspector. Never build in the Dashboard checkout.
function compile(work) {
  const modules = [
    "bff/src/project/service", "bff/src/project/analytics", "bff/src/project/reconcile",
    "bff/src/project/leafSelector", "bff/src/rpClient", "bff/src/auth", "bff/src/normalizer",
    "prototype/src/domain/rules", "prototype/src/domain/messages",
  ];
  for (const name of modules) {
    const source = execFileSync("git", ["--no-replace-objects", "show", revision + ":" + name + ".ts"],
      { cwd: dashboard, encoding: "utf8" });
    const { outputText } = ts.transpileModule(source, {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
    });
    const output = path.join(work, name + ".js");
    fs.mkdirSync(path.dirname(output), { recursive: true });
    fs.writeFileSync(output, outputText);
  }
}

async function inspect(work) {
  const src = path.join(work, "bff/src");
  const { ProjectQualityService } = require(path.join(src, "project/service"));
  const { RpUpstreamError } = require(path.join(src, "rpClient"));
  const { normalizeLeafItem } = require(path.join(src, "project/leafSelector"));
  const { computeRetrySummary } = require(path.join(src, "project/analytics"));
  const { launchId, leafId, attemptId, project } = fixture.target;
  const launch = { launchId };
  const leaves = fixture.items.map(item => normalizeLeafItem({
    ...item, statistics: { executions: { total: item.hasStats ? 1 : 0 } },
  }, {})).filter(Boolean);
  assert.deepEqual(leaves.map(item => item.itemId), [102, 103]);
  const summary = computeRetrySummary(leaves);
  assert.equal(summary.firstAttemptPassRate, 0);
  assert.equal(summary.finalPassRate, 0.5);
  assert.equal(summary.retryRecovered, 1);

  const client = {};
  const service = new ProjectQualityService({ client, config: {}, rpPublicUiUrl: "" });
  service.authorize = async () => ({ project });
  service.resolveOverviewAndLaunches = async () => ({ overview: { launches: [] } });
  service.ensureLaunchSummary = async () => launch;
  service.getLaunchLeavesCached = async () => ({ leaves });
  const read = (id = leafId) => service.getItemEvidence("synthetic", project, id,
    { launchId, baselineId: null });
  await assert.rejects(read(attemptId), { httpStatus: 404 });

  // First exercise item scoping. A log attached only to a child never reaches the leaf.
  const calls = [];
  client.listItemLogs = async (_, id, __, options) => {
    calls.push([id, options.size]);
    return { content: fixture.logs.filter(row => row.item === id) };
  };
  assert.deepEqual((await read()).logs, []);
  assert.deepEqual(calls, [[102, 20]]);

  // Move the synthetic rows to the leaf to isolate the independent page-size failure.
  const rows = fixture.logs.map(row => ({ ...row, item: leafId }));
  assert.equal(rows[20].assertion.id, fixture.target.assertionId);
  client.listItemLogs = async (_, id, __, { size }) => ({
    content: rows.filter(row => row.item === id).slice(0, size),
    page: { number: 1, totalPages: 2, totalElements: rows.length, size },
  });
  const excerpt = await read();
  assert.equal(excerpt.logs.length, 20);
  assert.equal(excerpt.logs.some(row => row.id === 521), false);
  assert.equal("page" in excerpt, false);

  const outcomes = {};
  for (const scenario of ["empty", "missing_page", "network", "forbidden", "timeout",
                          "unauthorized", "aborted"]) {
    client.listItemLogs = async () => {
      if (scenario === "empty") return { content: [], page: { totalElements: 0 } };
      if (scenario === "missing_page") return { content: [], page: { totalElements: 21 } };
      const codes = { network: 502, forbidden: 403, timeout: 504, unauthorized: 401, aborted: 499 };
      throw new RpUpstreamError(scenario, codes[scenario], "offline");
    };
    if (scenario === "unauthorized" || scenario === "aborted") {
      await assert.rejects(read(), { code: scenario });
      outcomes[scenario] = "propagated";
    } else {
      assert.deepEqual((await read()).logs, []);
      outcomes[scenario] = "[]";
    }
  }
  console.log(JSON.stringify({ revision, node: process.version, typescript: ts.version,
    leaves: leaves.length, firstPass: summary.firstAttemptPassRate, finalPass: summary.finalPassRate,
    priorAttempt: 404, leafLogRequests: calls, excerpt: excerpt.logs.length, outcomes }));
}

async function main() {
  const root = path.resolve(__dirname, "../../artifacts/m0");
  fs.mkdirSync(root, { recursive: true });
  const work = fs.mkdtempSync(path.join(root, "bff-"));
  try {
    compile(work);
    await inspect(work);
  } finally {
    fs.rmSync(work, { recursive: true, force: true });
  }
}

main().catch(error => {
  console.error(error.name, error.code || "inspector probe failed");
  process.exitCode = 1;
});
