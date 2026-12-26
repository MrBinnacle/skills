import { expect, test } from 'claude-code/testing'
import { idOf, takesNames, takesScroll } from '../hooks/register'

// In the terminal the sections scroll and the field stays under them, however long the Log is or short the window.
// From the packet on MRB-372 (2026-12-23): 14 thoughts, Review Log, then a window of 140x24 hid the field.
const LOG = Array.from({ length: 14 }, (_, i) => ({ text: `thought-${i + 1}.`, at: '2026-12-23T14:00:00.000Z', from: 'terminal' }))
const NOTES = Array.from({ length: 6 }, (_, i) => ({ key: `n${i}`, line: `note-${i + 1}.`, explanation: '', at: 0, how: 'own turn' }))
type Opts = { version?: string; surface?: 'terminal' | 'desktop'; placement?: 'dock' | 'inline'; rows?: number; expand?: number; state?: Record<string, unknown> }
const draw = async ($: any, on: any, { version = '2.1.357', surface = 'terminal', placement = 'dock', rows = 20, expand = 0, state = {} }: Opts = {}) => {
  const store: Record<string, any> = { fromStart: true, log: LOG, notes: { list: NOTES, free: true }, view: { ring: 0, expand, failed: '' }, ...state }
  let n = 0
  on('command.register', () => ({ value: undefined }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.version', () => ({ value: { version, base: version } }))
  on('session.start', (_: unknown, e: any) => ({ cwd: e.cwd }))
  on('state.get', (_: unknown, e: any) => ({ value: { value: structuredClone(store[e.key]), version: n } }))
  on('state.set', (_: unknown, e: any) => { store[e.key] = e.value; return { value: { isSet: true, version: ++n } } })
  await $.session.start({ cwd: '/', surface, isInteractive: true })
  const mount = (rows: number) => $.ui.mount({ plugin: 'binnacle-hud', component: 'Pane', requestId: 'binnacle-hud', surface,
    viewport: { columns: 140, rows: rows + 4, isFullscreen: true },
    props: { title: 'Binnacle', isFocused: true, bodyColumns: 46, placement, scroll: { offset: 0, bodyRows: rows }, view: {} } })
  const ui = await mount(rows)
  const tree: any = await ui.drawn()
  await ui.unmount()
  const boxes: any[] = [], inside: string[] = [], outside: string[] = []
  const walk = (x: any, within: boolean) => {
    if (typeof x === 'string') return void (within ? inside : outside).push(x)
    if (!x || typeof x !== 'object') return
    const here = x.props?.overflowY === 'scroll'
    if (here) boxes.push(x.props)
    if (x.type === 'Input') (within ? inside : outside).push('<field>')
    if (x.type === 'Button' && x.props?.label) (within ? inside : outside).push(x.props.label)
    for (const c of x.children ?? []) walk(c, within || here)
  }
  walk(tree, false)
  return { boxes, inside: inside.join(' '), outside: outside.join(' '), resize: async (to: number) => { const u = await mount(to); await u.drawn(); return u } }
}

test('version gates: the version itself passes, the one before and an unreadable one do not', () => {
  expect(['2.1.336', '2.1.337', '2.2.0', 'unknown', ''].map(takesScroll)).toEqual([false, true, true, false, false])
  expect(['2.1.287', '2.1.295', '2.1.357', 'unknown'].map(takesNames)).toEqual([false, true, true, false])
})

test('a short window reviewing 14 thoughts keeps the field and its keys outside the part that scrolls', async ($, on) => {
  const { boxes, inside, outside } = await draw($, on, { expand: 2 })
  expect(boxes.map(b => b.flexDirection)).toEqual(['column'])
  expect(outside).toContain('<field>')
  expect(outside).toContain('Close')
  expect(inside).not.toContain('<field>')
  expect(outside).toContain('Draft for Claude')
  for (const t of LOG) expect(inside).toContain(t.text)
})

test('a very short window gives the heading\'s rows to the list and the field', async ($, on) => {
  const { boxes, inside, outside } = await draw($, on, { rows: 10, expand: 2 })
  expect(boxes.length).toBe(1)
  expect(outside).toContain('<field>')
  expect(outside + inside).not.toContain('Binnacle')
})

test('the shortest window that scrolls keeps the field and every key of the picked thought', async ($, on) => {
  const { boxes, inside, outside } = await draw($, on, { rows: 6, expand: 2 })
  expect(boxes.length).toBe(1)
  for (const s of ['<field>', 'Close', 'Older', 'Newer', 'Copy to prompt', 'Mark handled', 'Edit copy', 'Draft']) expect(outside).toContain(s)
  expect(outside).not.toContain('Draft for Claude') // one row of keys less, so the list keeps it
  expect(inside).toContain('thought-14.')
})

const SENT = { approved: { lines: ['say pelican'], at: 1 }, memory: ['say pelican'] }
for (const [what, opts, says] of [
  ['a short window keeps Memory\'s state above the part that scrolls', { rows: 12, state: SENT }, true],
  ['so does one with its heading', { rows: 20, state: SENT }, true],
  ['a window with room says it once, in its section', { rows: 40, state: SENT }, false],
  ['a short window with little in it says it once too', { rows: 20, state: { ...SENT, log: [], notes: { list: [], free: true } } }, false],
  ['nothing sent and nothing drafted takes no row', { rows: 12 }, false],
  ['an open list keeps its rows', { rows: 12, expand: 2, state: { ...SENT, view: { ring: 0, expand: 2, failed: '' } } }, false],
  ['a very short window keeps its rows', { rows: 8, state: SENT }, false],
] as const) test(what, async ($, on) => {
  const { inside, outside } = await draw($, on, opts as any)
  expect(outside.includes('Memory: Approved, applies on your next message')).toBe(says)
  // Any state line, not only the approved one: with nothing sent or drafted, "Memory: Nothing sent" would spend a row on nothing.
  expect(outside.includes('Memory: ')).toBe(says)
  if (!('expand' in opts) && opts.state) expect(inside).toContain('Approved')
})

test('unopened, the Log and Heads-ups show their newest and count the rest', async ($, on) => {
  const { inside } = await draw($, on)
  expect(inside).toContain('newest 5 of 14')
  expect(inside).toContain('thought-10.')
  expect(inside).not.toContain('thought-9.')
  expect(inside).toContain('newest 3 of 6')
  expect(inside).toContain('4   note-4.')
  expect(inside).not.toContain('note-3.')
})

// A real 2.1.357 window, 2026-12-24: made shorter while reviewing, it showed Memory and not the thought the keys act on.
// This harness has no ui.scroll, so this sees only the pause before the move; scripts/hud-terminal/session.py sees the row.
for (const [what, view, moves] of [
  ['the picked thought', { expand: 2, pick: idOf(LOG[2] as any) }, 1],
  ['the newest note', { expand: 4 }, 1],
  ['nothing when no list is open', { expand: 0 }, 0],
] as const) test(`a window made shorter brings back ${what}`, async ($, on) => {
  let pauses = 0
  on('clock.sleep', () => { pauses++; return { value: undefined } })
  const { resize } = await draw($, on, { rows: 40, state: { view: { ring: 0, failed: '', ...view } } })
  expect(pauses).toBe(0)
  for (const rows of [16, 16]) {
    await (await resize(rows)).unmount()
    expect(pauses).toBe(moves)
  }
})

test('opened, Heads-ups show every note', async ($, on) => {
  const { inside } = await draw($, on, { expand: 4 })
  for (const n of NOTES) expect(inside).toContain(n.line)
})

test('Desktop shows the same newest few, and the app scrolls the pane', async ($, on) => {
  const { boxes, outside } = await draw($, on, { surface: 'desktop' })
  expect(boxes).toEqual([])
  expect(outside).toContain('newest 5 of 14')
  expect(outside).toContain('newest 3 of 6')
  expect(outside).not.toContain('Binnacle') // the app's title bar says it, and the terminal's layout would repeat it
})

test('the strip above the prompt keeps a lost thought\'s words by the field', { options: { narrow: 'strip' } }, async ($, on) => {
  const { outside } = await draw($, on, { placement: 'inline', state: { failed: [{ id: 'f', text: 'call the venue' }] } })
  expect(outside).toContain('call the venue')
  expect(outside).not.toContain('details above')
})

test('a lost thought keeps its full text in the part that scrolls and its sign by the field', async ($, on) => {
  const { inside, outside } = await draw($, on, { state: { failed: [{ id: 'f', text: 'call the venue' }] } })
  expect(inside).toContain('call the venue')
  expect(outside).toContain('Not saved to the Log')
  expect(outside).toContain('details above')
  expect(outside).toContain('Dismiss')
})

for (const [name, opts] of [
  ['an older Claude Code', { version: '2.1.336' }],
  ['a pane under 6 rows', { rows: 5 }],
  ['the strip above the prompt', { placement: 'inline' as const, rows: 20, expand: 2 }],
] as const) {
  test(`${name} draws the field with no scrolling Box`, { options: { narrow: 'strip' } }, async ($, on) => {
    const { boxes, outside } = await draw($, on, opts)
    expect(boxes).toEqual([])
    expect(outside).toContain('<field>')
  })
}
