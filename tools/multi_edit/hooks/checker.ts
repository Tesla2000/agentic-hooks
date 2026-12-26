export type CheckOutcome = { verdict: 'pass' } | { verdict: 'block' | 'error'; message: string }

export type CheckInput = {
  sessionId: string
  transcriptPath: string
  cwd: string
  toolUseId: string
  filePath: string
  content: string
}

export const CHECK_TIMEOUT_MS = 170_000

// Builds the command and payload for one file's run of the agentic-hooks chain, the
// same run the PreToolUse hook makes for a Write whose content is the file's text.
export class CheckCommand {
  argv(hooksRoot: string, chain: string): string[] {
    return [
      'uv',
      'run',
      '--project',
      hooksRoot,
      '--extra',
      'typesafe',
      '--extra',
      'postgres',
      'python',
      '-m',
      'agentic_hooks',
      '--hooks',
      chain,
    ]
  }

  // The system interpreter's bytecode cache is read-only, so without this every run
  // recompiles the standard library. A cache under the project is writable and reused.
  env(cwd: string): Record<string, string> {
    return { CLAUDE_PROJECT_DIR: cwd, PYTHONPYCACHEPREFIX: `${cwd}/.claude/cache/pycache` }
  }

  stdin(input: CheckInput): string {
    return JSON.stringify({
      session_id: input.sessionId,
      transcript_path: input.transcriptPath,
      cwd: input.cwd,
      permission_mode: 'default',
      hook_event_name: 'PreToolUse',
      tool_use_id: input.toolUseId,
      tool_name: 'Write',
      tool_input: { file_path: input.filePath, content: input.content },
    })
  }

  outcome(exitCode: number, stdout: string, stderr: string): CheckOutcome {
    if (exitCode === 0) {
      return { verdict: 'pass' }
    }
    if (exitCode === 2) {
      const reason = (stderr || stdout).trim()
      return {
        verdict: 'block',
        message: reason === '' ? 'blocked by a check with no reason given' : reason,
      }
    }
    return { verdict: 'error', message: `the checks exited ${exitCode}: ${stderr.trim()}` }
  }

  failed(error: unknown): CheckOutcome {
    return { verdict: 'error', message: `the checks could not run: ${describe(error)}` }
  }
}

export const describe = (error: unknown): string =>
  error instanceof Error ? error.message : String(error)
