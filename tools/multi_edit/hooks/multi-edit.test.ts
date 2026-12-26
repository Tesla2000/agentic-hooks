import type { On } from 'claude-code'
import { expect, test, type Engine } from 'claude-code/testing'

import { TOOL_NAME, CHAIN_PATH } from './tool'

const CWD = '/work'
const CHAIN_FILE = `${CWD}/${CHAIN_PATH}`

type Files = Map<string, string>

type Fakes = {
  files: Files
  // Paths whose `mv` into place fails, as a full disk or a locked file would.
  failMoves: ReadonlySet<string>
  // Runs before each file's check, to change the disk underneath the call.
  beforeCheck?: (files: Files) => void
}

const run = (exitCode: number, stderr = '') => ({
  exitCode,
  stdout: '',
  stderr,
  isStdoutTruncated: false,
  isStderrTruncated: false,
})

// Fakes the engine beneath the plugin: an in-memory disk, mv and rm, and the chain.
// A file whose content contains BLOCK fails the checks.
const engine = (on: On, fakes: Fakes): void => {
  const { files } = fakes
  files.set(CHAIN_FILE, '[]')
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('tool.register', () => ({ value: { tool: TOOL_NAME } }))
  on('session.cwd', () => ({ value: CWD }))
  on('session.id', () => ({ value: 'sess-1' }))
  on('session.info', () => ({ value: { transcriptPath: '/work/t.jsonl' } }))
  on('fs.exists', (_, e) => ({ value: files.has(e.path) }))
  on('fs.read', (_, e) => ({ value: files.get(e.path) ?? '' }))
  on('fs.write', (_, e) => {
    files.set(e.path, e.text)
    return { value: undefined }
  })
  on('process.run', (_, e) => {
    const [program = '', ...args] = e.argv
    if (program === 'mv') {
      const [, from = '', to = ''] = args
      if (fakes.failMoves.has(to)) {
        return { value: run(1, 'disk full') }
      }
      files.set(to, files.get(from) ?? '')
      files.delete(from)
      return { value: run(0) }
    }
    if (program === 'rm') {
      files.delete(args.at(-1) ?? '')
      return { value: run(0) }
    }
    if (program === 'chmod') {
      return { value: run(0) }
    }
    const payload = JSON.parse(e.init?.stdin ?? '{}') as {
      tool_input: { file_path: string; content: string }
    }
    fakes.beforeCheck?.(files)
    const { file_path: filePath, content } = payload.tool_input
    return content.includes('BLOCK')
      ? { value: run(2, `Blocked: ${filePath} contains BLOCK`) }
      : { value: run(0) }
  })
}

const replace = (old: string, next: string) => ({ old_string: old, new_string: next, replace_all: false })

const start = async ($: Engine): Promise<void> => {
  await $.session.start({ cwd: CWD, surface: 'desktop', isInteractive: true })
}

test('every file passes, so both are written in one call', async ($, on) => {
  const files: Files = new Map([
    ['/work/a.py', 'x = 1\n'],
    ['/work/b.py', 'y = 2\n'],
  ])
  engine(on, { files, failMoves: new Set() })
  await start($)

  const answer = await $.tool.call({
    tool: TOOL_NAME,
    edits: [
      { file_path: 'a.py', edits: [replace('x = 1', 'x = 10')] },
      { file_path: 'b.py', edits: [replace('y = 2', 'y = 20')] },
    ],
  })

  expect(answer.isError).toBeFalsy()
  expect(files.get('/work/a.py')).toBe('x = 10\n')
  expect(files.get('/work/b.py')).toBe('y = 20\n')
})

test('atomic by default: one blocked file means nothing is written', async ($, on) => {
  const files: Files = new Map([
    ['/work/a.py', 'x = 1\n'],
    ['/work/b.py', 'y = 2\n'],
  ])
  engine(on, { files, failMoves: new Set() })
  await start($)

  const answer = await $.tool.call({
    tool: TOOL_NAME,
    edits: [
      { file_path: 'a.py', edits: [replace('x = 1', 'x = 10')] },
      { file_path: 'b.py', edits: [replace('y = 2', 'BLOCK = 2')] },
    ],
  })

  expect(answer.isError).toBe(true)
  expect(files.get('/work/a.py')).toBe('x = 1\n')
  expect(files.get('/work/b.py')).toBe('y = 2\n')
  expect(JSON.stringify(answer)).toContain('Blocked: /work/b.py contains BLOCK')
})

