import { expect, mock, test } from 'claude-code/testing'

// What Claude reads: after a confirmed Send the approved lines join Claude
// Code's own `memory` section of the system prompt, on every request.

const NOW = Date.UTC(2026, 10, 13, 14, 2)
const hhmm = (ms: number) => new Date(ms).toTimeString().slice(0, 5)
const LINES = ['ship slice 1', 'probe step 2 decides']
const MEMORY = `Memory the operator approved at ${hhmm(NOW)}:\nship slice 1\nprobe step 2 decides`
const CORE = 'Contents of CLAUDE.md: run the tests before a commit.'

const pane = (placement: 'dock' | 'inline' = 'dock') => ({
  plugin: 'binnacle-hud', component: 'Pane', requestId: 'binnacle-hud', surface: 'terminal',
  viewport: { columns: 160, rows: 40, isFullscreen: true },
  props: {
    title: 'Binnacle', isFocused: true, bodyColumns: placement === 'dock' ? 46 : 90,
    placement, scroll: { offset: 0, bodyRows: 32 }, view: {},
  },
}) as const

type Store = Record<string, any>
type Opts = { answer?: string; deny?: string; turns?: number | 'fails' }

const start = async ($: any, on: any, store: Store, opts: Opts = {}) => {
  const versions: Record<string, number> = {}
  const invalidated: string[] = []
  on('command.register', () => ({ value: undefined }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.start', (_: unknown, e: { cwd: string }) => ({ cwd: e.cwd }))
  on('session.end', (_: unknown, e: { sessionId: string }) => ({ sessionId: e.sessionId }))
  on('state.get', (_: unknown, e: { key: string }) => ({ value: { value: store[e.key], version: versions[e.key] ?? 0 } }))
  on('state.set', (_: unknown, e: { key: string; value: unknown }) => {
    if (e.key === opts.deny) return { deny: 'policy says no' }
    store[e.key] = e.value
    versions[e.key] = (versions[e.key] ?? 0) + 1
    return { value: { isSet: true, version: versions[e.key] } }
  })
  on('session.turns', () => opts.turns === 'fails' ? { deny: 'no count' } : { value: opts.turns ?? 0 })
  on('prompt.submit', (_: unknown, e: { text: string }) => ({ text: e.text }))
  on('ui.focus', () => ({ value: {} }))
  on('ui.invalidate', (_: unknown, e: { event: string }) => { invalidated.push(e.event); return { value: undefined } })
  on('prompt.section', (_: unknown, e: { text: string | null }) => ({ text: e.text }))
  on('tool.call', (_: unknown, e: any) => ({ result: { answers: { [e.questions[0].question]: opts.answer ?? 'Send' } } }))
  const clock = mock.clock(on, { now: NOW })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  return { invalidated, clock }
}

const section = ($: any, text: string | null = CORE) => $.prompt.section({ name: 'memory', text })
const send = async ($: any) => { const ui = await $.ui.mount(pane()); await ui.press({ key: 'k-s' }); await ui.unmount() }
const shown = async ($: any, placement: 'dock' | 'inline' = 'dock') => {
  const ui = await $.ui.mount(pane(placement))
  const tree = await ui.drawn()
  await ui.unmount()
  return tree
}
const statusProps = async ($: any, words: string) => {
  const find = (n: any): any => n?.type === 'Text' && typeof n.children?.[0] === 'string' && n.children[0].startsWith(words) ? n
    : (Array.isArray(n?.children) ? n.children : []).map(find).find(Boolean)
  return find(await shown($))?.props
}

test('before any Send, the memory section is the engine\'s own and keeps the cache', async ($, on) => {
  await start($, on, { memory: LINES })
  expect(await section($)).toEqual({ text: CORE })
  expect(await section($, null)).toEqual({ text: null })
})

test('a confirmed Send adds the lines after the engine\'s text and asks the next turn for them', async ($, on) => {
  const s = await start($, on, { memory: LINES })
  await send($)
  expect(await section($)).toEqual({ text: `${CORE}\n\n${MEMORY}`, breakPromptCache: true })
  expect(await section($, null)).toEqual({ text: MEMORY, breakPromptCache: true })
  expect(s.invalidated).toEqual(['prompt.section'])
  expect(JSON.stringify(await shown($))).toContain(`In Claude's instructions since ${hhmm(NOW)}.`)
})

test('a Send leaves every other section of the prompt as the engine wrote it', async ($, on) => {
  await start($, on, { memory: LINES })
  await send($)
  expect(await $.prompt.section({ name: 'env_info_simple', text: 'Platform: win32' })).toEqual({ text: 'Platform: win32' })
})

test('Send answered Not now leaves Claude\'s prompt alone', async ($, on) => {
  const s = await start($, on, { memory: LINES }, { answer: 'Not now' })
  await send($)
  expect(await section($)).toEqual({ text: CORE })
  expect(s.invalidated).toEqual([])
})

test('an edit after Send keeps the sent version until the next Send', async ($, on) => {
  const store: Store = { memory: LINES }
  const s = await start($, on, store)
  await send($)
  store.memory = [...LINES, 'added later']
  expect((await section($)).text).toBe(`${CORE}\n\n${MEMORY}`)
  expect(JSON.stringify(await shown($))).toContain(`Changed since Send. Claude has the ${hhmm(NOW)} version.`)
  await send($)
  expect((await section($)).text).toBe(`${CORE}\n\n${MEMORY}\nadded later`)
  expect(s.invalidated).toEqual(['prompt.section', 'prompt.section'])
})

test('a Send whose snapshot write is refused gives Claude nothing and says why', async ($, on) => {
  const s = await start($, on, { memory: LINES }, { deny: 'approved' })
  await send($)
  expect(await section($)).toEqual({ text: CORE })
  expect(s.invalidated).toEqual([])
  const text = JSON.stringify(await shown($))
  expect(text).toContain('Not sent.')
  expect(text).toContain('policy says no')
})

test('the collapsed strip says a refused Send was not sent, with the reason', { options: { narrow: 'strip' } }, async ($, on) => {
  await start($, on, { memory: LINES }, { deny: 'approved' })
  await send($)
  expect(JSON.stringify(await shown($, 'inline'))).toMatch(/memory Not sent\. [^"]*policy says no/)
})

// 4.1.1 stored `view.unrecorded`; main's unreleased compaction code stored
// `attached` and drew Watch at expand 2. None of it may break the pane.
test('state an earlier version stored draws, and its Send still reaches Claude', { options: { narrow: 'strip' } }, async ($, on) => {
  await start($, on, {
    memory: LINES,
    approved: { lines: LINES, at: NOW },
    attached: { at: NOW, approvedAt: NOW, text: MEMORY, state: 'checking' },
    view: { ring: 2, expand: 2, failed: '', unrecorded: NOW },
  })
  expect(JSON.stringify(await shown($))).toContain(PENDING)
  const strip = JSON.stringify(await shown($, 'inline'))
  expect(strip).toContain('"Log"')
  expect(strip).not.toContain('could not record')
  expect((await section($)).text).toBe(`${CORE}\n\n${MEMORY}`)
  expect(JSON.stringify(await shown($))).toContain(`In Claude's instructions since ${hhmm(NOW)}.`)
})

test('an old expand of 3, the Log under Watch, draws the strip collapsed', { options: { narrow: 'strip' } }, async ($, on) => {
  await start($, on, { memory: LINES, view: { ring: 0, expand: 3, failed: '' } })
  const strip = JSON.stringify(await shown($, 'inline'))
  expect(strip).not.toContain('"Log"')
  expect(strip).not.toContain('"Memory"')
})

// The status says Claude has a Send only once the memory section carried it.
const PENDING = `Sent at ${hhmm(NOW)}. Not yet in Claude's instructions.`
const EARLIER = NOW - 3_600_000

test('after a Send and before the memory section is asked for, the status is pending and quiet', async ($, on) => {
  await start($, on, { memory: LINES })
  await send($)
  const text = JSON.stringify(await shown($))
  expect(text).toContain(PENDING)
  expect(text).not.toContain("In Claude's instructions since")
  const props = await statusProps($, 'Sent at')
  expect(props.color).toBeUndefined()
  expect(props.dimColor).toBe(true)
})

test('the status says In Claude\'s instructions from the time the section first carried the Send', async ($, on) => {
  const store: Store = { memory: LINES, approved: { lines: LINES, at: EARLIER } }
  const s = await start($, on, store)
  await section($)
  expect(store.delivered).toEqual({ at: EARLIER, since: NOW })
  await s.clock.advance(60_000)
  await section($)
  expect(store.delivered).toEqual({ at: EARLIER, since: NOW })
  const text = JSON.stringify(await shown($))
  expect(text).toContain(`In Claude's instructions since ${hhmm(NOW)}.`)
  expect(text).not.toContain('Not yet')
})

test('a section that is never asked for, as when it is renamed or dropped, leaves the status pending', async ($, on) => {
  await start($, on, { memory: LINES })
  await send($)
  await $.prompt.section({ name: 'env_info_simple', text: 'Platform: win32' })
  await $.prompt.section({ name: 'memories', text: CORE })
  expect(JSON.stringify(await shown($))).toContain(PENDING)
})

test('a new Send is pending although an earlier Send reached Claude', async ($, on) => {
  const store: Store = { memory: [...LINES, 'added later'], approved: { lines: LINES, at: EARLIER }, delivered: { at: EARLIER, since: EARLIER } }
  await start($, on, store)
  expect(JSON.stringify(await shown($))).toContain(`Changed since Send. Claude has the ${hhmm(EARLIER)} version.`)
  await send($)
  expect(JSON.stringify(await shown($))).toContain(`Sent at ${hhmm(NOW)}. Not yet in Claude's instructions.`)
})

test('lines changed after a Send that has not reached Claude say so', async ($, on) => {
  await start($, on, { memory: [...LINES, 'added later'], approved: { lines: LINES, at: EARLIER } })
  expect(JSON.stringify(await shown($))).toContain(`Changed since Send. The ${hhmm(EARLIER)} version is not yet in Claude's instructions.`)
})

test('a refused delivery record still gives Claude the lines and leaves the status pending', async ($, on) => {
  await start($, on, { memory: LINES }, { deny: 'delivered' })
  await send($)
  expect(await section($)).toEqual({ text: `${CORE}\n\n${MEMORY}`, breakPromptCache: true })
  expect(JSON.stringify(await shown($))).toContain(PENDING)
})

test('a late section ask for an older Send does not replace the record of a newer one', async ($, on) => {
  const newer = { at: NOW + 60_000, since: NOW + 60_000 }
  const store: Store = { memory: LINES, approved: { lines: LINES, at: NOW }, delivered: newer }
  await start($, on, store)
  await section($)
  expect(store.delivered).toEqual(newer)
})

test('lines changed after a Send Claude has are drawn in the board\'s light', async ($, on) => {
  await start($, on, { approved: { lines: LINES, at: NOW }, delivered: { at: NOW, since: NOW }, memory: [...LINES, 'added later'] })
  expect((await statusProps($, 'Changed since Send.')).color).toBe('#e2e0ae')
})

test('Not sent is drawn quietly', async ($, on) => {
  await start($, on, { memory: ['never sent'] })
  const props = await statusProps($, 'Not sent.')
  expect(props.color).toBeUndefined()
  expect(props.dimColor).toBe(true)
})

test('a Send Claude has is drawn in the success colour', async ($, on) => {
  await start($, on, { approved: { lines: LINES, at: NOW }, delivered: { at: NOW, since: NOW }, memory: LINES, view: { ring: 2, expand: 0, failed: '' } })
  expect((await statusProps($, "In Claude's instructions")).color).toBe('success')
  const text = JSON.stringify(await shown($))
  expect(text).toContain('"k-1"')
  expect(text).not.toContain('"k-s"')
})

test('lines changed since Send are drawn in the board\'s light, not the success colour', async ($, on) => {
  await start($, on, { approved: { lines: LINES, at: NOW }, memory: [...LINES, 'added later'] })
  expect((await statusProps($, 'Changed since Send.')).color).toBe('#e2e0ae')
})

for (const answer of ['Withdraw', 'Not now']) {
  test(`withdraw answered ${answer} preserves the host section and draft`, async ($, on) => {
    const store: Store = { memory: ['new draft'], approved: { lines: LINES, at: NOW } }
    const run = await start($, on, store, { answer })
    const ui = await $.ui.mount(pane())
    await ui.press({ key: 'k-w' })
    const result = await section($)
    expect(result).toEqual({ text: answer === 'Withdraw' ? CORE : CORE + '\n\n' + MEMORY, breakPromptCache: true })
    expect(run.invalidated).toEqual(answer === 'Withdraw' ? ['prompt.section'] : [])
  })
}

// A resumed session can keep sending the Memory it recorded, whatever this mod answers, and its mod state starts
// empty (live, 2.1.332, 2026-11-29: a new process and /resume in one process).
const UNSEEN = "Can't confirm Memory."
const CLAIMS = ['Not sent.', "In Claude's instructions since", 'Not yet in', 'Withdrawn from', 'Claude has the']
const claimsNothing = (text: string) => {
  expect(text).toContain(UNSEEN)
  for (const claim of CLAIMS) expect(text).not.toContain(claim)
}

for (const turns of [2, 'fails'] as const) {
  test(`a session the HUD did not see start claims nothing about Memory (turns: ${turns})`, async ($, on) => {
    await start($, on, {}, { turns })
    claimsNothing(JSON.stringify(await shown($)))
  })
}

test('a Send and a withdrawal in a resumed session are saved, and neither is called delivered', async ($, on) => {
  const store: Store = { memory: LINES }
  const opts: Opts = { turns: 2 }
  await start($, on, store, opts)
  await send($)
  expect(await section($)).toEqual({ text: `${CORE}\n\n${MEMORY}`, breakPromptCache: true })
  const sent = JSON.stringify(await shown($))
  claimsNothing(sent)
  expect(sent).toContain(`Send saved at ${hhmm(NOW)}. ${UNSEEN}`)
  expect((await statusProps($, 'Send saved')).color).toBe('#d0493a')
  opts.answer = 'Withdraw'
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-w' })
  await ui.unmount()
  await section($)
  const withdrawn = JSON.stringify(await shown($))
  claimsNothing(withdrawn)
  expect(withdrawn).toContain(`Withdrawal saved. ${UNSEEN}`)
})

test('the strip in a resumed session claims nothing about Memory', { options: { narrow: 'strip' } }, async ($, on) => {
  await start($, on, {}, { turns: 2 })
  claimsNothing(JSON.stringify(await shown($, 'inline')))
})

test('a refused Send in a resumed session keeps the warning beside the reason', async ($, on) => {
  await start($, on, { memory: LINES }, { turns: 2, deny: 'approved' })
  await send($)
  const text = JSON.stringify(await shown($))
  expect(text).toContain('policy says no')
  expect(text).toContain(UNSEEN)
})

test('a session seen from its start keeps its status after prompts', async ($, on) => {
  const opts: Opts = { turns: 0 }
  await start($, on, { memory: LINES }, opts)
  await send($)
  await section($)
  opts.turns = 3
  const text = JSON.stringify(await shown($))
  expect(text).toContain(`In Claude's instructions since ${hhmm(NOW)}.`)
  expect(text).not.toContain(UNSEEN)
})

// /clear and /resume start another session in one process, with empty mod state and no session.start. The
// prompt count is not 0 after /clear (live, 2.1.332, 2026-11-29), so the reason the last session ended decides.
test('after /clear the first prompt records the new session, and an in-process /resume does not', async ($, on) => {
  const store: Store = {}
  const opts: Opts = { turns: 0 }
  await start($, on, store, opts)
  const swap = async (reason: 'clear' | 'resume') => {
    await $.session.end({ reason, sessionId: 's', resume: { id: 's' } } as never)
    for (const key of Object.keys(store)) delete store[key]
  }
  opts.turns = 1
  await swap('clear')
  expect(JSON.stringify(await shown($))).not.toContain(UNSEEN)
  await $.prompt.submit({ text: 'hello', wait: false, origin: { kind: 'composer' } })
  expect(store.fromStart).toBe(true)
  await swap('resume')
  await $.prompt.submit({ text: 'hello again', wait: false, origin: { kind: 'composer' } })
  claimsNothing(JSON.stringify(await shown($)))
})

// /branch also empties mod state, and no reason for it is listed for session.end (2.1.332 types).
test('a /clear does not vouch for a session branched from it after its first prompt', async ($, on) => {
  const store: Store = {}
  const opts: Opts = { turns: 1 }
  await start($, on, store, opts)
  await $.session.end({ reason: 'clear', sessionId: 's', resume: { id: 's' } } as never)
  await $.prompt.submit({ text: 'hello', wait: false, origin: { kind: 'composer' } })
  expect(store.fromStart).toBe(true)
  for (const key of Object.keys(store)) delete store[key]
  claimsNothing(JSON.stringify(await shown($)))
})

test('/clear then /resume with no prompt between claims nothing', async ($, on) => {
  const store: Store = {}
  const opts: Opts = { turns: 0 }
  await start($, on, store, opts)
  opts.turns = 2
  await $.session.end({ reason: 'clear', sessionId: 's', resume: { id: 's' } } as never)
  for (const key of Object.keys(store)) delete store[key]
  await $.session.end({ reason: 'resume', sessionId: 's', resume: { id: 's' } } as never)
  claimsNothing(JSON.stringify(await shown($)))
})

test('a line approved before this version reaches Claude without its hidden characters', async ($, on) => {
  await start($, on, { approved: { lines: ['ship\u{e0141}\u200b it'], at: NOW } })
  expect((await section($)).text).toMatch(/:\nship it(\n|$)/)
})
