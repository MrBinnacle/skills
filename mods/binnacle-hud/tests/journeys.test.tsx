import { expect, mock, test } from 'claude-code/testing'
import { dropsMemory, statusOf } from '../hooks/register'

// What a person is told, and whether it is true, at the points Memory's chart does not cover: a save that fails,
// heads-ups that are off, and a resumed session's empty Log.
const pane = (surface: 'desktop' | 'terminal' = 'desktop') => ({
  plugin: 'binnacle-hud', component: 'Pane', requestId: 'binnacle-hud', surface,
  viewport: { columns: 160, rows: 40, isFullscreen: true },
  props: { title: 'Binnacle', isFocused: true, bodyColumns: 40, placement: 'dock', scroll: { offset: 0, bodyRows: 40 }, view: {} },
}) as const

type Fault = 'refused' | 'landed, then reported failed' | null
const start = async ($: any, on: any, store: Record<string, any> = {}, opts: { turns?: number; settings?: unknown; version?: string; refuse?: string } = {}) => {
  const run = { fault: null as Fault }
  let version = 0
  on('command.register', () => ({ value: undefined }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('ui.focus', () => ({ value: {} }))
  on('session.start', (_: unknown, e: any) => ({ cwd: e.cwd }))
  on('session.version', () => ({ value: { version: opts.version ?? '2.1.357', base: opts.version ?? '2.1.357' } }))
  on('session.turns', () => ({ value: opts.turns ?? 0 }))
  if ('settings' in opts) on('settings.read', () => ({ value: opts.settings }))
  on('state.get', (_: unknown, e: any) => ({ value: { value: structuredClone(store[e.key]), version } }))
  on('state.set', (_: unknown, e: any) => {
    if (opts.refuse === e.key) return { deny: 'the disk is full' }
    if (e.key === 'log' && run.fault === 'refused') return { deny: 'the disk is full' }
    store[e.key] = e.value
    version++
    if (e.key === 'log' && run.fault) return { deny: 'the reply was lost' }
    return { value: { isSet: true, version } }
  })
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
  const look = async (surface?: 'desktop' | 'terminal') => { const ui = await $.ui.mount(pane(surface)); const text = JSON.stringify(await ui.drawn()); await ui.unmount(); return text }
  const keep = async (text: string) => { const ui = await $.ui.mount(pane()); const f = await ui.find({ type: 'Input' }) as any; await ui.input({ key: f.key ?? f.props.key, text }); await ui.unmount() }
  return { store, run, look, keep }
}
const log = (store: Record<string, any>) => (store.log ?? []).map((t: any) => t.text)

for (const fault of ['refused', 'landed, then reported failed'] as const) {
  test(`a failed Log save stays editable, and trying again adds it once (${fault})`, async ($, on) => {
    const s = await start($, on, { typed: 'call the venue' })
    s.run.fault = fault
    await s.keep('call the venue')
    await s.keep('call the venue')
    expect(s.store.typed).toBe('call the venue')
    const failed = await s.look()
    expect(failed).toContain('It is still in the field. Edit it, or keep it again: a retry never adds it twice.')
    expect(failed.split('wrap","children":["call the venue"]').length - 1).toBeLessThan(2)
    s.run.fault = null
    await s.keep('call the venue')
    expect(log(s.store)).toEqual(['call the venue'])
    expect(await s.look()).not.toContain('Not saved to the Log')
  })
}

test('an edited retry keeps the edit and leaves the first wording on screen', async ($, on) => {
  const s = await start($, on, { typed: 'call the venue' })
  s.run.fault = 'refused'
  await s.keep('call the venue')
  s.run.fault = null
  s.store.typed = 'call the venue on Friday'
  await s.keep('call the venue on Friday')
  expect(log(s.store)).toEqual(['call the venue on Friday'])
  const text = await s.look()
  expect(text).toContain('Not saved to the Log')
  expect(text).toContain('This copy stays until it is kept, or you dismiss it.')
})

test('when nothing could be saved, the panel says where the thought still is', async ($, on) => {
  const toasts: string[] = []
  on('ui.toast', (_: unknown, e: any) => { toasts.push(e.text ?? e.message); return { value: undefined } })
  const s = await start($, on, {}, { refuse: 'failed' })
  s.run.fault = 'refused'
  await s.keep('call the venue')
  expect(toasts).toEqual(['Not saved to the Log. The thought is still in the field: keep it again.'])
})

test('a Claude Code that leaves Memory out of its requests refuses the Send and says which version it needs', async ($, on) => {
  expect(['2.1.287', '2.1.298', '2.1.299', '2.1.357', '3.0.0', '', 'unknown'].map(dropsMemory)).toEqual([true, true, false, false, false, false, false])
  let asked = 0
  on('tool.call', (_: unknown, e: any) => { asked++; return { result: { answers: { [e.questions[0].question]: 'Send' } } } })
  const s = await start($, on, { memory: [{ id: 'a', text: 'reply in French' }] }, { version: '2.1.296' })
  const ui = await $.ui.mount(pane('terminal'))
  await ui.press({ key: 'k-s' })
  await ui.unmount()
  expect(asked).toBe(0)
  expect(s.store.approved).toBeUndefined()
  expect(await s.look('terminal')).toContain('. Memory needs Claude Code 2.1.299 or later. Run claude update.')
})

test('the same thought kept twice on purpose is in the Log twice', async ($, on) => {
  const s = await start($, on)
  await s.keep('again')
  await s.keep('again')
  expect(log(s.store)).toEqual(['again', 'again'])
})

const SIDE = 'cc-plugin-you-should-know@builtin'
for (const [name, settings, says, points] of [
  ['on', { [SIDE]: true }, '"none yet"', false],
  ['off', { [SIDE]: false }, '"not turned on"', true],
  ['never set', undefined, '"not turned on"', true],
] as const) {
  test(`with the side agent ${name}, an empty Heads-ups says ${says}`, async ($, on) => {
    const s = await start($, on, {}, { settings: settings === undefined ? {} : { enabledPlugins: settings } })
    const text = await s.look('terminal')
    expect(text).toContain(says)
    expect(text.includes(`/plugin enable ${SIDE}`)).toBe(points)
  })
}

test('when the settings cannot be read, Heads-ups claims neither', async ($, on) => {
  const text = await (await start($, on)).look('terminal')
  expect(text).toContain('"none"')
  expect(text).toContain(`If you expected some, turn on Claude Code's side notes: /plugin enable ${SIDE}`)
})

for (const on of [true, false]) test(`Desktop never promises a heads-up it does not get (side agent ${on ? 'on' : 'off'})`, async ($, hook) => {
  const text = await (await start($, hook, {}, { settings: { enabledPlugins: { [SIDE]: on } } })).look('desktop')
  expect(text).toContain('"none here"')
  expect(text).toContain('Claude Code offered no side notes in the Desktop app when we tested it.')
  expect(text).not.toContain('none yet')
  expect(text).not.toContain('/plugin enable')
  expect(text).toContain('Auto-route')
})

test('a resumed session says its Log starts here, a new one does not', async ($, on) => {
  const text = await (await start($, on, {}, { turns: 3 })).look()
  expect(text).toContain("This Log starts with this panel session, so earlier notes don't show here.")
})

test('every Desktop button says what it does without the words around it', async ($, on) => {
  const s = await start($, on, { memory: [{ id: 'a', text: 'ship it' }], log: [{ text: 'call the venue', at: '2026-12-23T14:00:00.000Z', from: 'terminal' }] })
  const text = await s.look()
  for (const name of ['Remove from draft: ship it', 'Review Log', 'How this works']) expect(text).toContain(`"label":"${name}"`)
  expect(text).not.toContain('"hotkey"')
})

test('several lost thoughts each keep their words and their own way back, and nothing calls the Log empty', async ($, on) => {
  const s = await start($, on, { failed: [{ id: 'f1', text: 'call the venue' }, { id: 'f2', text: 'book the van' }] })
  const text = await s.look()
  for (const name of ['Edit copy: call the venue', 'Edit copy: book the van']) expect(text).toContain(`"label":"${name}"`)
  expect(text).toContain('Dismiss all 2')
  expect(text).toContain('These copies stay until each is kept, or you dismiss them.')
  expect(text).toContain('none saved')
  expect(text).not.toContain('"empty"')
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'edit-failed-1' })
  await ui.unmount()
  expect(s.store.typed).toBe('book the van')
  await s.keep('book the van')
  const after = await s.look()
  expect(after).toContain('call the venue')
  expect(after).not.toContain('Dismiss all')
})

