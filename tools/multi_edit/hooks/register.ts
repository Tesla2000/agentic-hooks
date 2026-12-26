import type { Register } from 'claude-code'

import { CHECK_TIMEOUT_MS, CheckCommand, describe } from './checker'
import { RequestParser } from './request'
import {
  CHAIN_PATH,
  HOOKS_ROOT,
  INPUT_SCHEMA,
  MultiEditPlan,
  TOOL_DESCRIPTION,
  TOOL_NAME,
  refusal,
  tempPath,
  type FileState,
  type Snapshot,
} from './tool'

const parser = new RequestParser()
const plan = new MultiEditPlan()
const checks = new CheckCommand()

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.tool.register({
      name: 'multi_edit',
      description: TOOL_DESCRIPTION,
      inputSchema: INPUT_SCHEMA,
      isDeferred: false,
    })
    return next(e)
  })

  // The engine's calls are spelled here, at each call site, so the hook's own $ is used.
  on('tool.run', { tool: TOOL_NAME }, async ($, e) => {
    try {
      const parsed = parser.parse(e)
      if (!parsed.ok) {
        return refusal(parsed.message)
      }
      const request = parsed.value
      const cwd = await $.session.cwd()
      const sessionId = await $.session.id()
      const { transcriptPath } = await $.session.info()
      const chain = await $.fs.read(`${cwd}/${CHAIN_PATH}`)
      const hooksRoot = `${cwd}/${HOOKS_ROOT}`

      const readNow = async (paths: readonly string[]): Promise<Map<string, Snapshot>> =>
        new Map(
          await Promise.all(
            paths.map(
              async path =>
                [path, (await $.fs.exists(path)) ? await $.fs.read(path) : undefined] as const,
            ),
          ),
        )

      const paths = plan.paths(request, cwd)
      const files = plan.build(request, cwd, await readNow(paths))

      await Promise.all(
        files.map(async file => {
          if (file.text === undefined) {
            return
          }
          const run = $.process
            .run(checks.argv(hooksRoot, chain), {
              cwd,
              env: checks.env(cwd),
              stdin: checks.stdin({
                sessionId,
                transcriptPath,
                cwd,
                toolUseId: `multi_edit_${crypto.randomUUID()}`,
                filePath: file.path,
                content: file.text,
              }),
              timeoutMs: CHECK_TIMEOUT_MS,
            })
            .then(
              result => checks.outcome(result.exitCode, result.stdout, result.stderr),
              (error: unknown) => checks.failed(error),
            )
          plan.record(file, await run)
        }),
      )

      plan.settle(files, request.atomic, await readNow(paths))

      // $.fs.write makes the temp file 0600; give it the target's mode before the rename,
      // or 644 for a file that does not exist yet, so the rename keeps the file's permissions.
      const replaceFile = async (
        path: string,
        text: string,
        existed: boolean,
      ): Promise<string | undefined> => {
        const temp = tempPath(path)
        try {
          await $.fs.write(temp, text)
          const mode = await $.process.run(
            existed ? ['chmod', `--reference=${path}`, temp] : ['chmod', '644', temp],
          )
          if (mode.exitCode !== 0) {
            await $.process.run(['rm', '-f', temp])
            return `could not set the file mode: ${mode.stderr.trim()}`
          }
          const moved = await $.process.run(['mv', '-f', temp, path])
          if (moved.exitCode === 0) {
            return undefined
          }
          await $.process.run(['rm', '-f', temp])
          return `could not replace the file: ${moved.stderr.trim()}`
        } catch (error: unknown) {
          return describe(error)
        }
      }

      const restore = async (file: FileState): Promise<string | undefined> => {
        if (file.snapshot !== undefined) {
          return replaceFile(file.path, file.snapshot, true)
        }
        try {
          const removed = await $.process.run(['rm', '-f', file.path])
          return removed.exitCode === 0 ? undefined : removed.stderr.trim()
        } catch (error: unknown) {
          return describe(error)
        }
      }

      const done: FileState[] = []
      for (const file of files) {
        if (file.problem !== undefined || file.text === undefined) {
          continue
        }
        const error = await replaceFile(file.path, file.text, file.snapshot !== undefined)
        if (error === undefined) {
          file.written = true
          done.push(file)
          continue
        }
        file.problem = `write failed: ${error}`
        if (!request.atomic) {
          continue
        }
        for (const written of [...done].reverse()) {
          const undone = await restore(written)
          written.written = false
          written.problem =
            undone === undefined
              ? 'rolled back: a later write in this call failed'
              : `rollback failed, check this file by hand: ${undone}`
        }
        for (const other of files) {
          other.problem ??= 'not written: a write in this call failed'
        }
        break
      }

      return plan.answer(request.atomic, files)
    } catch (error: unknown) {
      return refusal(`multi_edit stopped: ${describe(error)}`)
    }
  })
}
