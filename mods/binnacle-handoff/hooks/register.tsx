import { atom, read, update } from 'claude-code'
import type { EngineInterface, PluginOptions, Register } from 'claude-code'

import type { Phase } from '../types'

// The im-down and im-up skills own the packet and its verdict. This mod only
// joins them: it asks im-down for a packet, looks at what came back, swaps the
// conversation when the person says so, and hands the packet to im-up there.
//
// It never runs a command from the project's config. A mod's process calls ask
// no permission, and that file comes with the repository. The skills run those
// commands through Claude, under the person's own permission rules.
const COMMAND = 'handoff'
const CONFIG = '.claude/session-boundary.json'
const GO = 'Start fresh'
const STAY = 'Not yet'
const CLEAR = 'Clear anyway'
const KEEP = 'Keep this session'
const AGAIN_MS = 60_000
const MARKER = '__REQUIRED__'
const UNFILLED = 'the packet still has sections to fill in'
const MANIFEST = /^<!-- SESSION-PACKET-V1\r?\n([\s\S]*?)\r?\nSESSION-PACKET-V1 -->/

const DEFAULT_CONFIG = {
  packet_dir: '.claude/session-packets',
  state_file: '.claude/session-state.json',
  receiver_checks: [{ name: 'clean-tree', command: 'git diff --quiet && git diff --cached --quiet' }],
  trusted_probe_commands: [],
  close_commit: { contains: 'SESSION-STATE:' },
}

const IDLE: Phase = { kind: 'idle' }
const phase = atom({ plugin: 'binnacle-handoff', key: 'phase' } as const, IDLE)

// State comes back as a copy, so two phases are compared by what they hold.
function isSame(a: Phase, b: Phase): boolean {
  return JSON.stringify(a) === JSON.stringify(b)
}

type Place = { head: string; branch: string; isClean: boolean }

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

// The folder goes into a command line Claude reads, so only a plain relative
// path inside the project is taken.
export function packetDirOf(text: string): string | null {
  let config: unknown
  try {
    config = JSON.parse(text.replace(/^\uFEFF/, ''))
  } catch {
    return null
  }

  const dir = isRecord(config) ? config.packet_dir : undefined
  if (typeof dir !== 'string') {
    return null
  }

  const trimmed = dir.replace(/\/+$/, '')
  const isPlain = /^[\w.-]+(\/[\w.-]+)*$/.test(trimmed) && !trimmed.split('/').includes('..')

  return isPlain ? trimmed : null
}

// Why this packet cannot start the next session, or null when it can. im-up
// still decides: this only spares a person a fresh session it would refuse.
export function problemWith(packet: string, place: Place): string | null {
  const found = MANIFEST.exec(packet)
  if (!found) {
    return 'the packet has no manifest'
  }

  let data: unknown
  try {
    data = JSON.parse(found[1] ?? '')
  } catch {
    return 'the packet manifest is not valid JSON'
  }

  const repository = isRecord(data) && isRecord(data.repository) ? data.repository : {}
  const next = isRecord(data) && isRecord(data.next_action) ? data.next_action : {}
  if (packet.includes(MARKER)) {
    return UNFILLED
  }

  if (typeof next.task !== 'string' || next.task.trim() === '') {
    return 'the packet names no next action'
  }

  if (repository.branch !== place.branch) {
    return 'the branch changed after the packet was written'
  }

  if (repository.head !== place.head) {
    return 'a commit landed after the packet was written'
  }

  return place.isClean ? null : 'there are uncommitted changes the next session would not know about'
}

// A skill is `plugin:name` from a plugin and `name` from a skills folder.
export function commandFor(names: readonly string[], skill: string): string | null {
  const own = `mrbinnacle-engineering:${skill}`

  return [own, skill].find(name => names.includes(name)) ?? null
}

async function configText($: EngineInterface): Promise<string | null> {
  return (await $.fs.exists(CONFIG)) ? String(await $.fs.read(CONFIG)) : null
}

async function git($: EngineInterface, ...args: string[]): Promise<string | null> {
  const done = await $.process.run(['git', ...args]).catch(() => null)

  return done && done.exitCode === 0 ? done.stdout.trim() : null
}

async function placeOf($: EngineInterface): Promise<Place | null> {
  const head = await git($, 'rev-parse', 'HEAD')
  const branch = await git($, 'branch', '--show-current')
  const changed = await git($, 'status', '--porcelain', '--untracked-files=no')

  return head === null || branch === null || changed === null ? null : { head, branch, isClean: changed === '' }
}

