// node new-run.mjs <folder> [--candidate] [--no-model] : lays the test out in <folder> and starts a run with a fresh code.
// --candidate tests this repository's panel instead of the installed one, in that folder only: it installs nothing.
// Close the old test session first. --no-model answers with a fixed line instead of calling the model.
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { randomBytes } from 'node:crypto'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
const here = dirname(fileURLToPath(import.meta.url))
const [folder] = process.argv.slice(2).filter(a => !a.startsWith('--'))
if (!folder) { console.error('Usage: node new-run.mjs <folder> [--candidate] [--no-model]'); process.exit(2) }
const to = resolve(folder)
if (existsSync(to) && readdirSync(to).length && !existsSync(join(to, 'run.json'))) {
  console.error(`${to} holds other files. Name an empty folder, or one an earlier run made.`); process.exit(2)
}
const nonce = 'BNCL-' + randomBytes(3).toString('hex').toUpperCase()
mkdirSync(join(to, 'evidence', nonce), { recursive: true })
mkdirSync(join(to, 'result'), { recursive: true })
cpSync(join(here, 'witness'), join(to, '.claude/skills/e2e-witness'), { recursive: true })
for (const f of ['CLAUDE.md', 'BRIEF.md', 'check-run.mjs', 'requests.mjs']) cpSync(join(here, f), join(to, f))
for (const f of ['smoke.ps1', 'open-session.ps1']) cpSync(join(here, f), join(to, 'result', f))
if (process.argv.includes('--candidate')) {
  // An installed plugin blocks another of the same name in a project's .claude/skills, disabled or not, so the copy
  // has its own name and is otherwise the same code. The installed one is switched off by this folder's settings only.
  const mod = join(to, '.claude/skills/binnacle-hud-next')
  for (const part of ['.claude-plugin/plugin.json', 'hooks', 'types']) cpSync(join(here, '../../mods/binnacle-hud', part), join(mod, part), { recursive: true })
  for (const f of ['.claude-plugin/plugin.json', 'hooks/register.tsx', 'types/index.d.ts'])
    writeFileSync(join(mod, f), readFileSync(join(mod, f), 'utf8').replace(/binnacle-hud(?!\/)(?=['".])/g, 'binnacle-hud-next'))
  // A folder above this one may hold instructions of its own; the test is about this folder's.
  const above = []
  for (let d = dirname(resolve(to)); ; d = dirname(d)) { above.push(join(d, 'CLAUDE.md').replaceAll('\\', '/')); if (d === dirname(d)) break }
  writeFileSync(join(to, '.claude/settings.json'), JSON.stringify({ claudeMdExcludes: above, enabledPlugins: { 'binnacle-hud@mrbinnacle-skills': false, 'cc-plugin-you-should-know@builtin': true },
    // The jobs only read. Nothing is allowed that Claude Code would ask about.
    permissions: { deny: ['Bash', 'PowerShell', 'Edit', 'Write', 'WebFetch', 'WebSearch'] } }, null, 2))
  const { files, jobs } = JSON.parse(readFileSync(join(here, '../hud-terminal/jobs.json'), 'utf8'))
  for (const [f, text] of Object.entries(files)) { mkdirSync(dirname(join(to, f)), { recursive: true }); writeFileSync(join(to, f), text) }
  writeFileSync(join(to, 'jobs.json'), JSON.stringify(jobs))
}
writeFileSync(join(to, 'run.json'), JSON.stringify({ nonce, offline: process.argv.includes('--no-model') }))
console.log(`${nonce} in ${to}`)
