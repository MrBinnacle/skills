import { describe, expect, test } from "bun:test";
import { clip, fold, LOG_MAX, memoryText, type Note, records, type State, statusOf, TYPE, visible } from "./state";

const e = (data: unknown, customType = TYPE) => ({ type: "custom", customType, data });

describe("fold", () => {
  test("Log and notes come from every entry; the Memory draft only from the branch", () => {
    const all = [e({ k: "thought", text: "t1", at: 1 }), e({ k: "draft", lines: ["off-branch"] }), e({ k: "note", note: { key: "n", line: "L", how: "for you only" } })];
    const s = fold(all, []);
    expect(s.log.map((t) => t.text)).toEqual(["t1"]);
    expect(s.notes.map((n) => n.key)).toEqual(["n"]);
    expect(s.draft).toEqual([]);
    expect(fold(all, all).draft).toEqual(["off-branch"]);
  });
  test("forget removes a thought; the Log keeps the newest LOG_MAX", () => {
    const many = Array.from({ length: LOG_MAX + 3 }, (_, i) => e({ k: "thought", text: `t${i}`, at: i }));
    const s = fold([...many, e({ k: "forget", at: LOG_MAX + 2 })], []);
    expect(s.log.length).toBe(LOG_MAX - 1);
    expect(s.log[0]!.text).toBe("t3");
  });
  test("saved thoughts and notes are cleaned as new ones are, and a status or mark this version does not know is not taken", () => {
    const evil = "a\u001b]0;title\u0007\u001b[2J\u009b31mb\u202e\u200b";
    const saved = { key: "n", tag: evil, line: evil, details: `${evil}\n${evil}`, evidence: evil, stakes: evil, decision: evil, version: evil, agentKnows: "yes", at: "now", how: evil, mark: evil };
    const all = [e({ k: "thought", text: `${evil}\nc`, at: 1 }), e({ k: "note", note: saved }), e({ k: "how", key: "n", how: evil }), e({ k: "mark", key: "n", mark: evil }), e({ k: "note", note: { key: "blank", line: "\u001b" } }), e({ k: "note", note: { ...saved, key: "list", details: ["x"], stakes: {} } })];
    const s = fold(all, []);
    const text = "a]0;title[2J31mb";
    expect(s.log).toEqual([{ text: `${text}\nc`, at: 1 }]);
    expect(s.notes).toEqual([
      { key: "n", tag: "heads-up", line: text, details: `${text}\n${text}`, evidence: text, stakes: text, decision: text, version: text, agentKnows: false, at: 0, how: "delivery unconfirmed" },
      { key: "list", tag: "heads-up", line: text, details: "", evidence: text, decision: text, version: text, agentKnows: false, at: 0, how: "delivery unconfirmed" },
    ]);
  });
  test("a note the HUD saved itself is restored as it was", () => {
    const note: Note = { key: "n", tag: "worth-knowing", line: "The café test: “skipped” 2 × 3", details: "**T**\n- a\n\n- b", evidence: "ran 0 tests", agentKnows: true, at: 5, how: "waits for your next message", mark: "read", version: "v", stakes: "s", decision: "d" };
    expect(fold([e({ k: "note", note })], []).notes).toEqual([note]);
  });
  test("how and mark update a note", () => {
    const all = [e({ k: "note", note: { key: "n", line: "L", how: "waits for your next message" } }), e({ k: "how", key: "n", how: "sent with your message" }), e({ k: "mark", key: "n", mark: "read" })];
    expect(fold(all, []).notes[0]).toMatchObject({ how: "sent with your message", mark: "read" });
  });
  test("no saved record gives permission or a receipt: an older version's approve and delivered records are skipped", () => {
    const all = [e({ k: "draft", lines: ["a"] }), e({ k: "approve", lines: ["a"], at: 1 }), e({ k: "delivered", at: 1, since: 1 })];
    expect(records(all)).toEqual([{ k: "draft", lines: ["a"] }]);
    expect(fold(all, all)).toMatchObject({ draft: ["a"], approved: null, delivered: null });
    expect(statusOf(fold(all, all)).strip).toBe("Memory not sent");
  });
  test("records skip other types and malformed data", () => {
    expect(records([e({ k: "thought", text: 3, at: 1 }), e({ k: "draft", lines: [1] }), e({ k: "thought", text: "x", at: 1 }, "other"), { type: "message" }, e({ k: "nope" })])).toEqual([]);
  });
});