async function packetsIn($: EngineInterface, dir: string): Promise<string[]> {
  const entries = await $.fs.list(dir).catch(() => [])

  return entries
    .filter(one => one.kind === 'file' && /^[\w.-]+\.md$/.test(one.name))
    .sort((a, b) => b.mtimeMs - a.mtimeMs)
    .map(one => one.name)
}

async function check($: EngineInterface, path: string): Promise<string | null> {
  const place = await placeOf($)
  if (!place) {
    return 'git did not answer in this folder'
  }

  const packet = await $.fs.read(path).then(String, () => null)

  return packet === null ? 'the packet could not be read' : problemWith(packet, place)
}

async function skillNames($: EngineInterface): Promise<string[]> {
  return (await $.command.list()).map(one => one.name)
}

let isAsking = false
let keptAt = 0

// Asked outside any hook, so nothing waits on the person.
async function offer($: EngineInterface, path: string): Promise<void> {
  if (isAsking) {
    return
  }

  isAsking = true
  try {
    const answer = await $.ui
      .ask('The handoff is written and matches this commit. Start a fresh session from it?', {
        header: 'Handoff',
        options: [GO, STAY],
      })
      .catch(() => STAY)
    if (answer === GO) {
      await swap($, path)
    } else {
      $.ui.toast(`Handoff kept. Type /${COMMAND} go when you want the fresh session.`)
    }
  } finally {
    isAsking = false
  }
}

async function swap($: EngineInterface, path: string): Promise<void> {
  // The tree can move while the question waits.
  const problem = await check($, path)
  if (problem) {
    $.ui.toast(`Not started: ${problem}. Type /${COMMAND} with what comes next to write a new one.`)

    return
  }

  const opener = commandFor(await skillNames($), 'im-up')
  if (!opener) {
    $.ui.toast('Not started: the im-up skill is not loaded, so nothing would check the packet.')

    return
  }

  // The packet just passed, so the /clear question below lets this through.
  try {
    const loaded = await $.session.load({ messages: [] })
    if (loaded.skip !== undefined) {
      $.ui.toast(`Not started: ${loaded.skip}`)

      return
    }
  } catch (error) {
    $.ui.toast(`Not started: ${error instanceof Error ? error.message : 'the session could not be swapped here'}`)

    return
  }

  await update($, phase, now => (now.kind === 'ready' && now.path === path ? IDLE : now))
  await $.command.run({ command: opener, args: path }).catch(() => {
    // A toast is gone in seconds, and after the swap nothing else names the packet.
    $.ui.log(`Fresh session ready. Type: /${opener} ${path}`)
  })
}

// After each of Claude's turns while a packet is being written.
async function look($: EngineInterface): Promise<void> {
  const now = await read($, phase)
  if (now.kind !== 'writing') {
    return
  }

  const dir = packetDirOf((await configText($)) ?? '')
  const name = dir === null ? undefined : (await packetsIn($, dir)).find(one => !now.before.includes(one))
  if (dir === null || name === undefined) {
    return
  }

  const path = `${dir}/${name}`
  const problem = await check($, path)
  if (problem) {
    // An unfilled one is Claude still at work; anything else needs the person.
    if (problem !== UNFILLED) {
      $.ui.toast(`Handoff not ready: ${problem}.`)
    }

    return
  }

  // A cancel or a newer /handoff can land during the checks above; it wins.
  const ready: Phase = { kind: 'ready', path }
  const stored = await update($, phase, latest => (isSame(latest, now) ? ready : latest))
  if (isSame(stored, ready)) {
    await offer($, path)
  }
}

async function setUp($: EngineInterface): Promise<string> {
  if (await $.fs.exists(CONFIG)) {
    return `${CONFIG} is already here. Type /${COMMAND} and what comes next.`
  }

  if ((await git($, 'rev-parse', 'HEAD')) === null) {
    return 'A handoff is tied to a commit, so this folder needs to be a git repository with at least one commit.'
  }

  await $.fs.write(CONFIG, `${JSON.stringify(DEFAULT_CONFIG, null, 2)}\n`)

  return [
    `Wrote ${CONFIG}. Each handoff makes one commit, holding ${DEFAULT_CONFIG.state_file}.`,
    'The next session checks that the working tree is clean. Add your test command to receiver_checks to have it run that too.',
    `Commit the file, then type /${COMMAND} and what comes next.`,
  ].join('\n')
}

