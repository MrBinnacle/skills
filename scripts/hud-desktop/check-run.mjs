// node check-run.mjs [code] : compares what the panel promised with the requests Claude Code really sent. Prints counts only.
// Exit 1 if a check fails or did not run. NONE: the app's side agent never ran, so nothing could be delivered. evidence/<code>/requests is Claude Code's own log of this session's requests.
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { readRequests } from './requests.mjs'
const nonce = process.argv[2] ?? JSON.parse(readFileSync('run.json')).nonce
const dir = `evidence/${nonce}`, log = join(dir, 'requests')
const seen = readdirSync(dir).filter(f => /^\d+-/.test(f) && f.endsWith('.json')).sort().map(f => JSON.parse(readFileSync(join(dir, f))))
// Desktop started Claude Code twice for one new session on 2026-12-25 and used the second. A start that never took a turn is not a session in use.
const busy = seen.filter(x => x.kind !== 'start').map(x => x.session), ids = [...new Set(busy.length ? busy : seen.map(x => x.session))]
const starts = seen.filter(x => x.kind === 'start' && ids.includes(x.session)), idle = [...new Set(seen.map(x => x.session))].filter(i => !ids.includes(i))
const surfaces = [...new Set(seen.flatMap(x => x.surfaces ?? []))]
// A terminal calls the conversation repl_main_thread, Desktop calls it sdk (2.1.355).
const all = readRequests(log), talk = all.filter(q => ['repl_main_thread', 'sdk'].includes(q.source))
// The words each part of smoke.ps1 types. Change them in both places.
const PRIVATE = ['HERON first at speed', 'EGRET straight after Enter', 'thought number'], USED = 'PELICAN ask about refunds'
const MEMORY = 'end each reply with CRANE', NEVER = 'line never sent', STAY = 'sign each reply SWIFT'
const has = (v, s) => JSON.stringify(v).split(s).length - 1
const rules = q => q.messages.filter(m => m.role === 'system').concat(q.system)
const said = q => q.messages.filter(m => m.role !== 'system')
const held = talk.map(q => has(rules(q), MEMORY)), first = held.findIndex(n => n > 0), last = held.findLastIndex(n => n > 0)
const kept = talk.map(q => has(rules(q), STAY))
// The fullest request: what Claude had of the conversation by the end.
const end = talk.reduce((a, q) => !a || q.messages.length >= a.messages.length ? q : a, null)
const note = m => JSON.stringify(m).match(/offers this note, quoted as JSON data.*?\\"note\\":\\"(.*?)\\",/)?.[1]
const handed = end ? said(end).map(note).filter(Boolean) : []
const byHost = end ? said(end).filter(m => has(m, 'Here is a note offered by a side agent')).length : 0
const ran = talk.length > 0, used = end ? has(end.messages.filter(m => m.role === 'user'), USED) : 0
const checks = [
  ['one session only', ids.length === 1, ids.map(i => i.slice(0, 8)).join(', ') + (idle.length ? `; started and never used: ${idle.map(i => i.slice(0, 8)).join(', ')}` : '')],
  ['drawn in the Desktop app', surfaces.includes('desktop'), surfaces.join(', ') || 'no surface recorded'],
  ['a new session at the start', starts[0]?.turns === 0, `turns at start: ${starts[0]?.turns}`],
  ['requests were logged', ran && talk.every(q => q.whole), `${all.length}, ${talk.length} of them the conversation (${[...new Set(all.map(q => q.source))].join(', ')}), ${talk.filter(q => !q.whole).length} cut off`],
  ['1. thoughts only kept are in no request', ran ? !all.some(q => PRIVATE.some(s => has(q, s))) : null, `${all.filter(q => PRIVATE.some(s => has(q, s))).length} hold one`],
  ['2. the thought you used went once', used ? used === 1 : null, `${used} times in the conversation`],
  ['3. approved Memory is in the instructions once', first >= 0 ? held.every(n => n <= 1) : null, held.join(' ')],
  ['3. and never in the messages', ran ? !talk.some(q => has(said(q), MEMORY)) : null, `${talk.filter(q => has(said(q), MEMORY)).length} hold it`],
  ['3. withdrawn Memory left the instructions', first >= 0 && last < held.length - 1 ? true : first >= 0 ? false : null, `last seen in request ${last + 1} of ${held.length}`],
  ['3. a line never approved is in no request', ran ? !all.some(q => has(q, NEVER)) : null, `${all.filter(q => has(q, NEVER)).length} hold it`],
  ['5. Memory left active for the reopening is in the instructions once', kept.some(n => n) ? kept.every(n => n <= 1) : null, kept.join(' ')],
  // The side agent's own requests are named hook_prompt. With none of them there was no heads-up to deliver.
  ['4. a heads-up reached Claude, and none twice', !handed.length && !all.some(q => q.source === 'hook_prompt') ? undefined : handed.length ? new Set(handed).size === handed.length : null, `${handed.length} by the HUD, ${byHost} by Claude Code itself, ${all.filter(q => q.source === 'hook_prompt').length} side-agent requests`],
]
for (const [what, ok, why] of checks) console.log(`${ok === undefined ? 'NONE   ' : ok === null ? 'NOT RUN' : ok ? 'PASS   ' : 'FAIL   '} ${what} (${why})`)
process.exit(checks.every(c => c[1] || c[1] === undefined) ? 0 : 1)
