// The reviewer on Pi's real agent loop: this directory's extension, Pi's read-only tools, scripted
// model replies from faux providers, and a temp git repository per scenario. No network, no key.
// Usage: node mechanisms/reviewer/host-check.mjs
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const REVIEWER_DIR = dirname(fileURLToPath(import.meta.url));
const install = join(homedir(), ".pi", "agent", "install");
const PI_DIR = process.env.PI_CODING_AGENT_PACKAGE ?? (existsSync(join(install, "current-version"))
  ? join(install, "releases", readFileSync(join(install, "current-version"), "utf-8").trim(), "node_modules", "@earendil-works", "pi-coding-agent")
  : undefined);
if (!PI_DIR || !existsSync(join(PI_DIR, "dist", "index.js"))) {
  console.error("Pi not found. Set PI_CODING_AGENT_PACKAGE to the @earendil-works/pi-coding-agent directory.");
  process.exit(2);
}
const pi = await import(pathToFileURL(join(PI_DIR, "dist", "index.js")).href);
const ai = await import(pathToFileURL(join(PI_DIR, "..", "pi-ai", "dist", "index.js")).href);
console.log(`reviewer host check on Pi ${JSON.parse(readFileSync(join(PI_DIR, "package.json"), "utf-8")).version}`);

// A person's saved decision to trust the temp projects made here.
const settings = mkdtempSync(join(tmpdir(), "pi-agent-"));
writeFileSync(join(settings, "trust.json"), JSON.stringify({ [realpathSync.native(tmpdir())]: true }));
process.env.PI_CODING_AGENT_DIR = settings;
process.on("exit", () => rmSync(settings, { recursive: true, force: true }));

const git = (cwd, ...args) => execFileSync("git", ["-C", cwd, ...args], { encoding: "utf-8" }).trim();
const GOOD = "export const add = (a, b) => a + b;\n";
const PLANTED = "export const add = (a, b) => a - b;\n";

