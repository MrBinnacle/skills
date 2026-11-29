// The Memory question over Pi's real layout, dialog and focus code. Only the terminal is faked.
// Skipped when no Pi install is found (set PI_CODING_AGENT_PACKAGE to point at one).
import { expect, test } from "bun:test";
import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { Question } from "./panel";

function piDir() {
  if (process.env.PI_CODING_AGENT_PACKAGE) return process.env.PI_CODING_AGENT_PACKAGE;
  const root = join(homedir(), ".pi", "agent", "install");
  const v = join(root, "current-version");
  return existsSync(v) ? join(root, "releases", readFileSync(v, "utf-8").trim(), "node_modules", "@earendil-works", "pi-coding-agent") : "";
}
const PI = piDir();
const found = !!PI && existsSync(join(PI, "dist", "index.js"));
const load = (...path: string[]): Promise<any> => import(pathToFileURL(join(PI, ...path)).href);

const ENTER = "\r";
const LINES = Array.from({ length: 20 }, (_, i) => `- LINE${String(i).padStart(2, "0")}x`);
const DIALOG_ROWS = 2 + LINES.length + 10; // the question, its lines, then Pi's title, choices, key help, blanks and borders

/** Pi's chat with `pending` lines of `!` output and `queued` messages above the inline dialog slot. */
async function screen(rows: number, pending: number, queued = 0, fullscreen = true) {
  const kit = await load("..", "pi-tui", "dist", "index.js");
  const parts = (...p: string[]) => load("dist", "modes", "interactive", ...p);
  (await parts("theme", "theme.js")).initTheme("dark");
  const { ExtensionSelectorComponent: Dialog } = await parts("components", "extension-selector.js");
  const { BashExecutionComponent } = await parts("components", "bash-execution.js");
  const { createChatViewport } = await parts("chat-viewport.js");
  const { renderLayoutFrame } = await load("..", "pi-tui", "dist", "layout.js");

  const terminal = { rows, columns: 100, write() {}, hideCursor() {}, showCursor() {}, kittyProtocolActive: false };
  const host = new (fullscreen ? kit.TuiAltScreen : kit.TuiMainScreen)(terminal);
  host.requestRender = host.requestImmediateRender = () => {};
  const box = (...children: unknown[]) => {
    const c = new kit.Container();
    for (const child of children) c.addChild(child);
    return c;
  };
  const bash = new BashExecutionComponent("git log", { requestRender() {} }, false, 1);
  bash.appendOutput(Array.from({ length: pending }, (_, i) => `output ${i}`).join("\n"));
  bash.setComplete(0, false);
  const waiting = box(...(pending ? [bash] : []), ...Array.from({ length: queued }, (_, i) => new kit.TruncatedText(`Steering: message ${i}`, 1, 0)));
  const prompt = new kit.Text("the prompt", 0, 0);
  const slot = box(prompt);
  const chat = new kit.Text("chat\n".repeat(100), 1, 0);
  const view = createChatViewport({
    document: box(chat), pendingMessages: waiting, status: box(), widgetsAbove: box(),
    editor: slot, widgetsBelow: box(), footer: box(new kit.Text("footer", 0, 0)), scrollbar: "hidden",
  });
  host.addChild(slot);
  host.setFocus(prompt);

  const frame = () => {
    const base = fullscreen ? renderLayoutFrame(view.root, 100, terminal.rows, () => {}).lines : [...chat.render(100), ...waiting.render(100), ...slot.render(100)];
    return host.compositeOverlays(base, 100, terminal.rows).slice(-terminal.rows).map((l: string) => kit.stripTerminalSequences(l)).join("\n") as string;
  };
  const inline = (dialog: unknown) => {
    slot.clear();
    slot.addChild(dialog);
    host.setFocus(dialog);
  };
  const answers: boolean[] = [];
  const ask = (short: string, options: string[]) => {
    const part = (text: string, choices: string[]) => new Dialog(text, choices, (o: string) => answers.push(o === "Yes"), () => answers.push(false));
    host.showOverlay(
      new Question(host.terminal, part(`Send Memory\nGive these lines?\n\n${LINES.join("\n")}`, ["Yes", "No"]), part(short, options)),
      { anchor: "bottom-center", width: "100%" },
    );
  };
  return { Dialog, terminal, host, frame, inline, ask, answers, reset: () => inline(prompt), key: (k: string) => host.focusedComponent.handleInput(k) };
}
const readable = (frame: string) => LINES.every((l) => frame.includes(l)) && frame.includes("→ Yes") && /^\s+No\s*$/m.test(frame);

for (const fullscreen of [true, false]) {
  test.skipIf(!found)(`pending output and queued messages cannot hide a line or a choice (fullscreen ${fullscreen})`, async () => {
    for (const [pending, queued] of [[0, 0], [10, 0], [20, 0], [40, 0], [0, 20], [40, 20]] as const) {
      const s = await screen(DIALOG_ROWS, pending, queued, fullscreen);
      s.ask("too short", ["Close"]);
      expect(readable(s.frame())).toBe(true);
      s.key(ENTER);
      expect(s.answers).toEqual([true]);
    }
  });
}

test.skipIf(!found).each([[40, 0], [0, 20]])("Pi's inline dialog: %i lines of output and %i queued messages hide its choices, and Enter still chooses Yes", async (pending, queued) => {
  const clear = await screen(DIALOG_ROWS + 6, 0);
  clear.inline(new clear.Dialog(`Send Memory\nGive these lines?\n\n${LINES.join("\n")}`, ["Yes", "No"], () => {}, () => {}));
  expect(readable(clear.frame())).toBe(true);
  const s = await screen(DIALOG_ROWS + 6, pending, queued);
  let chose = "";
  s.inline(new s.Dialog(`Send Memory\nGive these lines?\n\n${LINES.join("\n")}`, ["Yes", "No"], (o: string) => (chose = o), () => {}));
  expect(readable(s.frame())).toBe(false);
  s.key(ENTER);
  expect(chose).toBe("Yes");
});

test.skipIf(!found)("one row short, only the short view is drawn and answered, also after a resize", async () => {
  const s = await screen(DIALOG_ROWS, 0);
  s.ask("too short", ["Close"]);
  s.key(ENTER); // nothing is drawn yet
  expect(readable(s.frame())).toBe(true);
  s.terminal.rows--;
  s.key(ENTER); // the window shrank after the last draw
  expect(s.answers).toEqual([]);
  expect(s.frame()).toContain("too short");
  expect(s.frame()).not.toContain("Yes");
  s.key(ENTER);
  expect(s.answers).toEqual([false]);
});

test.skipIf(!found)("a short question keeps its choices in a window smaller than it", async () => {
  const s = await screen(6, 40);
  s.ask("Withdraw all?", ["Yes", "No"]);
  expect(s.frame()).toContain("→ Yes");
  s.key(ENTER);
  expect(s.answers).toEqual([true]);
});

test.skipIf(!found)("the question never covers another extension's dialog that has the keys, and returns after it", async () => {
  const s = await screen(DIALOG_ROWS, 0);
  s.ask("too short", ["Close"]);
  expect(readable(s.frame())).toBe(true);
  let allowed = "";
  s.inline(new s.Dialog("Allow this command?", ["Allow", "Block"], (o: string) => (allowed = o), () => {}));
  expect(s.frame()).toContain("Allow this command?");
  expect(s.frame()).not.toContain("Send Memory");
  s.key(ENTER);
  expect([allowed, s.answers]).toEqual(["Allow", []]);
  s.reset();
  expect(readable(s.frame())).toBe(true);
  s.key(ENTER);
  expect(s.answers).toEqual([true]);
});
