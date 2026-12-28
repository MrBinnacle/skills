import { afterAll, expect, test } from "bun:test";
import { chmodSync, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { privateFolder } from "./private";

const dir = mkdtempSync(join(tmpdir(), "binnacle-eval-"));
afterAll(() => rmSync(dir, { recursive: true, force: true }));
const mode = (path: string) => (statSync(path).mode & 0o777).toString(8);
const tool = (name: string, ...args: string[]) => {
  const { exitCode, stderr } = Bun.spawnSync([process.execPath, join(import.meta.dir, `${name}.ts`), ...args]);
  expect([exitCode, stderr.toString()]).toEqual([0, ""]);
};

test.skipIf(process.platform === "win32")("every file the tools write is closed to other accounts, also one that was open before", () => {
  const session = join(dir, "s.jsonl");
  const row = (type: string, message: object) => JSON.stringify({ type, timestamp: "t", message });
  writeFileSync(session, [row("user", { role: "user", content: "go" }), ...[1, 2, 3].map((i) => row("assistant", { id: `a${i}`, content: [{ type: "text", text: "secret" }] }))].join("\n"));
  const [log, files] = [join(dir, "log.json"), join(dir, "files.txt")];
  writeFileSync(log, '{"samples": []}');
  writeFileSync(files, session);
  for (const was of ["new", "open"]) {
    const out = join(dir, was, "out");
    const written = ["samples.jsonl", "labels.md", "hindsight.jsonl", "hindsight.md"].map((f) => join(out, f));
    if (was === "open") {
      mkdirSync(out, { recursive: true });
      chmodSync(out, 0o755);
      for (const f of written) (writeFileSync(f, "old"), chmodSync(f, 0o644));
    }
    tool("slices", out, session);
    tool("report", log, written[1]!);
    tool("hindsight", "build", log, written[0]!, files, written[2]!);
    tool("hindsight", "score", log, written[3]!);
    expect([out, ...written].map(mode)).toEqual(["700", "600", "600", "600", "600"]);
    expect(readFileSync(written[0]!, "utf-8")).toContain("secret");
  }
});

test.skipIf(process.platform === "win32")("a shared folder is refused, not closed to the others who use it", () => {
  const shared = join(dir, "shared");
  mkdirSync(shared);
  chmodSync(shared, 0o1777);
  expect(() => privateFolder(shared)).toThrow("Name a folder of your own.");
  expect(statSync(shared).mode & 0o7777).toBe(0o1777);
});