/** A committed repo whose working tree carries `change` to src/calc.js and an untracked notes.txt. */
function repo({ reviewer, env = reviewer && { reviewer }, trusted = true, settings = true, change = PLANTED }) {
  const cwd = mkdtempSync(join(tmpdir(), "reviewer-host-"));
  git(cwd, "init", "-q");
  mkdirSync(join(cwd, ".pi"));
  mkdirSync(join(cwd, "src"));
  if (settings) writeFileSync(join(cwd, ".pi", "settings.json"), "{}");
  if (env) writeFileSync(join(cwd, ".pi", "engineering-env.json"), typeof env === "string" ? env : JSON.stringify(env)); // a string is written verbatim
  writeFileSync(join(cwd, ".gitignore"), "*.env\n.pi-agent/\n");
  writeFileSync(join(cwd, "src", "calc.js"), "export const add = (a, b) => 0;\n");
  git(cwd, "add", ".");
  git(cwd, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init");
  writeFileSync(join(cwd, "src", "calc.js"), change);
  writeFileSync(join(cwd, "notes.txt"), "untracked v1\n");
  writeFileSync(join(cwd, "secret.env"), "TOKEN=do-not-send\n");
  return { cwd, trusted };
}

const MODEL = { reasoning: true, cost: { input: 1, output: 10, cacheRead: 0, cacheWrite: 0 }, contextWindow: 400_000 };
const say = (t) => ai.fauxAssistantMessage(t);
const call = (name, args) => ai.fauxAssistantMessage([ai.fauxToolCall(name, args)], { stopReason: "toolUse" });
const lastToolText = (context) => {
  const r = [...context.messages].reverse().find((m) => m.role === "toolResult");
  return r ? r.content.map((c) => c.text ?? "").join("") : "";
};
const toolResults = (context) => context.messages.filter((m) => m.role === "toolResult").length;
const submit = (findings, status = "nominal", filesRead = ["src/calc.js"]) => call("submit_review", { findings, status, filesRead });
/** After `n` other calls: reads src/calc.js, then submits `status`. */
const readThenSubmit = (c, n, status) => toolResults(c) === n ? call("read", { path: "src/calc.js" }) : submit([], status);

/** Reads src/calc.js, then reports the planted subtraction only if the file it read holds it. */
const honest = ({ reads = 1, beforeRead } = {}) => (context) => {
  const n = toolResults(context);
  if (n < reads) {
    beforeRead?.();
    return call("read", { path: "src/calc.js" });
  }
  return lastToolText(context).includes("a - b")
    ? submit([{ severity: "major", file: "src/calc.js", line: 1, evidence: "export const add = (a, b) => a - b;", disposition: "fix-now", reasoning: "add subtracts.", whatWouldChangeIt: "A spec that add subtracts." }])
    : submit([]);
};

// First reply: a retriable-looking error that names a different model; later replies would pass.
const r0 = (c) => toolResults(c) === 0 && !c.messages.some((m) => m.role === "assistant")
  ? Object.assign(ai.fauxAssistantMessage("", { stopReason: "error", errorMessage: "overloaded" }), { responseModel: "openai/other" })
  : honest()(c);

const AUTHOR = "anthropic/author";
async function run(project, script, { author = AUTHOR, cost = 0, abortOnCall, reviews = 1, between, sub } = {}) {
  const { cwd: root, trusted } = project;
  const cwd = sub ? join(root, sub) : root;
  const agentDir = join(cwd, ".pi-agent");
  const calls = {};
  const dispatch = (context, _o, _s, model) => {
    calls[model.id] = (calls[model.id] ?? 0) + 1;
    // Abort only once the named model is mid-reply; a fixed timer can fire while the snapshot is taken.
    if (model.id === abortOnCall) setTimeout(() => session.abort(), 100);
    if (model.id === author) {
      const done = context.messages.filter((m) => m.role === "toolResult").length;
      if (done >= reviews) return say("done");
      if (done > 0) between?.();
      return call("review_diff", { task: "Make add return the sum of its two arguments." });
    }
    const step = script[model.id];
    if (!step) throw new Error(`no script for ${model.id}`);
    return step(context);
  };
  const withCost = (provider) => {
    for (const key of ["stream", "streamSimple"]) {
      const orig = provider[key];
      provider[key] = (model, context, options) => {
        const inner = orig(model, context, options);
        const outer = ai.createAssistantMessageEventStream();
        (async () => {
          for await (const ev of inner) {
            const m = ev.type === "done" ? ev.message : ev.type === "error" ? ev.error : undefined;
            if (m && model.id !== author) m.usage = { ...m.usage, cost: { ...m.usage.cost, total: cost } };
            outer.push(ev);
          }
          outer.end(await inner.result());
        })();
        return outer;
      };
    }
    return provider;
  };
  const router = ai.fauxProvider({ provider: "openrouter", models: [
    { id: AUTHOR, ...MODEL }, { id: "openrouter/auto-code", ...MODEL }, { id: "openai/rev", ...MODEL }, { id: "x-ai/rev2", ...MODEL },
    { id: "anthropic/same", ...MODEL }, { id: "openai/noreason", ...MODEL, reasoning: false },
  ] });
  const direct = ai.fauxProvider({ provider: "anthropic", models: [{ id: "claude-opus-5-5", ...MODEL }] });
  for (const f of [router, direct]) f.setResponses(Array.from({ length: 40 }, () => dispatch));
  const modelRuntime = await pi.ModelRuntime.create({ authPath: join(agentDir, "auth.json"), modelsPath: null, refreshOnCreate: false });
  for (const f of [router, direct]) {
    modelRuntime.registerNativeProvider(withCost(f.provider));
    await modelRuntime.setRuntimeApiKey(f.provider.id, "faux");
  }
  const settingsManager = pi.SettingsManager.inMemory({}, { projectTrusted: trusted });
  settingsManager.setProjectTrusted(trusted);
  const resourceLoader = new pi.DefaultResourceLoader({
    cwd, agentDir, settingsManager, noExtensions: true, additionalExtensionPaths: [REVIEWER_DIR],
    noSkills: true, noPromptTemplates: true, noThemes: true, noContextFiles: true,
  });
  await resourceLoader.reload();
  const { errors } = resourceLoader.getExtensions();
  if (errors.length) throw new Error(`extension load failed: ${JSON.stringify(errors)}`);
  let session;
  ({ session } = await pi.createAgentSession({
    cwd, agentDir, model: router.getModel(author), modelRuntime, resourceLoader, tools: ["review_diff"],
    sessionManager: pi.SessionManager.inMemory(), settingsManager,
  }));
  await session.bindExtensions({ uiContext: undefined });
  await session.prompt("review it");
  const results = session.messages.filter((m) => m.role === "toolResult" && m.toolName === "review_diff");
  session.dispose();
  return { reviews: results.map((r) => r.details), errors: results.filter((r) => r.isError).map((r) => r.content.map((c) => c.text).join("")), calls, cwd: root };
}

const CAND = (model, family, extra = {}) => ({ model, family, thinking: "high", tools: true, dataScope: "private", ...extra });
const ROLE = (...candidates) => ({ candidates, maxCostUsd: 1 });

let failed = 0;
async function scenario(name, project, script, opts, check) {
  try {
    const r = await run(project, script, opts);
    const problems = check(r).filter(([ok]) => !ok).map(([, what]) => what);
    if (problems.length) {
      failed++;
      console.log(`FAIL ${name}: ${problems.join("; ")}\n  ${JSON.stringify({ reviews: r.reviews, errors: r.errors, calls: r.calls }).slice(0, 1500)}`);
    } else console.log(`ok   ${name}`);
    if (process.env.REVIEWER_HOST_DEBUG) console.log(JSON.stringify({ reviews: r.reviews.map((v) => v && { status: v.status, why: v.statusReason }), errors: r.errors, calls: r.calls }));
  } catch (e) {
    failed++;
    console.log(`FAIL ${name}: threw ${e.stack}`);
  } finally {
    rmSync(project.cwd, { recursive: true, force: true });
  }
}
const want = (...pairs) => pairs;
const one = (r) => r.reviews[0] ?? {};

await scenario("default model when no reviewer is configured; planted defect found", repo({}), { "claude-opus-5-5": honest() }, {},
  (r) => want([one(r).selection?.requested === "anthropic/claude-opus-5-5", "default requested"], [one(r).observed?.models.includes("anthropic/claude-opus-5-5"), "observed"],
    [one(r).findings?.length === 1 && one(r).findings[0].evidence.includes("a - b"), "planted defect"], [one(r).status === "nominal", "nominal"]));

{
  const p = repo({ reviewer: ROLE(CAND("openrouter/anthropic/same", "anthropic"), CAND("openrouter/openai/rev", "openai")) });
  // The tree a fresh index builds from the working tree, computed independently of snapshot.ts.
  const idx = join(mkdtempSync(join(tmpdir(), "reviewer-idx-")), "index");
  const env = { ...process.env, GIT_INDEX_FILE: idx };
  execFileSync("git", ["-C", p.cwd, "add", "-A"], { env });
  const expected = execFileSync("git", ["-C", p.cwd, "write-tree"], { env, encoding: "utf-8" }).trim();
  rmSync(dirname(idx), { recursive: true, force: true });
  await scenario("explicit candidates: author family skipped, next one reviews; receipt is the exact tree", p, { "openai/rev": honest() }, {},
    (r) => want([one(r).selection?.requested === "openrouter/openai/rev", "selected openai/rev"],
      [one(r).selection?.rejected?.[0]?.why.includes("same family"), "same family rejected"], [!r.calls["anthropic/same"], "same family never called"],
      [one(r).observed?.models.join() === "openrouter/openai/rev", "observed openai/rev"], [one(r).receipt?.tree === expected, `tree ${one(r).receipt?.tree} = ${expected}`],
      [one(r).receipt?.head === git(p.cwd, "rev-parse", "HEAD"), "full head"], [one(r).current === true, "current"], [one(r).findings?.length === 1, "planted defect"]));
}

await scenario("clean control: a correct change gets no finding", repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")), change: GOOD }), { "openai/rev": honest() }, {},
  (r) => want([one(r).findings?.length === 0, "no findings"], [one(r).status === "nominal", "nominal"]));

await scenario("unavailable or unsupported candidates: blocked, no model called",
  repo({ reviewer: ROLE(CAND("openrouter/openai/missing", "openai"), CAND("openrouter/openai/noreason", "openai")) }), {}, {},
  (r) => want([one(r).status === "blocked", "blocked"], [one(r).statusReason?.includes("No model was called"), "says no call"],
    [one(r).selection?.rejected?.map((x) => x.why).join("|").includes("not in Pi's model registry"), "missing"],
    [one(r).selection?.rejected?.[1]?.why.includes("thinking"), "effort"], [!r.calls["openai/noreason"] && !r.calls["openai/missing"], "no reviewer call"]));

await scenario("payment error: blocked, the next candidate is not tried",
  repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai"), CAND("openrouter/x-ai/rev2", "x-ai")) }),
  { "openai/rev": () => ai.fauxAssistantMessage("", { stopReason: "error", errorMessage: "402 Payment Required: insufficient credits" }), "x-ai/rev2": honest() }, {},
  (r) => want([one(r).status === "blocked", "blocked"], [one(r).statusReason?.includes("402"), "402 named"], [one(r).statusReason?.includes("No other candidate"), "no fallback said"],
    [!r.calls["x-ai/rev2"], "x-ai never called"], [r.calls["openai/rev"] === 1, `one call, no re-prompt (${r.calls["openai/rev"]})`]));

await scenario("missing submission: re-prompted once, then blocked", repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) }), { "openai/rev": () => say("Looks fine to me.") }, {},
  (r) => want([one(r).status === "blocked", "blocked"], [one(r).statusReason?.includes("without calling submit_review"), "reason"], [r.calls["openai/rev"] === 2, "two calls"]));

