import { describe, expect, test } from "bun:test";
import { fold, LOG_MAX, records, type State, statusOf, TYPE } from "./state";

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
