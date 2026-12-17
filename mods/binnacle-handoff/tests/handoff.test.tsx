import { expect, test } from 'claude-code/testing'

import { commandFor, packetDirOf, problemWith } from '../hooks/register'

const PLACE = { head: 'a'.repeat(40), branch: 'main', isClean: true }

const packet = (change: Record<string, unknown> = {}, body = 'Done.') =>
  [
    '<!-- SESSION-PACKET-V1',
    JSON.stringify({
      packet_version: '1',
      repository: { head: PLACE.head, branch: PLACE.branch },
      next_action: { task: 'add the tests', purpose: 'the fix has none' },
      ...change,
    }),
    'SESSION-PACKET-V1 -->',
    '## Narrative',
    body,
  ].join('\n')

test('a finished packet at this commit has no problem', () => {
  expect(problemWith(packet(), PLACE)).toBe(null)
  expect(problemWith(packet().replaceAll('\n', '\r\n'), PLACE)).toBe(null)
})

test('a packet the next session would refuse is named before anything is cleared', () => {
  expect(problemWith('# notes', PLACE)).toContain('no manifest')
  expect(problemWith(packet({}, '__REQUIRED__'), PLACE)).toContain('sections to fill in')
  expect(problemWith(packet({ next_action: { task: ' ' } }), PLACE)).toContain('no next action')
  expect(problemWith(packet(), { ...PLACE, head: 'b'.repeat(40) })).toContain('a commit landed')
  expect(problemWith(packet(), { ...PLACE, branch: 'other' })).toContain('branch changed')
  expect(problemWith(packet(), { ...PLACE, isClean: false })).toContain('uncommitted')
})

test("the repository's config cannot point outside the project or add to a command", () => {
  for (const dir of ['../x', '/etc', 'a/../../b', 'a b', 'x;rm', 'a\nb', 'C:\\x', '', null, 3]) {
    expect(packetDirOf(JSON.stringify({ packet_dir: dir }))).toBe(null)
  }

  expect(packetDirOf('{')).toBe(null)
  expect(packetDirOf('{"packet_dir":".claude/session-packets/"}')).toBe('.claude/session-packets')
})

test("the plugin's own skill is used before a loose copy", () => {
  expect(commandFor(['im-up', 'mrbinnacle-engineering:im-up'], 'im-up')).toBe('mrbinnacle-engineering:im-up')
  expect(commandFor(['im-up'], 'im-up')).toBe('im-up')
  expect(commandFor(['other:im-up'], 'im-up')).toBe(null)
})
