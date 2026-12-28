"""Break each guard in hooks/register.tsx once and require the plugin tests to go red.

Run: python mods/binnacle-hud/tests/mutants.py [name ...]
Exit 0 only when every named mutant applies exactly once and turns the suite red.
Exit 3, before any mutant, when the unmutated suite is already red.
A mutant whose text no longer matches the source fails too: fix its row when the code moves.
Every mutant runs in a copy of the plugin, one per processor, so the source file is never written.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "hooks" / "register.tsx"
WALK = "memory-lifecycle.test.tsx"

# name -> list of (find, replace); each find must occur exactly once.
MUTANTS = {
    # The Desktop layout: a fixed field with the Log on it (native, 2026-12-26)
    'desktop: the field follows the Log': [("justifyContent={desktop ? 'flex-end' : 'space-between'}>", "justifyContent={desktop ? undefined : 'space-between'}>")],
    'desktop: the Log leaves the field for the top': [("justifyContent={desktop ? 'flex-end' : 'space-between'}>", 'justifyContent="space-between">')],
    'terminal: the Log drops onto the field': [("justifyContent={desktop ? 'flex-end' : 'space-between'}>", 'justifyContent="flex-end">')],
    'desktop: the counts go back to the far edge': [("justifyContent={desktop ? undefined : 'space-between'} gap={1} marginTop={1}>", 'justifyContent="space-between" gap={1} marginTop={1}>')],
    'terminal: the counts come beside the headings': [("justifyContent={desktop ? undefined : 'space-between'} gap={1} marginTop={1}>", 'gap={1} marginTop={1}>')],
    'terminal: the composer becomes a wrapping row': [('const wrapComposer = desktop && room', 'const wrapComposer = room')],
    'desktop: the composer stops wrapping': [("flexWrap={wrapComposer ? 'wrap' : undefined}", '')],
    'desktop: the buttons take a second line': [('<Box marginTop={desktop ? undefined : 1} flexDirection="row" flexWrap="wrap" gap={1}>', '<Box marginTop={1} flexDirection="row" flexWrap="wrap" gap={1}>')],
    # Letters that arrive with Enter (2026-12-24)
    "the kept thought is cut off the next one": [('const text = v.slice(stuck.length)', 'const text = v')],
    "only letters in the same breath are cut": [('Date.now() - entered.at < (entered.isApp ? APP_BREATH_MS : SAME_BREATH_MS) && ', '')],
    "the field is given only the new letters": [("if (stuck !== undefined || lead) void unstick($, text, mine).catch(() => undefined)", '')],
    # Send record and failed keeps (#665)
    "a refused snapshot write is reported": [(".then(() => '', (err: unknown) => err instanceof Error ? err.message : String(err))", ".then(() => '')")],
    "dismiss drops only the drawn ids": [("without(unsaved.flatMap(f => f.id ?? []))", "() => []")],
    "d shown only when something failed": [("unsaved.some(f => f.id) && { k: 'd'", "true && { k: 'd'")],
    "d needs an entry with an id": [("unsaved.some(f => f.id) && { k: 'd'", "unsaved.length > 0 && { k: 'd'")],
    "entry id is minted, not its text": [("({ id: crypto.randomUUID(), text })", "({ id: text, text })")],
    "bare string gets no id": [("{ id: null, text: s }", "{ id: s, text: s }")],
    "bare string keeps its text": [("{ id: null, text: s }", "{ id: null, text: '' }")],
    "start mints a 4.1.0 Memory": [("    if ((await read($, draft).catch(() => [])).some(s => typeof s === 'string')) await update($, draft, minted).catch(() => undefined)\n", "")],
    "start mints 4.1.0 failed keeps": [("    if ((await read($, failed).catch(() => [])).some(s => typeof s === 'string')) await update($, failed, minted).catch(() => undefined)\n", "")],
    "remove acts on the drawn entry": [("without([id])", "without([rows[0]!.id!])")],
    "remove matches by id, not text": [("saved.filter(s => typeof s === 'string' || !ids.includes(s.id))",
                                        "saved.filter(s => typeof s === 'string' || !saved.some(x => typeof x !== 'string' && ids.includes(x.id) && x.text === s.text))")],
    "p copies the thought on screen": [("promote($, newest)", "read($, kept).then(k => promote($, k.at(-1)!.text))")],
    "remove last acts on the drawn last": [("remove(last)", "remove(rows[0]!.id!)")],
    "remove puts the ring on the field": [("const moving = moveKeys($).catch(() => undefined)", "const moving = Promise.resolve()")],
    "remove records the ring it moved": [("await update($, view, v => ({ ...v, ring: 1 as const })).catch(() => undefined)", "undefined")],
    "a refused move records no ring": [("if (!moved.deny) {", "if (true) {")],
    "a failed move records no ring": [(".catch(() => ({ deny: 'failed' }))", ".catch(() => ({ deny: undefined }))")],
    "the key line names the prompt on a button": [("st.ring === 1 ? 'esc prompt' : 'esc or any other key: prompt'", "'esc prompt'")],
    "the key line drops the prompt on the field": [("st.ring === 1 ? 'esc prompt' : 'esc or any other key: prompt'", "'esc or any other key: prompt'")],
    "0 targets the line shown last": [("rows.at(-1)?.id", "rows.findLast(r => r.id)?.id")],
    # Refusal wording and the stale-refusal draw (#666)
    "status stays beside a refusal when a Send stands": [('{!(refused && !snap && seen) && (\n', '{!refused && (\n')],
    "a refusal with no Send says Not sent once": [('{!(refused && !snap && seen) && (\n', '{true && (\n')],
    "strip refusal wording": [('`Memory: ${refused || said.label', '`Memory: ${said.label')],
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
    "withdraw asks about the approved lines": [('${prior?.lines.map(', '${lines.map(')],
    "withdraw needs its own answer": [('withdraw ? WITHDRAW : SEND', 'SEND')],
    "w is offered only with approved lines": [("showsMemory && !!snap?.lines.length && { k: 'w'", "showsMemory && { k: 'w'")],
    "a withdrawn Memory adds no section": [("if (!snap.lines.length) return { ...out, breakPromptCache: true }", "if (false) return out")],
    "a saved withdrawal waits for the next instructions": [('if (!snap.lines.length) return arrived\n', 'if (!snap.lines.length) return true\n')],
    "a carried withdrawal reads as withdrawn": [('if (!snap.lines.length) return arrived\n', 'if (!snap.lines.length) return false\n')],
    "a draft can be sent after a withdrawal": [('instructions.", tone: null, send: true', 'instructions.", tone: null, send: false')],
    "a withdrawal has its own status": [('if (!snap.lines.length) return arrived\n', 'if (false) return arrived\n')],
    "a second withdraw asks nothing": [("  if (withdraw && !prior?.lines.length) return\n", "")],
    "withdraw works with an empty draft": [("if (!withdraw && !lines.length) return", "if (!lines.length) return")],
    "a saved withdrawal draws no refusal": [("!sentThem && st.failed ?", "!sentThem ?")],
    "the approved snapshot is drawn": [('{differs && (', '{false && (')],
    "a matching draft draws no snapshot": [('const differs = !!snap?.lines.length && !same(lines, snap.lines)', 'const differs = !!snap?.lines.length')],
    "a withdrawal draws no snapshot": [('const differs = !!snap?.lines.length && !same(lines, snap.lines)', 'const differs = !!snap && !same(lines, snap.lines)')],
    'a docked approved line stops at three lines': [('maxLines={inline ? undefined : rowLines}>{seen &&', 'maxLines={undefined}>{seen &&')],
    'a strip approved line takes no maxLines': [('maxLines={inline ? undefined : rowLines}>{seen &&', 'maxLines={rowLines}>{seen &&')],
    "a strip approved line is cut to one line": [("dimColor wrap={inline ? 'truncate-end' : 'wrap'}", "dimColor wrap=\"wrap\"")],
    "edit copy keeps newer text": [("if (isMine || value !== '' || edits !== at)", "if (isMine || edits !== at)")],
    "edit copy respects typing meanwhile": [("if (isMine || value !== '' || edits !== at) return isMine && edits === at ? text : value", "if (isMine || value !== '') return isMine ? text : value")],
    'edit copy needs an empty field': [("...(writing ? [] : [{ k: 'e'", "...(false ? [] : [{ k: 'e'")],
    "the strip offers w only with Memory open": [("showsMemory && !!snap?.lines.length && { k: 'w'", "!!snap?.lines.length && { k: 'w'")],
    "a withdrawal is recorded when the section carries it": [("    await update($, delivered, now => now && now.at >= snap.at", "    if (snap.lines.length) await update($, delivered, now => now && now.at >= snap.at")],
    "withdraw says what stays": [('\\n\\nYour Log, your draft and what was already said in this conversation stay.', '')],
    "a failed edit copy raises a toast": [(".catch(() => $.ui.toast('Could not copy the thought to the field. It is still in the panel.'))", ".catch(() => undefined)")],
    'a adds the drawn text': [('run: () => addLine($, now).then(', 'run: () => read($, typed).then(t => addLine($, t)).then(')],
    # Memory in Claude's system prompt
    "the section joins only Claude Code's memory section": [("on('prompt.section', { name: 'memory' },", "on('prompt.section',")],
    "the section keeps the engine's text": [("[out.text, memoryText(snap)]", "[memoryText(snap)]")],
    "the section drops an absent engine text": [("[out.text, memoryText(snap)].filter(Boolean).join", "[out.text, memoryText(snap)].join")],
    "a changed section breaks the cache": [("), breakPromptCache: true }", "), breakPromptCache: false }")],
    "a withdrawal breaks the cache": [("...out, breakPromptCache: true }", "...out, breakPromptCache: false }")],
    "no Send leaves the section as the engine wrote it": [("if (!snap) return out", "if (!snap) return { ...out, breakPromptCache: true }")],
    # The hook's record of what the section carried
    "the hook records what it carried": [("    await update($, delivered,", "    if (false) await update($, delivered,")],
    "a failed record does not fail the hook": [('count: snap.lines.length }).catch(() => undefined)', 'count: snap.lines.length })')],
    "the record names the Send it carried": [('{ at: snap.at, since, count', '{ at: since, since, count')],
    "a re-ask keeps the first time": [("now && now.at >= snap.at ? now :", "now && now.at > snap.at ? now :")],
    "a late ask keeps a newer record": [("now && now.at >= snap.at ? now :", "now && now.at === snap.at ? now :")],
    "the pane reads the record": [("statusOf(lines, snap, await read($, delivered))", "statusOf(lines, snap, null)")],
    "Send drops the cached section": [("  if (!refusal) $.ui.invalidate('prompt.section')\n", "")],
    "a refused Send leaves the cached section": [("if (!refusal) $.ui.invalidate('prompt.section')", "$.ui.invalidate('prompt.section')")],
    "Send drops prompt sections, not a drawing": [("$.ui.invalidate('prompt.section')", "$.ui.invalidate('ui.render')")],
    # The status line
    "a first draft offers Send": [("tone: 'yours', send: true }\n    : { label: 'Nothing sent'", "tone: 'yours', send: false }\n    : { label: 'Nothing sent'")],
    "changed lines are not called the lines Claude has": [('if (same(lines, snap.lines)) return { label: `Active', 'if (true) return { label: `Active')],
    "only the record says Claude has a Send": [("const arrived = seen?.at === snap.at", "const arrived = true")],
    "an earlier Send's record is not this Send's": [("const arrived = seen?.at === snap.at", "const arrived = !!seen")],
    "changed lines not yet carried never say Claude has them": [('if (!arrived) return { label: APPROVED', 'if (false) return { label: APPROVED')],
    "since is when the section carried it": [("since ${hhmm(seen.since)}", "since ${hhmm(snap.at)}")],
    "changed lines Claude has offer Send": [("label: 'Active in Claude', detail: '', tone: 'live', send: true", "label: 'Active in Claude', detail: '', tone: 'live', send: false")],
    "changed lines not yet carried offer Send": [("tone: 'pending', send: !same(lines, snap.lines) }", 'tone: null, send: false }')],
    "lines Claude has offer no Send": [("tone: 'live', send: false", "tone: 'live', send: true")],
    "a pending Send is quiet": [("tone: 'pending', send: !same(lines, snap.lines) }", "tone: 'live', send: !same(lines, snap.lines) }")],
    "a pending Send offers no Send": [("tone: 'pending', send: !same(lines, snap.lines) }", 'tone: null, send: true }')],
    "status colour comes from the status": [('said.tone ? TONE[said.tone] : ACCENT}', 'snap ? TONE.live : ACCENT}')],
    # The strip after Watch left
    "strip keys are m and l": [("toggle(2, 'l', reading", "toggle(2, 'w', reading")],
    # Heads-ups from the built-in side agent
    "only a built-in's store write counts": [("next.origin.tier !== 'builtin' || ", "")],
    "only the side agent's store write counts": [("next.origin.plugin !== SIDE || ", "")],
    "only this session's offer": [("s => isRecord(s) && s.id === sessionId", "s => isRecord(s)")],
    "a key must be a turn id": [("|| !KEY.test(row.offeredTurn)) return null", ") return null")],
    "only an offer view is taken": [("v.kind !== 'offer' || ", "")],
    "a listed note is taken once": [("if (now.list.some(n => n.key === found.key)) return now", "if (false) return now")],
    "one own turn until the person speaks": [("free: now.free && !own }", "free: now.free }")],
    "the person's message frees the turn": [('({ free: cur.free || entered,', '({ free: cur.free,')],
    "a slash command carries nothing": [(" || e.text.startsWith('/')) return next(e)", ") return next(e)")],
    'a refused turn leaves the note waiting': [("sent.drop === undefined ? 'own turn' : refused", "'own turn'")],
    'a pending turn has no receipt': [("how: kind ?? (own ? 'unconfirmed' : 'waiting')", "how: kind ?? (own ? 'own turn' : 'waiting')")],
    'waiting notes ride as context': [('...going.map(quoted)] } : e)', '] } : e)')],
    "only a listed note's row leaves the band": [("r.plugin === SIDE && isDone(list.findLast(n => n.line === headline(r.tree)))", "r.plugin === SIDE")],
    "brackets and separators are escaped": [(r"/[<>&`\u0085\u2028\u2029]/g", "/[&]/g")],
    "details are cleaned": [("clean(v.explanation, 2000)", "v.explanation")],
    "an empty line is not taken": [("return line ? { key:", "return true ? { key:")],
    "the line is cut at 280": [("clean(v.line, 280)", "clean(v.line, 300)")],
    "only a side-agent row leaves the band": [("r.plugin === SIDE && isDone(", "isDone(")],
    "a row leaves only on an exact headline": [("list.findLast(n => n.line === headline(r.tree))", "list.findLast(n => headline(r.tree).includes(n.line))")],
    "the headline skips debug lines": [("tree.startsWith('debug · ') ? '' : tree", "tree")],
    "the headline skips buttons": [("tree.type === 'Button' || ", "")],
    "only the sessions key is read": [(" || e.key !== 'sessions') return result", ") return result")],
    "a phone message carries notes": [("(from !== 'composer' && from !== 'bridge')", "(from !== 'composer')")],
    "the list is capped": [(".slice(-MAX_NOTES)", "")],
    "a retried capture resets own": [("        own = false\n        if (now.list", "        if (now.list")],
    "the headline skips opened details": [(" || tree.type === 'Markdown') return ''", ") return ''")],
    'a failed submit counts as refused': [('quoted(note) }).catch(() => null)', "quoted(note) }).catch(() => ({ drop: 'failed' }))")],
    "details are cut at 2000": [("clean(v.explanation, 2000)", "clean(v.explanation, 2100)")],
    'a message that changes nothing writes nothing': [('if (!due.length && !mine && now.free) return next(e)', 'if (false) return next(e)')],
    'a dropped message leaves notes waiting': [("entered ? 'with your message' as const : 'waiting' as const", "'with your message' as const")],
    'only the carried notes are marked sent': [("keys.includes(n.key) && n.how === 'unconfirmed' ?", "n.how === 'unconfirmed' ?")],
    'a free turn with a note waiting still carries it': [('if (!due.length && !mine && now.free) return next(e)', 'if (now.free) return next(e)')],
    "hidden characters go before NFKC": [(r"const once = text.replace(/\s/g, ' ').replace(HIDDEN, '')", r"const once = text.replace(/\s/g, ' ')")],
    "strip opens the Log at 2": [(': reading ? log :', ': st.expand === 3 ? log :')],
    'docked heads-up details stop at three lines': [('maxLines={inline || n === pickedNote ? undefined : rowLines}>{readable', 'maxLines={undefined}>{readable')],
    'strip heads-up details are whole': [('maxLines={inline || n === pickedNote ? undefined : rowLines}>{readable', 'maxLines={n === pickedNote ? undefined : rowLines}>{readable')],
    # PR 688 verifier rows, and the migration reads before the registers
    "the pane redraws once the version is known": [("    if (rowLines || names) $.ui.invalidate('ui.render')\n", "")],
    "the release base decides maxLines": [(".then(v => v.base ?? v.version", ".then(v => v.version")],
    "strip Memory rows take no maxLines": [('maxLines={inline ? undefined : rowLines}>{!click', 'maxLines={rowLines}>{!click')],
    "a failed long keep shows no cut toast": [("saved === 'kept' && isLong(text)", "isLong(text)")],
    "an unreadable Memory does not skip the registers": [("read($, draft).catch(() => [])", "read($, draft)")],
    "an unreadable failed list does not skip the registers": [("read($, failed).catch(() => [])", "read($, failed)")],
    # Panel defects (tests/pane-fixes.test.tsx)
    "one Memory line is counted as 1 line": [("n === 1 ? '1 line' :", "n === 0 ? '1 line' :")],
    "one Memory line is asked as this line": [("lines.length === 1 ? 'this' : 'these'", "'these'")],
    'a refused a press is reported': [('reading && !click ? shut() : undefined).catch(unadded)', 'reading && !click ? shut() : undefined).catch(() => undefined)')],
    "a refused p press is reported": [("promote($, newest).catch(unadded)", "promote($, newest).catch(() => undefined)")],
    "a clock failure after Send is a refusal": [("await $.clock.now()\n    .then(at =>", "await $.clock.now().catch(() => 0)\n    .then(at =>")],
    "an unrecorded refusal is toasted": [(".catch(() => { if (refusal) $.ui.toast(refusedText(withdraw, refusal)) })", ".catch(() => undefined)")],
    "a Send that stands shows no Not sent toast": [("if (refusal) $.ui.toast(refusedText(", "$.ui.toast(refusedText(")],
    'a failed Send dialog is not consent': [('[action, CANCEL]).catch(() => CANCEL)', '[action, CANCEL]).catch(() => action)')],
    # What the panel promises a newcomer (tests/memory-lifecycle.test.tsx, tests/journeys.test.tsx)
    "a refused Draft for Claude click is reported": [('writing ? () => addLine($, now).then(() => toField($)).catch(unadded)', 'writing ? () => addLine($, now).then(() => toField($)).catch(() => undefined)')],
    "a resumed session claims nothing about Memory": [('const said: Status = seen ? drawn', 'const said: Status = true ? drawn')],
    "an emptied draft does not hide the active Memory": [("return lines.length ? { label: 'Active in Claude'", "return true ? { label: 'Active in Claude'")],
    "Claude gets the approved lines, never the draft": [('[out.text, memoryText(snap)]', '[out.text, memoryText({ ...snap, lines: entries(await read($, draft)).map(l => l.text) })]')],
    "a withdrawal after a carried withdrawal waits for nothing": [('seen.count !== 0', 'true')],
    "a second heading marks the unsent draft": [('<Text bold>Your unsent draft</Text>', '<Text bold>Draft</Text>')],
    "a retry looks for the save that landed": [('items => retry && items.some(', 'items => false && items.some(')],
    "a retry reuses the first attempt's time": [('const at = retry || new Date().toISOString()', 'const at = new Date(Date.now() + 1).toISOString()')],
    "a retry that works clears its notice": [('all.filter(f => textOf(f) !== text)', 'all')],
    "one lost text is shown once": [('[...new Set(unsaved.map(f => f.text))]', 'unsaved.map(f => f.text)')],
    "heads-ups that are off are not called none yet": [("sideOn === false ? 'not turned on'", "false ? 'not turned on'")],
    "a side agent never set is off": [('isRecord(on) ? on[`${SIDE}@builtin`] === true : false', 'isRecord(on) ? on[`${SIDE}@builtin`] === true : undefined')],
    "unreadable settings are not called off": [('} catch { return undefined }', '} catch { return false }')],
    "a resumed Log says where it starts": [('quiet(seen ? "Notes to yourself. The HUD', 'quiet(true ? "Notes to yourself. The HUD')],
    "a button's name says what it acts on": [('label={click && names ? name : undefined}', 'label={undefined}')],
    # A short window and an older Claude Code (tests/terminal-window.test.tsx)
    "the field stays outside the part that scrolls": [("          {recovery}\n        </Box>\n        {field}\n        {rail}", "          {recovery}\n          {field}\n        </Box>\n        {rail}")],
    "a resized window brings back the selected row": [("rowsDrawn !== e.props.scroll.bodyRows && chosen >= 0", "false")],
    "only a resize brings the row back": [("rowsDrawn !== undefined && rowsDrawn !== e.props.scroll.bodyRows && chosen >= 0", "chosen >= 0")],
    "a resize with no list open moves nothing": [("rowsDrawn !== e.props.scroll.bodyRows && chosen >= 0", "rowsDrawn !== e.props.scroll.bodyRows")],
    "the scrolling Box stacks its sections": [('flexDirection="column" overflowY="scroll"', 'overflowY="scroll"')],
    "an older engine gets no scrolling Box": [("const pinned = scrolls && ", "const pinned = ")],
    "Desktop gets no scrolling Box": [("scrolls && !click && !inline", "scrolls && !inline")],
    "the strip gets no scrolling Box": [("scrolls && !click && !inline", "scrolls && !click")],
    "a tiny pane gets no scrolling Box": [("bodyRows >= PINNED_ROWS", "bodyRows >= 0")],
    "a 12-row window still scrolls": [("const PINNED_ROWS = 6", "const PINNED_ROWS = 10")],
    "a short window shortens the draft key": [("short ? 'Draft' : 'Draft for Claude'", "'Draft for Claude'")],
    "only a short window shortens it": [("short ? 'Draft' : 'Draft for Claude'", "'Draft'")],
    "a window with room says Memory's state once": [("&& needs > e.props.scroll.bodyRows - (roomy ? 8 : 6)", "")],
    "a short window keeps Memory's state in sight": [("{outOfSight ? ", "{false ? ")],
    "an open list keeps its rows from Memory's state": [("const outOfSight = !reading && ", "const outOfSight = ")],
    "a very short window keeps its rows from Memory's state": [("e.props.scroll.bodyRows >= STATE_ROWS && ", "")],
    "with nothing sent or drafted Memory's state takes no row": [("(!!snap || lines.length > 0) && ", "")],
    "a very short window drops the heading": [("{roomy && title}", "{title}")],
    "the scroll gate is the version that has it": [("SCROLL_SINCE = [2, 1, 337]", "SCROLL_SINCE = [2, 1, 336]")],
    "names wait for a version that takes them": [("names = takesNames(version)", "names = true")],
    "names are given once the version is known": [("names = takesNames(version)", "names = false")],
    'an open Log shows every thought': [('brief && !reading ? open', 'brief ? open')],
    'a closed Log shows the newest': [('open.slice(-RECENT_LOG)', 'open.slice(0, RECENT_LOG)')],
    "opened heads-ups show every note": [("brief && !opened ? Math.max", "brief ? Math.max")],
    "a shortened list keeps each note's own number": [("'›' : from + i + 1} ", "'›' : i + 1} ")],
    "a failed save is signed by the field": [("{pinned ? unsaved.length > 0 && notSaved : recovery}", "{pinned ? null : recovery}")],
    "a lost thought is never called an empty Log": [("unsaved.length ? 'none saved' : 'empty'", "'empty'")],
    "Dismiss says how many it drops": [("lost.length > 1 ? `Dismiss all ${lost.length}` : 'Dismiss'", "'Dismiss'")],
    "a lost thought's copy never replaces typed words": [("{(focused || click) && !now && <Button key={`edit-failed", "{(focused || click) && <Button key={`edit-failed")],
    "a lost thought can be copied back": [("onPress={() => loadThought(text)}", "onPress={() => undefined}")],
    # Auto-route (MRB-372)
    'a new install starts OFF': [('one.installedAt !== one.lastUpdated)', 'true)')],
    'an install that was updated keeps routing ON': [('one.installedAt !== one.lastUpdated)', 'false)')],
    "another plugin's record does not decide": [('id.startsWith(`${PANE}@`)', 'true')],
    'an unreadable record starts OFF': [('  } catch { return false }\n}\nconst isRoute', '  } catch { return true }\n}\nconst isRoute')],
    'the first answer is saved': [("await $.store.set('route', first).catch(() => undefined)", 'await Promise.resolve()')],
    'an unreadable switch sends nothing': [('    return first\n  } catch { return null }', '    return first\n  } catch { return { on: true, since: 0 } }')],
    'OFF holds a new note, checked twice': [("tips || !route?.on ? 'held'", "tips ? 'held'"), ('if ((await routeOf($))?.on) return void', 'if (true) return void')],
    'a dismissed list is not called none yet': [("all.length ? 'none left' : ", '')],
    'OFF holds a note that still waits': [("n.how === 'waiting' && route?.on && n.at", "n.how === 'waiting' && n.at")],
    'turning ON sends no backlog': [('&& n.at > route.since &&', '&&')],
    'the switch is read again at the last moment': [('if ((await routeOf($))?.on) return void', 'if (true) return void')],
    'a held note at the last moment is not left unconfirmed': [("{ ...n, how: 'held' as const } : n) }))\n    })()", 'n : n) }))\n    })()')],
    'a change that was not saved is told': [('if (now?.on !== on) $.ui.toast(', 'if (false) $.ui.toast(')],
    'the toggle flips what is drawn': [('setRoute($, !route?.on)', 'setRoute($, true)')],
    'the toggle shows its state': [("route.on ? 'ON' : 'OFF' : 'unknown'}`", "route.on ? 'ON' : 'ON' : 'unknown'}`")],
    # one note, one delivery (MRB-372)
    'a claim is made before the message goes': [("cur.list.map(n => going.includes(n) ? { ...n, how: 'unconfirmed' as const } : n)", 'cur.list')],
    'a handed note is claimed in one write': [("? { ...n, how: 'unconfirmed' as const } : n) } : now\n  })\n  if (!mine)", '? { ...n } : n) } : now\n  })\n  if (!mine)')],
    'only a held note can be handed over': [("n.key === key && stateOf(n, route, tips) === 'held')", 'n.key === key)')],
    'Hand to Claude shows only for a held note': [("stateOf(n, route, tips) === 'held' && !hosted ?", '!hosted ?')],
    "Hand to Claude hides under the host's auto-send": [("=== 'held' && !hosted ?", "=== 'held' ?")],
    "the host's auto-send stops the HUD's": [("host ? 'host' :", '')],
    "the host's switch can say off": [('return !!v && !/^(0|false|no|off)$/i.test(v.trim())', 'return !!v')],
    'a note handed over in Tips is not sent here': [("tips === 'handed' ? 'tips' :", '')],
    'a waiting note handed over in Tips stops waiting': [(": tips[n.key] === 'handed' ? 'tips'\n", '\n')],
    'a waiting note dismissed in Tips stops waiting': [('n.at > route.since && !tips[n.key] ?', 'n.at > route.since ?')],
    # one heads-up is one turn id, whatever its headline
    'an outcome is looked up by key first': [('byKey.get(n.key) ?? (', '(')],
    'an old outcome filed by line still counts': [('=== n ? byLine.get(line) : undefined', '=== n ? undefined : undefined')],
    'an old outcome settles the first note alone': [('all.find(o => flat(o.line) === line) === n ? ', 'true ? ')],
    'the copy for an older HUD is skipped': [(".filter(([line]) => !line.endsWith(' '))", '')],
    'an old outcome matches across spacing': [("const flat = (line: string) => line.replace(/\\s+/g, '')", 'const flat = (line: string) => line')],
    'a note that is just coming is looked up too': [('(await inTips($, found))[found.key]', '(await inTips($))[found.key]')],
    'a new note keeps its row beside a sent one with its line': [('isDone(list.findLast(', 'list.some(n => isDone(n) && n.line === headline(r.tree)) || isDone(list.find(')],
    'a row send is the newest note with its line': [('now.list.findLast(n => flat(n.line) === flat(row))', 'now.list.find(n => flat(n.line) === flat(row))')],
    'a row send never falls back to an older note': [('now.list.findLast(n => flat(n.line) === flat(row))', "now.list.findLast(n => flat(n.line) === flat(row) && ['held', 'waiting', 'host'].includes(n.how))")],
    "a note sent from Claude Code's own row is settled": [('entered && n.key === mine?.key ?', 'false ?')],
    'a dismissed note rides nowhere': [('n !== mine && !n.gone && stateOf', 'n !== mine && stateOf')],
    'Dismiss hides the note': [('{ ...o, gone: true }', '{ ...o }')],
    # Log to prompt (MRB-372)
    'the text goes after a draft, never over it': [("mode: 'append'", "mode: 'replace'")],
    "a draft and the thought don't run together": [('empty ? text : `\\n\\n${text}`', 'text')],
    'an unread prompt counts as a draft': [("before?.text.trim() === ''", '!before?.text.trim()')],
    'a refused copy is never called done': [('if (put.isFilled) return', 'if (true) return')],
    'the chosen thought is copied, not the newest': [('toPrompt($, visible(t.text))', 'toPrompt($, visible(newest ?? t.text))')],
    'Copy text is offered when the prompt refuses': [('...(st.copy ? [', '...(false ? [')],
    'a refused clipboard says so': [("did.isCopied ? 'Copied.", "true ? 'Copied.")],
    'Undo clears the mark': [('...(t.done ? {} : { done: true })', 'done: true')],
    'handled is by thought, not by text': [('idOf(o) === idOf(t) ?', 'o.text === t.text ?')],
    'a handled thought leaves the short list': [('thoughts.filter(t => !t.done)', 'thoughts')],
    'an unsaved mark is told': [("$.ui.toast(t.done ? 'Not saved. It is still marked handled.' : 'Not saved. It is not marked handled.')", 'undefined')],
    'Older and Newer count from the selection at the press': [('ids.indexOf(v.pick)', "ids.indexOf(st.pick ?? '')")],
    'the selected note stays selected when another comes': [('offered.find(n => n.key === noteDrawn) ?? ', '')],
    'a heads-ups list opened again starts at the newest': [('if (!click || !opened) noteDrawn = pickedNote?.key', 'noteDrawn = pickedNote?.key ?? noteDrawn')],
    'Older and Newer count from the note on screen': [('pickedNote ? chosen : ids.length - 1', 'ids.length - 1')],
    'typing does not change what the field is given': [('value={(given ??= { value: holds ?? now }).value}', 'value={now}')],
    'a pane opened again shows the text': [('if (ring !== 1) given = undefined', '')],
    'a pane opened again shows text not saved yet': [('{ value: holds ?? now }', '{ value: now }')],
    'Enter in the terminal does not empty the field a second time': [("submit($, text, !inApp)", 'submit($, text, false)')],
    'a field that keeps its text on Enter is emptied after the keep': [("submit($, text, !inApp)", 'submit($, text, true)')],
    'a thought not kept goes back in the field': [('if (byHost && edits === at) isBack = refill(text)', '')],
    'a thought not kept never goes over newer typing': [('if (byHost && edits === at) isBack', 'if (byHost) isBack')],
    'the same text can be given twice': [('const differs = isApp || given?.value !== text', 'const differs = true')],
    'the pause before the same text checks for newer typing': [('REDRAW_MS)\n  if (edits !== at) return\n  refill', 'REDRAW_MS)\n  refill')],
    'the pause before the typed words are given back checks for newer typing': [('REDRAW_MS)\n  if (edits !== at) return\n  settle', 'REDRAW_MS)\n  settle')],
    'the app gets longer than the terminal for typing that joins the kept thought': [('entered.isApp ? APP_BREATH_MS : SAME_BREATH_MS', 'SAME_BREATH_MS')],
    'the terminal does not': [('entered.isApp ? APP_BREATH_MS : SAME_BREATH_MS', 'APP_BREATH_MS')],
    # A new field for each keep in the app (Desktop, 2026-12-25)
    'the app draws a new field for each keep': [('if (isApp) nth++', '')],
    'the new field has a key of its own': [("isApp && nth ? `thought-${nth}` : 'thought'", "'thought'")],
    'the new field stands in a place of its own': [('click && nth % 2 ?', 'false ?')],
    'only the app gets a new field': [('if (isApp) nth++', 'nth++'), ("isApp && nth ?", "nth ?")],
    'a new field is drawn before it is given the keys': [('if (tries || isApp && to !== focusedNth) await', 'if (tries) await')],
    'a new field not drawn yet is asked again': [('tries < 3', 'tries < 1')],
    'the ring on a new field reads as on the field': [("e.element.startsWith('thought')", "e.element === 'thought'")],
    'a button does not wait for the keys to move': [('return isApp ? undefined : moving', 'return moving')],
    'letters that crossed the emptying draw are kept': [('lead = crossed', "lead = ''")],
    'letters replaced before the field was emptied stay gone': [('if (isEmptied) crossed = text', 'crossed = text')],
    'crossed letters are given back once': [("const settle = () => { stuck = undefined; crossed = lead = '' }", 'const settle = () => { stuck = undefined }')],
    'the keys go back to the field after a keep in the app': [("then(() => inApp ? toField($) : undefined)", 'then(() => undefined)')],
    'the keys go back only once the field is emptied': [("          void submit($, text, !inApp)", "          if (inApp) void toField($)\n          void submit($, text, !inApp)")],
    'Desktop does not say none yet': [("const noneHere = e.surface === 'desktop' && !all.length", 'const noneHere = false')],
    'a terminal still says none yet': [("const noneHere = e.surface === 'desktop' && !all.length", 'const noneHere = !all.length')],
    'a focused field has a heavier line': [("? 'bold' : 'round'", "? 'round' : 'round'")],
    'a withdrawal on its way is pending': [("leaves with your next message', detail: '', tone: 'pending'", "leaves with your next message', detail: '', tone: null")],
    'the terminal keeps its own focus after Enter': [("then(() => inApp ? toField($) : undefined)", 'then(() => toField($))')],
    'the keys go back to the field after a draft': [('addLine($, now).then(() => toField($)).catch(unadded)', 'addLine($, now).catch(unadded)')],
    'an edit that changes nothing does not stop the emptying': [("if (entered?.isApp && !isEmptied && v === entered.text) return // nothing was typed", '')],
    'a thought the app could not keep is edited whole': [("if (saved !== 'kept' && entered?.isApp) entered = undefined", '')],
    'the same letter typed again after a keep counts': [("entered?.isApp && !isEmptied &&", 'entered?.isApp &&')],
    'the field is known to be empty after Enter': [("if (byHost) holds = ''", '')],
    'Newer stops at the end': [('Math.min(ids.length - 1, Math.max(0,', 'Math.min(ids.length, Math.max(0,')],
    'Desktop selects nothing by itself': [('?? (click ? undefined : thoughts.at(-1))', '?? thoughts.at(-1)')],
    'drafting from the open Log closes it': [("click ? say('Added to your Memory draft. Not sent.') : shut()", "say('Added to your Memory draft. Not sent.')")],
    'drafting typed words closes the open Log': [('addLine($, now).then(() => reading && !click ? shut() : undefined)', 'addLine($, now)')],
    'a draft left after Withdraw is labelled': [('{leftOver && draftHeading}', '')],
    'a point that opens with a dash starts its own line': [(r".replace(/(?:\s{2,}|(?<=[.!?][)\"'`]?)\s)[-*] (?=\S)/g, '\n• ')", '')],
    'a dash or a times sign inside a sentence stays': [(r"(?:\s{2,}|(?<=[.!?][)\"'`]?)\s)[-*] ", r"\s+[-*] ")],
    'a lost thought is said to be in the field': [("edits === at ? 'Not saved to the Log. The thought", "edits !== at ? 'Not saved to the Log. The thought")],
    'an older Claude Code refuses Memory': [('if (!withdraw && dropsMemory(await versionOf($))) {', 'if (false) {')],
    'a version that can not be read keeps Memory': [("/^\\d+\\.\\d+\\.\\d+/.test(version) && ", '')],
    'a draft marks what Send would remove': [("? '− ' : '  '}{line}", "? '  ' : '  '}{line}")],
    'a draft marks what Send would add': [("? '  ' : '+ ' : ''}", "? '  ' : '  ' : ''}")],
}


def run_tests(folder: Path) -> tuple[int, list[str]]:
    out = subprocess.run("claude plugin test .", cwd=folder, shell=True, capture_output=True,
                         text=True, encoding="utf-8", errors="replace")
    fails = [line[7:70] for line in (out.stdout + out.stderr).splitlines() if line.startswith("(fail)")]
    return out.returncode, fails


def mutate(name: str, original: str) -> tuple[bool, str]:
    source = original
    for find, replace in MUTANTS[name]:
        if source.count(find) != 1:
            return False, f"MISSING {name}: found {source.count(find)} times: {find[:50]!r}"
        source = source.replace(find, replace)
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / ROOT.name
        shutil.copytree(ROOT, copy)
        (copy / "hooks" / SOURCE.name).write_text(source, encoding="utf-8", newline="\n")
        # The lifecycle walk is most of the suite's time, so it runs only for a mutant the other tests let live.
        walk = copy / "tests" / WALK
        held = walk.read_bytes()
        walk.unlink()
        code, fails = run_tests(copy)
        if not code:
            walk.write_bytes(held)
            code, fails = run_tests(copy)
    return code != 0, f"{'RED  ' if code else 'ALIVE'} {name} | {'; '.join(fails[:2])}"


def main(names: list[str]) -> int:
    unknown = [n for n in names if n not in MUTANTS]
    if unknown:
        print("unknown mutant(s):", ", ".join(unknown))
        return 2
    code, fails = run_tests(ROOT)
    if code:
        print("baseline is red, no mutant run:", "; ".join(fails[:3]))
        return 3
    original = SOURCE.read_text(encoding="utf-8")
    bad = 0
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for killed, line in pool.map(lambda n: mutate(n, original), names or list(MUTANTS)):
            print(line, flush=True)
            bad += not killed
    print("survivors or missing:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