describe("statusOf", () => {
  const status = (s: Partial<State>) => statusOf({ ...fold([], []), ...s });
  test("no Send", () => {
    expect(status({})).toMatchObject({ text: "Empty.", strip: "", send: false });
    expect(status({ draft: ["a"] })).toMatchObject({ text: "Not sent. This window adds no Memory to requests until you Send.", strip: "Memory not sent", send: true });
  });
  test("approved, with no receipt, says only that none is recorded yet", () => {
    const s = status({ draft: ["a"], approved: { lines: ["a"], at: 1 } });
    expect(s).toMatchObject({ strip: "Memory approved", tone: null, send: false });
    expect(s.text).toEndWith(" for this window. No request with these lines is recorded yet.");
  });
  test("a prepared request has the lines", () => {
    const s = status({ draft: ["a"], approved: { lines: ["a"], at: 1 }, delivered: { at: 1, since: 2 } });
    expect(s).toMatchObject({ strip: "Memory added to a request", tone: "success", send: false });
    expect(s.text).toStartWith("Added to a request prepared at ");
  });
  test("a receipt for an older Send does not count", () => {
    expect(status({ draft: ["a"], approved: { lines: ["a"], at: 5 }, delivered: { at: 1, since: 2 } }).tone).toBeNull();
  });
  test("a withdrawal names its scope and claims nothing about a request", () => {
    const approved = { lines: [], at: 2 };
    const text = "Withdrawn. This window adds no Memory to requests.";
    expect(status({ approved, delivered: { at: 1, since: 1 } })).toEqual({ text, strip: "Memory withdrawn", tone: null, send: false });
    expect(status({ draft: ["a"], approved })).toEqual({ text, strip: "Memory withdrawn", tone: null, send: true });
  });
  test("edited after Send", () => {
    const changed = { draft: ["b"], approved: { lines: ["a"], at: 1 } };
    expect(status({ ...changed, delivered: { at: 1, since: 2 } }).text).toContain("version was added to a request at ");
    expect(status(changed)).toMatchObject({ text: expect.stringMatching(/^Changed since Send\. No request with the \d\d:\d\d version is recorded yet\.$/), strip: "Memory draft changed" });
  });
});

// Consent: Send asks about the drafted lines as `fold` gives them and approves that same value.
describe("a Memory line holds only what the person can read", () => {
  const kinds: Record<string, string> = {
    control: "\u0007\u001b\u007f\u0085", format: "\u200b\u200d\u2060\ufeff\u00ad\u202e\u2066", tag: String.fromCodePoint(0xe0041, 0xe007f),
    selector: "\ufe0f" + String.fromCodePoint(0xe0141, 0xe01ef), filler: "\u115f\u3164\uffa0\u034f\u17b4", braille: "\u2800",
    separator: "\u2028\u2029", private: "\ue000" + String.fromCodePoint(0xf0041, 0x10fffd), unassigned: "\u0378" + String.fromCodePoint(0xe0fff), surrogate: "\ud800",
  };
  for (const [kind, hidden] of Object.entries(kinds)) test(kind, () => {
    const all = [e({ k: "draft", lines: [`ship${hidden} it`, hidden] })];
    const { draft } = fold(all, all);
    expect(draft).toEqual(["ship it"]);
    expect(memoryText({ lines: draft, at: 0 }).split("\n").slice(1)).toEqual(["- ship it"]);
    expect(clip(`ship${hidden} it`)).toBe("ship it");
    expect(clip(hidden)).toBe("");
  });
  test("odd spaces become plain ones; new lines, tabs, accents, other scripts and emoji stay", () => {
    expect(visible("a\u00a0\u2003b")).toBe("a  b");
    const text = "caf\u00e9\n\t\u4f60\u597d  e\u0301 \u{1f600}";
    expect(visible(text)).toBe(text);
  });
});
