import type { Replacement } from './request'

export type EditOutcome = { ok: true; text: string } | { ok: false; message: string }

export class EditApplier {
  // Same rules as the Edit tool: old_string must exist, and must be unique
  // unless replace_all is set. Edits apply in order, each to the last result.
  apply(current: string | undefined, edits: readonly Replacement[]): EditOutcome {
    if (current === undefined) {
      return { ok: false, message: 'the file does not exist' }
    }
    let text = current
    for (const edit of edits) {
      const outcome = this.replaceOne(text, edit)
      if (!outcome.ok) {
        return outcome
      }
      text = outcome.text
    }
    return { ok: true, text }
  }

  private replaceOne(text: string, edit: Replacement): EditOutcome {
    if (edit.old_string === '') {
      return { ok: false, message: 'old_string is empty' }
    }
    const pieces = text.split(edit.old_string)
    const count = pieces.length - 1
    if (count === 0) {
      return { ok: false, message: `old_string was not found: ${preview(edit.old_string)}` }
    }
    if (count > 1 && !edit.replace_all) {
      return {
        ok: false,
        message: `old_string matches ${count} places; add context to make it unique or set replace_all`,
      }
    }
    if (edit.replace_all) {
      return { ok: true, text: pieces.join(edit.new_string) }
    }
    // A function replacer keeps $-sequences in new_string literal.
    return { ok: true, text: text.replace(edit.old_string, () => edit.new_string) }
  }
}

const preview = (text: string): string => (text.length > 60 ? `${text.slice(0, 60)}...` : text)
