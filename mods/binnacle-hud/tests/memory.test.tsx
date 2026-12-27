import { expect, mock, test } from 'claude-code/testing'

import { visible } from '../hooks/register'

// Memory: the draft and the approved snapshot are two values, and only a
// confirmed Send gives Claude the lines. Claude reads the snapshot.

const NOW = Date.UTC(2026, 10, 9, 14, 2)
const hhmm = (ms: number) => new Date(ms).toTimeString().slice(0, 5)

const pane = (placement: 'dock' | 'inline' = 'dock') => ({
  plugin: 'binnacle-hud', component: 'Pane', requestId: 'binnacle-hud', surface: 'terminal',
  viewport: { columns: 160, rows: 40, isFullscreen: true },
  props: {
    title: 'Binnacle', isFocused: true, bodyColumns: placement === 'dock' ? 46 : 90,
    placement, scroll: { offset: 0, bodyRows: 32 }, view: {},
  },
}) as const

type Store = Record<string, any>
type Ask = (question: string) => string | Promise<string>

const start = async ($: any, on: any, store: Store, ask: Ask = () => 'Send', asked: string[] = [], refusal = '') => {
  const versions: Record<string, number> = {}
  on('command.register', () => ({ value: undefined }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.turns', () => ({ value: 0 }))
  on('session.start', (_: unknown, e: { cwd: string }) => ({ cwd: e.cwd }))
  on('state.get', (_: unknown, e: { key: string }) => ({ value: { value: store[e.key], version: versions[e.key] ?? 0 } }))
  on('state.set', (_: unknown, e: { key: string; value: unknown }) => {
    if (refusal && e.key === 'approved') return { deny: refusal }
    store[e.key] = e.value
    versions[e.key] = (versions[e.key] ?? 0) + 1
    return { value: { isSet: true, version: versions[e.key] } }
  })
  on('ui.focus', () => ({ value: {} }))
  on('tool.call', async (_: unknown, e: any) => {
    const question = e.questions[0].question
    asked.push(question)
    return { result: { answers: { [question]: await ask(question) } } }
  })
  mock.clock(on, { now: NOW })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
}

const shown = async (ui: any) => JSON.stringify(await ui.drawn())
// The kit redraws on its own state, not on this file's store, so a test
// reads a change by drawing the pane again.
const redraw = async ($: any, ui: any, placement: 'dock' | 'inline' = 'dock') => { await ui.unmount(); return $.ui.mount(pane(placement)) }
// Lets a held press reach the question before the test answers it.
const until = async (ui: any, ok: () => boolean) => { for (let i = 0; i < 50 && !ok(); i++) await ui.drawn() }

for (const answer of ['Not now', 'yes please']) {
  test(`Send answered "${answer}" approves nothing`, async ($, on) => {
    const store: Store = { memory: ['ship slice 1', 'probe step 2 decides'] }
    await start($, on, store, () => answer)
    const ui = await $.ui.mount(pane())
    await ui.press({ key: 'k-s' })
    expect(store.approved ?? null).toBeNull()
    expect(await shown(ui)).toContain('Draft, not sent')
  })
}

test('Send and yes approves exactly the draft lines, and adds no conversation row', async ($, on) => {
  const store: Store = { memory: ['ship slice 1', 'probe step 2 decides'] }
  const session = mock.session(on)
  const asked: string[] = []
  await start($, on, store, () => 'Send', asked)
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-s' })
  expect(asked[0]).toContain('ship slice 1')
  expect(session.appended()).toHaveLength(0)
  expect(store.approved).toEqual({ lines: ['ship slice 1', 'probe step 2 decides'], at: NOW })
  expect(await shown(await redraw($, ui))).toContain('Approved · applies on your next message')
})

test('an edit after Send leaves the approved snapshot and says the lines changed', async ($, on) => {
  const store: Store = { memory: ['ship slice 1', 'probe step 2 decides'] }
  await start($, on, store)
  let ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-s' })
  ui = await redraw($, ui)
  await ui.press({ key: 'k-1' })
  store.typed = 'model slice 2 first'
  ui = await redraw($, ui)
  await ui.press({ key: 'k-a' })
  expect(store.memory.map((e: any) => e.text)).toEqual(['probe step 2 decides', 'model slice 2 first'])
  expect(store.approved).toEqual({ lines: ['ship slice 1', 'probe step 2 decides'], at: NOW })
  expect(await shown(await redraw($, ui))).toMatch(/Approved · applies on your next message.*Your unsent draft/)
})

test('an edit during the confirmation does not change what is sent', async ($, on) => {
  const store: Store = { memory: ['ship slice 1'] }
  const asked: string[] = []
  let release = (_: string) => {}
  await start($, on, store, () => new Promise<string>(r => { release = r }), asked)
  const ui = await $.ui.mount(pane())
  const sending = ui.press({ key: 'k-s' })
  await until(ui, () => asked.length > 0)
  expect(asked[0]).toContain('- ship slice 1')
  store.memory = ['ship slice 1', 'added while asked']
  release('Send')
  await sending
  expect(store.approved).toEqual({ lines: ['ship slice 1'], at: NOW })
  expect(await shown(await redraw($, ui))).toContain('Your unsent draft')
})

test('a second Send while the confirmation is open asks nothing more', async ($, on) => {
  const store: Store = { memory: ['ship slice 1'] }
  const asked: string[] = []
  const releases: ((answer: string) => void)[] = []
  await start($, on, store, () => new Promise<string>(r => { releases.push(r) }), asked)
  const ui = await $.ui.mount(pane())
  const first = ui.press({ key: 'k-s' })
  await until(ui, () => asked.length > 0)
  const second = ui.press({ key: 'k-s' })
  await until(ui, () => asked.length > 1)
  releases.forEach(release => release('Send'))
  await Promise.all([first, second])
  expect(asked).toHaveLength(1)
  expect(store.approved).toEqual({ lines: ['ship slice 1'], at: NOW })
})

test('a refused Send keeps the earlier snapshot and says why in words', async ($, on) => {
  const earlier = { lines: ['ship slice 1'], at: NOW - 3_600_000 }
  const store: Store = { memory: ['ship slice 1', 'new line'], approved: earlier }
  await start($, on, store, () => 'Send', [], 'policy says no')
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-s' })
  expect(store.approved).toEqual(earlier)
  const text = await shown(await redraw($, ui))
  expect(text).toContain('policy says no')
  expect(text).toMatch(/Approved · applies on your next message.*Your unsent draft/)
})

test('a refused Send with nothing approved before approves nothing', async ($, on) => {
  const store: Store = { memory: ['ship slice 1'] }
  await start($, on, store, () => 'Send', [], 'policy says no')
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-s' })
  expect(store.approved ?? null).toBeNull()
  expect(await shown(await redraw($, ui))).toContain('policy says no')
})

test('a Log keep never touches Memory', async ($, on) => {
  const approved = { lines: ['ship slice 1'], at: NOW }
  const store: Store = { memory: ['ship slice 1'], approved }
  await start($, on, store)
  const memory = store.memory
  await $.ui.mount(pane())
  await $.ui.input({ plugin: 'binnacle-hud', key: 'thought', text: 'call the venue' })
  expect(store.log.map((t: { text: string }) => t.text)).toEqual(['call the venue'])
  expect(store.memory).toEqual(memory)
  expect(store.approved).toEqual(approved)
})

test('a draft nobody sent reads Draft, not sent, and the strip says it in words too', { options: { narrow: 'strip' } }, async ($, on) => {
  await start($, on, { memory: ['ship slice 1'] })
  expect(await shown(await $.ui.mount(pane('inline')))).toContain('Memory: Draft, not sent')
})

test('a is offered only with text in the field, and adds it as a line', async ($, on) => {
  const store: Store = { memory: [] }
  await start($, on, store)
  const ui = await $.ui.mount(pane())
  expect(await ui.find({ key: 'k-a' })).toBeUndefined()
  await ui.unmount()
  store.typed = 'ship slice 1'
  const again = await $.ui.mount(pane())
  await again.press({ key: 'k-a' })
  expect(store.memory.map((e: any) => e.text)).toEqual(['ship slice 1'])
  expect(store.typed).toBe('')
})

// Enter keeps a thought in the Log, so a Memory line typed by habit lands
// there. p copies the newest Log thought into Memory, so nothing is retyped.
const thought = (text: string) => ({ text, at: '2026-11-09T14:00:00.000Z', from: 'terminal' })

test('p copies the newest Log thought into Memory and keeps it in the Log', async ($, on) => {
  const store: Store = { memory: [], log: [thought('older'), thought('ship slice 1')], typed: '' }
  await start($, on, store)
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-p' })
  expect(store.memory.map((e: any) => e.text)).toEqual(['ship slice 1'])
  expect(store.log.map((t: any) => t.text)).toEqual(['older', 'ship slice 1'])
  expect(store.approved).toBeUndefined()
})

test('p is not offered when the newest Log thought is already a Memory line', async ($, on) => {
  const store: Store = { memory: ['ship slice 1'], log: [thought('ship slice 1')], typed: '' }
  await start($, on, store)
  const ui = await $.ui.mount(pane())
  expect(await shown(ui)).not.toContain('"k-p"')
})


test('two approvals in the same clock tick cannot share a delivery receipt', async ($, on) => {
  const store: Store = { memory: ['new'], approved: { lines: ['old'], at: NOW }, delivered: { at: NOW, since: NOW } }
  await start($, on, store)
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-s' })
  expect(store.approved.at).toBeGreaterThan(store.delivered.at)
  expect(await shown(await redraw($, ui))).toContain('Approved · applies on your next message')
})

test('withdraw clears only HUD instructions and keeps the working draft', async ($, on) => {
  const store: Store = { approved: { at: NOW - 1, lines: ['approved wording'] }, memory: ['later draft'] }
  const asked: string[] = []
  await start($, on, store, () => 'Withdraw Memory', asked)
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-w' })
  expect(asked[0]).toContain('approved wording')
  expect(store.approved.lines).toEqual([])
  expect(store.memory.map((r: any) => r.text)).toEqual(['later draft'])
})

test('editing an older Log thought leaves the original and approves only the edited wording', async ($, on) => {
  const store: Store = {}
  await start($, on, store)
  let ui = await $.ui.mount(pane())
  for (const text of ['original thought', 'newer thought']) {
    await ui.input({ key: 'thought', text })
    ui = await redraw($, ui)
  }
  await ui.press({ key: 'k-l' })
  ui = await redraw($, ui)
  await ui.press({ key: 'k-k' })
  ui = await redraw($, ui)
  await ui.press({ key: 'k-e' })
  expect(store.typed).toBe('original thought')
  ui = await redraw($, ui)
  await ui.input({ key: 'thought', text: 'edited instruction', kind: 'change' })
  ui = await redraw($, ui)
  await ui.press({ key: 'k-a' })
  expect(store.approved ?? null).toBeNull()
  ui = await redraw($, ui)
  await ui.press({ key: 'k-s' })
  expect(store.approved.lines).toEqual(['edited instruction'])
  expect(store.log.map((row: any) => row.text)).toEqual(['original thought', 'newer thought'])
})

for (const memory of [['approved wording'], ['later draft']]) {
  test(`a refused withdrawal stays on screen as not withdrawn, with the draft ${memory[0]}`, async ($, on) => {
    const toasts: string[] = []
    on('ui.toast', (_: unknown, e: { text: string }) => { toasts.push(e.text); return { value: undefined } })
    const store: Store = { approved: { at: NOW, lines: ['approved wording'] }, delivered: { at: NOW, since: NOW }, memory }
    await start($, on, store, () => 'Withdraw Memory', [], 'policy says no')
    let ui = await $.ui.mount(pane())
    await ui.press({ key: 'k-w' })
    expect(store.approved.lines).toEqual(['approved wording'])
    ui = await redraw($, ui)
    const text = await shown(ui)
    expect(text).toMatch(/"Not withdrawn"[^●]*"\. binnacle-hud: \$\.state\.set: policy says no/)
    expect(text).not.toContain('"Not sent"')
    expect(text).toContain(memory[0] === 'approved wording' ? 'Active in Claude since' : 'Your unsent draft')
    expect(toasts).toEqual([])
    store.approved = { at: NOW + 1, lines: ['a newer Send'] }
    expect(await shown(await redraw($, ui))).not.toContain('"Not withdrawn"')
  })
}

test('the strip says a refused withdrawal was not withdrawn', { options: { narrow: 'strip' } }, async ($, on) => {
  const store: Store = { approved: { at: NOW, lines: ['a'] }, memory: ['a'], view: { ring: 2, expand: 0, failed: 'policy says no', refusedLines: ['a'], refusedWithdraw: true } }
  await start($, on, store)
  expect(await shown(await $.ui.mount(pane('inline')))).toContain('Memory: Not withdrawn. policy says no')
})

test('a Send refused after a refused withdrawal says not sent', async ($, on) => {
  const store: Store = { approved: { at: NOW, lines: ['a'] }, memory: ['b'], view: { ring: 2, expand: 0, failed: 'old', refusedLines: ['a'], refusedWithdraw: true } }
  await start($, on, store, () => 'Send', [], 'policy says no')
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-s' })
  const text = await shown(await redraw($, ui))
  expect(text).toMatch(/"Not sent"[^●]*"\. binnacle-hud: \$\.state\.set: policy says no/)
  expect(text).not.toContain('"Not withdrawn"')
})

test('a withdrawal reads as waiting, then as withdrawn, and the draft can be sent again', async ($, on) => {
  const store: Store = { approved: { at: NOW, lines: [] }, memory: ['later draft'] }
  on('prompt.section', (_: unknown, e: { text: string | null }) => ({ text: e.text }))
  await start($, on, store)
  let ui = await $.ui.mount(pane())
  expect(await shown(ui)).toContain('It never became active in Claude.')
  expect(await shown(ui)).toMatch(/Your unsent draft.*later draft/)
  expect(await ui.find({ key: 'k-s' })).toBeDefined()
  await $.prompt.section({ name: 'memory', text: 'the engine text' })
  ui = await redraw($, ui)
  expect(await shown(ui)).toContain("No longer in Claude's instructions.")
})

test('the approved snapshot is drawn only beside a draft that differs from it', async ($, on) => {
  const store: Store = { approved: { at: NOW, lines: ['approved wording'] }, memory: ['later draft'] }
  await start($, on, store)
  const ui = await $.ui.mount(pane())
  expect(await shown(ui)).toMatch(/Approved · applies on your next message.*approved wording.*Your unsent draft.*later draft/)
  store.memory = ['approved wording']
  expect(await shown(await redraw($, ui))).not.toContain('Your unsent draft')
})

test('withdraw works with an empty draft, and its question says the draft stays', async ($, on) => {
  const store: Store = { approved: { at: NOW - 1, lines: ['approved wording'] }, memory: [] }
  const asked: string[] = []
  await start($, on, store, () => 'Withdraw Memory', asked)
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-w' })
  expect(asked).toEqual(['Take these instructions away from Claude, starting with your next message?\n- approved wording\n\nYour Log, your draft and what was already said in this conversation stay.'])
  expect(store.approved.lines).toEqual([])
})

test('a withdraw pressed after Memory was already withdrawn asks nothing', async ($, on) => {
  const store: Store = { approved: { at: NOW - 1, lines: ['approved wording'] }, memory: [] }
  const asked: string[] = []
  await start($, on, store, () => 'Withdraw Memory', asked)
  const ui = await $.ui.mount(pane())
  store.approved = { at: NOW, lines: [] }
  await ui.press({ key: 'k-w' })
  expect(asked).toEqual([])
  expect(store.approved).toEqual({ at: NOW, lines: [] })
})

test('a withdrawal that was saved leaves no refusal beside the same lines sent again', async ($, on) => {
  const store: Store = { approved: { at: NOW, lines: ['a'] }, memory: ['a'], view: { ring: 2, expand: 0, failed: '', refusedLines: ['a'], refusedWithdraw: true } }
  await start($, on, store)
  expect(await shown(await $.ui.mount(pane()))).not.toContain('"Not withdrawn"')
})

test('the strip offers withdraw only while Memory is open', { options: { narrow: 'strip' } }, async ($, on) => {
  const store: Store = { approved: { at: NOW, lines: ['a'] }, memory: ['a'], view: { ring: 2, expand: 0, failed: '' } }
  await start($, on, store)
  const ui = await $.ui.mount(pane('inline'))
  expect(await ui.find({ key: 'k-w' })).toBeUndefined()
  store.view = { ring: 2, expand: 1, failed: '' }
  expect(await (await redraw($, ui, 'inline')).find({ key: 'k-w' })).toBeDefined()
})

const copyable = { typed: '', view: { ring: 2, expand: 2, failed: '' } }
for (const [label, change, isFocused, offered] of [
  ['an open Log and an empty field', {}, true, true],
  ['no focus', {}, false, false],
  ['a closed Log', { view: { ring: 2, expand: 0, failed: '' } }, true, false],
  ['text in the field', { typed: 'typing' }, true, false],
] as const) {
  test(`edit copy with ${label} is ${offered ? 'offered' : 'not offered'}`, async ($, on) => {
    await start($, on, { log: [thought('kept')], ...copyable, ...change })
    const ui = await $.ui.mount({ ...pane(), props: { ...pane().props, isFocused } })
    expect((await shown(ui)).includes('"k-e"')).toBe(offered)
  })
}

// Consent: the person approves the lines the question shows, so Claude must get those and no other text.
const HIDDEN_KINDS: Record<string, string> = {
  control: '\u0007\u001b\u007f\u0085', format: '\u200b\u200d\u2060\ufeff\u00ad\u202e\u2066', tag: String.fromCodePoint(0xe0041, 0xe007f),
  selector: '\ufe0f' + String.fromCodePoint(0xe0141, 0xe01ef), filler: '\u115f\u3164\uffa0\u034f\u17b4', braille: '\u2800',
  separator: '\u2028\u2029', private: '\ue000' + String.fromCodePoint(0xf0041, 0x10fffd), unassigned: '\u0378' + String.fromCodePoint(0xe0fff), surrogate: '\ud800',
}
for (const [kind, hidden] of Object.entries({ ...HIDDEN_KINDS, 'every kind': Object.values(HIDDEN_KINDS).join('x'), 'odd spaces': '\u00a0\u2003\u3000' })) {
  test(`Claude gets exactly the Memory lines the question showed: ${kind}`, async ($, on) => {
    // One line drafted by an older version, one by this one.
    const store: Store = { memory: [`ship${hidden} it`, { id: 'b', text: `then${hidden} rest` }] }
    const asked: string[] = []
    await start($, on, store, () => 'Send', asked)
    const ui = await $.ui.mount(pane())
    await ui.press({ key: 'k-s' })
    const seen = asked[0]!.split('\n').filter(l => l.startsWith('- ')).map(l => l.slice(2))
    expect(seen.length).toBe(2)
    expect(store.approved.lines).toEqual(seen)
    expect(/[\p{C}\p{Default_Ignorable_Code_Point}\p{Zl}\p{Zp}\u2800]|[^\S ]/u.test(seen.join(''))).toBe(false)
  })
}

test('Memory keeps what a person can read: new lines, tabs, accents, other scripts and emoji', () => {
  const text = 'caf\u00e9\n\t\u4f60\u597d  e\u0301 \u{1f600}'
  expect(visible(text)).toBe(text)
})

test('a pasted line and a thought are drafted without their hidden characters, and one that is only hidden is not drafted', async ($, on) => {
  const hidden = '\u{e0141}\u200b\u3164'
  const store: Store = { memory: [], log: [thought(`thought${hidden}`)], typed: '' }
  await start($, on, store)
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-p' })
  let again = await redraw($, ui)
  expect(await again.find({ key: 'k-p' })).toBeUndefined()
  for (const text of [`pasted${hidden}`, hidden]) {
    store.typed = text
    again = await redraw($, again)
    await again.press({ key: 'k-a' }).catch(() => undefined)
  }
  expect(store.memory.map((l: any) => l.text)).toEqual(['thought', 'pasted'])
})
