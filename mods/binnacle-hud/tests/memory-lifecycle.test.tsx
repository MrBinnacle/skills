import { expect, mock, test } from 'claude-code/testing'

// Memory's lifecycle, walked on the real mod. `model` below is its
// chart as code. Every state two draft lines can reach is entered, every event is tried in it, and the pane,
// the buttons and the instructions Claude would get are compared with the chart.
const T0 = 1_794_600_000_000
const hhmm = (at: number) => new Date(at).toTimeString().slice(0, 5)
const PANE = {
  plugin: 'binnacle-hud', component: 'Pane', requestId: 'binnacle-hud', surface: 'desktop',
  viewport: { columns: 160, rows: 40, isFullscreen: true },
  props: { title: 'Binnacle', isFocused: true, bodyColumns: 40, placement: 'dock', scroll: { offset: 0, bodyRows: 40 }, view: {} },
} as const

type Model = { draft: string[]; approved: string[] | null; active: string[]; carried: boolean; since: number }
const eq = (a: string[], b: string[]) => a.join('\n') === b.join('\n')
const EVENTS: Record<string, (m: Model, now: number) => Model | null> = {
  'draft A': m => m.draft.length < 2 ? { ...m, draft: [...m.draft, 'A'] } : null,
  'draft B': m => m.draft.length < 2 ? { ...m, draft: [...m.draft, 'B'] } : null,
  'remove first line': m => m.draft.length ? { ...m, draft: m.draft.slice(1) } : null,
  send: m => canSend(m) ? { ...m, approved: m.draft, carried: false } : null,
  withdraw: m => m.approved?.length ? { ...m, approved: [], carried: false } : null,
  message: (m, now) => m.approved ? { ...m, active: m.approved, carried: true, since: m.carried ? m.since : now } : m,
}
const canSend = (m: Model) => m.draft.length > 0 && !(m.approved && eq(m.draft, m.approved))

// The one state name each model state shows, whether its dot is green, and the second heading when the draft differs.
const chart = (m: Model): { says: string; green: boolean; draftHeading: boolean } => {
  const draftHeading = !!m.approved && m.draft.length > 0 && !eq(m.draft, m.approved)
  if (!m.approved) return { says: m.draft.length ? 'Draft, not sent' : 'Nothing sent', green: false, draftHeading }
  if (!m.approved.length) return { says: m.carried || !m.active.length ? 'Withdrawn' : 'Withdrawn · leaves with your next message', green: false, draftHeading }
  if (!m.carried) return { says: 'Approved · applies on your next message', green: false, draftHeading }
  if (eq(m.draft, m.approved)) return { says: `Active in Claude since ${hhmm(m.since)}`, green: true, draftHeading }
  return { says: m.draft.length ? 'Active in Claude' : 'Previous Memory still active', green: true, draftHeading }
}

for (const known of [true, false]) {
  test(`every Memory state and event matches the chart, ${known ? 'session seen from its start' : 'resumed session'}`, { timeoutMs: 60_000 }, async ($: any, on: any) => {
    let store: Record<string, any> = {}
    let version = 0
    on('command.register', () => ({ value: undefined }))
    on('ui.open', () => ({ value: { isPlaced: true } }))
    on('ui.focus', () => ({ value: {} }))
    on('ui.invalidate', () => ({ value: undefined }))
    on('session.start', (_: unknown, e: any) => ({ cwd: e.cwd }))
    on('session.turns', () => ({ value: known ? 0 : 4 }))
    on('state.get', (_: unknown, e: any) => ({ value: { value: store[e.key], version } }))
    on('state.set', (_: unknown, e: any) => { store[e.key] = e.value; return { value: { isSet: true, version: ++version } } })
    on('prompt.section', (_: unknown, e: any) => ({ text: e.text }))
    on('tool.call', (_: unknown, e: any) => ({ result: { answers: { [e.questions[0].question]: /^Take/.test(e.questions[0].question) ? 'Withdraw Memory' : 'Send' } } }))
    const clock = mock.clock(on, { now: T0 })
    await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

    let now = T0
    const look = async () => { const ui = await $.ui.mount(PANE); const tree = await ui.drawn(); return { ui, tree, text: JSON.stringify(tree) } }
    const dots = (n: any): { color: string; words: string }[] => n?.children?.[0]?.children?.[0] === '● '
      ? [{ color: n.children[0].props.color, words: n.children[1].children[0] }] : (Array.isArray(n?.children) ? n.children : []).flatMap(dots)
    const carry = async () => (await $.prompt.section({ name: 'memory', text: 'core' })).text as string
    const act = async (event: string) => {
      if (event === 'message') return void await carry()
      if (event.startsWith('draft')) store.typed = event.slice(-1)
      const { ui } = await look()
      const first = store.memory?.[0]?.id
      await ui.press({ key: event === 'send' ? 'k-s' : event === 'withdraw' ? 'k-w' : event.startsWith('draft') ? 'k-a' : `rm-${first}` })
      await ui.unmount()
    }

    const check = async (m: Model, path: string) => {
      const { ui, tree, text } = await look()
      const want = chart(m)
      const [status, second] = dots(tree)
      const got = { says: status?.words, green: status?.color === 'success', draftHeading: second?.words === 'Your unsent draft',
        send: !!await ui.find({ key: 'k-s' }), withdraw: !!await ui.find({ key: 'k-w' }) }
      await ui.unmount()
      expect({ path, ...got }).toEqual({ path, ...(known ? want : { says: 'Previous Memory unverified', green: false, draftHeading: want.draftHeading }),
        send: canSend(m), withdraw: !!m.approved?.length })
      if (!known) expect(text).not.toContain('"success"')
      // The draft is headed once, and its lines are marked as added only against approved lines they differ from.
      // After a withdrawal there are none: the draft reads as a plain draft, not as lines added to an empty Memory.
      const headings = text.split('"Your unsent draft"').length - 1
      const marked = text.includes('"+ "')
      expect({ path, headings, marked }).toEqual({ path, headings: want.draftHeading ? 1 : 0,
        marked: known && want.draftHeading && !!m.approved?.length && m.draft.some(l => !m.approved!.includes(l)) })
      // Whatever the draft says, Claude gets the approved lines and nothing else. Asked on a copy, so the look changes nothing.
      const held = structuredClone(store)
      const lines = (await carry()).split('\n').filter(l => l === 'A' || l === 'B')
      store = held
      expect({ path, lines }).toEqual({ path, lines: m.approved ?? [] })
    }

    const start: Model = { draft: [], approved: null, active: [], carried: false, since: 0 }
    const id = (m: Model) => JSON.stringify([m.draft, m.approved, m.active, m.carried])
    const queue = [{ m: start, store: structuredClone(store), path: 'start' }]
    const met = new Set([id(start)])
    await check(start, 'start')
    while (queue.length) {
      const at = queue.shift()!
      for (const [event, step] of Object.entries(EVENTS)) {
        store = structuredClone(at.store)
        await clock.advance(60_000); now += 60_000
        const next = step(at.m, now)
        if (!next) continue
        await act(event)
        const path = `${at.path} > ${event}`
        if (met.has(id(next))) continue
        met.add(id(next))
        await check(next, path)
        queue.push({ m: next, store: structuredClone(store), path })
      }
    }
    expect(met.size).toBeGreaterThan(100)
  })
}
