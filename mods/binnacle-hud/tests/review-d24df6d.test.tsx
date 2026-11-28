import { expect, mock, test } from 'claude-code/testing'
const deferred = () => { let resolve!: () => void; const promise = new Promise<void>(r => { resolve = r }); return {promise, resolve} }
const pane = (placement: 'dock' | 'inline' = 'dock') => ({
  plugin: 'binnacle-hud', component: 'Pane', requestId: 'binnacle-hud', surface: 'terminal',
  viewport: { columns: 160, rows: 40, isFullscreen: true },
  props: { title: 'Binnacle', isFocused: true, bodyColumns: 46, placement, scroll: {offset: 0, bodyRows: 32}, view: {} },
}) as const
async function setup($: any, on: any, initial: Record<string, any>, holdDismiss = false, denyKeep = false) {
  const cells: Record<string, {value: any, version: number}> = Object.fromEntries(Object.entries(initial).map(([k,value]) => [k,{value,version:0}]))
  const cell = (k: string) => cells[k] ?? {value: undefined, version: 0}
  const clock = mock.clock(on, {now: Date.UTC(2026,10,9,14,2)})
  const entered = deferred(), release = deferred(), otherDismissed = deferred(), freshCaptured = deferred()
  let held = false, armed = false
  on('command.register', () => ({value: undefined}))
  on('ui.open', () => ({value: {isPlaced: true}}))
  on('ui.focus', () => ({value: {}}))
  on('session.start', (_: any, e: any) => ({cwd: e.cwd}))
  on('state.get', (_: any, e: any) => ({value: {...cell(e.key)}}))
  on('state.set', async (_: any, e: any) => {
    if (e.key === 'approved') return {deny: 'injected approval write failure'}
    if (e.key === 'log' && (holdDismiss || denyKeep)) return {deny: 'injected keep failure'}
    if (e.key === 'failed' && holdDismiss && armed && !held) { held = true; entered.resolve(); await release.promise }
    const old = cell(e.key)
    if (e.ifVersion !== undefined && e.ifVersion !== old.version) return {value: {isSet: false, version: old.version}}
    cells[e.key] = {value: e.value, version: old.version + 1}
    if (e.key === 'failed') {
      otherDismissed.resolve()
      if (e.value.some((f: any) => f.text === 'new unseen failure')) freshCaptured.resolve()
    }
    return {value: {isSet: true, version: old.version + 1}}
  })
  on('tool.call', (_: any, e: any) => ({result: {answers: {[e.questions[0].question]: 'Send'}}}))
  await $.session.start({cwd: '/', surface: 'terminal', isInteractive: true})
  armed = true
  return {clock, cells, cell, entered, release, otherDismissed, freshCaptured}
}
for (const placement of ['dock', 'inline'] as const) {
  test(`review ${placement}: a refused approval write says Not sent, with the reason`, {options: {narrow: 'strip'}}, async ($, on) => {
    const s = await setup($, on, {memory: [{ id: 'm1', text: 'approved synthetic line' }], view: {ring: 2, expand: 1, failed: ''}})
    const ui = await $.ui.mount(pane(placement))
    await ui.press({key: 'k-s'}); await s.clock.settle(); await ui.unmount()
    const after = await $.ui.mount(pane(placement))
    const text = JSON.stringify(await after.drawn()); await after.unmount()
    expect(s.cell('approved').value).toBeUndefined()
    expect(text).toContain('Not sent.')
    expect(text).toContain('injected approval write failure')
  })
}
for (const visible of ['old visible failure', 'new unseen failure']) {
test(`review: overlapping dismissals preserve fresh failure, old text=${visible}`, async ($, on) => {
  const s = await setup($, on, {failed: [visible]}, true)
  const ui = await $.ui.mount(pane())
  await ui.press({key: 'k-d'}); await s.entered.promise
  await ui.press({key: 'k-d'}); await s.otherDismissed.promise
  expect(s.cell('failed').value).toEqual([])
  // Use the real Input/keep path to append a failed capture after dismissal.
  await $.ui.input({plugin: 'binnacle-hud', key: 'thought', text: 'new unseen failure'})
  await s.freshCaptured.promise
  expect(s.cell('failed').value.map((e: any) => e.text)).toEqual(['new unseen failure'])
  s.release.resolve(); await s.clock.settle()
  await ui.unmount()
  expect(s.cell('failed').value.map((e: any) => e.text)).toEqual(['new unseen failure'])
})
}

test('review: stale drawn dismissal cannot consume a fresh equal-text failure before redraw', async ($, on) => {
  const s = await setup($, on, {failed: [{ id: 'f1', text: 'new unseen failure' }]}, false, true)
  const ui = await $.ui.mount(pane())
  await ui.press({key: 'k-d'}); await s.otherDismissed.promise
  expect(s.cell('failed').value).toEqual([])
  await $.ui.input({plugin: 'binnacle-hud', key: 'thought', text: 'new unseen failure'})
  await s.freshCaptured.promise
  expect(s.cell('failed').value.map((e: any) => e.text)).toEqual(['new unseen failure'])
  // The old drawn button is still actionable until the next redraw.
  await ui.press({key: 'k-d'}); await s.clock.settle()
  await ui.unmount()
  expect(s.cell('failed').value.map((e: any) => e.text)).toEqual(['new unseen failure'])
})

