import { realpathSync } from "node:fs";
import { join } from "node:path";
import {
  createAgentSession,
  createExtensionRuntime,
  createFindToolDefinition,
  createGrepToolDefinition,
  createLsToolDefinition,
  createReadToolDefinition,
  defineTool,
  type ExtensionAPI,
  type ExtensionContext,
  type ResourceLoader,
  SessionManager,
  SettingsManager,
  type ToolDefinition,
} from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";
import { CONFIG_PATH, inspectPolicy, loadConfig, namesNoReviewer, readRegularFile } from "../shared/config";
import { buildBrief, DEFAULT_MAX_DIFF_CHARS, REVIEWER_SYSTEM_PROMPT } from "./brief";
import { insideRoot } from "./confine";
import {
  DISPOSITIONS,
  finalizeReview,
  newReviewId,
  type Outcome,
  renderReview,
  type Review,
  type ReviewMeta,
  SEVERITIES,
  type Selection,
  STATUSES,
  type Submission,
} from "./review";
import { implementerFamilies, parseReviewerConfig, type Responder, type ReviewerConfig, selectReviewer } from "./select";
import { currentReceipt, type Receipt, refs, sameReceipt, takeSnapshot } from "./snapshot";

/** Used when the project configures no `reviewer` candidates; it may share the author's family. */
const REVIEWER_MODEL = { provider: "anthropic", id: "claude-opus-5-5", thinking: "high" } as const;
// `tools` is an allowlist that also governs custom tools, so submit_review must be named here.
const REVIEWER_TOOLS = ["read", "grep", "find", "ls", "submit_review"];
/** Pi's agent-level retries; each one goes to the same model, never to another candidate. */
const MAX_RETRIES = 2;

const literals = <T extends readonly string[]>(values: T) => Type.Union(values.map((v) => Type.Literal(v)));

const FindingSchema = Type.Object({
  severity: literals(SEVERITIES),
  file: Type.String({ description: "Repository-relative path" }),
  line: Type.Union([Type.Integer({ minimum: 1 }), Type.Null()], { description: "1-based line, or null for a whole-file finding" }),
  evidence: Type.String({ description: "The exact line(s) quoted from the file, or the observed fact" }),
  disposition: literals(DISPOSITIONS),
  reasoning: Type.String({ description: "At most three sentences" }),
  whatWouldChangeIt: Type.String({ description: "The fact that, if different, would change this disposition" }),
});

const SubmissionSchema = Type.Object({
  findings: Type.Array(FindingSchema),
  status: literals(STATUSES),
  statusReason: Type.Optional(Type.String()),
  filesRead: Type.Array(Type.String(), { description: "Only files you actually opened" }),
});

const ReviewSchema = Type.Object({
  reviewId: Type.String(),
  model: Type.String(),
  base: Type.String(),
  head: Type.String(),
  receipt: Type.Object({ base: Type.String(), head: Type.String(), tree: Type.String() }),
  current: Type.Boolean({ description: "Whether base, HEAD and the working tree still matched receipt when the review ended" }),
  selection: Type.Object({
    requested: Type.String(),
    thinking: Type.String(),
    reason: Type.String(),
    rejected: Type.Array(Type.Object({ model: Type.String(), why: Type.String() })),
    limits: Type.Object({
      maxCostUsd: Type.Union([Type.Number(), Type.Null()]),
      dataScope: Type.Union([Type.String(), Type.Null()]),
      maxRetries: Type.Number(),
    }),
  }),
  observed: Type.Object({
    models: Type.Array(Type.String()),
    thinking: Type.Array(Type.String()),
    costSource: literals(["provider", "catalog", "mixed", "none"] as const),
  }),
  cost: Type.Number(),
  status: literals(STATUSES),
  statusReason: Type.String(),
  filesRead: Type.Array(Type.String()),
  findings: Type.Array(Type.Intersect([Type.Object({ id: Type.String() }), FindingSchema])),
});

