import { expect, mock, test } from 'claude-code/testing'

// The Desktop layout as the real app drew it (20.3155.1, 2026-12-26). The field keeps one place at the bottom of the pane
// and the Log sits on it. With the field following the Log instead, Keep in Log moved 20 to 25 px per kept note, and a
// pointer left on it missed five clicks of six. The terminal keeps the list at the top and the field at the bottom.
const pane = (surface: string) => ({
  plugin: 'binnacle-hud', component: 'Pane', requestId: 'binnacle-hud', surface,
  viewport: { columns: 160, rows: 40, isFullscreen: true },
  props: { title: 'Binnacle', isFocused: true, bodyColumns: 46, placement: 'dock', scroll: { offset: 0, bodyRows: 32 }, view: {} },
}) as any

type Node = { type: string; props?: Record<string, unknown>; children?: unknown[] }
const isNode = (n: unknown): n is Node => typeof n === 'object' && n !== null && 'type' in n
const kids = (n: Node) => (n.children ?? []).filter(isNode)
const holds = (n: Node, hit: (n: Node) => boolean): boolean => hit(n) || kids(n).some(k => holds(k, hit))
const says = (word: string) => (n: Node) => n.type === 'Text' && n.children?.[0] === word
const isField = (n: Node) => n.type === 'Input'
// The path from the top of the pane to the first element that matches, both ends included.
const pathTo = (n: Node, hit: (n: Node) => boolean): Node[] => {
  if (hit(n)) return [n]
  for (const k of kids(n)) { const p = pathTo(k, hit); if (p.length) return [n, ...p] }
  return []
}

async function drawn($: any, on: any, surface: string, notes: string[] = []) {
  const store: any = { log: notes.map((text, i) => ({ id: `n${i}`, text, at: 1 })), view: { ring: 1, expand: 0, failed: '' } }
  on('command.register', () => ({ value: undefined }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('ui.invalidate', () => ({ value: undefined }))
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('ui.focus', { plugin: '*' }, () => ({ value: {} }))
  on('state.get', (_: any, e: any) => ({ value: { value: store[e.key], version: 0 } }))
  on('state.set', (_: any, e: any) => { store[e.key] = e.value; return { value: { isSet: true, version: 1 } } })
  mock.clock(on)
  await $.session.start({ cwd: '/', surface, isInteractive: true })
  const ui = await $.ui.mount(pane(surface))
  return await ui.drawn() as Node
}
// The box that takes the pane's free room: what it does with that room decides where the field stands.
const anchor = (tree: Node) => pathTo(tree, isField).findLast(n => n.props?.flexGrow === 1)!

for (const notes of [[], ['one'], ['one', 'two', 'three', 'four', 'five', 'six']]) {
  test(`desktop: the field stands at the bottom and the Log sits on it, ${notes.length} kept`, async ($, on) => {
    const box = anchor(await drawn($, on, 'desktop', notes))
    // All the free room goes above the Log, so nothing kept moves the field and no room parts the newest note from it.
    expect(box.props?.justifyContent).toBe('flex-end')
    const [log, field, ...more] = kids(box)
    expect(more).toEqual([])
    expect(holds(log!, says('Log'))).toBe(true)
    expect(holds(log!, isField)).toBe(false)
    // The newest note is the last one drawn, so it is the one next to the field.
    const text = JSON.stringify(log)
    const at = notes.map(note => text.indexOf(`"${note}"`)).filter(i => i >= 0)
    expect(at.length).toBe(Math.min(notes.length, 5))
    expect(at).toEqual([...at].sort((a, b) => a - b))
    if (notes.length) expect(text).toContain(`"${notes.at(-1)}"`)
    expect(holds(field!, isField)).toBe(true)
  })
}

test('terminal: the Log stays at the top and the field at the bottom', async ($, on) => {
  const box = anchor(await drawn($, on, 'terminal', ['one']))
  expect(box.props?.justifyContent).toBe('space-between')
  expect(holds(kids(box)[0]!, says('Log'))).toBe(true)
  expect(holds(kids(box).at(-1)!, isField)).toBe(true)
})

const headingRow = (tree: Node, word: string) => pathTo(tree, says(word)).at(-2)!

test('desktop: each count stands beside its heading', async ($, on) => {
  const tree = await drawn($, on, 'desktop')
  for (const word of ['Memory', 'Heads-ups', 'Log']) expect(headingRow(tree, word).props?.justifyContent).toBe(undefined)
})

test('terminal: each count stays at the far edge', async ($, on) => {
  const tree = await drawn($, on, 'terminal')
  for (const word of ['Memory', 'Log']) expect(headingRow(tree, word).props?.justifyContent).toBe('space-between')
})

test('desktop: the field and its buttons share one row that wraps when the pane is narrow', async ($, on) => {
  const composer = pathTo(await drawn($, on, 'desktop'), isField).findLast(n => n.type === 'Box' && n.props?.flexDirection === 'row')!
  expect(composer.props?.flexWrap).toBe('wrap')
  expect(holds(composer, n => n.type === 'Button' && n.props?.label === 'Draft for Claude')).toBe(true)
  // No margin pushes the buttons to a second line while the row has room.
  const buttons = kids(composer).find(n => n.type === 'Box' && holds(n, k => k.type === 'Button'))!
  expect(buttons.props?.marginTop).toBe(undefined)
})

test('terminal: the field keeps its own column, with no wrapping row', async ($, on) => {
  const path = pathTo(await drawn($, on, 'terminal'), isField)
  const box = path.findLast(n => n.type === 'Box')!
  expect(box.props?.flexDirection).toBe('column')
  expect(box.props?.flexWrap).toBe(undefined)
  expect(box.props?.gap).toBe(undefined)
})
