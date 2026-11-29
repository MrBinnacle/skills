import { describe, expect, test } from "bun:test";
import { fold, LOG_MAX, records, statusOf, TYPE } from "./state";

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
    expect(statusOf(back).text).toBe("Withdrawal saved. Waiting for a request without the lines.");
    expect(fold(sent, []).approved).toEqual({ lines: ["a"], at: 1 });
  });
  test("records skip other types and malformed data", () => {
    expect(records([e({ k: "thought", text: 3, at: 1 }), e({ k: "draft", lines: [1] }), e({ k: "thought", text: "x", at: 1 }, "other"), { type: "message" }, e({ k: "nope" })])).toEqual([]);
  });
});

describe("statusOf", () => {
  test("no Send", () => {
    expect(statusOf({ draft: [], approved: null, delivered: null })).toMatchObject({ text: "Empty.", send: false });
    expect(statusOf({ draft: ["a"], approved: null, delivered: null })).toMatchObject({ text: "Not sent.", send: true });
  });
  test("sent but no request has carried it yet", () => {
    expect(statusOf({ draft: ["a"], approved: { lines: ["a"], at: 1 }, delivered: null })).toMatchObject({ tone: null, send: false });
  });
  test("a request carried it", () => {
    const s = statusOf({ draft: ["a"], approved: { lines: ["a"], at: 1 }, delivered: { at: 1, since: 2 } });
    expect(s).toMatchObject({ tone: "success", send: false });
    expect(s.text).toStartWith("In the agent's instructions");
  });
  test("a carried delivery of an older Send does not count", () => {
    expect(statusOf({ draft: ["a"], approved: { lines: ["a"], at: 5 }, delivered: { at: 1, since: 2 } }).tone).toBeNull();
  });
  test("a withdrawal is pending until a request goes out without the lines", () => {
    const approved = { lines: [], at: 2 };
    expect(statusOf({ draft: [], approved, delivered: { at: 1, since: 1 } })).toMatchObject({ text: "Withdrawal saved. Waiting for a request without the lines.", send: false });
    expect(statusOf({ draft: ["a"], approved, delivered: { at: 2, since: 3 } })).toMatchObject({ text: "Withdrawn from the agent's instructions.", send: true });
  });
  test("edited after Send", () => {
    expect(statusOf({ draft: ["b"], approved: { lines: ["a"], at: 1 }, delivered: { at: 1, since: 2 } }).text).toStartWith("Changed since Send. The agent has");
    expect(statusOf({ draft: ["b"], approved: { lines: ["a"], at: 1 }, delivered: null }).text).toContain("has not reached the agent");
  });
});
