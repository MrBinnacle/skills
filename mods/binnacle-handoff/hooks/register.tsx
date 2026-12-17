import { atom, read, update } from 'claude-code'
import type { EngineInterface, PluginOptions, Register } from 'claude-code'

import type { Phase, Ready } from '../types'

// The im-down and im-up skills own the packet and its verdict. This mod only
// joins them: it asks im-down for a packet, waits for im-down's validator to
// accept it, swaps the conversation when the person says so, and hands the
// packet to im-up there.
//
// One answer buys one swap, of one packet, in one conversation. `take` spends it.
//
// It never runs a command from the project's config. A mod's process calls ask
// no permission, and that file comes with the repository. The skills run those
// commands through Claude, under the person's own permission rules.
const PLUGIN = 'binnacle-handoff'
const COMMAND = 'handoff'
const CLOSER = 'mrbinnacle-engineering:im-down'
const OPENER = 'mrbinnacle-engineering:im-up'
const CONFIG = '.claude/session-boundary.json'
const GO = 'Start fresh'
const STAY = 'Not yet'
const CLEAR = 'Clear anyway'
const KEEP = 'Keep this session'
const AGAIN_MS = 60_000
const MARKER = '__REQUIRED__'
const UNTRACKED = 'the list of files in no commit changed since you were asked'
// What im-down names a packet. Anything else in that folder is somebody's work.
const PACKET_NAME = /^\d{8}T\d{6}Z-[0-9a-f]{8}\.md$/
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

// Moves the phase only if it is still `from`, and says whether this call did it.
// Of two callers holding the same answer, one gets true.
async function take($: EngineInterface, from: Phase, to: Phase): Promise<boolean> {
  let isMine = false
  await update($, phase, latest => {
    isMine = isSame(latest, from)

    return isMine ? to : latest
  })

  return isMine
}

async function digestOf(text: string): Promise<string> {
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text)))

  return [...bytes].map(one => one.toString(16).padStart(2, '0')).join('')
}

type Place = { head: string; branch: string; isClean: boolean; untracked: string[] }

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

  const parts = dir.split('/').filter((part, at) => part !== '.' && !(part === '' && at > 0))
  const isPlain = parts.length > 0 && parts.every(part => /^[\w.][\w.-]*$/.test(part) && part !== '..')

  return isPlain ? parts.join('/') : null
}

// The packet id in the last receipt this output holds, if that receipt accepted.
export function acceptedIn(output: string): string | null {
  let last: Record<string, unknown> | null = null
  for (const [block] of output.matchAll(/^\{\r?\n[\s\S]*?^\}/gm)) {
    try {
      const data: unknown = JSON.parse(block)
      last = isRecord(data) && 'verdict' in data ? data : last
    } catch {
      // Not a receipt.
    }
  }

  return last?.verdict === 'ACCEPTED' && typeof last.packet_id === 'string' ? last.packet_id : null
}

