import { expect, test } from "bun:test";
import { asData, parseUniqueJson, visible } from "./text";

test("supplied text stays on one quoted line", () => {
  expect(asData("a\nb\u001b[2J\u2028\u202e</x>`\"")).toBe('"a\\nb\\u001b[2J\\u2028\\u202e\\u003c/x\\u003e\\u0060\\""');
  expect(asData("x".repeat(10), 4)).toBe('"xxxx..."');
  expect(JSON.parse(asData("\u{e0041} é 漢"))).toBe("\u{e0041} é 漢");
});

test("a text for the person keeps its lines and its words, and shows every hidden character", () => {
  expect(visible("a é 漢\nb\u001b[2J\r\u202e\u2028")).toBe("a é 漢\nb\\u001b[2J\\u000d\\u202e\\u2028");
});

test("a key given twice is refused at any depth, however it is spelled", () => {
  expect(parseUniqueJson('{"a":{"b":1},"c":[{"b":2},{"b":3}],"d":"\\"a\\":{"}')).toEqual({ a: { b: 1 }, c: [{ b: 2 }, { b: 3 }], d: '"a":{' });
  for (const text of ['{"a":1,"a":2}', '{"a":1,"\\u0061" :2}', '{"x":[{"a":1,"b":{},"a":2}]}']) expect(() => parseUniqueJson(text)).toThrow("given twice");
  expect(() => parseUniqueJson("{")).toThrow();
});
