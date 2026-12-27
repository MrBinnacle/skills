import { expect, test } from 'claude-code/testing'
import type { On } from 'claude-code'
import type { Engine } from 'claude-code/testing'

import { cardText, offerForSession } from '../hooks/register'

// One heads-up is one turn id (`offeredTurn`), whatever its headline: Binnacle HUD keeps the same id as `key`.

const SESSION = 'this-session'
const LINE = 'Check the migration.'
const keyOf = (n: number) => `00000000-0000-4000-8000-${n.toString(16).padStart(12, '0')}`
const rowOf = (n: number | null, line = LINE, explanation = '') =>
  ({ id: SESSION, ...(n === null ? {} : { offeredTurn: keyOf(n) }), view: { kind: 'offer', line, explanation } })
const land = async () => { for (let i = 0; i < 3000; i++) await Promise.resolve() }
const COMPUTER = { deliver: 'computer' }

// The side agent: `/raise <json>` makes one write of its own, to its state or its store.
const AGENT = {
  plugins: [{
    name: 'cc-plugin-you-should-know', tier: 'builtin' as const,
    register: (on: any) => {
      on('command.run', { command: 'raise' }, async ($: any, e: { args: string }) => {
        const { state, store } = JSON.parse(e.args)
        await (state ? $.state.set({ plugin: 'cc-plugin-you-should-know', key: 'view' }, state) : $.store.set('sessions', store))
        return { text: '' }
      })
    },
  }],
}
const raise = async ($: any, write: { state?: unknown; store?: unknown[] }) => {
  await $.command.run({ command: 'raise', origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 40 }, args: JSON.stringify(write) })
  await land()
}
const tips = ($: Engine, args = '') =>
  $.command.run({ command: 'tips', args, origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 40 } })
const NOTHING = 'Nothing from the side agent is waiting.'

type Seed = { file?: ReturnType<typeof rowOf>; mine?: Record<string, unknown>; hud?: object[]; answer?: (question: string) => Promise<string> | string; drop?: boolean }
async function world($: Engine, on: On, seed: Seed = {}) {
  const mine: Record<string, any> = { ...seed.mine }
  const hud = seed.hud ?? []
  const prompts: string[] = [], contexts: string[][] = [], toasts: string[] = [], asks: string[] = []
  let file = seed.file
  on('env.get', (_$, e) => ({ value: e.name === 'HOME' ? '/home/me' : undefined }))
  on('fs.list', () => ({ value: [{ name: 'cc-plugin-you-should-know_builtin-1.json', kind: 'file', size: 1, mtimeMs: 0, isLink: false }] }))
  on('fs.read', () => ({ value: JSON.stringify({ sessions: file ? [file] : [] }) }))
  on('session.id', () => ({ value: SESSION }))
  on('session.surfaces', () => ({ value: [] }))
  on('command.register', () => ({ value: { command: 'tips' } }))
  on('session.start', (_$, e) => ({ cwd: e.cwd }))
  on('state.get', (_$, e) => ({ value: { value: (e.plugin as string) === 'binnacle-hud' ? { list: hud } : mine[e.key], version: 0 } }) as never)
  on('state.set', (_$, e) => { mine[e.key] = e.value; return { value: { isSet: true, version: 0 } } })
  on('store.set', () => ({ value: undefined }) as never)
  on('prompt.submit', (_$, e) => {
    if (seed.drop) return { drop: 'refused by a guard' } as never
    prompts.push(e.text)
    contexts.push([...(e.context ?? [])])
    return { text: e.text }
  })
  on('ui.toast', (_$, e) => { toasts.push(e.text); return { value: undefined } })
  on('tool.call', async (_$, e) => {
    if (e.tool !== 'AskUserQuestion') return { result: 'sent' }
    const question = (e.questions as { question: string }[])[0]?.question ?? ''
    asks.push(question)
    const said = (await seed.answer?.(question)) ?? 'later'
    return { result: { answers: { [question]: said } }, text: `"${question}"="${said}"` }
  })
  on('clock.sleep', () => ({ value: undefined }))
  on('clock.now', () => ({ value: 1_000_000_000 }))
  on('turn.start', (_$, e) => ({ turnId: e.turnId }))
  on('turn.complete', (_$, e) => ({ text: e.answer }))
  on('tool.check', () => ({ decision: 'allow' as const }))
  await $.session.start({ cwd: '/', surface: 'mobile', isInteractive: true })
  await land()
  let turns = 0
  const turnEnds = async (next?: ReturnType<typeof rowOf>) => {
    file = next ?? file
    const turnId = `t${++turns}`
    await $.turn.start({ text: 'main', turnId })
    await $.turn.complete({ answer: '', durationMs: 1, isAborted: false, reason: 'answer', turnId })
    await land()
  }
  const set = (row: ReturnType<typeof rowOf>) => { file = row }
  return { mine, hud, prompts, contexts, toasts, asks, turnEnds, set }
}
const BAND = `Here is a note offered by a side agent:\n\n> Heads up · ${LINE}`
const typed = ($: Engine, text: string) => $.prompt.submit({ text, wait: false, origin: { kind: 'composer' } })
const card = (line: string) =>
  ({ plugin: 'tips-anywhere', component: 'CommandOutput', surface: 'terminal', props: { command: 'tips', args: '', text: cardText({ line, explanation: '' }), isErrored: false } }) as const

