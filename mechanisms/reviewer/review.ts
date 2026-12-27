import { randomBytes } from "node:crypto";
import type { Rejection } from "./select";
import type { Receipt } from "./snapshot";

// The closed vocabularies a reviewer must choose from, so reviews join without reconciliation.
export const SEVERITIES = ["critical", "major", "minor", "nit"] as const;
export const DISPOSITIONS = ["fix-now", "fix-later", "needs-decision", "no-action"] as const;
export const STATUSES = ["nominal", "degraded", "blocked"] as const;

export type Severity = (typeof SEVERITIES)[number];
export type Disposition = (typeof DISPOSITIONS)[number];
export type Status = (typeof STATUSES)[number];

/** What the reviewer submits. It never chooses ids. */
export interface SubmittedFinding {
  severity: Severity;
  file: string;
  line: number | null;
  evidence: string;
  disposition: Disposition;
  reasoning: string;
  whatWouldChangeIt: string;
}

export interface Submission {
  findings: SubmittedFinding[];
  status: Status;
  statusReason?: string;
  filesRead: string[];
}

export interface Finding extends SubmittedFinding {
  /** `<reviewId>-F<n>`: unique across reviews; paste through unchanged when consolidating. */
  id: string;
}

export interface Selection {
  /** The model asked for, `<provider>/<id>`, and its thinking level. */
  requested: string;
  thinking: string;
  reason: string;
  rejected: Rejection[];
  /** The limits the review ran under; null where nothing was configured. */
  limits: { maxCostUsd: number | null; dataScope: string | null; maxRetries: number };
}

export interface ReviewMeta {
  reviewId: string;
  /** Same as `selection.requested`. */
  model: string;
  /** The ref as given; `receipt.base` is the commit it resolved to. */
  base: string;
  head: string;
  receipt: Receipt;
  selection: Selection;
}

export interface Review extends ReviewMeta {
  status: Status;
  statusReason: string;
  filesRead: string[];
  findings: Finding[];
  /**
   * Models that answered, as the provider reported them, and the thinking levels sent.
   * `costSource` says whether `cost` is the provider's billed amount or Pi's catalog estimate.
   */
  observed: { models: string[]; thinking: string[]; costSource: "provider" | "catalog" | "mixed" | "none" };
  /** Measured cost of the review session in US dollars. */
  cost: number;
  /** Whether base, HEAD and the working tree all still matched `receipt` when the review ended. */
  current: boolean;
}

/** What happened in the review session, beyond what the reviewer submitted. */
export interface Outcome {
  observed: Review["observed"];
  cost: number;
  current: boolean;
  aborted?: boolean;
  providerError?: string;
  overBudget?: number;
  /** A response came from a model other than the one selected. */
  foreign?: string;
  /** The brief's diff was cut; the copy has no base versions, so some hunks went unseen. */
  truncated?: boolean;
  /** Changed text files whose lines git left out of the diff; the copy has no base versions. */
  hidden?: string[];
  /** Why the live repository could not be compared with the receipt after the review. */
  recheckFailed?: string;
}

export function newReviewId(): string {
  return `R${randomBytes(3).toString("hex")}`;
}

const NO_OUTCOME: Outcome = { observed: { models: [], thinking: [], costSource: "none" }, cost: 0, current: true };

/**
 * The reviewer's submission, with the session's facts applied. A missing submission, a review
 * answered by another family, or content that changed under it never comes out nominal.
 */