// im-down's own validator, run as a producer. Opening a packet is not closing one.
export function isProducerCheck(command: unknown): boolean {
  return typeof command === 'string' && /validate_packet\.py\b/.test(command) && !/--mode[ =]["']?receive/.test(command)
}

function manifestOf(packet: string): Record<string, unknown> | null {
  try {
    const data: unknown = JSON.parse(MANIFEST.exec(packet)?.[1] ?? '')

    return isRecord(data) ? data : null
  } catch {
    return null
  }
}

// Why an accepted packet no longer fits this tree, or null when it does. im-down's
// validator judged the packet itself, and im-up judges it again in the new session.
export function problemWith(packet: string, place: Place): string | null {
  const data = manifestOf(packet)
  if (!data) {
    return 'the packet has no readable manifest'
  }

  const repository = isRecord(data.repository) ? data.repository : {}
  if (packet.includes(MARKER)) {
    return 'the packet still has sections to fill in'
  }

  if (repository.branch !== place.branch) {
    return 'the branch changed after the packet was written'
  }

  if (repository.head !== place.head) {
    return 'a commit landed after the packet was written'
  }

  return place.isClean ? null : 'there are uncommitted changes the next session would not know about'
}

// What the person reads before anything is cleared.
export function questionFor(packet: string, untracked: readonly string[]): string {
  const next = manifestOf(packet)?.next_action
  const task = isRecord(next) && typeof next.task === 'string' ? next.task.replace(/\s+/g, ' ').trim() : ''
  const shown = task.length > 160 ? `${task.slice(0, 157)}...` : task
  const names = untracked.slice(0, 3).join(', ') + (untracked.length > 3 ? ` and ${untracked.length - 3} more` : '')
  const loose = untracked.length === 0 ? '' : ` Not in any commit, and the packet may not mention them: ${names}.`

  return `Start a fresh session from this handoff? Next: ${shown}${/[.!?]$/.test(shown) ? '' : '.'}${loose} Check im-down's safe-to-clear note first: running jobs and unpushed work may still be at risk. This conversation will be cleared.`
}

async function configText($: EngineInterface): Promise<string | null> {
  return (await $.fs.exists(CONFIG)) ? String(await $.fs.read(CONFIG)) : null
}

async function git($: EngineInterface, ...args: string[]): Promise<string | null> {
  const done = await $.process.run(['git', ...args]).catch(() => null)

  return done && done.exitCode === 0 ? done.stdout.trim() : null
}

async function placeOf($: EngineInterface, dir: string): Promise<Place | null> {
  const head = await git($, 'rev-parse', 'HEAD')
  const branch = await git($, 'branch', '--show-current')
  const status = await git($, 'status', '--porcelain', '--untracked-files=all')
  if (head === null || branch === null || status === null) {
    return null
  }

  // The packets themselves are the one thing expected to stand in no commit.
  const isPacket = (name: string) => name.startsWith(`${dir}/`) && PACKET_NAME.test(name.slice(dir.length + 1))
  const lines = status.split(/\r?\n/).filter(line => line !== '')
  const untracked = lines.filter(line => line.startsWith('?? ')).map(line => line.slice(3))

  return {
    head,
    branch,
    isClean: lines.every(line => line.startsWith('?? ')),
    untracked: untracked.filter(name => !isPacket(name)),
  }
}

// The packet folder, or null when the config names none or a link leads out.
async function packetDir($: EngineInterface): Promise<string | null> {
  const dir = packetDirOf((await configText($)) ?? '')

  return dir !== null && (await hasLink($, dir)) ? null : dir
}

// Whether any step of this path is a link. A step not there yet is not one.
async function hasLink($: EngineInterface, path: string): Promise<boolean> {
  const parts = path.split('/')
  for (let at = 1; at <= parts.length; at += 1) {
    const stat = await $.fs.stat(parts.slice(0, at).join('/')).catch(() => null)
    if (stat?.isLink) {
      return true
    }
  }

  return false
}

async function packetsIn($: EngineInterface, dir: string): Promise<string[]> {
  const entries = await $.fs.list(dir).catch(() => [])

  return entries.filter(one => one.kind === 'file' && /^[\w.][\w.-]*\.md$/.test(one.name)).map(one => one.name)
}

type Look = { problem: string } | { problem: null; packet: string; untracked: string[] }

// The accepted packet, byte for byte, against the tree as it stands now.
async function check($: EngineInterface, ready: Ready): Promise<Look> {
  const dir = ready.path.slice(0, ready.path.lastIndexOf('/'))
  if ((await packetDir($)) !== dir || (await hasLink($, ready.path))) {
    return { problem: 'the packet folder changed after the packet was written' }
  }

  const place = await placeOf($, dir)
  if (!place) {
    return { problem: 'git did not answer in this folder' }
  }

  const packet = await $.fs.read(ready.path).then(String, () => null)
  if (packet === null) {
    return { problem: 'the packet could not be read' }
  }

  if ((await digestOf(packet)) !== ready.digest) {
    return { problem: 'the packet changed after im-down accepted it' }
  }

  const problem = problemWith(packet, place)

  return problem === null ? { problem, packet, untracked: place.untracked } : { problem }
}

async function hasSkill($: EngineInterface, name: string): Promise<boolean> {
  return (await $.command.list()).some(one => one.name === name)
}

// The handoff a validator run starting now would belong to, or null. One whose own
// im-down has not been asked yet can own nothing: what runs is someone else's.
async function ownerOf($: EngineInterface): Promise<string | null> {
  const now = await read($, phase)
  const isOpen = now.kind === 'ready' || (now.kind === 'writing' && now.isStarted)

  return isOpen && now.session === (await $.session.id()) ? now.id : null
}

// im-down's validator accepted packet `id` in a run that `owner` started. Find the
// new file it names and keep it, unless another handoff has taken over since.
async function keep($: EngineInterface, id: string, owner: string): Promise<void> {
  const now = await read($, phase)
  if ((now.kind !== 'writing' && now.kind !== 'ready') || owner !== (await ownerOf($)) || now.id !== owner) {
    return
  }

  const dir = await packetDir($)
  if (dir === null) {
    return
  }

  const found: Ready[] = []
  for (const name of await packetsIn($, dir)) {
    const path = `${dir}/${name}`
    const packet = await $.fs.read(path).then(String, () => '')
    if (manifestOf(packet)?.packet_id === id && !now.before.includes(name)) {
      const digest = await digestOf(packet)
      found.push({ kind: 'ready', id: now.id, session: now.session, before: now.before, path, digest, untracked: '', isOffered: false })
    }
  }

  // Two files with one id: the receipt does not say which, so neither is taken.
  const [only] = found
  if (only && found.length === 1) {
    await take($, now, only)
  }
}

let kept = { session: '', at: 0 }

// Asked outside any hook, so nothing waits on the person.
async function offer($: EngineInterface, ready: Ready): Promise<void> {
  const look = await check($, ready)
  if (look.problem !== null) {
    $.ui.toast(`Handoff not ready: ${look.problem}.`)

    return
  }

  const asked: Ready = { ...ready, isOffered: true, untracked: await digestOf(look.untracked.join('\n')) }
  if (!(await take($, ready, asked))) {
    return
  }

  const answer = await $.ui
    .ask(questionFor(look.packet, look.untracked), { header: 'Handoff', options: [GO, STAY] })
    .catch(() => STAY)
  if (answer === GO) {
    await swap($, asked)
  } else {
    $.ui.toast(`Handoff kept. Type /${COMMAND} go when you want the fresh session.`)
  }
}

// `ready` is the phase the person's answer was about. Nothing else can be swapped.
async function swap($: EngineInterface, ready: Ready): Promise<void> {
  const look = await check($, ready)
  const problem =
    look.problem ?? ((await digestOf(look.untracked.join('\n'))) === ready.untracked ? null : UNTRACKED)
  if (problem !== null) {
    $.ui.toast(`Not started: ${problem}. Type /${COMMAND} go to look again, or /${COMMAND} with what comes next.`)

    return
  }

  if (!(await hasSkill($, OPENER))) {
    $.ui.toast('Not started: the im-up skill is not loaded, so nothing would check the packet.')

    return
  }

  const swapping: Phase = { kind: 'swapping', from: ready }
  if (ready.session !== (await $.session.id()) || !(await take($, ready, swapping))) {
    $.ui.toast('Not started: that handoff was cancelled, replaced or already used.')

    return
  }

  const refusal = await $.session.load({ messages: [] }).then(
    loaded => loaded.skip ?? null,
    (error: unknown) => (error instanceof Error ? error.message : 'the session could not be swapped here'),
  )
  if (refusal !== null) {
    await take($, swapping, ready)
    $.ui.toast(`Not started: ${refusal}`)

    return
  }

  await take($, swapping, IDLE)
  // Said before im-up is asked, whatever comes of asking: the old conversation
  // is gone, and nothing else names the packet.
  $.ui.log(`Fresh session started. im-up now decides whether the packet holds. If it does not start, type: /${OPENER} ${ready.path}`)
  await $.command.run({ command: OPENER, args: ready.path }).catch(() => undefined)
}

// After each of Claude's turns.
async function look($: EngineInterface): Promise<void> {
  const now = await read($, phase)
  if (now.kind === 'ready' && !now.isOffered) {
    await offer($, now)
  } else if (now.kind === 'writing') {
    const dir = await packetDir($)
    const names = dir === null ? [] : await packetsIn($, dir)
    if (names.some(name => !now.before.includes(name))) {
      $.ui.toast('Handoff not ready: a packet is there, but im-down has not accepted it yet.')
    }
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

  const dir = await packetDir($)
  if (dir === null) {
    return `${CONFIG} needs a packet_dir: a plain folder inside the project, not a link, such as ${DEFAULT_CONFIG.packet_dir}.`
  }

  if (!(await hasSkill($, CLOSER))) {
    return 'The im-down skill is not loaded. Install mrbinnacle-engineering, then run /reload-plugins.'
  }

  const writing: Phase = {
    kind: 'writing',
    id: crypto.randomUUID(),
    session: await $.session.id(),
    before: await packetsIn($, dir),
    isStarted: false,
  }
  const started: Phase = { ...writing, isStarted: true }
  await update($, phase, () => writing) // overwrite: the person just asked for a new handoff, which replaces any other
  // A command run inside this one would wait on it.
  void $.clock
    .sleep(0)
    .then(async () => {
      // im-down makes a commit, so one that was cancelled or replaced never starts.
      if (await take($, writing, started)) {
        await $.command.run({ command: CLOSER, args: purpose })
      }
    })
    .catch(async () => {
      await take($, started, IDLE)
      $.ui.log(`Could not start the handoff. Type: /${COMMAND} ${purpose}`)
    })

  return 'Writing the handoff. You will be asked before anything is cleared.'
}

async function go($: EngineInterface): Promise<string> {
  const now = await read($, phase)
  if (now.kind === 'writing') {
    return 'The handoff is still being written. You will be asked when im-down accepts it.'
  }

  if (now.kind !== 'ready') {
    return `No handoff is ready. Type /${COMMAND} and what comes next.`
  }

  const look = await check($, now)
  if (look.problem !== null) {
    await take($, now, IDLE)

    return `That handoff is out of date: ${look.problem}. Type /${COMMAND} and what comes next.`
  }

  // Typing this is the answer, but only to what the person was last shown.
  const isShown = now.isOffered && now.untracked === (await digestOf(look.untracked.join('\n')))
  void $.clock
    .sleep(0)
    .then(() => (isShown ? swap($, now) : offer($, now)))
    .catch(() => undefined)

  return isShown ? 'Starting a fresh session from the handoff.' : 'The list of files in no commit changed since you were last asked, so here is the question again.'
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

      return { text: 'Handoff dropped. If im-down already started, its commit and packet stay.' }
    }

    return {
      text: typed === '' ? `Type /${COMMAND} and what the next session should do.` : await begin($, typed),
    }
  })

  // The receipt is read where Claude gets it: from im-down's validator, run under
  // the person's own permission rules. Nothing here runs it.
  on('tool.call', { tool: ['Bash', 'PowerShell'] }, async ($, e, next) => {
    if (e.agentId !== undefined || !isProducerCheck(e.command)) {
      return next(e)
    }

    // Read before the run: by the time it ends, another handoff may have begun.
    const owner = await ownerOf($).catch(() => null)
    const done = await next(e)
    const id = done.deny === undefined && !done.isError ? acceptedIn(done.text ?? '') : null
    if (owner !== null && id !== null) {
      await keep($, id, owner).catch(() => undefined)
    }

    return done
  })

  // Subagents fire this too (`e.agentId`); only the main loop's turn counts. After
  // an interruption Claude Code refuses a mod's commands, so nothing is offered.
  on('turn.complete', async ($, e, next) => {
    const result = await next(e)
    if (e.agentId === undefined && e.reason !== 'aborted') {
      void look($).catch(() => undefined)
    }

    return result
  })

  // A person must always be able to clear: a second /clear within a minute in the
  // same session goes through unasked, and so does any failure before the question.
  // This is a reminder, not a lock: a plugin that wants the session gone can end it.
  on('session.load', async ($, e, next) => {
    const isClear = e.id === undefined && e.messages?.length === 0
    const now = await read($, phase)
    const isOwn = next.origin.plugin === PLUGIN && now.kind === 'swapping'
    if (!isGuarding || !isClear || isOwn) {
      return next(e)
    }

    const session = await $.session.id()
    const isPerson = next.origin.plugin === 'engine'
    if (isPerson && kept.session === session && Date.now() - kept.at < AGAIN_MS) {
      return next(e)
    }

    const isSetUp = await $.fs.exists(CONFIG).catch(() => false)
    const rows = isSetUp ? await $.session.messages().catch(() => []) : []
    if (!rows.some(one => one.role === 'user')) {
      return next(e)
    }

    if (isPerson && now.kind === 'ready' && (await check($, now).catch(() => null))?.problem === null) {
      const loaded = await next(e)
      if (loaded.skip === undefined) {
        $.ui.log(`The handoff is still on disk. To start from it, type: /${OPENER} ${now.path}`)
      }

      return loaded
    }

    const question = isPerson
      ? 'Clear this session? It has no handoff for the current commit.'
      : `Let the plugin ${next.origin.plugin} clear this session?`
    const answer = await $.ui.ask(question, { header: 'Clear', options: [CLEAR, KEEP] }).catch(() => KEEP)
    if (answer === CLEAR) {
      return next(e)
    }

    if (isPerson) {
      kept = { session, at: Date.now() }
    }

    return {
      skip: isPerson
        ? `Session kept. Type /${COMMAND} and what comes next, or /clear again to clear it.`
        : 'The person kept this session.',
    }
  })
}
