import { expect, test } from 'claude-code/testing'

import { CheckCommand } from './checker'
import { EditApplier } from './editor'
import { RequestParser } from './request'
import { MultiEditPlan, tempPath, type FileState } from './tool'

const applier = new EditApplier()
const parser = new RequestParser()
const checks = new CheckCommand()
const plan = new MultiEditPlan()

const replacement = (old: string, next: string, replaceAll = false) => ({
  old_string: old,
  new_string: next,
  replace_all: replaceAll,
})

test('a single replacement changes the one match', () => {
  expect(applier.apply('a b c', [replacement('b', 'X')])).toEqual({ ok: true, text: 'a X c' })
})

test('edits apply in order, each to the result of the one before', () => {
  const outcome = applier.apply('one', [replacement('one', 'two'), replacement('two', 'three')])
  expect(outcome).toEqual({ ok: true, text: 'three' })
})

test('an old_string that is not in the file fails', () => {
  const outcome = applier.apply('abc', [replacement('zzz', 'q')])
  expect(outcome.ok).toBe(false)
})

test('an old_string that matches twice fails unless replace_all is set', () => {
  expect(applier.apply('x x', [replacement('x', 'y')]).ok).toBe(false)
  expect(applier.apply('x x', [replacement('x', 'y', true)])).toEqual({ ok: true, text: 'y y' })
})

test('a file that does not exist cannot be edited', () => {
  expect(applier.apply(undefined, [replacement('a', 'b')]).ok).toBe(false)
})

test('an empty old_string fails', () => {
  expect(applier.apply('abc', [replacement('', 'b')]).ok).toBe(false)
})

test('new_string is inserted literally, with no $-sequence expansion', () => {
  expect(applier.apply('x', [replacement('x', '$&$1')])).toEqual({ ok: true, text: '$&$1' })
})

test('a well-formed request parses with atomic defaulting to true', () => {
  const parsed = parser.parse({
    edits: [{ file_path: 'a.py', edits: [replacement('a', 'b')] }],
  })
  expect(parsed.ok).toBe(true)
  if (parsed.ok) {
    expect(parsed.value.atomic).toBe(true)
    expect(parsed.value.writes).toEqual([])
  }
})

test('atomic false is kept', () => {
  const parsed = parser.parse({ writes: [{ file_path: 'n.py', content: '' }], atomic: false })
  expect(parsed.ok).toBe(true)
  if (parsed.ok) {
    expect(parsed.value.atomic).toBe(false)
  }
})

test('a request with nothing in it is refused', () => {
  expect(parser.parse({}).ok).toBe(false)
})

test('edits that are not an array are refused', () => {
  expect(parser.parse({ edits: 'a.py' }).ok).toBe(false)
})

test('a non-boolean atomic is refused', () => {
  const parsed = parser.parse({ writes: [{ file_path: 'n.py', content: '' }], atomic: 'yes' })
  expect(parsed.ok).toBe(false)
})

test('a file listed twice is refused', () => {
  const parsed = parser.parse({
    edits: [{ file_path: 'a.py', edits: [replacement('a', 'b')] }],
    writes: [{ file_path: 'a.py', content: 'x' }],
  })
  expect(parsed.ok).toBe(false)
})

test('a replacement without new_string is refused', () => {
  const parsed = parser.parse({
    edits: [{ file_path: 'a.py', edits: [{ old_string: 'a' }] }],
  })
  expect(parsed.ok).toBe(false)
})

test('the check command runs the agentic-hooks chain against the hooks folder', () => {
  const argv = checks.argv('/work/.claude/shared/hooks', '[]')
  expect(argv.slice(0, 4)).toEqual(['uv', 'run', '--project', '/work/.claude/shared/hooks'])
  expect(argv.slice(-3)).toEqual(['agentic_hooks', '--hooks', '[]'])
})

test('the check runs with a writable bytecode cache under the project', () => {
  expect(checks.env('/work')).toEqual({
    CLAUDE_PROJECT_DIR: '/work',
    PYTHONPYCACHEPREFIX: '/work/.claude/cache/pycache',
  })
})

test('the check payload is a Write whose content is the resulting text', () => {
  const payload = JSON.parse(
    checks.stdin({
      sessionId: 's',
      transcriptPath: '/t',
      cwd: '/work',
      toolUseId: 'u',
      filePath: '/work/a.py',
      content: 'x = 1\n',
    }),
  ) as { tool_name: string; tool_input: { file_path: string; content: string } }
  expect(payload.tool_name).toBe('Write')
  expect(payload.tool_input).toEqual({ file_path: '/work/a.py', content: 'x = 1\n' })
})

test('exit 0 passes, exit 2 blocks with the reason, anything else is an error', () => {
  expect(checks.outcome(0, '', '')).toEqual({ verdict: 'pass' })
  expect(checks.outcome(2, '', 'Blocked: no')).toEqual({ verdict: 'block', message: 'Blocked: no' })
  expect(checks.outcome(2, '', '').verdict).toBe('block')
  expect(checks.outcome(1, '', 'boom').verdict).toBe('error')
})

test('a check that could not start is an error, never a pass', () => {
  expect(checks.failed(new Error('uv missing')).verdict).toBe('error')
})

test('a planning failure keeps its file out of the checks', () => {
  const files = plan.build(
    {
      edits: [{ file_path: 'a.py', edits: [replacement('nope', 'b')] }],
      writes: [],
      atomic: true,
    },
    '/work',
    new Map([['/work/a.py', 'x']]),
  )
  expect(files[0]?.text).toBeUndefined()
  expect(files[0]?.problem).toContain('not found')
})

test('a file changed on disk after it was read is refused', () => {
  const files: FileState[] = [
    { label: 'a.py', path: '/work/a.py', snapshot: 'old', text: 'new', problem: undefined, written: false },
  ]
  plan.settle(files, false, new Map([['/work/a.py', 'changed']]))
  expect(files[0]?.problem).toContain('changed on disk')
})

test('in atomic mode one problem stops every file', () => {
  const files: FileState[] = [
    { label: 'a.py', path: '/work/a.py', snapshot: 'a', text: 'b', problem: 'blocked', written: false },
    { label: 'b.py', path: '/work/b.py', snapshot: 'c', text: 'd', problem: undefined, written: false },
  ]
  plan.settle(files, true, new Map([['/work/b.py', 'c']]))
  expect(files[1]?.problem).toContain('not written')
})

test('a report with every file written is not an error', () => {
  const answer = plan.answer(true, [
    { label: 'a.py', path: '/work/a.py', snapshot: 'a', text: 'b', problem: undefined, written: true },
  ])
  expect(answer.isError).toBeFalsy()
})

test('a report with a file not written is an error, with a summary for the model', () => {
  const answer = plan.answer(false, [
    { label: 'a.py', path: '/work/a.py', snapshot: 'a', text: 'b', problem: undefined, written: true },
    { label: 'b.py', path: '/work/b.py', snapshot: 'c', text: 'd', problem: 'blocked', written: false },
  ])
  expect(answer.isError).toBe(true)
  expect(answer.text).toContain('1 of 2 files written')
})

test('the report is text, the only result shape the engine accepts from a tool', () => {
  const answer = plan.answer(true, [
    { label: 'a.py', path: '/work/a.py', snapshot: 'a', text: 'b', problem: undefined, written: true },
  ])
  expect(typeof answer.result).toBe('string')
})

test('a temporary file sits beside its target', () => {
  expect(tempPath('/work/a.py')).toBe('/work/a.py.multi-edit-tmp')
})