test('atomic false writes the files that pass and reports the rest', async ($, on) => {
  const files: Files = new Map([
    ['/work/a.py', 'x = 1\n'],
    ['/work/b.py', 'y = 2\n'],
  ])
  engine(on, { files, failMoves: new Set() })
  await start($)

  const answer = await $.tool.call({
    tool: TOOL_NAME,
    atomic: false,
    edits: [
      { file_path: 'a.py', edits: [replace('x = 1', 'x = 10')] },
      { file_path: 'b.py', edits: [replace('y = 2', 'BLOCK = 2')] },
    ],
  })

  expect(answer.isError).toBe(true)
  expect(files.get('/work/a.py')).toBe('x = 10\n')
  expect(files.get('/work/b.py')).toBe('y = 2\n')
})

test('a file changed on disk during the checks is not written over', async ($, on) => {
  const files: Files = new Map([
    ['/work/a.py', 'x = 1\n'],
    ['/work/b.py', 'y = 2\n'],
  ])
  engine(on, {
    files,
    failMoves: new Set(),
    beforeCheck: current => current.set('/work/b.py', 'changed by someone else\n'),
  })
  await start($)

  const answer = await $.tool.call({
    tool: TOOL_NAME,
    atomic: false,
    edits: [
      { file_path: 'a.py', edits: [replace('x = 1', 'x = 10')] },
      { file_path: 'b.py', edits: [replace('y = 2', 'y = 20')] },
    ],
  })

  expect(answer.isError).toBe(true)
  expect(files.get('/work/b.py')).toBe('changed by someone else\n')
})

test('an edit whose old_string is missing stops the call in atomic mode', async ($, on) => {
  const files: Files = new Map([
    ['/work/a.py', 'x = 1\n'],
    ['/work/b.py', 'y = 2\n'],
  ])
  engine(on, { files, failMoves: new Set() })
  await start($)

  const answer = await $.tool.call({
    tool: TOOL_NAME,
    edits: [
      { file_path: 'a.py', edits: [replace('not here', 'x')] },
      { file_path: 'b.py', edits: [replace('y = 2', 'y = 20')] },
    ],
  })

  expect(answer.isError).toBe(true)
  expect(files.get('/work/b.py')).toBe('y = 2\n')
  expect(JSON.stringify(answer)).toContain('old_string was not found')
})

test('a failed move rolls back the files already written', async ($, on) => {
  const files: Files = new Map([
    ['/work/a.py', 'x = 1\n'],
    ['/work/b.py', 'y = 2\n'],
  ])
  engine(on, { files, failMoves: new Set(['/work/b.py']) })
  await start($)

  const answer = await $.tool.call({
    tool: TOOL_NAME,
    edits: [
      { file_path: 'a.py', edits: [replace('x = 1', 'x = 10')] },
      { file_path: 'b.py', edits: [replace('y = 2', 'y = 20')] },
    ],
  })

  expect(answer.isError).toBe(true)
  expect(files.get('/work/a.py')).toBe('x = 1\n')
  expect(files.get('/work/b.py')).toBe('y = 2\n')
  expect(files.has('/work/b.py.multi-edit-tmp')).toBe(false)
})

test('a request that is not valid is refused and touches nothing', async ($, on) => {
  const files: Files = new Map([['/work/a.py', 'x = 1\n']])
  engine(on, { files, failMoves: new Set() })
  await start($)

  const answer = await $.tool.call({ tool: TOOL_NAME, edits: 'a.py' })

  expect(JSON.stringify(answer)).toContain('edits must be an array')
  expect(files.get('/work/a.py')).toBe('x = 1\n')
})
