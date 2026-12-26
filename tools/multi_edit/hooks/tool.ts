import type { ToolCallResult } from 'claude-code'

import type { CheckOutcome } from './checker'
import { EditApplier } from './editor'
import type { MultiEditRequest } from './request'

export const TOOL_NAME = 'mcp__multi-edit__multi_edit'

export const TOOL_DESCRIPTION =
  'Edits several files in one call and runs the same pre-edit checks as Edit and Write ' +
  '(scope, public classes, any-hook, DTO and name checks) on every file, in parallel. ' +
  'Use it when one change touches more than one file. `edits` change existing files ' +
  '(old_string must match once unless replace_all); `writes` create or replace whole files. ' +
  'With atomic true (the default) nothing is written unless every file passes. With atomic ' +
  'false, the files that pass are written and the rest are reported. The result lists each ' +
  'file as written, or with the reason it was not.'

export const INPUT_SCHEMA = {
  type: 'object',
  properties: {
    edits: {
      type: 'array',
      description: 'Existing files to change, each with its replacements applied in order.',
      items: {
        type: 'object',
        properties: {
          file_path: {
            type: 'string',
            description: 'Absolute, or relative to the session directory.',
          },
          edits: {
            type: 'array',
            minItems: 1,
            items: {
              type: 'object',
              properties: {
                old_string: { type: 'string' },
                new_string: { type: 'string' },
                replace_all: { type: 'boolean' },
              },
              required: ['old_string', 'new_string'],
            },
          },
        },
        required: ['file_path', 'edits'],
      },
    },
    writes: {
      type: 'array',
      description: 'Files to create or replace with the given content.',
      items: {
        type: 'object',
        properties: {
          file_path: { type: 'string' },
          content: { type: 'string' },
        },
        required: ['file_path', 'content'],
      },
    },
    atomic: {
      type: 'boolean',
      description:
        'true (default): write nothing unless every file passes. false: write the files that pass.',
    },
  },
}

export const CHAIN_PATH = '.claude/shared/hooks/hooks/configs/pre_tool_use_edit.json'
export const HOOKS_ROOT = '.claude/shared/hooks'

// The file's text before the call, or undefined when it does not exist.
export type Snapshot = string | undefined

export type FileReport = {
  file_path: string
  written: boolean
  message: string
}

export type MultiEditReport = {
  atomic: boolean
  written: number
  not_written: number
  files: readonly FileReport[]
}

// One file of the call, from the plan through the checks to the write.
export type FileState = {
  label: string
  path: string
  snapshot: Snapshot
  text: string | undefined
  problem: string | undefined
  written: boolean
}

// The pure half of multi_edit: planning, settling and reporting over plain data.
// It never calls the engine; the hook does that and hands the results here.
export class MultiEditPlan {
  applier = new EditApplier()

  paths(request: MultiEditRequest, cwd: string): string[] {
    return [
      ...request.edits.map(fileEdit => absolute(cwd, fileEdit.file_path)),
      ...request.writes.map(fileWrite => absolute(cwd, fileWrite.file_path)),
    ]
  }

  build(request: MultiEditRequest, cwd: string, before: ReadonlyMap<string, Snapshot>): FileState[] {
    const edited = request.edits.map(fileEdit => {
      const path = absolute(cwd, fileEdit.file_path)
      const snapshot = before.get(path)
      const outcome = this.applier.apply(snapshot, fileEdit.edits)
      return outcome.ok
        ? state(fileEdit.file_path, path, snapshot, outcome.text, undefined)
        : state(fileEdit.file_path, path, snapshot, undefined, outcome.message)
    })
    const written = request.writes.map(fileWrite => {
      const path = absolute(cwd, fileWrite.file_path)
      return state(fileWrite.file_path, path, before.get(path), fileWrite.content, undefined)
    })
    return [...edited, ...written]
  }

  record(file: FileState, outcome: CheckOutcome): void {
    if (outcome.verdict !== 'pass') {
      file.problem = outcome.message
    }
  }

  // Refuses any file changed on disk since it was read, and in atomic mode makes
  // one problem stop every file.
  settle(files: readonly FileState[], atomic: boolean, now: ReadonlyMap<string, Snapshot>): void {
    for (const file of files) {
      if (file.problem === undefined && file.text !== undefined && now.get(file.path) !== file.snapshot) {
        file.problem = 'changed on disk since it was read; not written'
      }
    }
    if (atomic && files.some(file => file.problem !== undefined)) {
      for (const file of files) {
        file.problem ??= 'not written: another file in this call failed'
      }
    }
  }

  answer(atomic: boolean, files: readonly FileState[]): ToolCallResult {
    const reports = files.map(file => ({
      file_path: file.label,
      written: file.written,
      message: file.written ? 'written' : (file.problem ?? 'not written'),
    }))
    const written = reports.filter(report => report.written).length
    const result: MultiEditReport = {
      atomic,
      written,
      not_written: reports.length - written,
      files: reports,
    }
    // The engine takes a tool's result as text, so the report goes out as JSON.
    const body = JSON.stringify(result, null, 2)
    if (written === reports.length) {
      return { result: body }
    }
    return {
      result: body,
      isError: true,
      text: `${written} of ${reports.length} files written; see result.files for the rest`,
    }
  }
}

export const tempPath = (path: string): string => `${path}.multi-edit-tmp`

// A refusal before anything is written: the call's error, with the reason.
export const refusal = (message: string): ToolCallResult => ({ deny: message })

const absolute = (cwd: string, filePath: string): string =>
  filePath.startsWith('/') ? filePath : `${cwd}/${filePath}`

const state = (
  label: string,
  path: string,
  snapshot: Snapshot,
  text: string | undefined,
  problem: string | undefined,
): FileState => ({ label, path, snapshot, text, problem, written: false })
