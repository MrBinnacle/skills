import { expect, mock, test } from 'claude-code/testing'

const NOW = Date.UTC(2026, 10, 23, 14, 2)
const pane = (placement: 'dock' | 'inline' = 'dock', columns = 160) => ({
  plugin: 'binnacle-hud', component: 'Pane', requestId: 'binnacle-hud', surface: 'terminal',
  viewport: { columns, rows: 40, isFullscreen: true },
  props: { title: 'Binnacle', isFocused: true, bodyColumns: placement === 'dock' ? 46 : columns - 10, placement, scroll: { offset: 0, bodyRows: placement === 'dock' ? 32 : 8 }, view: {} },
}) as const

type Opts = { deny?: string[]; askAnswer?: string; clockThrows?: boolean }
const start = async ($: any, on: any, store: Record<string, any> = {}, opts: Opts = {}) => {
  const w = { store, toasts: [] as string[], asked: [] as string[] }
  const versions: Record<string, number> = {}
  on('ui.invalidate', () => ({ value: undefined }))
  on('command.register', () => ({ value: undefined }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('ui.toast', (_: unknown, e: { text: string }) => { w.toasts.push(e.text); return { value: undefined } })
  on('session.turns', () => ({ value: 0 }))
  on('session.start', (_: unknown, e: { cwd: string }) => ({ cwd: e.cwd }))
  on('state.get', (_: unknown, e: { key: string }) => ({ value: { value: store[e.key], version: versions[e.key] ?? 0 } }))
  on('state.set', (_: unknown, e: { key: string; value: unknown; ifVersion?: number }) => {
    if (opts.deny?.includes(e.key)) return { deny: 'disk full' }
    if (e.ifVersion !== undefined && e.ifVersion !== (versions[e.key] ?? 0)) return { value: { isSet: false, version: versions[e.key] ?? 0 } }
    store[e.key] = e.value
    versions[e.key] = (versions[e.key] ?? 0) + 1
    return { value: { isSet: true, version: versions[e.key] } }
  })
  on('tool.call', (_: unknown, e: any) => {
    if (opts.askAnswer === 'DENY') return { deny: 'dismissed' }
    const q = e.questions[0].question
    w.asked.push(q)
    return { result: { answers: { [q]: opts.askAnswer ?? 'Send' } } }
  })
  if (opts.clockThrows) on('clock.now', () => { throw new Error('clock gone') })
  else mock.clock(on, { now: NOW })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  return w
}

test('B12 one Memory line reads "1 line" in the header and in the Send question', { timeoutMs: 20000 }, async ($, on) => {
  const w = await start($, on, { memory: ['only one'] })
  const ui = await $.ui.mount(pane())
  const drawn = JSON.stringify(await ui.drawn())
  expect(drawn).toContain('"1 line drafted"')
  expect(drawn).not.toContain('1 lines')
  await ui.press({ key: 'k-s' })
  expect(w.asked[0]).toContain('Send this 1 line?')
})

test('B12 two Memory lines still read "2 lines"', { timeoutMs: 20000 }, async ($, on) => {
  const w = await start($, on, { memory: ['one', 'two'] })
  const ui = await $.ui.mount(pane())
  expect(JSON.stringify(await ui.drawn())).toContain('"2 lines drafted"')
  await ui.press({ key: 'k-s' })
  expect(w.asked[0]).toContain('Send these 2 lines?')
})

test('B7 a refused Memory write on a is toasted and the field keeps its text', { timeoutMs: 20000 }, async ($, on) => {
  const w = await start($, on, { typed: 'a line' }, { deny: ['memory'] })
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-a' })
  expect(w.toasts).toEqual(['Memory save failed. No line was added.'])
  expect(w.store.typed).toBe('a line')
})

test('B7 a refused Memory write on p is toasted', { timeoutMs: 20000 }, async ($, on) => {
  const w = await start($, on, { log: [{ text: 'kept one', at: new Date(NOW).toISOString(), from: 'terminal' }] }, { deny: ['memory'] })
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-p' })
  await ui.drawn()
  expect(w.toasts).toEqual(['Memory save failed. No line was added.'])
})

test('B7 a clock that fails after a confirmed Send reads as Not sent in the pane', { timeoutMs: 20000 }, async ($, on) => {
  const w = await start($, on, { memory: ['ship slice 1'] }, { clockThrows: true })
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-s' })
  expect(w.asked.length).toBe(1)
  expect(w.store.approved ?? null).toBeNull()
  await ui.unmount() // mocked state never redraws a mounted pane
  expect(JSON.stringify(await (await $.ui.mount(pane())).drawn())).toMatch(/"Not sent"[^●]*"\. no implementation for clock.now/)
})

test('B7 a refused Send the pane cannot record is toasted', { timeoutMs: 20000 }, async ($, on) => {
  const w = await start($, on, { memory: ['ship slice 1'] }, { deny: ['approved', 'view'] })
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-s' })
  expect(w.store.approved ?? null).toBeNull()
  expect(w.toasts.length).toBe(1)
  expect(w.toasts[0]).toMatch(/^Not sent\. .*disk full/)
})

test('B7 a Send that stands reads as sent when only the view write is refused', { timeoutMs: 20000 }, async ($, on) => {
  const w = await start($, on, { memory: ['ship slice 1'] }, { deny: ['view'] })
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-s' })
  expect(w.store.approved?.lines).toEqual(['ship slice 1'])
  expect(w.toasts).toEqual([])
  await ui.unmount() // mocked state never redraws a mounted pane
  expect(JSON.stringify(await (await $.ui.mount(pane())).drawn())).toContain('Approved · applies on your next message')
})

test('K1 a Send dialog that fails approves nothing', { timeoutMs: 20000 }, async ($, on) => {
  const w = await start($, on, { memory: ['ship slice 1'] }, { askAnswer: 'DENY' })
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-s' })
  expect(w.store.approved ?? null).toBeNull()
})

const standing = { memory: ['draft'], approved: { at: NOW, lines: ['approved wording'] } }

test('a clock that fails after a confirmed Withdraw reads as Not withdrawn in the pane', { timeoutMs: 20000 }, async ($, on) => {
  const w = await start($, on, { ...standing }, { clockThrows: true, askAnswer: 'Withdraw Memory' })
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-w' })
  expect(w.store.approved.lines).toEqual(['approved wording'])
  await ui.unmount() // mocked state never redraws a mounted pane
  expect(JSON.stringify(await (await $.ui.mount(pane())).drawn())).toMatch(/"Not withdrawn"[^●]*"[.] no implementation for clock.now/)
})

test('a refused withdrawal the pane cannot record is toasted once, as Not withdrawn', { timeoutMs: 20000 }, async ($, on) => {
  const w = await start($, on, { ...standing }, { deny: ['approved', 'view'], askAnswer: 'Withdraw Memory' })
  const ui = await $.ui.mount(pane())
  await ui.press({ key: 'k-w' })
  expect(w.store.approved.lines).toEqual(['approved wording'])
  expect(w.toasts.length).toBe(1)
  expect(w.toasts[0]).toMatch(/^Not withdrawn[.] .*disk full/)
})
