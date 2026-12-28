import { expect, mock, test } from 'claude-code/testing'

// The app's field as the real Desktop run showed it (19.56994.1, 2026-12-24): Enter and Keep in Log leave the text where it
// is, and the button takes the keys. What the app does with a text drawn into a field that is already there is not known: with
// Claude idle it ignored the empty one 14 times out of 14 (20.3155.1, 2026-12-25). So the field is tried four ways. `start`
// is that one: a drawn text only starts a field, and a field with another key is a new one, without the keys. `place` is the
// same for an app that tells fields apart by where they stand in the tree and not by key. In the other two a drawn text that differs from the last one replaces what the field holds, and nothing drawn is ignored or is empty.
const NONE = ['start', 'place', 'ignored', 'empty'] as const
const pane = (surface: string) => ({
  plugin: 'binnacle-hud', component: 'Pane', requestId: 'binnacle-hud', surface,
  viewport: { columns: 160, rows: 40, isFullscreen: true },
  props: { title: 'Binnacle', isFocused: true, bodyColumns: 46, placement: 'dock', scroll: { offset: 0, bodyRows: 32 }, view: {} },
}) as any

async function app($: any, on: any, none: (typeof NONE)[number] = 'start', surface = 'desktop') {
  const store: any = { log: [], view: { ring: 1, expand: 0, failed: '' } }
  const versions: Record<string, number> = {}
  const moved: string[] = []
  const refused: string[] = []
  const heldAtMove: string[] = []
  let failing = ''
  on('command.register', () => ({ value: undefined }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('ui.invalidate', () => ({ value: undefined }))
  on('session.start', (_: any, e: any) => ({ cwd: e.cwd }))
  on('ui.focus', { plugin: '*' }, (_: any, e: any) => {
    const to = e.key ?? e.element
    if (to.startsWith('thought') && to !== at) { refused.push(to); return { deny: 'not drawn' } }
    moved.push(to)
    heldAtMove.push(held)
    keysIn = to
    return { value: {} }
  })
  on('state.get', (_: any, e: any) => ({ value: { value: store[e.key], version: versions[e.key] ?? 0 } }))
  on('state.set', (_: any, e: any) => {
    if (e.key === failing) return { deny: 'planted' }
    if (e.ifVersion !== undefined && e.ifVersion !== (versions[e.key] ?? 0)) return { value: { isSet: false, version: versions[e.key] ?? 0 } }
    store[e.key] = e.value
    versions[e.key] = (versions[e.key] ?? 0) + 1
    return { value: { isSet: true, version: versions[e.key] } }
  })
  let held = '', last: string | undefined, at = '', place = '', keysIn = 'thought'
  const clock = mock.clock(on)
  await $.session.start({ cwd: '/', surface, isInteractive: true })
  let ui = await $.ui.mount(pane(surface))
  const seen = (v: string | undefined) => none === 'empty' ? v ?? '' : v
  const draw = async () => {
    await ui.unmount()
    ui = await $.ui.mount(pane(surface))
    const field = await ui.find({ type: 'Input' })
    const v = field?.props.value as string | undefined, key = String(field?.key ?? field?.props.key)
    const stands = await ui.find({ key: 'new' }) ? 'boxed' : 'bare'
    const isNew = none === 'place' ? stands !== place : key !== at
    at = key
    place = stands
    if (isNew) held = v ?? ''
    else if (none !== 'start' && none !== 'place' && seen(v) !== seen(last) && seen(v) !== undefined) held = seen(v)!
    last = v
  }
  const send = (kind: 'change' | 'submit', text = held) => ui.input({ key: at, text, kind })
  await draw()
  return {
    store, clock, moved, refused, heldAtMove, hasKeys: () => keysIn === at, field: () => at,
    fail: (key: string) => { failing = key },
    press: (key: string) => ui.press({ key }),
    text: () => held,
    // The letters go in the field at once; the panel hears of them, and draws, a moment later.
    letter: async (c: string) => { held += c; await send('change') },
    replace: async (s: string) => { held = s; await send('change') },
    echo: () => send('change'),
    hears: (s: string) => send('change', s),
    keep: () => send('submit'),
    rest: async () => { await clock.settle(); await draw(); await clock.advance(200); await clock.settle(); await draw() },
    thoughts: () => store.log.map((t: any) => t.text),
  }
}
const type = async (a: any, s: string) => { for (const c of s) await a.letter(c) }

for (const none of NONE) {
  test(`desktop: every one of five keeps empties the field, nothing drawn is ${none}`, async ($, on) => {
    const a = await app($, on, none)
    const said = ['one', 'two', 'three', 'four', 'five']
    for (const thought of said) {
      await type(a, thought)
      await a.keep()
      await a.rest()
      expect(a.text()).toBe('')
      expect(a.store.typed).toBe('')
      expect(a.hasKeys()).toBe(true)
    }
    expect(a.thoughts()).toEqual(said)
  })

  test(`desktop: typing straight on after Enter makes a thought of its own, nothing drawn is ${none}`, async ($, on) => {
    const a = await app($, on, none)
    await type(a, 'first')
    void a.keep()
    await type(a, 'second')
    await a.rest()
    expect(a.text()).toBe('second')
    await a.keep()
    await a.rest()
    expect(a.text()).toBe('')
    expect(a.thoughts()).toEqual(['first', 'second'])
  })
}

test('desktop: letters that cross the emptying draw are not lost', async ($, on) => {
  const a = await app($, on)
  await type(a, 'first')
  await a.keep()
  await a.clock.settle()
  // The field is emptied on the way to the panel hearing of the letter typed just before.
  await a.hears('firsts')
  await a.hears('e')
  await a.hears('ec')
  await a.rest()
  expect(a.text()).toBe('sec')
  await a.letter('o')
  await a.rest()
  expect(a.store.typed).toBe('seco')
})

test('desktop: words typed over the kept thought do not bring the replaced letters back', async ($, on) => {
  const a = await app($, on)
  await type(a, 'first')
  void a.keep()
  await a.letter('s')
  await a.replace('new')
  await a.rest()
  expect(a.store.typed).toBe('new')
})

test('desktop: typing that starts up to two seconds after Enter still stays apart', async ($, on) => {
  const a = await app($, on)
  await type(a, 'first')
  await a.keep()
  for (const until = Date.now() + 400; Date.now() < until;); // the panel reads the real time here
  await a.hears('firstsecond')
  await a.rest()
  expect(a.store.typed).toBe('second')
})

test('desktop: an edit that changes nothing does not keep the thought in the field', async ($, on) => {
  const a = await app($, on)
  await type(a, 'first')
  const keeping = a.keep()
  void a.echo()
  await keeping
  await a.rest()
  expect(a.text()).toBe('')
})

test('desktop: the same letter can be a thought twice', async ($, on) => {
  const a = await app($, on)
  for (let i = 0; i < 2; i++) {
    await a.letter('a')
    expect(a.store.typed).toBe('a')
    await a.keep()
    await a.rest()
    expect(a.text()).toBe('')
  }
})

// Desktop 20.3155.1, 2026-12-25: with the keys back before the emptying draw, 15 of 17 keeps left the thought in the field.
// Draft for Claude empties it first and then gives the keys back, and left nothing.
test('desktop: a keep empties the field before it gives the keys back', async ($, on) => {
  const a = await app($, on)
  for (const thought of ['one', 'two', 'three']) {
    await type(a, thought)
    await a.keep()
    await a.rest()
  }
  expect(a.moved).toEqual(['thought-1', 'thought-2', 'thought-3'])
  expect(a.heldAtMove).toEqual(['', '', ''])
})

test('desktop: a keep that fails gives the keys back too', async ($, on) => {
  const a = await app($, on)
  await type(a, 'one')
  a.fail('log')
  await a.keep()
  await a.rest()
  expect(a.moved).toEqual(['thought'])
  expect(a.text()).toBe('one')
})

// The next thought was typed into Claude's prompt.
test('desktop: a keep gives the keys back to the field, and the terminal is left alone', async ($, on) => {
  const a = await app($, on)
  await type(a, 'first')
  await a.keep()
  await a.rest()
  expect(a.moved).toEqual(['thought-1'])
  expect(a.hasKeys()).toBe(true)
  expect(a.store.view.ring).toBe(1)
})

test('terminal: a keep moves no keys', async ($, on) => {
  const a = await app($, on, 'ignored', 'terminal')
  await type(a, 'first')
  await a.keep()
  await a.rest()
  expect(a.moved).toEqual([])
})

test('desktop: drafting typed words gives the keys back to the field and empties it', async ($, on) => {
  const a = await app($, on)
  await type(a, 'a rule')
  await a.rest()
  await a.press('k-a')
  await a.rest()
  expect(a.moved).toEqual(['thought-1'])
  expect(a.text()).toBe('')
  expect(a.store.memory.map((l: any) => l.text)).toEqual(['a rule'])
})

test('desktop: a new field drawn late still gets the keys', async ($, on) => {
  const a = await app($, on)
  await type(a, 'first')
  await a.keep()
  await a.clock.settle()
  await a.clock.advance(100) // asked for before the app has drawn it, and refused
  await a.clock.settle()
  expect(a.moved).toEqual([])
  await a.rest()
  expect(a.hasKeys()).toBe(true)
  expect(a.text()).toBe('')
})

// The app draws a new field a moment after the keep, so asking for the keys at once is always refused and costs a try.
test('desktop: a new field is not asked for the keys before the app has had time to draw it', async ($, on) => {
  const a = await app($, on)
  await type(a, 'first')
  await a.keep()
  await a.clock.settle()
  expect(a.refused).toEqual([])
  await a.rest()
  expect(a.hasKeys()).toBe(true)
})

// Typing did not empty the field, so nothing may take the field away from under the typing.
test('desktop: typing alone never draws a new field', async ($, on) => {
  const a = await app($, on)
  await type(a, 'first')
  await a.rest()
  await type(a, ' and more')
  await a.rest()
  expect(a.field()).toBe('thought')
  expect(a.text()).toBe('first and more')
})

test('desktop: moving to a button and back to a new field counts as being on the field', async ($, on) => {
  const a = await app($, on)
  await type(a, 'first')
  await a.keep()
  await a.rest()
  const move = (element: string) => $.ui.focus({ component: 'Pane', requestId: 'binnacle-hud', plugin: 'binnacle-hud', element, origin: { kind: 'person' } } as any)
  await move('k-a')
  await a.clock.settle()
  expect(a.store.view.ring).toBe(2)
  await move('thought-1')
  await a.clock.settle()
  expect(a.store.view.ring).toBe(1)
})
