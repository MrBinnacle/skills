import { expect, test } from "bun:test";
import { type Kit, Panel } from "./panel";
import { fold, type State } from "./state";

const kit: Kit = {
  truncateToWidth: (t, w, _e, pad) => (t.length > w ? t.slice(0, w) : pad ? t.padEnd(w) : t),
  wrapTextWithAnsi: (t, w) => t.match(new RegExp(`.{1,${w}}`, "g")) ?? [""],
};
const theme = { fg: (_: string, t: string) => t, bold: (t: string) => t };
const note = { key: "n1", tag: "heads-up" as const, line: "Skipped test " + "z".repeat(200), details: "**Why**", agentKnows: false, at: 1, how: "for you only" as const };
const panel = (state: Partial<State>) => new Panel(kit, theme, () => ({ ...fold([], []), ...state }), () => "panel only");

test("every rendered line fits the width", () => {
  const p = panel({ draft: ["x".repeat(300)], notes: [note], log: [{ text: "y".repeat(300), at: 1 }] });
  for (const w of [30, 60, 120]) for (const l of p.render(w)) expect(l.length).toBe(w);
});
test("a long heads-up wraps inside the panel instead of being cut", () => {
  const text = panel({ notes: [note] }).render(40).join("").replace(/\s+/g, "");
  expect(text).toContain("z".repeat(200));
});
test("a closed heads-up leaves the panel", () => {
  const text = panel({ notes: [{ ...note, mark: "useful" }] }).render(60).join("");
  expect(text).not.toContain("Skipped test");
});
test("a useful heads-up stays on the panel as read while its delivery is unconfirmed, and any other closing mark removes it", () => {
  const rows = (mark: "useful" | "known" | "wrong" | "dismissed") => panel({ notes: [{ ...note, mark, how: "delivery unconfirmed" as any }] }).render(60).join("\n");
  expect(rows("useful")).toContain("◇ Skipped test");
  for (const mark of ["known", "wrong", "dismissed"] as const) expect(rows(mark)).not.toContain("Skipped test");
});
test("the panel takes no keys: it has no input handler", () => {
  expect("handleInput" in panel({})).toBe(false);
});

test("an empty panel names all three paths and the active observer policy", () => {
  const rows = panel({}).render(40).join("\n");
  for (const label of ["Log", "/log", "Memory", "Heads-ups", "panel only", "alt+h"]) expect(rows).toContain(label);
});

test("the approved snapshot shows beside a changed draft, and not after a withdrawal or a match", () => {
  const draft = ["new wording"];
  expect(panel({ draft, approved: { lines: draft, at: 1 } }).render(60).join("")).not.toContain("Approved snapshot");
  const changed = panel({ draft, approved: { lines: ["old wording"], at: 1 } }).render(60).join("");
  expect(changed).toContain("Approved snapshot");
  expect(changed).toContain("old wording");
  expect(changed.indexOf("new wording")).toBeLessThan(changed.indexOf("Approved snapshot"));
  const withdrawn = panel({ draft, approved: { lines: [], at: 2 } }).render(60).join("");
  expect(withdrawn).not.toContain("Approved snapshot");
  expect(withdrawn).toContain("new wording");
});