{
  const p = repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) });
  await scenario("tracked file changed during review: reviewer read the frozen copy; degraded, not a pass", p,
    { "openai/rev": honest({ beforeRead: () => writeFileSync(join(p.cwd, "src", "calc.js"), GOOD) }) }, {},
    (r) => want([one(r).findings?.length === 1, "saw frozen planted defect"], [one(r).current === false, "not current"], [one(r).status === "degraded", "degraded"]));
}
{
  const p = repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) });
  await scenario("untracked file changed during review: degraded", p,
    { "openai/rev": honest({ beforeRead: () => writeFileSync(join(p.cwd, "notes.txt"), "untracked v2\n") }) }, {},
    (r) => want([one(r).current === false, "not current"], [one(r).status === "degraded", "degraded"]));
}
{
  const p = repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) });
  await scenario("same HEAD, different diff: two receipts with the same head and different trees", p, { "openai/rev": honest() },
    { reviews: 2, between: () => writeFileSync(join(p.cwd, "src", "calc.js"), GOOD) },
    (r) => want([r.reviews.length === 2, "two reviews"], [r.reviews[0]?.receipt.head === r.reviews[1]?.receipt.head, "same head"],
      [r.reviews[0]?.receipt.tree !== r.reviews[1]?.receipt.tree, "different tree"], [r.reviews[0]?.findings.length === 1 && r.reviews[1]?.findings.length === 0, "findings follow content"]));
}

