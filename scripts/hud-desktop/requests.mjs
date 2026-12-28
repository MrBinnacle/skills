// requests.mjs <folder> <words>...: for each request Claude Code logged (OTEL_LOG_RAW_API_BODIES=file:<folder>), in order,
// how often each of the words is in Claude's instructions and in the messages. Prints counts only, never the text.
import { existsSync, readFileSync } from 'node:fs'
import { isAbsolute, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

// A request can say "continue from message X" and carry only what is new. Claude still has the rest, so each one is
// given back the instructions and messages it continues from. `whole` is false when that earlier request is not in the log.
export function readRequests(folder) {
  const index = join(folder, 'index.jsonl'), byMessage = new Map()
  if (!existsSync(index)) return []
  return readFileSync(index, 'utf8').trim().split('\n').filter(Boolean).map(line => {
    const row = JSON.parse(line)
    const body = JSON.parse(readFileSync(isAbsolute(row.request_file) ? row.request_file : join(folder, row.request_file), 'utf8'))
    const from = (body.thread?.type === 'continue' ? body.thread.previous_message_id : body.previous_message_id) ?? null // 2.1.357 uses both
    const before = from ? byMessage.get(from) : null
    const list = v => Array.isArray(v) ? v : v ? [v] : []
    const q = {
      at: row.timestamp, source: row.query_source, whole: from ? !!before?.whole : true,
      system: [...before?.system ?? [], ...list(body.system)], messages: [...before?.messages ?? [], ...body.messages],
    }
    if (row.message_id) byMessage.set(row.message_id, q)
    return q
  })
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const [folder, ...words] = process.argv.slice(2)
  if (!folder || !words.length) {
    console.error('Usage: node requests.mjs <folder> <words>...')
    process.exit(2)
  }
  const strings = v => typeof v === 'string' ? [v] : v && typeof v === 'object' ? Object.values(v).flatMap(strings) : []
  const count = (v, word) => strings(v).reduce((n, s) => n + s.split(word).length - 1, 0)
  for (const q of readRequests(folder))
    console.log(q.at.slice(11, 19), q.source, q.whole ? '' : '(its start is not in the log)', ...words.map(w => `| instructions ${count(q.system, w)}, messages ${count(q.messages, w)}`))
}
