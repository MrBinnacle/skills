import { expect, mock, test } from 'claude-code/testing'

// The heads-up path against the side agent's own store writes: what its counters see once the mod gave Claude a
// note, the note list's cap, a receipt whose write failed, a resumed session's old offer, and a long line.

const NOW = Date.UTC(2026, 10, 23, 14, 2)
const SIDE = 'cc-plugin-you-should-know'
const SESSION = 'this-session'
const keyOf = (n: number) => `00000000-0000-4000-8000-${n.toString(16).padStart(12, '0')}`

// `/raise <json>` makes the side agent's writes in order, each `{ key, value }`, as its binary does.
const sideAgent = { name: SIDE, tier: 'builtin' as const, register: (on: any) => {
  on('command.run', { command: 'raise' }, async ($: any, e: { args: string }) => {
    for (const w of JSON.parse(e.args)) await $.store.set(w.key, w.value)
    return { text: '' }
  })
} }
const AGENT = { plugins: [sideAgent] }
const writes = ($: any, list: { key: string; value: unknown }[]) => $.command.run({ command: 'raise', origin: { kind: 'composer' },
  presentation: { isFullscreen: true, columns: 160 }, args: JSON.stringify(list) })
const offer = (n: number, line: string, shownAt: number | undefined = Date.now()) =>
  ({ key: 'sessions', value: [{ id: SESSION, offeredTurn: keyOf(n), tag: 'Heads up', view: { kind: 'offer', line, explanation: '', shownAt } }] })
const raise = ($: any, n: number, line: string, shownAt?: number) => writes($, [offer(n, line, shownAt)])
// The side agent's ignore path (2.1.332): the view cleared under the same turn id, the count up, the skip set from it.
const ignored = ($: any, n: number, count: number, skip: number) => writes($, [
  { key: 'sessions', value: [{ id: SESSION, offeredTurn: keyOf(n), tag: 'Heads up' }] },
  { key: 'typedPastInARow', value: count },
  { key: 'looksToSkip', value: skip },
])
const listed = (key: number, line: string, how: string) => ({ key: keyOf(key), line, explanation: '', at: NOW, how })