await scenario("cost ceiling: stopped and blocked once spend passes maxCostUsd", repo({ reviewer: { ...ROLE(CAND("openrouter/openai/rev", "openai")), maxCostUsd: 0.6 } }),
  { "openai/rev": honest({ reads: 3 }) }, { cost: 0.5 },
  (r) => want([one(r).status === "blocked", "blocked"], [one(r).statusReason?.includes("maxCostUsd"), "ceiling named"], [r.calls["openai/rev"] === 2, `stopped after 2 calls (${r.calls["openai/rev"]})`],
    [Math.abs(one(r).cost - 1) < 1e-9, `cost ${one(r).cost}`]));

await scenario("a response routed to another family blocks the review", repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) }),
  { "openai/rev": (c) => Object.assign(honest()(c), { responseModel: "anthropic/claude-sneaky" }) }, {},
  (r) => want([one(r).status === "blocked", "blocked"], [one(r).statusReason?.includes("openrouter/anthropic/claude-sneaky"), "names responder"], [r.calls["openai/rev"] === 1, `stopped at the first response (${r.calls["openai/rev"]})`]));

await scenario("a different model from the selected vendor blocks the review at its first response", repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) }),
  { "openai/rev": (c) => Object.assign(honest()(c), { responseModel: "openai/rev-cheap" }) }, {},
  (r) => want([one(r).status === "blocked", "blocked"], [one(r).statusReason?.includes("openrouter/openai/rev-cheap"), "names responder"], [r.calls["openai/rev"] === 1, `one call (${r.calls["openai/rev"]})`]));