function bareResourceLoader(): ResourceLoader {
  return {
    getExtensions: () => ({ extensions: [], errors: [], runtime: createExtensionRuntime() }),
    getSkills: () => ({ skills: [], diagnostics: [] }),
    getPrompts: () => ({ prompts: [], diagnostics: [] }),
    getThemes: () => ({ themes: [], diagnostics: [] }),
    getAgentsFiles: () => ({ agentsFiles: [] }),
    getSystemPrompt: () => REVIEWER_SYSTEM_PROMPT,
    getSystemPromptSource: () => undefined,
    getAppendSystemPrompt: () => [],
    getAppendSystemPromptSources: () => [],
    extendResources: () => {},
    reload: async () => {},
  };
}

/** Pi's read-only tools, each refusing a path outside the copy, links included. */
function confinedTools(dir: string): ToolDefinition[] {
  const defs = [createReadToolDefinition(dir), createGrepToolDefinition(dir), createFindToolDefinition(dir), createLsToolDefinition(dir)];
  return defs.map((d) => ({
    ...d,
    execute(id, params, signal, onUpdate, ctx) {
      const path = (params as { path?: unknown }).path;
      if (typeof path === "string" && !insideRoot(dir, path)) {
        throw new Error(`${path} is outside the review copy. Only files under the working directory can be read.`);
      }
      return d.execute(id, params as never, signal, onUpdate, ctx);
    },
  })) as unknown as ToolDefinition[];
}

function report(ctx: ExtensionContext, message: string): void {
  if (ctx.hasUI) ctx.ui.notify(message, "error");
  else console.error(message);
}

async function git(pi: ExtensionAPI, cwd: string, args: string[], signal?: AbortSignal): Promise<string> {
  const result = await pi.exec("git", ["-C", cwd, ...args], { signal, timeout: 60_000 });
  if (result.code !== 0) throw new Error(`git ${args.join(" ")} failed: ${result.stderr.trim()}`);
  return result.stdout;
}

interface ReviewRequest {
  task: string;
  base?: string;
  context?: string;
}

type AssistantLike = Responder & {
  role?: string;
  errorMessage?: string;
  thinkingLevel?: string;
  providerThinkingLevel?: string;
  usage?: { cost?: { totalFromProvider?: boolean } };
};
const assistants = (messages: readonly unknown[]) =>
  messages.filter((m): m is AssistantLike => (m as { role?: string }).role === "assistant");
const responderName = (m: Responder) => `${m.provider}/${m.responseModel || m.model}`;
const samePath = (a: string, b: string) => realpathSync.native(a) === realpathSync.native(b);

/** Whether the config file in `dir` may configure a reviewer: it does, or nothing certain can be read from it. */
function mayNameReviewer(dir: string): boolean {
  const path = join(dir, CONFIG_PATH);
  if (inspectPolicy(path) !== "file") return true;
  try {
    return !namesNoReviewer(JSON.parse(readRegularFile(path)));
  } catch {
    return true;
  }
}

/**
 * The reviewer policy for the repository being exported. It is read at the repository root and
 * used only when Pi runs at that root, so a subproject's policy never governs its siblings. A
 * subproject that has one is refused, because the default reviewer would honour none of its limits.
 */
function loadRole(ctx: ExtensionContext, root: string): { role?: ReviewerConfig; note?: string; refused?: string } {
  const entry = inspectPolicy(join(root, CONFIG_PATH));
  if (!samePath(ctx.cwd, root)) {
    // Nothing is sent: the root policy may restrict who sees this repository, and it cannot be applied from here.
    if (entry !== "absent") {
      throw new Error(`${CONFIG_PATH} at the repository root cannot be applied: Pi runs in a subdirectory, and the review copies the whole repository. Start Pi at the root.`);
    }
    if (inspectPolicy(join(ctx.cwd, CONFIG_PATH)) !== "absent" && mayNameReviewer(ctx.cwd)) {
      throw new Error(`${CONFIG_PATH} in this subdirectory may configure a reviewer, and it cannot be applied: the review copies the whole repository. Move its reviewer section to the file at the repository root and start Pi there.`);
    }
    return {};
  }
  // A broken link, directory or special file (a FIFO could block the read) is a policy that cannot be read.
  if (entry !== "file" && entry !== "absent") {
    return { refused: `${CONFIG_PATH} ${entry}, so its reviewer policy cannot be read, and no other reviewer stands in for it.` };
  }
  const loaded = loadConfig(root, ctx.isProjectTrusted());
  if (!loaded.ok) throw new Error(loaded.error);
  if (loaded.ignored) {
    // The ignored file may restrict which models see this repository, and the default reviewer
    // honours none of its limits. Reading it can only make the review stricter, never looser.
    return !mayNameReviewer(root) ? { note: loaded.ignored } : { refused: `${loaded.ignored} It may configure a reviewer, so no other reviewer stands in for it.` };
  }
  if (loaded.config.reviewer === undefined) return {};
  const parsed = parseReviewerConfig(loaded.config.reviewer);
  if (!parsed.ok) throw new Error(`${CONFIG_PATH}: ${parsed.error}`);
  return { role: parsed.value };
}