type Opts = { refuseNotes?: number; dropOwnTurn?: boolean; unreadable?: string[] }
const start = async ($: any, on: any, store: Record<string, any> = {}, opts: Opts = {}) => {
  const w = { store, sent: [] as string[], carried: [] as string[][], side: {} as Record<string, unknown> }
  const versions: Record<string, number> = {}
  let refuse = opts.refuseNotes ?? 0
  on('ui.invalidate', () => ({ value: undefined }))
  on('command.register', () => ({ value: undefined }))
  on('command.run', () => ({ text: '' }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('ui.focus', () => ({ value: {} }))
  on('session.start', (_: unknown, e: { cwd: string }) => ({ cwd: e.cwd }))
  on('session.id', () => ({ value: SESSION }))
  // What reaches the side agent's store file.
  on('store.set', (_: unknown, e: { key: string; value: unknown }) => { w.side[e.key] = e.value; return { value: undefined } })
  on('store.get', () => ({ value: undefined }))
  on('state.get', (_: unknown, e: { key: string }) => opts.unreadable?.includes(e.key) ? { deny: 'unreadable' } : ({ value: { value: store[e.key], version: versions[e.key] ?? 0 } }))
  on('state.set', (_: unknown, e: { key: string; value: unknown; ifVersion?: number }) => {
    // Refuses the next `refuseNotes` writes of `notes` that come after the first.
    if (e.key === 'notes' && store.notes?.list?.length && refuse > 0) { refuse--; return { deny: 'disk full' } }
    if (e.ifVersion !== undefined && e.ifVersion !== (versions[e.key] ?? 0)) return { value: { isSet: false, version: versions[e.key] ?? 0 } }
    store[e.key] = e.value
    versions[e.key] = (versions[e.key] ?? 0) + 1
    return { value: { isSet: true, version: versions[e.key] } }
  })
  on('prompt.submit', async (_: unknown, e: any) => {
    if (e.origin?.kind === 'plugin') { w.sent.push(e.text); return opts.dropOwnTurn ? { drop: 'refused here' } : { text: e.text } }
    w.carried.push([...(e.context ?? [])])
    return { text: e.text }
  })
  on('ui.render', { component: 'AbovePromptList' }, (_: unknown, e: any) => ({ type: 'Box', props: {}, children: e.props.rows.map((r: any) => r.plugin) }))
  mock.clock(on, { now: NOW })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  return w
}
const settle = async ($: any) => {
  const ui = await $.ui.mount({ plugin: 'binnacle-hud', component: 'Pane', requestId: 'binnacle-hud', surface: 'terminal',
    viewport: { columns: 160, rows: 40, isFullscreen: true },
    props: { title: 'Binnacle', isFocused: true, bodyColumns: 46, placement: 'dock', scroll: { offset: 0, bodyRows: 32 }, view: {} } })
  for (let i = 0; i < 12; i++) await ui.drawn()
  await ui.unmount()
}
const say = ($: any, text: string) => $.prompt.submit({ text, origin: { kind: 'composer' } } as never)
const how = (w: any) => w.store.notes.list.map((n: any) => [n.line, n.how])

// --- B3: a note the mod gave Claude is not counted as ignored ---------------

test('a note that took its own turn is not counted as ignored: the count and the skip reach the store as 0', AGENT, async ($, on) => {
  const w = await start($, on)
  await raise($, 1, 'First note.')
  await settle($)
  expect(how(w)).toEqual([['First note.', 'own turn']])
  await ignored($, 1, 5, 4)
  expect([w.side.typedPastInARow, w.side.looksToSkip]).toEqual([0, 0])
})

test('a note that went with the message is not counted as ignored', AGENT, async ($, on) => {
  const w = await start($, on, { notes: { list: [listed(1, 'First note.', 'waiting')], free: false } })
  await say($, 'hello')
  expect(how(w)).toEqual([['First note.', 'with your message']])
  await ignored($, 1, 3, 1)
  expect([w.side.typedPastInARow, w.side.looksToSkip]).toEqual([0, 0])
})

for (const state of ['waiting', 'unconfirmed']) {
  test(`a note still ${state} keeps its count`, AGENT, async ($, on) => {
    const w = await start($, on, { notes: { list: [listed(1, 'First note.', state)], free: false } })
    await ignored($, 1, 3, 1)
    expect([w.side.typedPastInARow, w.side.looksToSkip]).toEqual([3, 1])
  })
}

test('an offer the mod never listed keeps its count, though another note was delivered', AGENT, async ($, on) => {
  const w = await start($, on, { notes: { list: [listed(1, 'First note.', 'own turn')], free: true } })
  await ignored($, 2, 3, 1)
  expect([w.side.typedPastInARow, w.side.looksToSkip]).toEqual([3, 1])
})

test('the skip counting down on its own passes as written, after a delivered note too', AGENT, async ($, on) => {
  const w = await start($, on, { notes: { list: [listed(1, 'First note.', 'own turn')], free: true } })
  await ignored($, 1, 3, 1)
  await writes($, [{ key: 'looksToSkip', value: 2 }])
  expect(w.side.looksToSkip).toBe(2)
})

test('an unreadable note list passes the count as written, and later counts are still answered', AGENT, async ($, on) => {
  const unreadable = ['notes']
  const w = await start($, on, { notes: { list: [listed(1, 'First note.', 'own turn')], free: true } }, { unreadable })
  await ignored($, 1, 3, 1)
  expect([w.side.typedPastInARow, w.side.looksToSkip]).toEqual([3, 1])
  unreadable.length = 0
  await ignored($, 1, 4, 2)
  expect([w.side.typedPastInARow, w.side.looksToSkip]).toEqual([0, 0])
})

test("another session's cleared row is not this session's answer", AGENT, async ($, on) => {
  const w = await start($, on, { notes: { list: [listed(1, 'First note.', 'own turn')], free: true } })
  await writes($, [
    { key: 'sessions', value: [{ id: 'another', offeredTurn: keyOf(1) }, { id: SESSION, offeredTurn: keyOf(9) }] },
    { key: 'typedPastInARow', value: 3 },
    { key: 'looksToSkip', value: 1 },
  ])
  expect([w.side.typedPastInARow, w.side.looksToSkip]).toEqual([3, 1])
})
