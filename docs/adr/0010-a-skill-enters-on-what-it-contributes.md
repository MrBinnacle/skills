# A skill enters on what it contributes

Status: proposed, 2026-12-16. Accepted when the owner merges the pull request that adds it.
Changes [`ADMISSION.md`](../../ADMISSION.md) and bumps its version. Extends
[ADR 0007](0007-retirement-is-staged-for-three-exits.md) to a card that records no failure. Leaves
the always-on bar in [ADR 0008](0008-always-on-needs-two-occasions-or-a-controlled-result.md),
the authorship rule in [ADR 0006](0006-the-collection-holds-only-what-it-authored.md) and the mod
rule in [ADR 0009](0009-the-collection-also-ships-mods-it-authored.md) unchanged.

## What happened

The collection began as corrections. Each card answered a mistake an agent made in real work, and
the policy asked for that mistake: seen without the skill, and seen more than once.

The owner then built skills that start from something a person wants to do: notice what they are
missing, put someone else's technique to work, reopen a settled decision, get value out of a tool
update. No agent failed first. The old first question could only refuse them, or invite an author
to dress up a failure that was not there. On 2026-12-16 the owner agreed to widen the collection's
purpose to advancing what people can accomplish with agents.

## Decision

**A skill enters on what it contributes.** A recurring failure is one form of contribution and no
longer the only one. `ADMISSION.md` holds the question and the four conditions.

**No new kinds of card.** A card that prevents a mistake and a card that opens a possibility take
the same form and answer the same question. The occasion count already tells them apart: a card
that rests on no failure counts zero.

**A card that counts zero says what it contributes.** Its `EVIDENCE.md` carries a `Contribution`
row naming what a person can accomplish with it and the dated run where that was seen.
`RECURRENCE-THIN` marks a card that rests on one occasion. It does not apply at zero, where there
is no recurrence to be thin.

**It runs by hand.** The always-on bar does not move. A card with zero occasions and no controlled
result loads only when someone calls it, so it costs nothing until it is wanted.

**Its watch listens for a person.** ADR 0007 watches a retired card for its failure coming back. A
card with no failure is watched for someone reaching for it: two independent requests for the job
it did, inside the same window, bring it back.

**A new bucket enters the marketplace as a mod does.** Its entry names the current release until the
next one ships, as ADR 0009 describes for a mod, and it cannot be installed in between. Merge a new
bucket with the release that ships it, so that window stays short.

## Considered and rejected

**Separate admission rules for corrective and constructive skills.** Rejected. Many useful skills
do both, and authors would spend their effort choosing a label.

**One exception for each skill.** Rejected. An exception had already been made for one skill. A
second would mean the rule, not the skill, was the problem.

**Require a measured advantage over working without the skill.** Rejected as an entry condition.
It is the right test for a claim of advantage, and the policy still asks for it there.

## Decision status

- **Revisable with new evidence:** that one seen run is enough to enter. *Revisit if:* cards
  admitted at zero occasions are not called again by anyone, their author included, within 90 days.