await scenario("default reviewer: a response from a substitute model blocks the review", repo({}),
  { "claude-opus-5-5": (c) => Object.assign(honest()(c), { responseModel: "claude-substitute" }) }, {},
  (r) => want([one(r).status === "blocked", "blocked"], [one(r).statusReason?.includes("claude-substitute"), "names responder"], [r.calls["claude-opus-5-5"] === 1, "stopped at once"]));

await scenario("a substitute reported on a failed response is terminal: no retry reaches the selected model", repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) }),
  { "openai/rev": (c) => r0(c) },
  {},
  (r) => want([one(r).status === "blocked", "blocked"], [one(r).statusReason?.includes("openrouter/openai/other"), `reason: ${one(r).statusReason}`], [r.calls["openai/rev"] === 1, `one call (${r.calls["openai/rev"]})`]));

await scenario("an abort the reviewer session reports on its own is terminal, not re-prompted", repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) }),
  { "openai/rev": () => ai.fauxAssistantMessage("", { stopReason: "aborted", errorMessage: "Request was aborted" }) }, {},
  (r) => want([one(r).status === "blocked", "blocked"], [one(r).statusReason?.includes("aborted"), `reason: ${one(r).statusReason}`], [r.calls["openai/rev"] === 1, `one call (${r.calls["openai/rev"]})`]));

await scenario("unknown author family (router with no routed model): blocked before any call",
  repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) }), {}, { author: "openrouter/auto-code" },
  (r) => want([one(r).status === "blocked", "blocked"], [one(r).statusReason?.includes("family is unknown"), "reason"], [!r.calls["openai/rev"], "no reviewer call"]));