test('an offer carries its turn id, and one without a turn id is still an offer', () => {
  const at = (row: object) => offerForSession({ sessions: [row] }, SESSION)
  expect(at(rowOf(1, 'Check\n\tthe migration.'))).toEqual({ key: keyOf(1), line: LINE, spaced: 'Check  the migration.', explanation: '' })
  expect(at(rowOf(null))).toEqual({ line: LINE, explanation: '' })
  expect(at({ ...rowOf(null), offeredTurn: 'turn-1' })).toEqual({ line: LINE, explanation: '' })
})

test('one heads-up, written many times, is delivered and handed over once', { options: COMPUTER }, async ($, on) => {
  const w = await world($, on, { file: rowOf(1) })
  await w.turnEnds()
  await tips($, 'do')
  await land()
  await w.turnEnds(rowOf(1, 'Check  the migration.'))
  expect((await tips($)).text).toBe(NOTHING)
  expect([w.toasts.length, w.prompts.length]).toEqual([1, 1])
})

test('two plainly different heads-ups are both delivered', { options: COMPUTER }, async ($, on) => {
  const w = await world($, on, { file: rowOf(1) })
  await tips($, 'do')
  await w.turnEnds(rowOf(2, 'Another note.'))
  await tips($, 'do')
  await land()
  expect(w.prompts.map(p => [LINE, 'Another note.'].filter(l => p.includes(l)))).toEqual([[LINE], ['Another note.']])
})

for (const word of ['do', 'skip']) {
  test(`after /tips ${word}, a later heads-up with the same headline is delivered`, { options: COMPUTER }, async ($, on) => {
    const w = await world($, on, { file: rowOf(1, LINE, 'In service A.') })
    await tips($, word)
    await land()
    const before = w.prompts.length
    await w.turnEnds(rowOf(2, LINE, 'In service B.'))
    expect((await tips($, 'why')).text).toBe('In service B.')
    expect((await tips($, 'do')).text).toContain('Handed to Claude.')
    await land()
    expect(w.prompts.length).toBe(before + 1)
    expect(w.prompts.at(-1)).toContain('In service B.')
  })
}

test('details shown for one heads-up are not taken as shown for another with its headline', { options: COMPUTER }, async ($, on) => {
  const w = await world($, on, { file: rowOf(1, LINE, 'In service A.') })
  let ui = await $.ui.mount(card(LINE))
  await ui.press({ key: 'why' })
  await ui.unmount()
  ui = await $.ui.mount(card(LINE))
  expect(await ui.find({ type: 'Text', text: /service A/ })).toBeDefined()
  await ui.unmount()
  await w.turnEnds(rowOf(2, LINE, 'In service B.'))
  ui = await $.ui.mount(card(LINE))
  expect(await ui.find({ type: 'Text', text: /service B/ })).toBeUndefined()
  await ui.unmount()
  await tips($, 'do')
  await land()
  expect(w.prompts.length).toBe(1)
  expect(w.prompts[0]).not.toContain('In service B.')
})

test('two live heads-ups with one headline: the answer to the first acts on the first, and the second is asked about', { options: { deliver: 'buttons' } }, async ($, on) => {
  let answer = (_: string) => {}
  const w = await world($, on, { file: rowOf(1), answer: () => new Promise<string>(done => { answer = done }) })
  expect(w.asks.length).toBe(1)
  await w.turnEnds(rowOf(2))
  answer('Hand to Claude')
  await land()
  expect(w.prompts.length).toBe(1)
  expect(w.mine.outcomes[keyOf(1)]).toBe('handed')
  expect(w.mine.outcomes[keyOf(2)]).toBeUndefined()
  await w.turnEnds()
  expect(w.asks.length).toBe(2)
  answer('Hand to Claude')
  await land()
  expect(w.prompts.length).toBe(2)
  await w.turnEnds()
  expect(w.asks.length).toBe(2)
})

test('a second press on a card, or a late answer to its question, changes nothing once the heads-up is handed over', { options: { deliver: 'buttons' } }, async ($, on) => {
  let answer = (_: string) => {}
  const w = await world($, on, { file: rowOf(1), answer: () => new Promise<string>(done => { answer = done }) })
  const ui = await $.ui.mount(card(LINE))
  await ui.press({ key: 'act' })
  await land()
  await ui.press({ key: 'act' })
  await land()
  answer('Dismiss')
  await land()
  await ui.unmount()
  expect(w.prompts.length).toBe(1)
  expect(w.mine.outcomes[keyOf(1)]).toBe('handed')
})

