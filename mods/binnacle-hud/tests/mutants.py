"""Break each guard in hooks/register.tsx once and require the plugin tests to go red.

Run: python mods/binnacle-hud/tests/mutants.py [name ...]
Exit 0 only when every named mutant applies exactly once and a test fails on it.
Exit 3, before any mutant, when the unmutated suite is already red.
A mutant whose text no longer matches the source fails too: fix its row when the code moves.
Mutants run in a temporary copy of the mod, so a killed run leaves nothing in the source.
A run whose only failures are the machine's (see MACHINE) is retried, then reported UNCLEAR and counted bad.
A mutant that stops the module loading fails every test and proves nothing: it is reported BROKEN and counted bad.
"""
import contextlib
import io
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# name -> list of (find, replace); each find must occur exactly once.
MUTANTS = {
    # Send record and failed keeps (#665)
    "a refused snapshot write is reported": [(".then(() => '', (err: unknown) => err instanceof Error ? err.message : String(err))", ".then(() => '')")],
    "dismiss drops only the drawn ids": [("without(unsaved.flatMap(f => f.id ?? []))", "() => []")],
    "d shown only when something failed": [("...(unsaved.some(f => f.id) ? [{ k: 'd'", "...(true ? [{ k: 'd'")],
    "d needs an entry with an id": [("...(unsaved.some(f => f.id) ? [{ k: 'd'", "...(unsaved.length ? [{ k: 'd'")],
    "entry id is minted, not its text": [("({ id: crypto.randomUUID(), text })", "({ id: text, text })")],
    "bare string gets no id": [("{ id: null, text: s }", "{ id: s, text: s }")],
    "bare string keeps its text": [("{ id: null, text: s }", "{ id: null, text: '' }")],
    "start mints a 4.1.0 Memory": [("    if ((await read($, draft).catch(() => [])).some(s => typeof s === 'string')) await update($, draft, minted).catch(() => undefined)\n", "")],
    "start mints 4.1.0 failed keeps": [("    if ((await read($, failed).catch(() => [])).some(s => typeof s === 'string')) await update($, failed, minted).catch(() => undefined)\n", "")],
    "remove acts on the drawn entry": [("without([id])", "without([rows[0]!.id!])")],
    "remove matches by id, not text": [("saved.filter(s => typeof s === 'string' || !ids.includes(s.id))",
                                        "saved.filter(s => typeof s === 'string' || !saved.some(x => typeof x !== 'string' && ids.includes(x.id) && x.text === s.text))")],
    "p copies the thought on screen": [("promote($, newest)", "read($, kept).then(k => promote($, k.at(-1)!.text))")],
    "remove last acts on the drawn last": [("without([last])", "without([rows[0]!.id!])")],
    "0 targets the line shown last": [("rows.at(-1)?.id", "rows.findLast(r => r.id)?.id")],
    # Refusal wording and the stale-refusal draw (#666)
    "status stays beside a refusal when a Send stands": [("!(refused && !snap && seen)", "!refused")],
    "a refusal with no Send says Not sent once": [("!(refused && !snap && seen)", "true")],
    "strip refusal wording": [("`memory ${refused || status}`", "`memory ${status}`")],
    "refusal wording": [("refusedText(st.refusedWithdraw, st.failed)", "st.failed")],
    "refusal hidden once lines match the snapshot": [("besideRefused && !sentThem", "besideRefused")],
    # A refusal is drawn only beside the lines it refused
    "refusal bound to its lines": [("!!st.refusedLines && same(st.refusedWithdraw ? snap?.lines ?? [] : lines, st.refusedLines)", "true")],
    "a refusal without lines is not drawn": [("!!st.refusedLines && same(st.refusedWithdraw ? snap?.lines ?? [] : lines, st.refusedLines)", "same(st.refusedWithdraw ? snap?.lines ?? [] : lines, st.refusedLines ?? [])")],
    "Send records the refused lines": [("refusedLines: withdraw ? prior?.lines : lines,", "refusedLines: withdraw ? prior?.lines : undefined,")],
    # Withdrawal and the edited copy of a thought
    "a refused withdrawal names the approved lines": [("refusedLines: withdraw ? prior?.lines : lines,", "refusedLines: lines,")],
    "a refusal records which action it refused": [("refusedWithdraw: withdraw }", "refusedWithdraw: undefined }")],
    "a later refused Send is not called a withdrawal": [("refusedWithdraw: withdraw }", "refusedWithdraw: v.refusedWithdraw || withdraw }")],
    "a refused withdrawal says Not withdrawn": [("withdraw ? 'Not withdrawn' : 'Not sent'", "'Not sent'")],
    "a refused withdrawal is checked against the approved lines": [("same(st.refusedWithdraw ? snap?.lines ?? [] : lines, st.refusedLines)", "same(lines, st.refusedLines)")],
    "a refused withdrawal shows while the draft matches": [("!said.send && !st.refusedWithdraw", "!said.send")],
    "an unrecorded refusal names its action": [("$.ui.toast(refusedText(withdraw, refusal))", "$.ui.toast(refusedText(false, refusal))")],
    "withdraw writes no lines": [("({ lines: withdraw ? [] : lines, at:", "({ lines, at:")],
    "withdraw asks about the approved lines": [("${prior?.lines.join(", "${lines.join(")],
    "withdraw needs its own answer": [("const action = withdraw ? 'Withdraw' : SEND", "const action = SEND")],
    "w is offered only with approved lines": [("...(showsMemory && snap?.lines.length ? [{ k: 'w'", "...(showsMemory ? [{ k: 'w'")],
    "a withdrawn Memory adds no section": [("if (!snap.lines.length) return { ...out, breakPromptCache: true }", "if (false) return out")],
    "a saved withdrawal waits for the next instructions": [("text: arrived ? \"Withdrawn from", "text: true ? \"Withdrawn from")],
    "a carried withdrawal reads as withdrawn": [("text: arrived ? \"Withdrawn from", "text: false ? \"Withdrawn from")],
    "a draft can be sent after a withdrawal": [("    tone: null, send: true,\n", "    tone: null, send: false,\n")],
    "a withdrawal has its own status": [("if (!snap.lines.length) return {\n    text: arrived", "if (false) return {\n    text: arrived")],
    "a second withdraw asks nothing": [("  if (withdraw && !prior?.lines.length) return\n", "")],
    "withdraw works with an empty draft": [("if (!withdraw && !lines.length) return", "if (!lines.length) return")],
    "a saved withdrawal draws no refusal": [("!sentThem && st.failed ?", "!sentThem ?")],
    "the approved snapshot is drawn": [("{!!snap?.lines.length && !same(lines, snap.lines) && (", "{false && (")],
    "a matching draft draws no snapshot": [("{!!snap?.lines.length && !same(lines, snap.lines) && (", "{!!snap?.lines.length && (")],
    "a withdrawal draws no snapshot": [("{!!snap?.lines.length && !same(lines, snap.lines) && (", "{!!snap && !same(lines, snap.lines) && (")],
    "a docked approved line stops at three lines": [("maxLines={inline ? undefined : rowLines}>{line}", "maxLines={undefined}>{line}")],
    "a strip approved line takes no maxLines": [("maxLines={inline ? undefined : rowLines}>{line}", "maxLines={rowLines}>{line}")],
    "a strip approved line is cut to one line": [("dimColor wrap={inline ? 'truncate-end' : 'wrap'}", "dimColor wrap=\"wrap\"")],
    "edit copy keeps newer text": [("value === '' && edits === at ? text : value", "edits === at ? text : value")],
    "edit copy respects typing meanwhile": [("value === '' && edits === at ? text : value", "value === '' ? text : value")],
    "edit copy needs focus": [("{focused && st.expand === 2 && !now && <Button", "{st.expand === 2 && !now && <Button")],
    "edit copy needs an open Log": [("{focused && st.expand === 2 && !now && <Button", "{focused && !now && <Button")],
    "edit copy needs an empty field": [("{focused && st.expand === 2 && !now && <Button", "{focused && st.expand === 2 && <Button")],
    "the strip offers w only with Memory open": [("...(showsMemory && snap?.lines.length ? [{ k: 'w'", "...(snap?.lines.length ? [{ k: 'w'")],
    "a withdrawal is recorded when the section carries it": [("    await update($, delivered, now => now && now.at >= snap.at", "    if (snap.lines.length) await update($, delivered, now => now && now.at >= snap.at")],
    "withdraw promises the draft stays": [("future prompts? Your draft stays.", "future prompts?")],
    "a failed edit copy raises a toast": [(".catch(() => $.ui.toast('Could not copy the thought to the field. It is still in the Log.'))", ".catch(() => undefined)")],
    "a adds the drawn text": [("run: () => addLine($, now).catch", "run: () => read($, typed).then(t => addLine($, t)).catch")],
    # Memory in Claude's system prompt
    "the section joins only Claude Code's memory section": [("on('prompt.section', { name: 'memory' },", "on('prompt.section',")],
    "the section keeps the engine's text": [("[out.text, memoryText(snap)]", "[memoryText(snap)]")],
    "the section drops an absent engine text": [("[out.text, memoryText(snap)].filter(Boolean).join", "[out.text, memoryText(snap)].join")],
    "a changed section breaks the cache": [("), breakPromptCache: true }", "), breakPromptCache: false }")],
    "a withdrawal breaks the cache": [("...out, breakPromptCache: true }", "...out, breakPromptCache: false }")],
    "no Send leaves the section as the engine wrote it": [("if (!snap) return out", "if (!snap) return { ...out, breakPromptCache: true }")],
    # The hook's record of what the section carried
    "the hook records what it carried": [("    await update($, delivered,", "    if (false) await update($, delivered,")],
    "a failed record does not fail the hook": [("{ at: snap.at, since }).catch(() => undefined)", "{ at: snap.at, since })")],
    "the record names the Send it carried": [("{ at: snap.at, since })", "{ at: since, since })")],
    "a re-ask keeps the first time": [("now && now.at >= snap.at ? now :", "now && now.at > snap.at ? now :")],
    "a late ask keeps a newer record": [("now && now.at >= snap.at ? now :", "now && now.at === snap.at ? now :")],
    "the pane reads the record": [("statusOf(lines, snap, await read($, delivered))", "statusOf(lines, snap, null)")],
    "Send drops the cached section": [("  if (!refusal) $.ui.invalidate('prompt.section')\n", "")],
    "a refused Send leaves the cached section": [("if (!refusal) $.ui.invalidate('prompt.section')", "$.ui.invalidate('prompt.section')")],
    "Send drops prompt sections, not a drawing": [("$.ui.invalidate('prompt.section')", "$.ui.invalidate('ui.render')")],
    # The status line
    "nothing sent offers Send": [("'Not sent.', tone: null, send: true", "'Not sent.', tone: null, send: false")],
    "changed lines say Changed since Send": [("if (!same(lines, snap.lines)) return", "if (false) return")],
    "only the record says Claude has a Send": [("const arrived = seen?.at === snap.at", "const arrived = true")],
    "an earlier Send's record is not this Send's": [("const arrived = seen?.at === snap.at", "const arrived = !!seen")],
    "changed lines not yet carried never say Claude has them": [("if (!same(lines, snap.lines)) return arrived", "if (!same(lines, snap.lines)) return true")],
    "since is when the section carried it": [("since ${hhmm(seen.since)}", "since ${hhmm(snap.at)}")],
    "changed lines Claude has offer Send": [("version.`, tone: 'claude', send: true", "version.`, tone: 'claude', send: false")],
    "changed lines not yet carried offer Send": [("instructions.`, tone: 'claude', send: true", "instructions.`, tone: 'claude', send: false")],
    "lines Claude has offer no Send": [("tone: 'remember', send: false", "tone: 'remember', send: true")],
    "a pending Send is quiet": [("tone: null, send: false", "tone: 'remember', send: false")],
    "a pending Send offers no Send": [("tone: null, send: false", "tone: null, send: true")],
    "status colour comes from the status": [("color={said.tone ? TONE[said.tone] : undefined}", "color={snap ? TONE.remember : undefined}")],
    "a quiet status is dimmed": [("dimColor={!said.tone}", "dimColor={false}")],
    # The strip after Watch left
    "strip keys are m and l": [("toggle(2, 'l', 'review log')", "toggle(2, 'w', 'review log')")],
    # Heads-ups from the built-in side agent
    "only a built-in's store write counts": [("next.origin.tier !== 'builtin' || ", "")],
    "only the side agent's store write counts": [("next.origin.plugin !== SIDE || ", "")],
    "only this session's offer": [("s => isRecord(s) && s.id === sessionId", "s => isRecord(s)")],
    "a key must be a turn id": [("|| !KEY.test(row.offeredTurn)) return null", ") return null")],
    "only an offer view is taken": [("v.kind !== 'offer' || ", "")],
    "a listed note is taken once": [("if (now.list.some(n => n.key === found.key)) return now", "if (false) return now")],
    "one own turn until the person speaks": [("free: now.free && !own }", "free: now.free }")],
    "the person's message frees the turn": [("cur => ({ free: true, list:", "cur => ({ free: cur.free, list:")],
    "a slash command carries nothing": [(" || e.text.startsWith('/')) return next(e)", ") return next(e)")],
    "a refused turn leaves the note waiting": [("sent.drop === undefined ? 'own turn' : 'waiting'", "'own turn'")],
    "a pending turn has no receipt": [("how: own ? 'unconfirmed' : 'waiting'", "how: own ? 'own turn' : 'waiting'")],
    "waiting notes ride as context": [("...waiting.map(quoted)] } : e)", "] } : e)")],
    "only a listed note's row leaves the band": [("r.plugin === SIDE && lines.includes(headline(r.tree))", "r.plugin === SIDE")],
    "brackets and separators are escaped": [(r"/[<>&`\u0085\u2028\u2029]/g", "/[&]/g")],
    "details are cleaned": [("clean(v.explanation, 2000)", "v.explanation")],
    "an empty line is not taken": [("return line ? { key:", "return true ? { key:")],
    "the line is cut at 280": [("clean(v.line, 280)", "clean(v.line, 300)")],
    "only a side-agent row leaves the band": [("r.plugin === SIDE && lines.includes(", "lines.includes(")],
    "a row leaves only on an exact headline": [("lines.includes(headline(r.tree))", "lines.some(l => headline(r.tree).includes(l))")],
    "the headline skips buttons": [("tree.type === 'Button' || ", "")],
    "only the sessions key is read": [(" || e.key !== 'sessions') return result", ") return result")],
    "a phone message carries notes": [("(from !== 'composer' && from !== 'bridge')", "(from !== 'composer')")],
    "the list is capped": [(".slice(-MAX_NOTES)", "")],
    "a retried capture resets own": [("        own = false\n        if (now.list", "        if (now.list")],
    "the headline skips opened details": [(" || tree.type === 'Markdown') return ''", ") return ''")],
    "a failed submit counts as refused": [("quoted(found) }).catch(() => ({ drop: 'failed' }))", "quoted(found) })")],
    "details are cut at 2000": [("clean(v.explanation, 2000)", "clean(v.explanation, 2100)")],
    "a message that changes nothing writes nothing": [("if (!waiting.length && now.free) return next(e)", "if (false) return next(e)")],
    "a dropped message leaves notes waiting": [("    if (result.drop !== undefined) return result\n    const keys", "    const keys")],
    "only the carried notes are marked sent": [("keys.includes(n.key) && n.how === 'waiting'", "n.how === 'waiting'")],
    "a free turn with a note waiting still carries it": [("if (!waiting.length && now.free) return next(e)", "if (now.free) return next(e)")],
    "hidden characters go before NFKC": [(r"const once = text.replace(/\s/g, ' ').replace(HIDDEN, '')", r"const once = text.replace(/\s/g, ' ')")],
    "strip opens the Log at 2": [("st.expand === 2 ? log", "st.expand === 3 ? log")],
    "docked heads-up details stop at three lines": [("<Text wrap=\"wrap\" maxLines={inline ? undefined : rowLines}>{n.explanation}", "<Text wrap=\"wrap\">{n.explanation}")],
    "strip heads-up details are whole": [("maxLines={inline ? undefined : rowLines}>{n.explanation}", "maxLines={rowLines}>{n.explanation}")],
    # PR 688 verifier rows, and the migration reads before the registers
    "the pane redraws once the version is known": [("    if (rowLines) $.ui.invalidate('ui.render')\n", "")],
    "the release base decides maxLines": [("takesMaxLines(v.base ?? v.version)", "takesMaxLines(v.version)")],
    "strip Memory rows take no maxLines": [("maxLines={inline ? undefined : rowLines}><Text dimColor>{i + 1}", "maxLines={rowLines}><Text dimColor>{i + 1}")],
    "a failed long keep shows no cut toast": [("  if (saved !== 'kept') return\n  if (isLong(text))", "  if (isLong(text)) $.ui.toast('binnacle-hud kept the first 2000 characters. The rest was dropped.')\n  if (saved !== 'kept') return\n  if (false)")],
    "an unreadable Memory does not skip the registers": [("read($, draft).catch(() => [])", "read($, draft)")],
    "an unreadable failed list does not skip the registers": [("read($, failed).catch(() => [])", "read($, failed)")],
    # Panel defects (tests/pane-fixes.test.tsx)
    "one Memory line is counted as 1 line": [("n === 1 ? '1 line' :", "n === 0 ? '1 line' :")],
    "one Memory line is asked as this line": [("lines.length === 1 ? 'this' : 'these'", "'these'")],
    "a refused a press is reported": [("addLine($, now).catch(unadded)", "addLine($, now).catch(() => undefined)")],
    "a refused p press is reported": [("promote($, newest).catch(unadded)", "promote($, newest).catch(() => undefined)")],
    "a clock failure after Send is a refusal": [("await $.clock.now()\n    .then(at =>", "await $.clock.now().catch(() => 0)\n    .then(at =>")],
    "an unrecorded refusal is toasted": [(".catch(() => { if (refusal) $.ui.toast(refusedText(withdraw, refusal)) })", ".catch(() => undefined)")],
    "a Send that stands shows no Not sent toast": [("if (refusal) $.ui.toast(refusedText(", "$.ui.toast(refusedText(")],
    "a failed Send dialog is not consent": [("[action, NOT_NOW]).catch(() => NOT_NOW)", "[action, NOT_NOW]).catch(() => action)")],
}