async function runReview(
  pi: ExtensionAPI,
  ctx: ExtensionContext,
  request: ReviewRequest,
  signal: AbortSignal | undefined,
): Promise<Review> {
  if (signal?.aborted) throw new Error("The review was cancelled before it started.");
  const base = request.base?.trim() || "HEAD";
  const root = (await git(pi, ctx.cwd, ["rev-parse", "--show-toplevel"], signal)).trim();
  const policy = loadRole(ctx, root); // fails before anything is copied

  if (policy.refused) {
    // Decided already, so no copy is made and no file of the change is read.
    const reason = `${policy.refused} No model was called.`;
    const at = await refs(root, base, signal).catch((e: Error) => {
      throw new Error(`${reason} (The base could not be read either: ${e.message})`);
    });
    return {
      reviewId: newReviewId(), base, head: at.head.slice(0, 7), receipt: { ...at, tree: "(not read)" }, model: "(none)",
      selection: { requested: "(none)", thinking: "-", reason: policy.refused, rejected: [], limits: { maxCostUsd: null, dataScope: null, maxRetries: MAX_RETRIES } },
      status: "blocked", statusReason: reason, filesRead: [], findings: [],
      observed: { models: [], thinking: [], costSource: "none" }, cost: 0, current: true,
    };
  }

  const snapshot = await takeSnapshot(root, base, signal);
  try {
    // The policy must be the same after the copy, so it governs the content that was frozen.
    if (JSON.stringify(loadRole(ctx, root)) !== JSON.stringify(policy)) {
      throw new Error(`${CONFIG_PATH} or the project's trust changed while the review copy was made; nothing was sent. Run the review again.`);
    }
    const { role, note } = policy;
    const { receipt } = snapshot;
    const head = receipt.head.slice(0, 7);
    const brief = buildBrief({ task: request.task, base, head, tree: receipt.tree, diff: snapshot.diff, context: request.context });
    const ids = { reviewId: newReviewId(), base, head, receipt };
    const limits = { maxCostUsd: role?.maxCostUsd ?? null, dataScope: role?.dataScope ?? null, maxRetries: MAX_RETRIES };
    const blocked = (reason: string, rejected: Selection["rejected"] = []): Review => ({
      ...ids, model: "(none)", selection: { requested: "(none)", thinking: "-", reason, rejected, limits },
      status: "blocked", statusReason: `${reason} No model was called.`, filesRead: [], findings: [],
      observed: { models: [], thinking: [], costSource: "none" }, cost: 0, current: true,
    });

    // The parent's runtime carries the credentials, --api-key overrides and registered providers
    // the selection was checked against. shortcut: Pi 1.7.0 keeps it in a private ModelRegistry
    // field; without it a configured review is blocked, and the default reviewer uses Pi's default runtime as before.
    const probe = (ctx.modelRegistry as unknown as { runtime?: { registerNativeProvider?: unknown } }).runtime;
    const runtime = typeof probe?.registerNativeProvider === "function" ? probe : undefined;

    let model;
    let thinking: string;
    let selection: Selection;
    if (!role) {
      model = ctx.modelRegistry.find(REVIEWER_MODEL.provider, REVIEWER_MODEL.id);
      const why = note ?? `${CONFIG_PATH} configures no reviewer`;
      if (!model) return blocked(`The default reviewer ${REVIEWER_MODEL.provider}/${REVIEWER_MODEL.id} is not in Pi's model registry (${why}).`);
      thinking = REVIEWER_MODEL.thinking;
      selection = { requested: `${model.provider}/${model.id}`, thinking, reason: `default: ${why}`, rejected: [], limits };
    } else {
      if (!runtime) return blocked("This Pi version does not expose the model runtime the candidates were checked against.");
      const branch = ctx.sessionManager.getBranch().flatMap((e) => (e.type === "message" ? [e.message] : []));
      const authors = implementerFamilies(assistants(branch), ctx.model && { provider: ctx.model.provider, id: ctx.model.id });
      const picked = selectReviewer(role, ctx.modelRegistry, authors, brief.length);
      if (!picked.ok) return blocked(picked.reason, picked.rejected);
      model = picked.model;
      thinking = picked.candidate.thinking;
      selection = { requested: picked.candidate.model, thinking, reason: picked.reason, rejected: picked.rejected, limits };
    }
    const meta: ReviewMeta = { ...ids, model: selection.requested, selection };

    let submission: Submission | undefined;
    const submitTool = defineTool({
      name: "submit_review",
      label: "Submit review",
      description: "Submit the complete review. Call exactly once, at the end.",
      parameters: SubmissionSchema,
      async execute(_id, params) {
        submission = params as Submission;
        return { content: [{ type: "text", text: "Review recorded." }], details: undefined, terminate: true };
      },
    });

    let session: Awaited<ReturnType<typeof createAgentSession>>["session"] | undefined;
    let setupError: string | undefined;
    try {
    ({ session } = await createAgentSession({
      cwd: snapshot.dir,
      model,
      thinkingLevel: thinking as "high",
      modelRuntime: runtime as never,
      resourceLoader: bareResourceLoader(),
      tools: REVIEWER_TOOLS,
      // Same names as Pi's built-ins, which these replace.
      customTools: [...confinedTools(snapshot.dir), submitTool],
      sessionManager: SessionManager.inMemory(snapshot.dir),
      settingsManager: SettingsManager.inMemory({ compaction: { enabled: false }, retry: { enabled: true, maxRetries: MAX_RETRIES } }),
    }));
    } catch (e) {
      setupError = (e as Error).message;
    }
    if (!session) {
      return finalizeReview(meta, undefined, undefined, {
        observed: { models: [], thinking: [], costSource: "none" }, cost: 0, current: false,
        providerError: `the review session could not start: ${setupError}`, recheckFailed: "not checked: no review ran",
      });
    }
    const child = session;
    let overBudget: number | undefined;
    let foreign: string | undefined;
    const unsubscribe = child.subscribe((event) => {
      if (event.type !== "message_end") return;
      const m = event.message as AssistantLike;
      // Every response must come from the selected model itself; the first one that does not stops
      // the session. Pi records `responseModel` only when the provider reported a different model.
      // A reported substitute counts even on a failed response, so a retry cannot hide it.
      const reported = m.responseModel !== undefined || (m.stopReason !== "error" && m.stopReason !== "aborted");
      if (!foreign && m.role === "assistant" && reported
        && (m.provider !== model.provider || (m.responseModel || m.model) !== model.id)) {
        foreign = responderName(m);
        void child.abort();
      }
      const spent = child.getSessionStats().cost;
      if (role && overBudget === undefined && spent >= role.maxCostUsd) {
        overBudget = spent;
        void child.abort();
      }
    });
    const onAbort = () => void child.abort();
    signal?.addEventListener("abort", onAbort);
    try {
      const stopped = () => signal?.aborted || overBudget !== undefined || foreign !== undefined;
      // An error, or an abort nobody here asked for, ends the review: it is never re-prompted into a pass.
      const sessionFailure = () => {
        const last = assistants(child.messages).at(-1);
        if (last?.stopReason === "error") return last.errorMessage || "unknown error";
        if (last?.stopReason === "aborted" && !stopped()) return "the review session was aborted";
        return undefined;
      };
      try {
        if (!stopped()) await child.prompt(brief);
        if (!submission && !stopped() && !sessionFailure()) {
          await child.prompt("You have not called submit_review. Call it now with your findings, filesRead and status.");
        }
      } catch (e) {
        setupError = (e as Error).message;
      }
      const answered = assistants(child.messages).filter((m) => m.stopReason !== "error" && m.stopReason !== "aborted");
      let now: Receipt | undefined;
      let recheckFailed: string | undefined;
      if (signal?.aborted) recheckFailed = "not checked: the review was cancelled";
      else {
        try {
          now = await currentReceipt(root, base, signal);
        } catch (e) {
          recheckFailed = (e as Error).message;
        }
      }
      const billed = answered.filter((m) => m.usage?.cost?.totalFromProvider === true).length;
      const outcome: Outcome = {
        observed: {
          models: [...new Set(answered.map(responderName))],
          thinking: [...new Set(answered.map((m) => m.providerThinkingLevel ?? m.thinkingLevel).filter((t): t is string => !!t))],
          costSource: answered.length === 0 ? "none" : billed === answered.length ? "provider" : billed === 0 ? "catalog" : "mixed",
        },
        cost: child.getSessionStats().cost,
        current: now !== undefined && sameReceipt(now, receipt),
        aborted: signal?.aborted,
        providerError: setupError ? `the review session failed: ${setupError}` : sessionFailure(),
        overBudget,
        foreign,
        truncated: snapshot.diff.length > DEFAULT_MAX_DIFF_CHARS,
        hidden: snapshot.hidden,
        recheckFailed,
      };
      const diagnostics = submission
        ? undefined
        : `Active tools: ${child.getActiveToolNames().join(", ")}. Last reviewer text: ${(child.getLastAssistantText() ?? "(none)").slice(0, 600)}`;
      return finalizeReview(meta, submission, diagnostics, outcome);
    } finally {
      unsubscribe();
      signal?.removeEventListener("abort", onAbort);
      child.dispose();
    }
  } finally {
    snapshot.dispose();
  }
}

