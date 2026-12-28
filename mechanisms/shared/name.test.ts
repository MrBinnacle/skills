import { expect, test } from "bun:test";
import { asName } from "./name";

test("an ordinary name is shown as it is, and any other is one quoted line", () => {
  for (const name of ["src/a.ts", "C:\\x\\a.ts", "é.txt", "@a.txt", "HEAD~2", "openrouter/x-ai/grok:free"]) expect(asName(name)).toBe(name);
  for (const name of ["", "a b", "a\nstatus: nominal", "a\u2028b", "a\u202eb", "a\u0085b", "x`y", "<b>", "-x", "a".repeat(400)]) {
    const shown = asName(name);
    expect(shown.startsWith('"') && shown.endsWith('"')).toBe(true);
    expect(shown).not.toMatch(/[\n\u0085\u2028\u202e<`]/);
  }
});
