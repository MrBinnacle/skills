// TEST ONLY. Labels the session on screen and writes what this session really held to evidence/.
// It reads the HUD's effect from outside; it never presses, types or changes anything in the HUD.
let run = { nonce: 'NO-RUN-FILE', offline: true }
let dir = '', id = ''
const put = async ($, kind, data) => {
  const n = Date.now()
  await $.fs.write(`${dir}/evidence/${run.nonce}/${n}-${id.slice(0, 8)}-${kind}.json`, JSON.stringify({ kind, at: new Date().toISOString(), nonce: run.nonce, session: id, ...data }, null, 1)).catch(e => $.ui.log('e2e-witness could not write: ' + e.message))
}
const who = async $ => {
  dir = (await $.session.cwd()).replaceAll('\\', '/'); id = await $.session.id()
  run = { ...run, ...JSON.parse(await $.fs.read(`${dir}/run.json`).catch(() => '{}')) }
}
export function register(on) {
  on('session.start', async ($, e, next) => {
    await who($)
    // Claude Code's own log of each request it sends, for this session only, kept in this folder. Both exporters are off, so it goes nowhere else.
    await $.env.set('CLAUDE_CODE_ENABLE_TELEMETRY', '1')
    await $.env.set('OTEL_METRICS_EXPORTER', 'none')
    await $.env.set('OTEL_LOGS_EXPORTER', 'none')
    await $.env.set('OTEL_LOG_RAW_API_BODIES', `file:${dir}/evidence/${run.nonce}/requests`)
    // Its side agent otherwise stays quiet for half an hour or more after its last note, in any session on this PC.
    await $.env.set('CLAUDE_CODE_YOU_SHOULD_KNOW_DEBUG', '1')
    const r = await next(e)
    await put($, 'start', { cwd: dir, surface: e.surface, interactive: e.isInteractive, surfaces: await $.session.surfaces(), turns: await $.session.turns(), engine: await $.session.version(), offline: run.offline })
    $.ui.invalidate('ui.render')
    return r
  })
  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (!id) await who($)
    const { Text } = $.ui.resolve(e)
    return Text({ bold: true, children: [`TEST SESSION ${run.nonce} | ${id.slice(0, 8)} | ${dir}`] })
  })
  on('prompt.compose', async ($, e, next) => {
    const r = await next(e)
    if (!id) await who($)
    const m = r.sections.filter(s => /memory/i.test(s.name ?? s.id ?? ''))
    await put($, 'instructions', { names: r.sections.map(s => s.name ?? s.id), memory: m, surfaces: e.surfaces })
    return r
  })
  on('turn.step', async function* ($, e, next) {
    if (!id) await who($)
    await put($, 'request', { turnId: e.turnId, index: e.index, agent: e.agentId ?? null, model: e.model, messages: await $.session.messages({ as: 'api' }).catch(x => String(x)) })
    if (!run.offline || e.agentId) return yield* next(e)
    const text = `Test reply ${run.nonce}: no model was called.`
    yield { kind: 'text', index: 0, text }
    return { turnId: e.turnId, index: e.index, answer: text, toolUses: [], stopReason: 'end_turn', usage: null }
  })
}
