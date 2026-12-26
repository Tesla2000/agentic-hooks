export type Replacement = {
  old_string: string
  new_string: string
  replace_all: boolean
}

export type FileEdit = {
  file_path: string
  edits: readonly Replacement[]
}

export type FileWrite = {
  file_path: string
  content: string
}

export type MultiEditRequest = {
  edits: readonly FileEdit[]
  writes: readonly FileWrite[]
  atomic: boolean
}

export type Parsed<T> = { ok: true; value: T } | { ok: false; message: string }

const invalid = <T>(message: string): Parsed<T> => ({ ok: false, message })

const collect = <T>(results: readonly Parsed<T>[]): Parsed<T[]> => {
  const values: T[] = []
  for (const result of results) {
    if (!result.ok) {
      return result
    }
    values.push(result.value)
  }
  return { ok: true, value: values }
}

export class RequestParser {
  parse(input: object): Parsed<MultiEditRequest> {
    const edits: unknown = Reflect.get(input, 'edits') ?? []
    const writes: unknown = Reflect.get(input, 'writes') ?? []
    const atomic: unknown = Reflect.get(input, 'atomic') ?? true
    if (!Array.isArray(edits)) {
      return invalid('edits must be an array')
    }
    if (!Array.isArray(writes)) {
      return invalid('writes must be an array')
    }
    if (typeof atomic !== 'boolean') {
      return invalid('atomic must be true or false')
    }
    if (edits.length === 0 && writes.length === 0) {
      return invalid('give at least one entry in edits or writes')
    }
    const fileEdits = collect(edits.map(item => this.fileEdit(item)))
    const fileWrites = collect(writes.map(item => this.fileWrite(item)))
    if (!fileEdits.ok) {
      return fileEdits
    }
    if (!fileWrites.ok) {
      return fileWrites
    }
    const paths = [
      ...fileEdits.value.map(item => item.file_path),
      ...fileWrites.value.map(item => item.file_path),
    ]
    const repeated = paths.find((path, index) => paths.indexOf(path) !== index)
    if (repeated !== undefined) {
      return invalid(`${repeated} is listed more than once; merge its entries`)
    }
    return {
      ok: true,
      value: { edits: fileEdits.value, writes: fileWrites.value, atomic },
    }
  }

  private fileEdit(item: unknown): Parsed<FileEdit> {
    const filePath = this.text(item, 'file_path')
    if (filePath === undefined) {
      return invalid('each edits entry needs a file_path string')
    }
    const list: unknown = this.field(item, 'edits')
    if (!Array.isArray(list) || list.length === 0) {
      return invalid(`${filePath}: edits must be a non-empty array`)
    }
    const replacements = collect(list.map(entry => this.replacement(filePath, entry)))
    if (!replacements.ok) {
      return replacements
    }
    return { ok: true, value: { file_path: filePath, edits: replacements.value } }
  }

  private replacement(filePath: string, item: unknown): Parsed<Replacement> {
    const oldString = this.text(item, 'old_string')
    const newString = this.text(item, 'new_string')
    const replaceAll: unknown = this.field(item, 'replace_all') ?? false
    if (oldString === undefined || newString === undefined) {
      return invalid(`${filePath}: each replacement needs old_string and new_string`)
    }
    if (typeof replaceAll !== 'boolean') {
      return invalid(`${filePath}: replace_all must be true or false`)
    }
    return {
      ok: true,
      value: { old_string: oldString, new_string: newString, replace_all: replaceAll },
    }
  }

  private fileWrite(item: unknown): Parsed<FileWrite> {
    const filePath = this.text(item, 'file_path')
    const content = this.text(item, 'content')
    if (filePath === undefined || content === undefined) {
      return invalid('each writes entry needs file_path and content strings')
    }
    return { ok: true, value: { file_path: filePath, content } }
  }

  private field(item: unknown, key: string): unknown {
    return typeof item === 'object' && item !== null ? Reflect.get(item, key) : undefined
  }

  private text(item: unknown, key: string): string | undefined {
    const value = this.field(item, key)
    return typeof value === 'string' ? value : undefined
  }
}