# The line under "(fail)" when the machine, not the mod, failed the test (2.1.332). These say nothing about a mutant.
MACHINE = re.compile(
    r"(?:Error: )?timed out after \d+ ms|its run ended without a report"
    r"|its child did not run|a rejection nothing handled: this test has ended")
# How the host says the module never loaded (2.1.332). A file that fails outside a test prints only the cause,
# so the whole output is searched, not each failure.
NO_LOAD = "hooks module did not load"
TRIES = 3


def failures(output: str) -> tuple[list[str], list[str]]:
    """Split the failed tests into (failed on the code, failed on the machine)."""
    code, machine = [], []
    lines = output.splitlines()
    for line, reason in zip(lines, [*lines[1:], ""]):
        if line.startswith("(fail)"):
            (machine if MACHINE.match(reason.strip()) else code).append(line[7:70])
    return code, machine


def score(returncode: int, output: str) -> tuple[str, list[str]]:
    """GREEN: the suite passed. BROKEN: the module did not load. RED: a test failed on the code. Else UNCLEAR."""
    if returncode == 0:
        return "GREEN", []
    if NO_LOAD in output:
        return "BROKEN", [NO_LOAD]
    code, machine = failures(output)
    if code:
        return "RED", code
    return "UNCLEAR", machine or ["the test command failed and named no test"]