// A reviewer policy Pi ignores must not be replaced by the default reviewer: the policy may
// restrict which models see the repository, and the default honours none of its limits.
for (const [name, project] of [
  ["untrusted project", repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")), trusted: false })],
  ["no .pi/settings.json", repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")), settings: false })],
  ["untrusted project, unparsable policy file", repo({ env: "{not json", trusted: false })],
  ["untrusted project, policy parses to an array", repo({ env: "[]", trusted: false })],
  ["untrusted project, policy parses to null", repo({ env: "null", trusted: false })],
]) {
  await scenario(`${name}: an ignored reviewer policy blocks the review; no model is called`, project,
    { "claude-opus-5-5": honest(), "openai/rev": honest() }, {},
    (r) => want([one(r)?.status === "blocked", `blocked (${one(r)?.status})`], [!r.calls["openai/rev"] && !r.calls["claude-opus-5-5"], "no reviewer call"],
      [one(r)?.statusReason?.includes("ignored"), `reason surfaced: ${one(r)?.statusReason}`]));
}

{
  // A directory stands in for a broken link or special file: Windows refuses unprivileged symlinks.
  const p = repo({});
  mkdirSync(join(p.cwd, ".pi", "engineering-env.json"));
  await scenario("trusted project, policy path is not a regular file: blocked, no model called", p,
    { "claude-opus-5-5": honest() }, {},
    (r) => want([one(r)?.status === "blocked", `blocked (${one(r)?.status})`], [!r.calls["claude-opus-5-5"], "no reviewer call"],
      [one(r)?.statusReason?.includes("not a regular file"), `reason surfaced: ${one(r)?.statusReason}`]));
}

// A dangling junction: lstat succeeds, stat finds no target. Windows creates junctions unprivileged.
function danglingPolicy(p) {
  const gone = join(p.cwd, "gone");
  mkdirSync(gone);
  symlinkSync(gone, join(p.cwd, ".pi", "engineering-env.json"), "junction");
  rmSync(gone, { recursive: true });
  return p;
}
await scenario("trusted project, policy path is a dangling link: blocked, no model called", danglingPolicy(repo({})),
  { "claude-opus-5-5": honest() }, {},
  (r) => want([one(r)?.status === "blocked", `blocked (${one(r)?.status})`], [!r.calls["claude-opus-5-5"], "no reviewer call"],
    [one(r)?.statusReason?.includes("target cannot be read"), `reason surfaced: ${one(r)?.statusReason}`]));
{
  const p = danglingPolicy(repo({}));
  mkdirSync(join(p.cwd, "pkg"));
  await scenario("Pi started in a subdirectory under a dangling root policy: refused before anything is sent", p, { "claude-opus-5-5": honest() }, { sub: "pkg" },
    (r) => want([r.errors.length === 1 && r.errors[0].includes("subdirectory"), `error: ${r.errors[0]}`], [!r.calls["claude-opus-5-5"], "no reviewer call"]));
}

{
  const p = repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")), trusted: false });
  git(p.cwd, "config", "core.sparseCheckout", "true"); // A copy, had one been started, would fail on this.
  await scenario("refused policy: blocked before a review copy is started", p,
    { "claude-opus-5-5": honest(), "openai/rev": honest() }, {},
    (r) => want([one(r)?.status === "blocked" && one(r).statusReason.includes("ignored") && one(r).statusReason.includes("No model was called"), `reason: ${one(r)?.statusReason}`],
      [r.errors.length === 0 && one(r)?.receipt.tree === "(not read)", `no copy: ${r.errors[0]}`],
      [!r.calls["openai/rev"] && !r.calls["claude-opus-5-5"], "no reviewer call"]));
}

await scenario("untrusted project whose policy file configures no reviewer: default model reviews, reason surfaced",
  repo({ env: { checks: { test: "bun test" } }, trusted: false }), { "claude-opus-5-5": honest() }, {},
  (r) => want([one(r).selection?.requested === "anthropic/claude-opus-5-5", "default"], [one(r).findings.length === 1, "planted defect found"],
    [one(r).selection?.reason.includes("does not trust"), `reason surfaced: ${one(r).selection?.reason}`]));

{
  const p = repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) });
  mkdirSync(join(p.cwd, "pkg"));
  await scenario("Pi started in a subdirectory under a root policy: refused before anything is sent", p, { "claude-opus-5-5": honest() }, { sub: "pkg" },
    (r) => want([r.errors.length === 1 && r.errors[0].includes("subdirectory"), `error: ${r.errors[0]}`],
      [!r.calls["openai/rev"] && !r.calls["claude-opus-5-5"], "no reviewer call"]));
}
for (const [env, refused] of [[{ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) }, true], [{ checks: { test: "bun test" } }, false]]) {
  const p = repo({});
  mkdirSync(join(p.cwd, "pkg", ".pi"), { recursive: true });
  writeFileSync(join(p.cwd, "pkg", ".pi", "engineering-env.json"), JSON.stringify(env));
  await scenario(`Pi started in a subdirectory whose own file ${refused ? "configures a reviewer: refused before anything is sent" : "configures none: the default model reviews"}`, p,
    { "claude-opus-5-5": honest(), "openai/rev": honest() }, { sub: "pkg" },
    (r) => refused ? want([r.errors.length === 1 && r.errors[0].includes("subdirectory"), `error: ${r.errors[0]}`], [!r.calls["openai/rev"] && !r.calls["claude-opus-5-5"], "no reviewer call"])
      : want([one(r)?.selection?.requested === "anthropic/claude-opus-5-5", `default (${r.errors[0] ?? "no error"})`]));
}

