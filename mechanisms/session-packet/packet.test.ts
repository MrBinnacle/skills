import { describe, expect } from "bun:test";
import { extract, lintReceiverChecks, publishScan, validateRecordedChecks, validateStructure } from "./packet";
import { fixture, renderPacket, test } from "./testkit";

describe("extract", () => {
  test("reads the hidden manifest", () => {
    expect(extract(fixture("fixture-clean.md")).packet_id).toBe("clean-1");
  });

  test("absent or out-of-order markers are a packet error", () => {
    expect(() => extract("## Narrative only")).toThrow("markers are absent or out of order");
    expect(() => extract("SESSION-PACKET-V1 --> {} <!-- SESSION-PACKET-V1")).toThrow("out of order");
  });

  test("invalid JSON is a packet error", () => {
    expect(() => extract("<!-- SESSION-PACKET-V1\n{nope\nSESSION-PACKET-V1 -->")).toThrow("not valid JSON");
  });
});

describe("validateStructure", () => {
  const check = (text: string) => validateStructure(extract(text), text);

  test("the clean fixture has no structure errors", () => {
    expect(check(fixture("fixture-clean.md"))).toEqual([]);
  });

  test("a missing required field is named", () => {
    expect(check(fixture("fixture-missing-field.md"))).toContain("missing field: objective");
  });
});

describe("validateStructure field rules", () => {
  const clean = () => extract(fixture("fixture-clean.md"));
  const claim = (over: Record<string, unknown>) => (m: any) => {
    m.claims = [{ id: "C001", text: "t", status: "verified", probe: { kind: "path", value: "README.md" }, evidence: "e", ...over }];
  };
  const cases: [string, (m: any) => void, string][] = [
    ["empty objective", (m) => (m.objective = ""), "empty field: objective"],
    ["empty packet_id", (m) => (m.packet_id = ""), "empty field: packet_id"],
    ["wrong version", (m) => (m.packet_version = 1), "packet_version must equal 1"],
    ["bad timestamp", (m) => (m.created_at = "yesterday"), "created_at must be ISO-8601"],
    ["no repository head", (m) => delete m.repository.head, "missing repository field: head"],
    ["no porcelain field", (m) => delete m.repository.status_porcelain, "missing repository field: status_porcelain"],
    ["empty next_action task", (m) => (m.next_action.task = ""), "empty next_action field: task"],
    ["unlabelled skills source", (m) => (m.skills_dispatched.source = "memory"), "skills_dispatched.source must be telemetry or model-reported"],
    ["skills items not array", (m) => (m.skills_dispatched.items = "x"), "skills_dispatched.items must be an array"],
    ["test lacks head", (m) => delete m.tests[0].head, "tests[0] lacks head"],
    ["exit code not integer", (m) => (m.tests[0].exit_code = "0"), "tests[0].exit_code must be an integer"],
    ["exit code fractional", (m) => (m.tests[0].exit_code = 0.5), "tests[0].exit_code must be an integer"],
    ["claim status invalid", claim({ status: "probably" }), "claims[0].status is invalid"],
    ["claim lacks text", claim({ text: "" }), "claims[0] lacks id or text"],
    ["verified claim untyped probe", claim({ probe: { kind: "vibes", value: "x" } }), "claims[0] lacks a typed probe"],
    ["verified claim no evidence", claim({ evidence: "" }), "claims[0] lacks evidence"],
    ["unverified claim no source", claim({ status: "unverified", probe: undefined, evidence: "" }), "claims[0] lacks a source in evidence"],
  ];
  test.each(cases)("%s is rejected", (_name, mutate, expected) => {
    const m = clean();
    mutate(m);
    const text = renderPacket(m);
    expect(validateStructure(m, text)).toContain(expected);
  });

  test("a field in the wrong container is refused, and named; empty ones are sound (MRB-372)", () => {
    const wrong: Record<string, unknown[]> = {
      repository: [[], null, "x"], next_action: [[], null], skills_dispatched: [[], null], scope: [[], null],
      claims: [{}, null, "x", 0, ["x"], [null], [[]]], tests: [{}, null, "x", ["x"], [null]],
      blockers: [{}, null], wake_conditions: [{}, null], failed_approaches: ["x"], references: [{}],
    };
    const text = fixture("fixture-clean.md");
    const data = extract(text);
    for (const [field, values] of Object.entries(wrong)) {
      for (const value of values) {
        const errors = validateStructure({ ...data, [field]: value }, text);
        expect(errors.length).toBeGreaterThan(0);
        for (const error of errors) expect(error).toMatch(new RegExp(`^${field}(\\[0\\])? must be an (object|array)$`));
      }
    }
    expect(validateStructure({ ...data, claims: [], tests: [], blockers: [] }, text)).toEqual([]);
  });

  test("a verified claim's probe value must be text", () => {
    const text = fixture("fixture-clean.md");
    const claim = { id: "c", text: "x", status: "verified", evidence: "x", probe: { kind: "path", value: 1 } };
    expect(validateStructure({ ...extract(text), claims: [claim] }, text)).toContain("claims[0] lacks a typed probe");
  });

  test("an unverified claim with a source passes", () => {
    const m = clean();
    claim({ status: "unverified", probe: undefined, evidence: "operator said so" })(m);
    expect(validateStructure(m, renderPacket(m))).toEqual([]);
  });

  test("a missing narrative section is named", () => {
    const text = fixture("fixture-clean.md").replace("## What We Tried", "## Tried");
    expect(validateStructure(extract(text), text)).toContain("missing narrative section: ## What We Tried");
  });

  test("a possible secret is rejected", () => {
    const text = fixture("fixture-clean.md") + "\nkey ghp_abcdefghijklmnopqrstuvwxyz0123\n";
    expect(validateStructure(extract(text), text)).toContain("possible secret detected");
  });

  // Built from pieces, so no token-shaped string is committed.
  const letters = "Abcdefghij0123456789KLMNOPqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";
  test.each([
    ["a fine-grained GitHub token", ["github", "pat", letters.slice(0, 22), letters.slice(0, 59)].join("_")],
    ["a GitHub installation token that carries a JWT", ["ghs", "123456", "eyJ" + letters.slice(0, 30)].join("_")],
    ["an AWS access key id", "AKIA" + "Q7ZX".repeat(4)],
    ["an AWS temporary key id", "ASIA" + "Q7ZX".repeat(4)],
    ["a Slack bot token", ["xoxb", "123456789012", "123456789012", letters.slice(0, 24)].join("-")],
    ["a Slack user token", ["xoxp", "123456789012", "123456789012", "123456789012", "0a1b2c3d".repeat(4)].join("-")],
    ["a Slack app token", ["xapp", "1", "A0123456789", "1234567890123", "0a1b2c3d".repeat(8)].join("-")],
  ])("%s is a secret for the validator and for the store's scan", (_what, token) => {
    const text = `${fixture("fixture-clean.md")}\nthe key is ${token}.\n`;
    expect(validateStructure(extract(text), text)).toContain("possible secret detected");
    expect(publishScan(`key=${token}\n`)).toContain("possible secret detected");
  });

  test("names, hashes and ids that only resemble a token are not secrets", () => {
    const words = [
      ["github", "pat", "rotation_schedule_for_the_release_job"].join("_"), "github_pat_", "ghs_123456_summary_of_the_run",
      "0123456789abcdef".repeat(4), "0123456789ABCDEF".repeat(4), "AKIA is the prefix of an AWS key id", "X" + "AKIA" + "Q7ZX".repeat(4), "AKIA" + "Q7ZX".repeat(4) + "Z",
      "arn:aws:iam::123456789012:role/release", "xoxb-token-rotation-runbook-for-the-team", "xapp-1-of-2", "20260101T000000Z-sound",
    ];
    const text = `${fixture("fixture-clean.md")}\n${words.join("\n")}\n`;
    expect(validateStructure(extract(text), text)).not.toContain("possible secret detected");
    expect(publishScan(words.join("\n"))).toEqual([]);
  });

  test("sk- inside a word is not a secret; a bare sk- key still is", () => {
    const clean = fixture("fixture-clean.md");
    const inWord = clean + "\nbranch task-session-packet-chain\n";
    expect(validateStructure(extract(inWord), inWord)).not.toContain("possible secret detected");
    const bare = clean + "\nkey sk-abcdefghijklmnopqrstuv\n";
    expect(validateStructure(extract(bare), bare)).toContain("possible secret detected");
  });
});