export default function (pi: ExtensionAPI) {
  pi.registerTool({
    name: "review_diff",
    label: "Review diff",
    description:
      `Have an independent model review the working-tree change against a git base in a fresh, read-only context, on a frozen copy of that content. The repository's ${CONFIG_PATH} "reviewer" key picks the model from a candidate list, excluding the author's family; without it, ${REVIEWER_MODEL.provider}/${REVIEWER_MODEL.id} reviews, which may be the model you are running on. Returns typed findings with collision-free ids, the content receipt and the cost.`,
    promptSnippet: "review_diff: read-only review of the current git change in a fresh context",
    parameters: Type.Object({
      task: Type.String({ description: "The task statement the change is meant to satisfy, verbatim" }),
      base: Type.Optional(Type.String({ description: "Git ref to diff against (default HEAD)" })),
      context: Type.Optional(Type.String({ description: "Evidence or prior advice the reviewer should see, verbatim" })),
    }),
    outputSchema: ReviewSchema,
    async execute(_id, params, signal, _onUpdate, ctx) {
      const review = await runReview(pi, ctx, params, signal);
      return {
        content: [{ type: "text", text: renderReview(review) }],
        details: review,
        structuredContent: review as unknown as Record<string, unknown>,
      };
    },
  });

  pi.registerCommand("review", {
    description: "Independent review of the working-tree change: /review <task statement>",
    handler: async (args, ctx) => {
      const task = args.trim();
      if (!task) {
        report(ctx, "Usage: /review <task statement the change should satisfy>");
        return;
      }
      try {
        const review = await runReview(pi, ctx, { task }, ctx.signal);
        pi.sendMessage({
          customType: "review",
          content: renderReview(review),
          display: true,
          details: review,
        });
      } catch (e) {
        report(ctx, `review failed: ${(e as Error).message}`);
      }
    },
  });
}
