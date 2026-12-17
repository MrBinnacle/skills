import { expect, test } from 'claude-code/testing'

import { acceptedIn, isProducerCheck, packetDirOf, problemWith, questionFor } from '../hooks/register'

const PLACE = { head: 'a'.repeat(40), branch: 'main', isClean: true, untracked: [] }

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

test('an accepted packet at this commit has no problem', () => {
  expect(problemWith(packet(), PLACE)).toBe(null)
  expect(problemWith(packet().replaceAll('\n', '\r\n'), PLACE)).toBe(null)
})

test('a packet the next session would refuse is named before anything is cleared', () => {
  expect(problemWith('# notes', PLACE)).toContain('no readable manifest')
  expect(problemWith(packet({}, '__REQUIRED__'), PLACE)).toContain('sections to fill in')
  expect(problemWith(packet(), { ...PLACE, head: 'b'.repeat(40) })).toContain('a commit landed')
  expect(problemWith(packet(), { ...PLACE, branch: 'other' })).toContain('branch changed')
  expect(problemWith(packet(), { ...PLACE, isClean: false })).toContain('uncommitted')
})

test("the repository's config cannot point outside the project or add to a command", () => {
  for (const dir of ['../x', '/etc', 'a/../../b', 'a b', 'x;rm', 'a\nb', 'C:\\x', '--foo', 'a/-b', '.', '/', '', null, 3]) {
    expect(packetDirOf(JSON.stringify({ packet_dir: dir }))).toBe(null)
  }

  expect(packetDirOf('{')).toBe(null)
  expect(packetDirOf('{"packet_dir":".claude/session-packets/"}')).toBe('.claude/session-packets')
})

const receipt = (verdict: string) => `${JSON.stringify({ verdict, packet_id: 'p-1', errors: [] }, null, 2)}\n`

test("only im-down's own ACCEPTED receipt counts, and the last one decides", () => {
  expect(acceptedIn(receipt('ACCEPTED'))).toBe('p-1')
  expect(acceptedIn(`note\n${receipt('REJECTED')}${receipt('ACCEPTED')}`.replaceAll('\n', '\r\n'))).toBe('p-1')
  expect(acceptedIn(receipt('ACCEPTED') + receipt('REJECTED'))).toBe(null)
  expect(acceptedIn('ACCEPTED')).toBe(null)

  expect(isProducerCheck('python im-down/validate_packet.py p.md --mode produce')).toBe(true)
  expect(isProducerCheck('python im-up/validate_packet.py p.md --mode receive')).toBe(false)
  expect(isProducerCheck('python im-up/open_session.py p.md')).toBe(false)
  expect(isProducerCheck(undefined)).toBe(false)
})

test('the question names the next action and the files in no commit', () => {
  expect(questionFor(packet(), [])).toMatch(/Next: add the tests\. Check im-down's safe-to-clear note first.*This conversation will be cleared\.$/)
  expect(questionFor(packet(), ['a', 'b', 'c', 'd'])).toContain('a, b, c and 1 more')
})