async function begin($: EngineInterface, purpose: string): Promise<string> {
  const text = await configText($)
  if (text === null) {
    return `This project is not set up for handoffs. Type /${COMMAND} setup to add ${CONFIG}.`
  }

  const dir = packetDirOf(text)
  if (dir === null) {
    return `${CONFIG} needs a packet_dir: a plain folder inside the project, such as ${DEFAULT_CONFIG.packet_dir}.`
  }

  const closer = commandFor(await skillNames($), 'im-down')
  if (!closer) {
    return 'The im-down skill is not loaded. Install mrbinnacle-engineering, then run /reload-plugins.'
  }

  const before = await packetsIn($, dir)
  const writing: Phase = { kind: 'writing', before }
  await update($, phase, () => writing) // overwrite: the person just asked for a new handoff, which replaces any other
  // A command run inside this one would wait on it.
  void $.clock
    .sleep(0)
    .then(() => $.command.run({ command: closer, args: purpose }))
    .catch(async () => {
      await update($, phase, now => (isSame(now, writing) ? IDLE : now))
      $.ui.log(`Could not start the handoff. Type: /${closer} ${purpose}`)
    })

  return 'Writing the handoff. You will be asked before anything is cleared.'
}

async function go($: EngineInterface): Promise<string> {
  const now = await read($, phase)
  if (now.kind !== 'ready') {
    return `No handoff is ready. Type /${COMMAND} and what comes next.`
  }

  const problem = await check($, now.path)
  if (problem) {
    await update($, phase, latest => (isSame(latest, now) ? IDLE : latest))

    return `That handoff is out of date: ${problem}. Type /${COMMAND} and what comes next.`
  }

  void $.clock.sleep(0).then(() => swap($, now.path)).catch(() => undefined)

  return 'Starting a fresh session from the handoff.'
}

export const register: Register = (on, options: PluginOptions) => {
  const isGuarding = options.clear !== 'off'

  on('session.start', async ($, e, next) => {
    const started = await next(e)
    const registered = await $.command
      .register({
        name: COMMAND,
        description: 'End this session with a checked packet, then start the next one from it',
        argumentHint: '[what comes next]',
        isTerminalOnly: true,
      })
      .catch(() => ({ command: '' }))
    if (registered.command !== COMMAND) {
      $.ui.toast(`binnacle-handoff could not register /${COMMAND}: another command holds the name.`)
    }

    return started
  })

  on('command.run', { command: COMMAND }, async ($, e) => {
    // Clearing a conversation is the person's act, never another plugin's.
    if (e.origin.kind !== 'composer') {
      return { text: `/${COMMAND} runs only when you type it.` }
    }

    const typed = e.args.trim()
    const word = typed.toLowerCase()
    if (word === 'setup') {
      return { text: await setUp($) }
    }

    if (word === 'go') {
      return { text: await go($) }
    }

    if (word === 'cancel') {
      await update($, phase, () => IDLE) // overwrite: cancel drops whatever is under way

      return { text: 'Handoff dropped. Any packet already written stays on disk.' }
    }

    return {
      text: typed === '' ? `Type /${COMMAND} and what the next session should do.` : await begin($, typed),
    }
  })

  // Subagents fire this too (`e.agentId`); only the main loop's turn counts.
  on('turn.complete', async ($, e, next) => {
    const result = await next(e)
    if (e.agentId === undefined) {
      void look($).catch(() => undefined)
    }

    return result
  })

  // A person must always be able to clear: a second /clear within a minute
  // goes through unasked, and so does any failure before the question.
  on('session.load', async ($, e, next) => {
    const isClear = e.id === undefined && e.messages?.length === 0
    if (!isGuarding || !isClear || Date.now() - keptAt < AGAIN_MS) {
      return next(e)
    }

    const isSetUp = await $.fs.exists(CONFIG).catch(() => false)
    const rows = isSetUp ? await $.session.messages().catch(() => []) : []
    if (!rows.some(one => one.role === 'user')) {
      return next(e)
    }

    const now = await read($, phase)
    if (now.kind === 'ready' && (await check($, now.path).catch(() => 'unknown')) === null) {
      return next(e)
    }

    const answer = await $.ui
      .ask('This session has no handoff for the current commit. Clear it anyway?', {
        header: 'Clear',
        options: [CLEAR, KEEP],
      })
      .catch(() => KEEP)
    if (answer === CLEAR) {
      return next(e)
    }

    keptAt = Date.now()

    return { skip: `Session kept. Type /${COMMAND} and what comes next, or /clear again to clear it.` }
  })
}