test('a refused hand-over is waiting again, and its headline is not left settled', { options: COMPUTER }, async ($, on) => {
  const w = await world($, on, { file: rowOf(1), drop: true })
  await tips($, 'do')
  await land()
  expect(w.toasts.at(-1)).toContain('/tips shows it again.')
  expect(w.mine.outcomes).toEqual({})
  expect((await tips($)).text).toContain(LINE)
})

// --- Binnacle HUD beside this mod --------------------------------------------

for (const line of [LINE, 'Check  the migration.', 'Check \u2714 the plan.']) {
  test(`a heads-up the HUD sent first, kept there as "${line}", is not sent again or asked about`, { options: { deliver: 'buttons' } }, async ($, on) => {
    const w = await world($, on, { file: rowOf(1), hud: [{ key: keyOf(1), line, how: 'own turn' }] })
    await tips($, 'do')
    await land()
    expect([w.asks, w.prompts]).toEqual([[], []])
  })
}

test('a heads-up with the headline of one the HUD sent is still asked about and handed over', { options: { deliver: 'buttons' } }, async ($, on) => {
  const w = await world($, on, { file: rowOf(2), hud: [{ key: keyOf(1), line: LINE, how: 'own turn' }], answer: () => 'Hand to Claude' })
  expect(w.asks.length).toBe(1)
  expect(w.prompts.length).toBe(1)
})

test('of two notes the HUD holds with one headline, only the one with the same turn id counts', { options: COMPUTER }, async ($, on) => {
  const hud = [{ key: keyOf(1), line: LINE, how: 'own turn' }, { key: keyOf(2), line: LINE, how: 'waiting' }]
  const w = await world($, on, { file: rowOf(1), hud })
  expect((await tips($, 'do')).text).toBe('Already settled.')
  await w.turnEnds(rowOf(2))
  expect((await tips($, 'do')).text).toContain('Handed to Claude.')
  await land()
  expect(w.prompts.length).toBe(1)
})

// A HUD from before ids reads an outcome by its headline, trimmed; a newer one must see that entry is a copy.
test('an outcome is kept under the turn id, and under the headline and a space for an older HUD', { options: COMPUTER }, async ($, on) => {
  const w = await world($, on, { file: rowOf(1) })
  await tips($, 'skip')
  expect(w.mine.outcomes).toEqual({ [keyOf(1)]: 'dismissed', [`${LINE} `]: 'dismissed' })
  await w.turnEnds(rowOf(2, 'Another\n\tnote.'))
  await tips($, 'skip')
  expect(w.mine.outcomes).toMatchObject({ [keyOf(2)]: 'dismissed', 'Another note. ': 'dismissed', 'Another  note. ': 'dismissed' })
})

// --- state a version before ids left behind ----------------------------------

test('a heads-up an older version settled is not raised again, and a later one with its headline is', { options: COMPUTER }, async ($, on) => {
  const w = await world($, on, { file: rowOf(1), mine: { outcomes: { [LINE]: 'handed' } } })
  await w.turnEnds()
  expect((await tips($)).text).toBe(NOTHING)
  expect(w.toasts).toEqual([])
  expect(w.mine.outcomes[LINE]).toBeUndefined()
  await w.turnEnds(rowOf(2))
  expect((await tips($)).text).toContain(LINE)
})

test('an outcome an older version left does not settle a heads-up that comes after the start', { options: COMPUTER }, async ($, on) => {
  const w = await world($, on, { mine: { outcomes: { [LINE]: 'handed' } } })
  await w.turnEnds(rowOf(2))
  expect((await tips($)).text).toContain(LINE)
})

test('nor one that is already waiting here under its turn id when the session starts again', { options: COMPUTER }, async ($, on) => {
  const w = await world($, on, { file: rowOf(2), mine: { outcomes: { [LINE]: 'handed' }, tip: { key: keyOf(2), line: LINE, explanation: '' } } })
  expect((await tips($)).text).toContain(LINE)
  expect(w.mine.outcomes).toEqual({ [LINE]: 'handed' })
})

test('the outcome of one heads-up does not settle another with its headline at the next start', { options: COMPUTER }, async ($, on) => {
  await world($, on, { file: rowOf(2), mine: { outcomes: { [keyOf(1)]: 'handed', [`${LINE} `]: 'handed' } } })
  expect((await tips($)).text).toContain(LINE)
})