def self_check() -> None:
    for reason in ("Error: timed out after 5000 ms", "timed out after 5000 ms", "its run ended without a report (exit code 9)",
                   "its child did not run: Command failed with EUNKNOWN", "a rejection nothing handled: this test has ended"):
        assert failures(f"(fail) a test\n  {reason}") == ([], ["a test"]), reason
    assert failures("(fail) a test\n  AssertionError: expect(received).toEqual()") == (["a test"], [])
    assert failures("(fail) slow\n  Error: timed out after 5000 ms\n(fail) real\n  TypeError: x") == (["real"], ["slow"])
    assert failures("(fail) last line") == (["last line"], [])
    assert score(0, "") == ("GREEN", [])
    assert score(1, "(fail) a test\n  AssertionError: x") == ("RED", ["a test"])
    assert score(1, "(fail) a test\n  Error: timed out after 5000 ms") == ("UNCLEAR", ["a test"])
    assert score(1, "(fail) a test\n  HooksError: binnacle-hud: hooks module did not load: planted\n"
                    "(fail) bounds.test.tsx\n  Expected identifier but found \"=\"") == ("BROKEN", [NO_LOAD])
    assert failures("(fail) a test\n  AssertionError: timed out after 5 ms") == (["a test"], [])
    assert score(1, "") == ("UNCLEAR", ["the test command failed and named no test"])

    # One stand-in suite for the retries and the counting. Each key is what register.tsx holds when the suite runs.
    # An extra run raises IndexError.
    slow = (1, "(fail) slow\n  Error: timed out after 5000 ms")
    real = (1, "(fail) real\n  TypeError: x")
    broken = (1, "HooksError: " + NO_LOAD)
    green = (0, "")

    def counted(baseline: list[tuple[int, str]], mutant: list[tuple[int, str]], find: str = "a") -> tuple[int, str]:
        with tempfile.TemporaryDirectory(prefix="hud-mutants-") as tmp, contextlib.redirect_stdout(io.StringIO()) as printed:
            target = Path(tmp) / "hooks" / "register.tsx"
            target.parent.mkdir()
            target.write_text("a", encoding="utf-8")
            runs = {"a": list(baseline), "b": list(mutant)}
            code = run_mutants(Path(tmp), {"m": [(find, "b")]}, lambda _: runs[target.read_text(encoding="utf-8")].pop(0))
            assert not any(runs.values()), f"suite runs left over: {runs}"
        return code, printed.getvalue().split(" ")[0]

    assert counted([green], [real]) == (0, "RED")
    assert counted([slow, slow, green], [slow, slow, real]) == (0, "RED")
    assert counted([green], [green]) == (1, "ALIVE")
    assert counted([green], [broken]) == (1, "BROKEN")
    assert counted([green], [slow] * 3) == (1, "UNCLEAR")
    assert counted([green], [], find="missing") == (1, "MISSING")
    assert counted([green], [], find="") == (1, "MISSING")  # "" occurs twice in "a"
    assert counted([real], []) == (3, "baseline")
    assert counted([slow] * 3, []) == (3, "baseline")


