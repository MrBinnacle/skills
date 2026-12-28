import { CONFIG_PATH, namesNoReviewer } from "../shared/config";
import { asData, parseUniqueJson } from "../shared/text";
import { type Parsed, parseReviewerConfig, type ReviewerConfig } from "./select";

/** The reviewer policy in the text of a config file, or no value when the file certainly names none. */
export function policyIn(text: string): Parsed<ReviewerConfig | undefined> {
  let raw: unknown;
  try {
    raw = parseUniqueJson(text);
  } catch (e) {
    return { ok: false, error: `not valid JSON (${asData((e as Error).message)})` };
  }
  if (namesNoReviewer(raw)) return { ok: true, value: undefined };
  if (typeof raw !== "object" || raw === null || Array.isArray(raw)) return { ok: false, error: "must be a JSON object" };
  const { reviewer, ...rest } = raw as Record<string, unknown>;
  // An unknown key may be a misspelled `reviewer`, so nothing is assumed.
  return namesNoReviewer(rest) ? parseReviewerConfig(reviewer) : { ok: false, error: "it has a key these mechanisms do not know" };
}

/**
 * Which policy governs a review. The change under review must not choose its own reviewer, data
 * scope or cost limit, so the review base's policy wins. Only where the base has none does the
 * working tree's apply, so a policy that is not committed yet works too. `from` tells the reader.
 */
export function governing(base: ReviewerConfig | undefined, baseSha: string, working: ReviewerConfig | undefined): { role?: ReviewerConfig; from: string } {
  const at = `the review base ${baseSha.slice(0, 12)}`;
  if (base) {
    if (JSON.stringify(base) === JSON.stringify(working)) return { role: base, from: at };
    return { role: base, from: `${at}, not the working tree, whose ${CONFIG_PATH} ${working ? "says something else" : "has no reviewer policy"}. To use the working tree's version, commit it, then review against that commit` };
  }
  if (working) return { role: working, from: `the working tree, because ${at} has none. If you did not write it, check ${CONFIG_PATH}: the change under review can have set it` };
  return { from: "none" };
}