export function finalizeReview(
  meta: ReviewMeta,
  submission: Submission | undefined,
  diagnostics?: string,
  outcome: Outcome = NO_OUTCOME,
): Review {
  const facts = { observed: outcome.observed, cost: outcome.cost, current: outcome.current };
  let review: Review;
  // A terminal failure blocks the review even when findings were submitted; the findings are kept.
  // A foreign responder is named first: it is the fact that makes the review not independent.
  const terminal = outcome.foreign
    ? `A response came from ${outcome.foreign}, not the selected reviewer; this is not an independent review, and the session was stopped.`
    : outcome.aborted
      ? "The review was cancelled."
      : outcome.providerError
        ? `The reviewer's provider returned an error: ${outcome.providerError.slice(0, 300)}. No other candidate was tried.`
        : outcome.overBudget !== undefined
          ? `The review was stopped at $${outcome.overBudget.toFixed(4)}, past the maxCostUsd stop threshold.`
          : undefined;
  if (!submission) {
    const why = terminal ?? `The reviewer finished without calling submit_review; its findings, if any, are lost.${diagnostics ? ` ${diagnostics}` : ""}`;
    review = { ...meta, ...facts, status: "blocked", statusReason: why, filesRead: [], findings: [] };
  } else {
    review = {
      ...meta,
      ...facts,
      status: submission.status,
      statusReason: submission.statusReason ?? "",
      filesRead: submission.filesRead,
      findings: submission.findings.map((f, i) => ({ id: `${meta.reviewId}-F${i + 1}`, ...f })),
    };
  }
  const add = (why: string) => (review.statusReason ? `${review.statusReason} ${why}` : why);
  const degrade = (why: string) => {
    review = { ...review, status: review.status === "nominal" ? "degraded" : review.status, statusReason: add(why) };
  };
  if (submission && terminal) review = { ...review, status: "blocked", statusReason: add(terminal) };
  if (outcome.recheckFailed) degrade(`The repository could not be compared with the receipt after the review: ${outcome.recheckFailed}`);
  else if (!outcome.current) degrade(`The repository changed during the review: the findings cover base ${meta.receipt.base}, HEAD ${meta.receipt.head} and tree ${meta.receipt.tree}, not the current state.`);
  if (outcome.truncated) degrade("The diff was cut to fit the brief, and the copy holds no base versions, so the review does not cover every hunk.");
  if (outcome.hidden?.length) {
    const more = outcome.hidden.length > 5 ? ` and ${outcome.hidden.length - 5} more` : "";
    degrade(`Git left the changed lines of ${outcome.hidden.slice(0, 5).join(", ")}${more} out of the diff, usually because .gitattributes says \`-diff\`, so the review does not cover them.`);
  }
  return review;
}

export function renderReview(review: Review): string {
  const lines = [
    `Review ${review.reviewId} by ${review.model} of ${review.base}..working tree (HEAD ${review.head})`,
    `content: base ${review.receipt.base.slice(0, 12)}, tree ${review.receipt.tree}${review.current ? "" : " (the working tree has changed since)"}`,
    `selection: ${review.selection.requested} thinking ${review.selection.thinking}; ${review.selection.reason}`,
    `limits: maxCostUsd ${review.selection.limits.maxCostUsd ?? "none"} (stop threshold), dataScope ${review.selection.limits.dataScope ?? "not configured"}, retries ${review.selection.limits.maxRetries} on the same model`,
    ...review.selection.rejected.map((r) => `  rejected ${r.model}: ${r.why}`),
    `answered by: ${review.observed.models.join(", ") || "(no response)"}${review.observed.thinking.length ? `; thinking sent: ${review.observed.thinking.join(", ")}` : ""}`,
    `${review.findings.length} finding(s).`,
    "",
  ];
  for (const f of review.findings) {
    const where = f.line === null ? f.file : `${f.file}:${f.line}`;
    lines.push(
      `- ${f.id} [${f.severity}] ${where} → ${f.disposition}`,
      `  evidence: ${f.evidence}`,
      `  reasoning: ${f.reasoning}`,
      `  what would change it: ${f.whatWouldChangeIt}`,
    );
  }
  lines.push(
    "",
    `files read: ${review.filesRead.length ? review.filesRead.join(", ") : "(none reported)"}`,
    `status: ${review.status}${review.statusReason ? ` [${review.statusReason}]` : ""}`,
    `reviewer cost: $${review.cost.toFixed(4)} (${review.observed.costSource === "provider" ? "billed by the provider" : review.observed.costSource === "none" ? "no response" : `${review.observed.costSource} estimate`})`,
  );
  return lines.join("\n");
}
