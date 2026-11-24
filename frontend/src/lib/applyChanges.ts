import type { Change } from '../api/types'

/** Where `find` occurs in `text`, treating any run of whitespace as equal; null if it doesn't. */
export function findText(text: string, find: string): { start: number; end: number } | null {
  const words = find.trim().split(/\s+/).filter(Boolean)
  if (!words.length) return null
  const match = new RegExp(words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s+')).exec(text)
  return match ? { start: match.index, end: match.index + match[0].length } : null
}

/** Applies text replacements to the CV in order; one whose text isn't found is skipped. */
export function applyChanges(cv: string, changes: Change[]): string {
  let result = cv
  for (const { edit } of changes) {
    if (edit.kind !== 'replaceText') continue
    const at = findText(result, edit.find)
    if (at) result = result.slice(0, at.start) + edit.text + result.slice(at.end)
  }
  return result
}