test('a waiting heads-up an older version kept takes its turn id and is not delivered twice', { options: COMPUTER }, async ($, on) => {
  const w = await world($, on, { file: rowOf(1), mine: { tip: { line: LINE, explanation: '' } } })
  expect(w.toasts).toEqual([])
  await tips($, 'do')
  await land()
  await w.turnEnds()
  expect(w.prompts.length).toBe(1)
  expect(w.mine.outcomes[keyOf(1)]).toBe('handed')
  expect((await tips($)).text).toBe(NOTHING)
})

// --- one heads-up written twice, with and without its turn id ------------------

for (const order of ['before', 'after']) {
  test(`a write without the turn id ${order} the one with it is the same heads-up`, { ...AGENT, options: { deliver: 'buttons' } }, async ($, on) => {
    let answer = (_: string) => {}
    const w = await world($, on, { answer: () => new Promise<string>(done => { answer = done }) })
    const [bare, whole] = [{ state: { kind: 'offer', line: LINE, explanation: '' } }, { store: [rowOf(1)] }]
    await raise($, order === 'before' ? bare : whole)
    await raise($, order === 'before' ? whole : bare)
    expect([w.asks.length, w.toasts.length]).toEqual([1, 1])
    answer('Hand to Claude')
    await land()
    expect(w.mine.outcomes[keyOf(1)]).toBe('handed')
    await raise($, bare)
    await raise($, whole)
    expect([w.asks.length, w.toasts.length, w.prompts.length]).toEqual([1, 1, 1])
  })
}

test('a question held back while the turn id arrives is still asked', { ...AGENT, options: { deliver: 'buttons' } }, async ($, on) => {
  // The HUD sent another note with this headline, which only the id tells apart.
  const w = await world($, on, { hud: [{ key: keyOf(1), line: LINE, how: 'waiting' }, { key: keyOf(3), line: LINE, how: 'own turn' }] })
  await $.turn.start({ text: 'main', turnId: 'busy' })
  await raise($, { state: { kind: 'offer', line: LINE, explanation: '' } })
  await raise($, { store: [rowOf(1)] })
  expect(w.asks.length).toBe(0)
  await w.turnEnds()
  expect(w.asks.length).toBe(1)
})

// --- texts that carry only the headline ----------------------------------------

test("a send from Claude Code's own row settles the waiting heads-up, not an earlier one with its headline", { options: COMPUTER }, async ($, on) => {
  const w = await world($, on, { file: rowOf(1) })
  await tips($, 'do')
  await w.turnEnds(rowOf(2))
  await typed($, BAND)
  expect(w.contexts.at(-1)).toEqual([])
  expect(w.mine.outcomes[keyOf(2)]).toBe('handed')
  expect((await tips($)).text).toBe(NOTHING)
  await typed($, BAND)
  expect(w.contexts.at(-1)!.join()).toContain('already handed this heads-up to you')
})

test('a heads-up sent from the row before this mod saw it is not raised afterwards', { options: COMPUTER }, async ($, on) => {
  const w = await world($, on, { mine: { outcomes: { [keyOf(1)]: 'handed', [`${LINE} `]: 'handed' } } })
  await w.turnEnds()
  const seen = w.toasts.length
  // The file gains the note with no write this mod could see; the turn that the send starts then ends.
  w.set(rowOf(2))
  await typed($, BAND)
  expect(w.contexts.at(-1)).toEqual([])
  await w.turnEnds()
  expect(w.toasts.length).toBe(seen)
  expect(w.mine.outcomes[keyOf(2)]).toBe('handed')
})

test("a send from the row settles the heads-up waiting here when the store file does not hold it", { ...AGENT, options: COMPUTER }, async ($, on) => {
  const w = await world($, on)
  await raise($, { store: [rowOf(1)] })
  await typed($, BAND)
  expect(w.mine.outcomes[keyOf(1)]).toBe('handed')
})

test('a card shows buttons for the waiting heads-up, and the latest outcome when none waits', { options: COMPUTER }, async ($, on) => {
  const w = await world($, on, { file: rowOf(1) })
  await tips($, 'do')
  await land()
  let ui = await $.ui.mount(card(LINE))
  expect(await ui.find({ type: 'Text', text: /Handed to Claude/ })).toBeDefined()
  expect(await ui.find({ key: 'act' })).toBeUndefined()
  await ui.unmount()
  await w.turnEnds(rowOf(2))
  ui = await $.ui.mount(card(LINE))
  expect(await ui.find({ type: 'Text', text: /Handed to Claude/ })).toBeUndefined()
  await ui.press({ key: 'skip' })
  await ui.unmount()
  ui = await $.ui.mount(card(LINE))
  expect(await ui.find({ type: 'Text', text: /Dismissed/ })).toBeDefined()
  expect(w.mine.outcomes).toMatchObject({ [keyOf(1)]: 'handed', [keyOf(2)]: 'dismissed' })
  await ui.unmount()
})