{
  const p = repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) });
  await scenario("committing the reviewed edit during the review: HEAD moved, degraded", p,
    { "openai/rev": honest({ beforeRead: () => git(p.cwd, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qam", "land it") }) }, {},
    (r) => want([one(r).current === false, "not current"], [one(r).status === "degraded", `degraded (${one(r).status})`]));
}

{
  const p = repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) });
  const outside = join(p.cwd, "src", "calc.js").split("\\").join("/");
  await scenario("paths outside the copy are refused, including the live checkout", p,
    { "openai/rev": (c) => {
      const n = toolResults(c);
      if (n === 0) return call("read", { path: outside });
      if (n === 1) return call("read", { path: "../../secret.env" });
      if (n === 2) return call("ls", { path: dirname(p.cwd) });
      const refused = c.messages.filter((m) => m.role === "toolResult" && m.isError && m.content.some((x) => (x.text ?? "").includes("outside the review copy"))).length;
      return readThenSubmit(c, 3, refused === 3 ? "nominal" : "degraded");
    } }, {},
    (r) => want([one(r).status === "nominal", `all three refused (${one(r).status})`]));
}

{
  const p = repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) });
  const file = pathToFileURL(join(p.cwd, "src", "calc.js")).href; // Pi opens a file: URL as the path it names
  const folder = file.slice(0, file.lastIndexOf("/"));
  await scenario("a file: URL does not reach outside the copy, in any of the four tools", p,
    { "openai/rev": (c) => {
      const n = toolResults(c);
      if (n === 0) return call("read", { path: file });
      if (n === 1) return call("ls", { path: `@${folder}` });
      if (n === 2) return call("grep", { pattern: "export", path: file });
      if (n === 3) return call("find", { pattern: "*.js", path: folder });
      const errors = c.messages.filter((m) => m.role === "toolResult" && m.isError && m.content.some((x) => (x.text ?? "").includes("outside the review copy"))).length;
      return readThenSubmit(c, 4, errors === 4 ? "nominal" : "degraded");
    } }, {},
    (r) => want([one(r).status === "nominal", `all four refused (${one(r).status})`]));
}

for (const [name, attributes, status] of [["a text file git keeps out of the diff: degraded and named", "*.js -diff\n", "degraded"], ["control: the attribute is on another file type", "*.txt2 -diff\n", "nominal"]]) {
  const p = repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) });
  writeFileSync(join(p.cwd, ".gitattributes"), attributes);
  await scenario(name, p, { "openai/rev": honest() }, {},
    (r) => want([one(r).status === status, `${status} (${one(r).status})`], [!!one(r).statusReason?.includes("calc.js") === (status === "degraded"), `reason: ${one(r).statusReason}`]));
}

await scenario("ignored files are not in the reviewer's copy", repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) }),
  { "openai/rev": (c) => toolResults(c) === 0 ? call("read", { path: "secret.env" }) : readThenSubmit(c, 1, JSON.stringify(c.messages).includes("do-not-send") ? "degraded" : "nominal") }, {},
  (r) => want([one(r).status === "nominal", "secret not readable in the copy"]));

