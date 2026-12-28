import { expect, mock, test } from 'claude-code/testing'

import { saidOfCopy } from '../hooks/register'

// Using a kept thought: pick it in the open Log, copy it to the prompt without sending or losing what is typed there,
// mark it handled and undo that. The terminal does it with keys on the selected row, the app with buttons under it.

const NOW = Date.UTC(2026, 11, 23, 14, 2)
const at = (i: number) => new Date(NOW + i * 60_000).toISOString()
const thoughts = (n: number, done: number[] = []) => Array.from({ length: n }, (_, i) => ({ text: `thought ${i + 1}`, at: at(i), from: 'terminal', ...(done.includes(i + 1) ? { done: true } : {}) }))
const READING = { ring: 2, expand: 2, failed: '' }
const SURFACES = ['terminal', 'desktop'] as const
type Surface = (typeof SURFACES)[number]
const pane = (surface: Surface = 'terminal', bodyRows = 32) => ({
  plugin: 'binnacle-hud', component: 'Pane', requestId: 'binnacle-hud', surface,
  viewport: { columns: 160, rows: 40, isFullscreen: true },
  props: { title: 'Binnacle', isFocused: true, bodyColumns: 46, placement: 'dock', scroll: { offset: 0, bodyRows }, view: {} },
}) as const