describe("placeholder detection", () => {
  const text = fixture("fixture-clean.md");
  const errorsFor = (t: string, m = extract(t)) => validateStructure(m, t);

  test("a TODO mentioned inside prose is content, not a placeholder", () => {
    expect(errorsFor(text + "\nClosed the ticket titled 'sweep the remaining TODO comments'.\n")).toEqual([]);
  });

  test.each(["TODO", "  TBD  ", "- TODO:", "**TODO**", "1. TBD."])("a whole-line placeholder %p is rejected", (line) => {
    const errors = errorsFor(`${text}\n${line}\n`);
    expect(errors.some((e) => e.startsWith("unfinished marker present: T"))).toBe(true);
  });

  test("a manifest value that is only a placeholder token is rejected", () => {
    const m = extract(text);
    m.objective = "TBD";
    expect(validateStructure(m, text)).toContain("unfinished marker present: TBD");
  });

  test("the scaffold marker is rejected wherever it appears", () => {
    expect(errorsFor(text + "\nsee __REQUIRED__ here\n")).toContain("unfinished marker present: __REQUIRED__");
  });
});

describe("validateRecordedChecks", () => {
  test("a manifest recording a red receiver check names the failing entry", () => {
    const errors = validateRecordedChecks(extract(fixture("fixture-red-check.md")));
    expect(errors).toHaveLength(1);
    expect(errors[0]).toContain("recorded receiver check failed: tests[1] exited 1: python test_guard.py");
  });

  test("all-green tests[] passes", () => {
    expect(validateRecordedChecks(extract(fixture("fixture-clean.md")))).toEqual([]);
  });
});

describe("lintReceiverChecks", () => {
  test("a check that always exits zero is named as unfailable", () => {
    const notes = lintReceiverChecks([{ name: "git-status", command: "git status --porcelain" }]);
    expect(notes).toHaveLength(1);
    expect(notes[0]).toContain("receiver check 'git-status' always exits zero");
  });

  test("a check that can fail is not flagged", () => {
    expect(lintReceiverChecks([{ name: "clean-tree", command: "git diff --quiet && git diff --cached --quiet" }])).toEqual([]);
  });
});