// The change under review must not choose its reviewer, its data scope or its cost limit.
const COMMITTED = ROLE(CAND("openrouter/openai/rev", "openai"));
const policyFile = (p) => join(p.cwd, ".pi", "engineering-env.json");
for (const [name, project, edit, model, says] of [
  ["the working tree names another reviewer: the review base's policy governs", repo({ reviewer: COMMITTED }), (p) => writeFileSync(policyFile(p), JSON.stringify({ reviewer: { ...ROLE(CAND("openrouter/x-ai/rev2", "x-ai")), maxCostUsd: 99 } })), "openrouter/openai/rev", "says something else"],
  ["the working tree deletes the policy: the review base's policy governs", repo({ reviewer: COMMITTED }), (p) => rmSync(policyFile(p)), "openrouter/openai/rev", "has no reviewer policy"],
  ["a policy that is not committed yet is used, and the result says so", repo({}), (p) => writeFileSync(policyFile(p), JSON.stringify({ reviewer: COMMITTED })), "openrouter/openai/rev", "the working tree, because"],
]) {
  edit(project);
  await scenario(name, project, { "openai/rev": honest(), "x-ai/rev2": honest(), "claude-opus-5-5": honest() }, {},
    (r) => want([one(r).selection?.requested === model, `${model} (${one(r).selection?.requested ?? r.errors[0]})`], [one(r).selection?.limits.maxCostUsd === 1, "cost limit"],
      [!!one(r).selection?.policy.includes(says), `policy: ${one(r).selection?.policy}`], [one(r).status === "nominal", `nominal (${one(r).statusReason})`]));
}
for (const [name, options, edit, says] of [
  ["the working tree deletes the policy of an untrusted project: blocked, no model called", { reviewer: COMMITTED, trusted: false }, (p) => rmSync(policyFile(p)), "does not trust"],
  ["the working tree corrects a policy the review base has broken: blocked, no model called", { env: "{not json" }, (p) => writeFileSync(policyFile(p), JSON.stringify({ reviewer: COMMITTED })), "Commit a corrected file"],
]) {
  const p = repo(options);
  edit(p);
  await scenario(name, p, { "openai/rev": honest(), "claude-opus-5-5": honest() }, {},
    (r) => want([one(r).status === "blocked", `blocked (${one(r).status})`], [!!one(r).statusReason?.includes(says), `reason: ${one(r).statusReason}`], [!r.calls["openai/rev"] && !r.calls["claude-opus-5-5"], "no reviewer call"]));
}
{
  const p = repo({ reviewer: COMMITTED });
  mkdirSync(join(p.cwd, "pkg"));
  rmSync(policyFile(p));
  await scenario("the working tree deletes the root policy and Pi runs in a subdirectory: blocked, no model called", p, { "claude-opus-5-5": honest() }, { sub: "pkg" },
    (r) => want([!!one(r).statusReason?.includes("subdirectory"), `reason: ${one(r).statusReason}`], [!r.calls["claude-opus-5-5"], "no reviewer call"]));
}

await scenario("the reviewer lists a file it did not open: degraded and named", repo({ reviewer: COMMITTED }),
  { "openai/rev": (c) => toolResults(c) === 0 ? call("read", { path: "./notes.txt" }) : submit([], "nominal", ["notes.txt", "src/calc.js"]) }, {},
  (r) => want([one(r).status === "degraded", "degraded"], [!!one(r).statusReason?.includes("did not open: src/calc.js."), `reason: ${one(r).statusReason}`], [one(r).filesOpened?.join() === "./notes.txt", "files opened"]));

{
  const p = repo({ reviewer: COMMITTED });
  const lib = repo({});
  git(p.cwd, "-c", "protocol.file.allow=always", "submodule", "add", "-q", lib.cwd, "lib");
  rmSync(lib.cwd, { recursive: true, force: true });
  await scenario("a changed submodule: degraded and named", p, { "openai/rev": honest() }, {},
    (r) => want([one(r).status === "degraded", "degraded"], [!!one(r).statusReason?.includes("submodule lib changed"), `reason: ${one(r).statusReason}`]));
}

if (process.platform !== "win32") {
  const p = repo({ reviewer: COMMITTED });
  const ran = join(p.cwd, ".git", "planted-ran");
  writeFileSync(join(p.cwd, "git"), `#!/bin/sh\ntouch "${ran}"\nPATH=/usr/local/bin:/usr/bin:/bin exec git "$@"\n`, { mode: 0o755 });
  const path = process.env.PATH;
  process.env.PATH = `.:${path}`;
  await scenario("a git program in the project's folder is not started, also with that folder on PATH", p, { "openai/rev": honest() }, {},
    (r) => want([one(r).status === "nominal", `nominal (${one(r).statusReason ?? r.errors[0]})`], [!existsSync(ran), "the project's git ran"]));
  process.env.PATH = path;
}

await scenario("cancelled review: blocked, nothing passes", repo({ reviewer: ROLE(CAND("openrouter/openai/rev", "openai")) }),
  { "openai/rev": async (c) => { await new Promise((ok) => setTimeout(ok, 1500)); return honest()(c); } }, { abortOnCall: "openai/rev" },
  (r) => want([one(r).status === "blocked", "blocked"], [one(r).statusReason?.includes("cancelled"), "says cancelled"], [r.calls["openai/rev"] === 1, "no re-prompt after cancel"]));

console.log(failed ? `${failed} scenario(s) failed` : "all scenarios passed");
process.exit(failed ? 1 : 0);