test('one thought lost twice is shown once', async ($, on) => {
  const s = await start($, on, { failed: [{ id: 'f1', text: 'call the venue' }, { id: 'f2', text: 'call the venue' }] })
  expect((await s.look()).split('Edit copy: call the venue').length - 1).toBe(1)
})

test('a Draft for Claude click that cannot save says so and keeps the words', async ($, on) => {
  const toasts: string[] = []
  on('ui.toast', (_: unknown, e: any) => { toasts.push(e.text ?? e.message ?? JSON.stringify(e)); return { value: undefined } })
  const s = await start($, on, { typed: 'ship it' }, { refuse: 'memory' })
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-a' })
  await ui.unmount()
  expect(toasts.join()).toContain('Memory save failed. No line was added.')
  expect(s.store.typed).toBe('ship it')
})

// The chart's walk keeps one path to each state, so this second path to the same picture is checked by hand.
test('withdrawing a Send that never reached Claude, after an earlier withdrawal did, waits for nothing', () => {
  expect(statusOf([], { at: 2, lines: [] } as any, { at: 1, since: 1, count: 0 } as any).label).toBe('Withdrawn')
  expect(statusOf([], { at: 2, lines: [] } as any, { at: 1, since: 1, count: 1 } as any).label).toBe('Withdrawn · leaves with your next message')
  expect(statusOf([], { at: 2, lines: [] } as any, { at: 1, since: 1, count: 1 } as any).tone).toBe('pending')
})

test('while the field holds words, a lost thought offers no copy that would replace them', async ($, on) => {
  const s = await start($, on, { typed: 'something else', failed: [{ id: 'f1', text: 'call the venue' }] })
  expect(await s.look()).not.toContain('Edit copy')
})

test('a refused first Send is the one status shown', async ($, on) => {
  const s = await start($, on, { fromStart: true, memory: [{ id: 'a', text: 'ship it' }], view: { ring: 0, expand: 0, failed: 'Claude Code refused the write.', refusedLines: ['ship it'] } })
  const text = await s.look()
  expect(text).toContain('"Not sent"')
  expect(text).not.toContain('Draft, not sent')
})

// 2.1.287 refuses a button with both a drawn word and a name, and then the whole pane is blank.
for (const [version, named] of [['2.1.287', false], ['2.1.295', true]] as const) {
  test(`buttons carry a separate name only where Claude Code takes one (${version})`, async ($, on) => {
    const s = await start($, on, { memory: [{ id: 'a', text: 'ship it' }] }, { version })
    expect((await s.look()).includes('"label":"Remove from draft: ship it"')).toBe(named)
  })
}
