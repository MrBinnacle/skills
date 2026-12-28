import { expect, mock, test } from 'claude-code/testing'

// Exercise real SDK update retries: an older edit must not replace newer typing.
const pane = () => ({
  plugin: 'binnacle-hud', component: 'Pane', requestId: 'binnacle-hud', surface: 'terminal',
  viewport: { columns: 160, rows: 40, isFullscreen: true },
  props: { title: 'Binnacle', isFocused: true, bodyColumns: 46, placement: 'dock', scroll: { offset: 0, bodyRows: 32 }, view: {} },
}) as const
const deferred = () => {
  let resolve = () => {}
  const promise = new Promise<void>(r => { resolve = r })
  return { promise, resolve }
}

async function start($: any, on: any, store: any, hold?: { gate: Promise<void>; entered: () => void; key?: string }, refuses?: string) {
  const versions: Record<string, number> = {}
  const writes: { key: string; value: unknown; isSet: boolean }[] = []
  let held = false
  on('command.register', () => ({ value: undefined }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('ui.focus', () => ({ value: {} }))
  on('state.get', (_: any, e: any) => ({ value: { value: store[e.key], version: versions[e.key] ?? 0 } }))
  on('state.set', async (_: any, e: any) => {
    if (hold && e.key === (hold.key ?? 'typed') && !held) { held = true; hold.entered(); await hold.gate }
    if (e.key === refuses) return { deny: 'the disk is full' }
    const miss = e.ifVersion !== undefined && e.ifVersion !== (versions[e.key] ?? 0)
    writes.push({ key: e.key, value: e.value, isSet: !miss })
    if (miss) return { value: { isSet: false, version: versions[e.key] ?? 0 } }
    store[e.key] = e.value
    versions[e.key] = (versions[e.key] ?? 0) + 1
    return { value: { isSet: true, version: versions[e.key] } }
  })
  const clock = mock.clock(on)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  return { clock, writes }
}

test('three overlapping edits leave the newest text in the shared field', async ($, on) => {
  const store: any = {}
  const { clock } = await start($, on, store)
  const ui = await $.ui.mount(pane())
  await Promise.all(['a', 'ab', 'abc'].map(text => ui.input({ key: 'thought', text, kind: 'change' })))
  await clock.settle()
  expect(store.typed).toBe('abc')
})

test('an older input write retried after later edits preserves the newest text', async ($, on) => {
  const store: any = {}
  const gate = deferred(), entered = deferred()
  const { clock, writes } = await start($, on, store, { gate: gate.promise, entered: entered.resolve })
  const ui = await $.ui.mount(pane())
  const first = ui.input({ key: 'thought', text: 'a', kind: 'change' })
  await entered.promise
  await ui.input({ key: 'thought', text: 'ab', kind: 'change' })
  await ui.input({ key: 'thought', text: 'abc', kind: 'change' })
  expect(store.typed).toBe('abc')
  gate.resolve()
  await first
  await clock.settle()
  expect(writes.some(w => w.key === 'typed' && !w.isSet)).toBe(true)
  expect(store.typed).toBe('abc')
})

const reviewing = () => ({ typed: '', log: [{ text: 'kept', at: '2026-11-09T14:00:00.000Z', from: 'terminal' }], view: { ring: 2, expand: 2, failed: '' } })

test('edit copy never replaces text that reached the field first', async ($, on) => {
  const store: any = reviewing()
  const { clock } = await start($, on, store)
  const ui = await $.ui.mount(pane())
  store.typed = 'newer text'
  await ui.press({ key: 'k-e' })
  await clock.settle()
  expect(store.typed).toBe('newer text')
})

test('edit copy does not refill a field typed in and cleared while it was saving', async ($, on) => {
  const store: any = reviewing()
  const gate = deferred(), entered = deferred()
  const { clock, writes } = await start($, on, store, { gate: gate.promise, entered: entered.resolve })
  const ui = await $.ui.mount(pane())
  const copy = ui.press({ key: 'k-e' })
  await entered.promise
  await ui.input({ key: 'thought', text: 'x', kind: 'change' })
  await ui.input({ key: 'thought', text: '', kind: 'change' })
  gate.resolve()
  await copy
  await clock.settle()
  expect(writes.some(w => w.key === 'typed' && !w.isSet)).toBe(true)
  expect(store.typed).toBe('')
})

// Claude Code gives the field any value that differs from the last one drawn, over keys typed since. In a real terminal
// (2.1.357) a value that followed the typing lost letters at 30 ms a key.
const value = async (ui: any) => (await ui.find({ type: 'Input' }))?.props.value as string | undefined

const redrawing = ($: any, clock: any, surface: string) => async (text: string, kind: 'change' | 'submit') => {
  const ui = await $.ui.mount({ ...pane(), surface })
  const field = await ui.find({ type: 'Input' }) // the app gets a new one for each keep
  await ui.input({ key: (field as any).key ?? (field as any).props.key, text, kind })
  await clock.settle()
  await ui.unmount()
  const next = await $.ui.mount({ ...pane(), surface })
  const got = await value(next)
  await next.unmount()
  return got
}

// The terminal's field empties itself on Enter. Emptying it again after the save took the first letters of the next thought.
for (const surface of ['terminal', 'desktop']) {
  test(`${surface}: typing never changes what the field is given, and a keep leaves it empty`, async ($, on) => {
    const store: any = { log: [], view: { ring: 1, expand: 0, failed: '' } }
    const { clock } = await start($, on, store)
    const drawnAfter = redrawing($, clock, surface)
    let before = await drawnAfter('', 'change')
    for (const thought of ['one', 'two', 'three']) {
      for (const text of [thought.slice(0, 1), thought]) expect(await drawnAfter(text, 'change')).toBe(before)
      const after = await drawnAfter(thought, 'submit')
      expect(after || '').toBe('')
      expect(store.typed).toBe('')
      before = after
    }
    expect(store.log.map((t: any) => t.text)).toEqual(['one', 'two', 'three'])
  })
}

test('text typed straight after Enter is all there, and only the first thought is kept', async ($, on) => {
  const store: any = { log: [], view: { ring: 1, expand: 0, failed: '' } }
  const { clock } = await start($, on, store)
  const ui = await $.ui.mount(pane())
  const before = await value(ui)
  await ui.input({ key: 'thought', text: 'first', kind: 'change' })
  const keeping = ui.input({ key: 'thought', text: 'first', kind: 'submit' })
  await ui.input({ key: 'thought', text: 'n', kind: 'change' })
  await keeping
  await ui.input({ key: 'thought', text: 'ne', kind: 'change' })
  await clock.settle()
  await ui.unmount()
  expect(await value(await $.ui.mount(pane()))).toBe(before)
  expect(store.typed).toBe('ne')
  expect(store.log.map((t: any) => t.text)).toEqual(['first'])
})

// Windows Terminal, 2026-12-24: the letters that came with Enter were added to the thought it kept.
test('letters that come in the same breath as Enter are a thought of their own', async ($, on) => {
  const store: any = { log: [], view: { ring: 1, expand: 0, failed: '' } }
  on('ui.invalidate', () => ({ value: undefined }))
  const { clock } = await start($, on, store)
  const ui = await $.ui.mount(pane())
  await ui.input({ key: 'thought', text: 'first', kind: 'change' })
  const keeping = [ui.input({ key: 'thought', text: 'first', kind: 'submit' })]
  await ui.input({ key: 'thought', text: 'firsts', kind: 'change' })
  await ui.input({ key: 'thought', text: 'firstse', kind: 'change' })
  await Promise.all(keeping)
  await clock.settle()
  expect(store.typed).toBe('se')
  await clock.advance(200)
  await clock.settle()
  await ui.unmount()
  const next = await $.ui.mount(pane())
  expect(await value(next)).toBe('se')
  await next.input({ key: 'thought', text: 'sec', kind: 'change' })
  await next.input({ key: 'thought', text: 'sec', kind: 'submit' })
  await clock.settle()
  expect(store.log.map((t: any) => t.text)).toEqual(['first', 'sec'])
})

test('the field is not given back older words while typing goes on after that Enter', async ($, on) => {
  const store: any = { log: [], view: { ring: 1, expand: 0, failed: '' } }
  on('ui.invalidate', () => ({ value: undefined }))
  const { clock } = await start($, on, store)
  const ui = await $.ui.mount(pane())
  const keeping = [ui.input({ key: 'thought', text: 'first', kind: 'submit' })]
  await ui.input({ key: 'thought', text: 'firsts', kind: 'change' })
  await Promise.all(keeping)
  await clock.advance(60)
  await ui.input({ key: 'thought', text: 'firstse', kind: 'change' })
  await clock.advance(60)
  await clock.settle()
  await ui.unmount()
  const between = await $.ui.mount(pane())
  expect(await value(between)).not.toBe('s')
  await clock.advance(60)
  await clock.settle()
  await between.unmount()
  expect(await value(await $.ui.mount(pane()))).toBe('se')
})

test('three thoughts in one breath stay three', async ($, on) => {
  const store: any = { log: [], view: { ring: 1, expand: 0, failed: '' } }
  on('ui.invalidate', () => ({ value: undefined }))
  const { clock } = await start($, on, store)
  const ui = await $.ui.mount(pane())
  const all = ['a', 'b', 'c'].map((_, i, s) => ui.input({ key: 'thought', text: s.slice(0, i + 1).join(''), kind: 'submit' }))
  await Promise.all(all)
  await clock.settle()
  expect(store.log.map((t: any) => t.text).sort()).toEqual(['a', 'b', 'c'])
})

test('a later thought that begins with the last one is kept whole', async ($, on) => {
  const store: any = { log: [], view: { ring: 1, expand: 0, failed: '' } }
  const { clock } = await start($, on, store)
  const ui = await $.ui.mount(pane())
  await ui.input({ key: 'thought', text: 'fix it', kind: 'submit' })
  await clock.settle()
  for (const until = Date.now() + 200; Date.now() < until;); // the panel reads the real time here
  await ui.input({ key: 'thought', text: 'fix it tomorrow', kind: 'change' })
  await ui.input({ key: 'thought', text: 'fix it tomorrow', kind: 'submit' })
  await clock.settle()
  expect(store.log.map((t: any) => t.text)).toEqual(['fix it', 'fix it tomorrow'])
})

test('a thought that is not kept goes back in the field, each time', async ($, on) => {
  const store: any = { log: [], view: { ring: 1, expand: 0, failed: '' } }
  const seen: unknown[] = []
  on('ui.invalidate', () => ({ value: undefined }))
  const { clock } = await start($, on, store, undefined, 'log')
  for (let i = 0; i < 2; i++) {
    const ui = await $.ui.mount(pane())
    await ui.input({ key: 'thought', text: 'mine', kind: 'change' })
    await ui.input({ key: 'thought', text: 'mine', kind: 'submit' })
    await ui.unmount()
    const next = await $.ui.mount(pane())
    seen.push(await value(next))
    await clock.advance(200)
    await clock.settle()
    await next.unmount()
    const last = await $.ui.mount(pane())
    seen.push(await value(last))
    await last.unmount()
  }
  // The second time the field has to be given something else first, or it would ignore the same text.
  expect(seen).toEqual(['mine', 'mine', '', 'mine'])
})

const saving = async ($: any, on: any, refuses?: string) => {
  const store: any = { log: [], view: { ring: 1, expand: 0, failed: '' } }
  const gate = deferred(), entered = deferred()
  on('ui.invalidate', () => ({ value: undefined }))
  const { clock } = await start($, on, store, { gate: gate.promise, entered: entered.resolve, key: 'log' }, refuses)
  const ui = await $.ui.mount(pane())
  await ui.input({ key: 'thought', text: 'mine', kind: 'change' })
  const keeping = ui.input({ key: 'thought', text: 'mine', kind: 'submit' })
  await entered.promise
  return { store, clock, ui, done: async () => { gate.resolve(); await keeping; await clock.settle() } }
}
const drawnNow = async ($: any) => { const ui = await $.ui.mount(pane()); const got = await value(ui); await ui.unmount(); return got }

test('a thought that is not kept never goes over what was typed meanwhile', async ($, on) => {
  const s = await saving($, on, 'log')
  await s.ui.input({ key: 'thought', text: 'next', kind: 'change' })
  await s.done()
  await s.ui.unmount()
  expect(await drawnNow($) || '').toBe('')
  expect(s.store.typed).toBe('next')
})

test('nor does it when it fails again and typing starts in the pause', async ($, on) => {
  const s = await saving($, on, 'log')
  await s.done()
  await s.ui.unmount()
  expect(await drawnNow($)).toBe('mine')
  const ui = await $.ui.mount(pane())
  const again = ui.input({ key: 'thought', text: 'mine', kind: 'submit' })
  await s.clock.advance(20)
  await ui.input({ key: 'thought', text: 'next', kind: 'change' })
  await s.clock.advance(200)
  await again
  await s.clock.settle()
  await ui.unmount()
  expect(await drawnNow($) || '').toBe('')
})

test('a pane drawn again while Enter is saving shows the empty field it has', async ($, on) => {
  const s = await saving($, on)
  await $.ui.focus({ component: 'Pane', requestId: 'binnacle-hud', origin: { kind: 'person' } } as any)
  await s.ui.unmount()
  expect(await drawnNow($) || '').toBe('')
  await s.done()
})

test('once the keys leave the field, a pane drawn again holds all of its text, also what is not saved yet', async ($, on) => {
  const store: any = { view: { ring: 1, expand: 0, failed: '' } }
  const gate = deferred(), entered = deferred()
  const { clock } = await start($, on, store, { gate: gate.promise, entered: entered.resolve })
  const ui = await $.ui.mount(pane())
  const typing = ui.input({ key: 'thought', text: 'half a thought', kind: 'change' })
  await entered.promise
  await $.ui.focus({ component: 'Pane', requestId: 'binnacle-hud', origin: { kind: 'person' } } as any)
  await ui.unmount()
  expect(await value(await $.ui.mount(pane()))).toBe('half a thought')
  gate.resolve()
  await typing
  await clock.settle()
})