type Box = { text: string; refusal?: string; throws?: boolean; blind?: boolean }
const start = async ($: any, on: any, store: Record<string, any>, opts: { box?: Box; deny?: string[]; copies?: boolean; version?: string } = {}) => {
  const seen = { fills: [] as any[], copied: [] as string[], toasts: [] as string[], focus: [] as unknown[], sent: 0 }
  const versions: Record<string, number> = {}
  const box = opts.box ?? { text: '' }
  on('command.register', () => ({ value: undefined }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('ui.focus', (_: unknown, e: any) => { seen.focus.push(e.element ?? e.key); return { value: {} } })
  on('ui.toast', (_: unknown, e: { text: string }) => { seen.toasts.push(e.text); return { value: undefined } })
  on('ui.copy', (_: unknown, e: { text: string }) => { seen.copied.push(e.text); return { value: { isCopied: opts.copies !== false } } })
  on('prompt.read', () => { if (box.blind) throw new Error('no answer'); return { value: { text: box.text, cursor: box.text.length } } })
  on('prompt.fill', (_: unknown, e: any) => {
    seen.fills.push({ text: e.text, mode: e.mode })
    if (box.throws) throw new Error('gone')
    if (box.refusal) return { isFilled: false, refusal: box.refusal }
    box.text = e.mode === 'append' ? box.text + e.text : e.text
    return { isFilled: true }
  })
  on('prompt.submit', (_: unknown, e: any) => { seen.sent++; return { text: e.text } })
  on('session.start', (_: unknown, e: { cwd: string }) => ({ cwd: e.cwd }))
  on('session.version', () => ({ value: { version: opts.version ?? '2.1.357' } }))
  on('session.turns', () => ({ value: 0 }))
  on('store.get', () => ({ value: { on: false, since: 0 } }))
  on('state.get', (_: unknown, e: { key: string }) => ({ value: { value: store[e.key], version: versions[e.key] ?? 0 } }))
  on('state.set', (_: unknown, e: { key: string; value: unknown; ifVersion?: number }) => {
    if (opts.deny?.includes(e.key)) return { deny: 'refused' }
    if (e.ifVersion !== undefined && e.ifVersion !== (versions[e.key] ?? 0)) return { value: { isSet: false, version: versions[e.key] ?? 0 } }
    store[e.key] = e.value
    versions[e.key] = (versions[e.key] ?? 0) + 1
    return { value: { isSet: true, version: versions[e.key] } }
  })
  mock.clock(on, { now: NOW })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  return { ...seen, seen, box }
}
const draw = async ($: any, surface: Surface = 'terminal') => { const ui = await $.ui.mount(pane(surface)); const text = JSON.stringify(await ui.drawn()); await ui.unmount(); return text }
const press = async ($: any, key: string, surface: Surface = 'terminal') => {
  const ui = await $.ui.mount(pane(surface))
  await ui.press({ key })
  for (let i = 0; i < 8; i++) await ui.drawn()
  await ui.unmount()
}
const has = async ($: any, key: string, surface: Surface = 'terminal') => { const ui = await $.ui.mount(pane(surface)); const b = await ui.find({ key }); await ui.unmount(); return b?.text as string | undefined }
// Opens the actions of the thought at `i`: the app's row button, or Older from the newest.
const pick = async ($: any, surface: Surface, i: number, of: number) => {
  if (surface === 'desktop') return press($, `pick-${i}`, surface)
  for (let n = of - 1; n > i; n--) await press($, 'k-k')
}

for (const surface of SURFACES) {
  test(`${surface}: the chosen thought, not the newest, goes into an empty prompt, unsent, and stays in the Log`, async ($, on) => {
    const store: any = { log: thoughts(14), view: { ...READING } }
    const s = await start($, on, store)
    await pick($, surface, 8, 14)
    await press($, 'k-c', surface)
    expect(s.box.text).toBe('thought 9')
    expect(s.seen.sent).toBe(0)
    expect(store.log).toEqual(thoughts(14))
    expect(await draw($, surface)).toContain('In your prompt, not sent.')
  })

  test(`${surface}: a draft already in the prompt is kept, and the thought goes after it`, async ($, on) => {
    const s = await start($, on, { log: thoughts(1), view: { ...READING } }, { box: { text: 'my own draft' } })
    await pick($, surface, 0, 1)
    await press($, 'k-c', surface)
    expect(s.box.text).toBe('my own draft\n\nthought 1')
    expect(s.fills).toEqual([{ text: '\n\nthought 1', mode: 'append' }])
    expect(await draw($, surface)).toContain('Added after what was in your prompt. Not sent.')
  })

  test(`${surface}: where the app has no prompt to write in, Copy text is offered and does it`, async ($, on) => {
    const s = await start($, on, { log: thoughts(1), view: { ...READING } }, { box: { text: '', refusal: 'no_composer' } })
    await pick($, surface, 0, 1)
    expect(await has($, 'k-y', surface)).toBeUndefined()
    await press($, 'k-c', surface)
    expect(await draw($, surface)).toContain("Your prompt didn't take it.")
    await press($, 'k-y', surface)
    expect(s.copied).toEqual(['thought 1'])
    expect(await draw($, surface)).toContain('Copied. Paste it in your prompt.')
    expect(await has($, 'k-y', surface)).toBeUndefined()
  })

  test(`${surface}: Mark handled takes a thought off the short list and Undo puts it back, with nothing else changed`, async ($, on) => {
    const store: any = { log: thoughts(3), view: { ...READING } }
    await start($, on, store)
    await pick($, surface, 1, 3)
    expect(await has($, 'k-x', surface)).toBe('Mark handled')
    await press($, 'k-x', surface)
    expect(store.log).toEqual(thoughts(3, [2]))
    expect(await draw($, surface)).toContain('2 open · 1 handled')
    expect(await has($, 'k-x', surface)).toBe('Undo handled')
    await press($, 'k-l', surface)
    const short = await draw($, surface)
    expect(short).toContain('thought 3')
    expect(short).not.toContain('thought 2')
    store.view = { ...READING, pick: `${at(1)} thought 2` }
    await press($, 'k-x', surface)
    expect(store.log).toEqual(thoughts(3))
  })
}

test('an unread prompt is treated as holding a draft, so nothing can run together', async ($, on) => {
  const s = await start($, on, { log: thoughts(1), view: { ...READING } }, { box: { text: 'unseen', blind: true } })
  await press($, 'k-c')
  expect(s.box.text).toBe('unseen\n\nthought 1')
})

// The kit strips a cause that a test's own hook writes, so the words are checked on the function that picks them.
test('a prompt that did not take the text is never reported as filled', () => {
  expect(saidOfCopy({ isFilled: false, refusal: 'dialog' }, true)).toEqual({ said: 'A question is open. Answer it, then copy again.', copy: false })
  expect(saidOfCopy({ isFilled: false, refusal: 'unanswered' }, true)).toEqual({ said: 'No answer from the app. Look in your prompt before you copy again.', copy: true })
  for (const put of [{ isFilled: false }, { isFilled: false, refusal: 'no_composer' as const }]) expect(saidOfCopy(put, true)).toEqual({ said: "Your prompt didn't take it. Copy the text and paste it there.", copy: true })
})

test('a clipboard that refuses keeps Copy text and says so', async ($, on) => {
  await start($, on, { log: thoughts(1), view: { ...READING, copy: true, said: 'x' } }, { copies: false })
  await press($, 'k-y')
  expect(await draw($)).toContain('Could not copy it. Select the text here instead.')
  expect(await has($, 'k-y')).toBe('Copy text')
})

test('a handled mark that was not saved says so and changes nothing', async ($, on) => {
  const store: any = { log: thoughts(1), view: { ...READING } }
  const s = await start($, on, store, { deny: ['log'] })
  await press($, 'k-x')
  expect(s.toasts).toEqual(['Not saved. It is not marked handled.'])
  expect(await has($, 'k-x')).toBe('Mark handled')
})

test('two thoughts with one text are handled one at a time', async ($, on) => {
  const twins = [{ text: 'same', at: at(0), from: 'terminal' }, { text: 'same', at: at(1), from: 'terminal' }]
  const store: any = { log: twins, view: { ...READING } }
  await start($, on, store)
  await press($, 'k-x')
  expect(store.log.map((t: any) => !!t.done)).toEqual([false, true])
})

test('Older and Newer move the selection, stop at the ends', async ($, on) => {
  const store: any = { log: thoughts(3), view: { ...READING } }
  await start($, on, store)
  const chosen = async (key: string) => { await press($, key); return store.view.pick }
  expect(await chosen('k-j')).toBe(`${at(2)} thought 3`)
  expect(await chosen('k-k')).toBe(`${at(1)} thought 2`)
  expect(await chosen('k-k')).toBe(`${at(0)} thought 1`)
  expect(await chosen('k-k')).toBe(`${at(0)} thought 1`)
  expect(await chosen('k-j')).toBe(`${at(1)} thought 2`)
})

test('two presses of Older before a redraw move two rows', async ($, on) => {
  const store: any = { log: thoughts(5), view: { ...READING } }
  await start($, on, store)
  await press($, 'k-k')
  const older = await $.ui.mount(pane())
  await Promise.all([older.press({ key: 'k-k' }), older.press({ key: 'k-k' })])
  for (let i = 0; i < 8; i++) await older.drawn()
  expect(store.view.pick).toBe(`${at(1)} thought 2`)
})

test('the open Log shows only the keys for its selected row, and closing it brings Send back', async ($, on) => {
  const store: any = { log: thoughts(2), memory: [{ id: 'm', text: 'a line' }], view: { ...READING } }
  await start($, on, store)
  for (const key of ['k-s', 'k-1', 'k-i', 'k-r']) expect(await has($, key)).toBeUndefined()
  for (const key of ['k-c', 'k-x', 'k-e', 'k-p', 'k-j', 'k-k']) expect(await has($, key)).toBeDefined()
  await press($, 'k-l')
  expect(await has($, 'k-s')).toBe('Send')
  expect(await has($, 'k-c')).toBeUndefined()
})

test('drafting a line from the open Log closes it, so Send is the next key', async ($, on) => {
  const picked: any = { log: thoughts(2), view: { ...READING } }
  await start($, on, picked)
  await press($, 'k-p')
  expect(await has($, 'k-s')).toBe('Send')
  expect(await has($, 'k-c')).toBeUndefined()
})

test('drafting what is typed while the Log is open closes it too', async ($, on) => {
  const store: any = { log: thoughts(2), typed: 'a rule', view: { ...READING } }
  await start($, on, store)
  await press($, 'k-a')
  expect(await has($, 'k-s')).toBe('Send')
})

test('desktop: rows carry no action buttons until one is selected, and one at a time', async ($, on) => {
  const store: any = { log: thoughts(3), view: { ...READING } }
  await start($, on, store)
  expect(await has($, 'k-c', 'desktop')).toBeUndefined()
  await press($, 'pick-0', 'desktop')
  expect(await has($, 'pick-0', 'desktop')).toBe('Close')
  await press($, 'pick-2', 'desktop')
  expect(await has($, 'pick-0', 'desktop')).toBe('Select')
  await press($, 'pick-2', 'desktop')
  expect(await has($, 'k-c', 'desktop')).toBeUndefined()
})

test('a full Log says that the next thought drops the oldest', async ($, on) => {
  await start($, on, { log: thoughts(100), view: { ring: 2, expand: 0, failed: '' } })
  expect(await draw($)).toContain('The Log holds 100. Each new thought now drops the oldest.')
})

test('a Log with everything handled says where the thoughts are', async ($, on) => {
  await start($, on, { log: thoughts(2, [1, 2]), view: { ring: 2, expand: 0, failed: '' } })
  expect(await draw($)).toContain('Everything is handled. Review shows it all.')
})

test('the draft marks what a Send would add and remove', async ($, on) => {
  await start($, on, { log: [], fromStart: true, memory: [{ id: 'a', text: 'stays' }, { id: 'b', text: 'new line' }], approved: { at: NOW, lines: ['stays', 'goes'] }, delivered: { at: NOW, since: NOW, count: 2 }, view: { ring: 2, expand: 0, failed: '' } })
  const drawn = await draw($)
  for (const [mark, line] of [['− ', 'goes'], ['+ ', 'new line']]) expect(drawn).toContain(`"${mark}","${line}"`)
  expect(drawn).not.toContain('"− ","stays"')
  expect(drawn).not.toContain('"+ ","stays"')
})
