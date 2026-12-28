import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { resolve } from "node:path";
import { configRoot, loadConfig } from "../shared/config";
import { createGate, RUN_CHECK_TOOL, type Gate } from "./gate";

function report(ctx: ExtensionContext, message: string, level: "warning" | "error" = "error"): void {
  if (ctx.hasUI) ctx.ui.notify(message, level);
  else console.error(message);
}

const fail = (text: string) => ({ content: [{ type: "text" as const, text }], details: undefined, isError: true });

export default function (pi: ExtensionAPI) {
  let gate: Gate | undefined;
  let checks: Readonly<Record<string, string>> | undefined;

  // Runs a declared check through Pi's own bash tool, so permission and tool_call hooks apply
  // and the gate observes the nested call like any other. This tool never grants credit itself.
  function registerRunCheck(names: readonly string[]): void {
    pi.registerTool({
      name: RUN_CHECK_TOOL,
      label: "Run check",
      description: `Run one of this project's declared checks (${names.join(", ")}) with the shell tool and return its output. Only a declared check that passes counts as verification for the verify gate.`,
      promptSnippet: `${RUN_CHECK_TOOL}: run a declared project check (${names.join(", ")})`,
      // Plain JSON Schema: mechanisms/ installs no packages, so typebox is not importable in tests.
      parameters: {
        type: "object",
        properties: { check: { type: "string", enum: [...names], description: "Declared check name" } },
        required: ["check"],
        additionalProperties: false,
      } as any,
      reachesTools: () => ["bash", "powershell"],
      async execute(_id, params: { check: string }, signal, _onUpdate, ctx) {
        const command = checks && Object.hasOwn(checks, params.check) ? checks[params.check] : undefined;
        if (command === undefined) {
          return fail(`Unknown check ${JSON.stringify(params.check)}. Declared: ${Object.keys(checks ?? {}).join(", ") || "none"}.`);
        }
        // Nested calls reach only active tools; use powershell when it is the only shell.
        const shell = ctx.tools?.some((t) => t.name === "bash") === false && ctx.tools.some((t) => t.name === "powershell") ? "powershell" : "bash";
        const outcome = await ctx.executeTool(shell, { command }, { signal });
        return { ...outcome.result, isError: outcome.isError || outcome.result.isError === true };
      },
    });
  }

  pi.on("session_start", async (_event, ctx) => {
    const result = loadConfig(ctx.cwd, ctx.isProjectTrusted());
    if (result.ok) {
      const root = configRoot(ctx.cwd);
      // Pi's shell starts in ctx.cwd, and a declared check belongs to the root.
      const enter = root === resolve(ctx.cwd) ? "" : `cd '${root.replaceAll("'", String.raw`'\''`)}' && `;
      checks = result.config.checks && Object.fromEntries(Object.entries(result.config.checks).map(([name, command]) => [name, enter + command]));
      gate = createGate(result.config.checkCommands, root, checks, ctx.cwd);
      if (checks) registerRunCheck(Object.keys(checks));
      if (result.ignored) report(ctx, `verify-gate: ${result.ignored}`, "warning");
    } else {
      gate = undefined;
      checks = undefined;
      report(ctx, `verify-gate disabled: ${result.error}`);
    }
  });

  // Fires once per user prompt; a continuation the gate requests does not fire it again
  // (observed on Pi 1.1.0), so the one-nudge-per-run guard holds across the continuation.
  pi.on("before_agent_start", async () => {
    gate?.runStarted();
  });

  pi.on("tool_execution_start", async (event) => {
    gate?.toolStarted(event.toolName, event.args, event);
  });

  pi.on("tool_result", async (event) => {
    gate?.toolFinished(event.toolName, event.input, event.isError, event.details, event);
  });

  pi.on("agent_before_settle", async (event) => {
    const nudge = gate?.beforeSettle(event.outcome);
    if (!nudge) return undefined;
    return {
      entries: [...event.entries, { type: "custom_message", customType: "verify-gate", content: nudge, display: true }],
      continue: true,
    };
  });
}