def plugin_test(mod: Path) -> tuple[int, str]:
    out = subprocess.run("claude plugin test .", cwd=mod, shell=True, capture_output=True,
                         text=True, encoding="utf-8", errors="replace")
    return out.returncode, out.stdout + out.stderr


def run_tests(mod: Path, suite=plugin_test) -> tuple[str, list[str]]:
    """Score the suite, running it up to TRIES times while the result is UNCLEAR."""
    result, fails = "UNCLEAR", []
    for _ in range(TRIES):
        result, fails = score(*suite(mod))
        if result != "UNCLEAR":
            break
    return result, fails


def main(names: list[str]) -> int:
    unknown = [n for n in names if n not in MUTANTS]
    if unknown:
        print("unknown mutant(s):", ", ".join(unknown))
        return 2
    self_check()
    with tempfile.TemporaryDirectory(prefix="hud-mutants-", ignore_cleanup_errors=True) as tmp:
        mod = Path(tmp) / ROOT.name
        shutil.copytree(ROOT, mod, ignore=shutil.ignore_patterns("node_modules", "__pycache__"))
        return run_mutants(mod, {name: MUTANTS[name] for name in names or MUTANTS})


def run_mutants(mod: Path, table: dict[str, list[tuple[str, str]]], suite=plugin_test) -> int:
    target = mod / "hooks" / "register.tsx"
    original = target.read_text(encoding="utf-8")
    result, fails = run_tests(mod, suite)
    if result != "GREEN":
        print(f"baseline is {result.lower()}, no mutant run:", "; ".join(fails[:3]))
        return 3
    bad = 0
    for name, edits in table.items():
        source = original
        for find, replace in edits:
            if source.count(find) != 1:
                print(f"MISSING {name}: found {source.count(find)} times: {find[:50]!r}")
                bad += 1
                break
            source = source.replace(find, replace)
        else:
            target.write_text(source, encoding="utf-8", newline="\n")
            result, fails = run_tests(mod, suite)
            print({"GREEN": "ALIVE", "RED": "RED  "}.get(result, result), name, "|", "; ".join(fails[:2]), flush=True)
            bad += result != "RED"
    print("survivors, unclear, broken or missing:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
