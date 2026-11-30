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
  test("an empty Send withdraws Memory", () => {
    const all = [e({ k: "approve", lines: ["a"], at: 1 }), e({ k: "approve", lines: [], at: 2 })];
    expect(fold(all, all).approved).toEqual({ lines: [], at: 2 });
    expect(fold(all.slice(0, 1), all.slice(0, 1)).approved).toEqual({ lines: ["a"], at: 1 });
  });
  test("the latest Memory decision holds on every branch; its receipt stays on its own", () => {
    const sent = [e({ k: "approve", lines: ["a"], at: 1 }), e({ k: "delivered", at: 1, since: 1 })];
    const all = [...sent, e({ k: "approve", lines: [], at: 2 }), e({ k: "delivered", at: 2, since: 2 })];
    const back = fold(all, sent);
    expect(back.approved).toEqual({ lines: [], at: 2 });
    expect(back.delivered).toEqual({ at: 1, since: 1 });
    expect(statusOf({ ...back, saved: "read" }).text).toBe("Withdrawn. No request without the lines is recorded here.");
    expect(fold(sent, []).approved).toEqual({ lines: ["a"], at: 1 });
  });
  test("records skip other types and malformed data", () => {
    expect(records([e({ k: "thought", text: 3, at: 1 }), e({ k: "draft", lines: [1] }), e({ k: "thought", text: "x", at: 1 }, "other"), { type: "message" }, e({ k: "nope" })])).toEqual([]);
  });
});

describe("statusOf", () => {
  const status = (s: Partial<State>) => statusOf({ ...fold([], []), saved: "read", ...s });
  test("no Send", () => {
    expect(status({})).toMatchObject({ text: "Empty.", strip: "", send: false });
    expect(status({ draft: ["a"] })).toMatchObject({ text: "Not sent.", strip: "Memory not sent", send: true });
  });
  test("approved, with no receipt here, does not say that no request had the lines", () => {
    const s = status({ draft: ["a"], approved: { lines: ["a"], at: 1 } });
    expect(s).toMatchObject({ strip: "Memory approved", tone: null, send: false });
    expect(s.text).toEndWith(". No request with these lines is recorded here.");
  });
  test("a prepared request has the lines", () => {
    const s = status({ draft: ["a"], approved: { lines: ["a"], at: 1 }, delivered: { at: 1, since: 2 } });
    expect(s).toMatchObject({ strip: "Memory added to a request", tone: "success", send: false });
    expect(s.text).toStartWith("Added to a request prepared at ");
  });
  test("a receipt for an older Send does not count", () => {
    expect(status({ draft: ["a"], approved: { lines: ["a"], at: 5 }, delivered: { at: 1, since: 2 } }).tone).toBeNull();
  });
  test("a withdrawal, with and without a receipt here", () => {
    const approved = { lines: [], at: 2 };
    expect(status({ approved, delivered: { at: 1, since: 1 } })).toMatchObject({ text: "Withdrawn. No request without the lines is recorded here.", strip: "Memory withdrawn", send: false });
    const done = status({ draft: ["a"], approved, delivered: { at: 2, since: 3 } });
    expect(done).toMatchObject({ strip: "Memory withdrawn", send: true });
    expect(done.text).toStartWith("Withdrawn. Left out of a request prepared at ");
  });
  test("edited after Send", () => {
    const changed = { draft: ["b"], approved: { lines: ["a"], at: 1 } };
    expect(status({ ...changed, delivered: { at: 1, since: 2 } }).text).toContain("version was added to a request at ");
    expect(status(changed)).toMatchObject({ text: expect.stringMatching(/^Changed since Send\. No request with the \d\d:\d\d version is recorded here\.$/), strip: "Memory draft changed" });
  });
  test("a decision in no file says so, and an unconfirmed one claims neither a save nor a request", () => {
    for (const lines of [["a"], ["b"], []]) {
      const s = { draft: ["a"], approved: { lines, at: 1 }, delivered: { at: 1, since: 2 } };
      expect(status({ ...s, saved: "none" }).text).toEndWith(" Not saved to a file.");
      expect(status(s).text).not.toContain("Not saved");
      expect(status({ ...s, saved: "unknown" })).toEqual({ text: "Left out of requests. The latest decision could not be confirmed.", strip: "Memory left out", tone: "warning", send: true });
    }
  });
});
