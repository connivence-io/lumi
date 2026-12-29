/**
 * Value conventions shared by every host: which `values` key is the body, which properties get
 * the markdown editor, how select options are stored, and how a record's title is read.
 * Ported from the admin app (`src/lib/eav-export.ts`, `src/lib/eav.ts`).
 */

import { isJsonObject, type JsonObject } from './util.js'
import type { LumiObject, LumiProperty, LumiRecord } from './types.js'

/** Body keys in read order: `body`, then legacy `body_md`. */
export const BODY_PROPERTY_KEYS = ['body', 'body_md'] as const

/** The record's long-form text: the first present body key, else ''. */
export function recordBody(values: JsonObject): string {
  for (const key of BODY_PROPERTY_KEYS) {
    const value = values[key]
    if (typeof value === 'string' && value.trim()) return value
  }
  return ''
}

/** True for the two body keys. */
export function isBodyProperty(slug: string): boolean {
  return (BODY_PROPERTY_KEYS as readonly string[]).includes(slug)
}

const LONG_FORM_SLUGS = new Set(['body', 'content', 'markdown', 'description', 'notes', 'preview', 'prompt', 'instructions'])

/** Text properties that deserve a markdown editor rather than a one-line input. */
export function isLongFormProperty(property: Pick<LumiProperty, 'slug'>, value?: unknown): boolean {
  if (LONG_FORM_SLUGS.has(property.slug)) return true
  return typeof value === 'string' && (value.includes('\n') || value.length > 160)
}

/**
 * Select/multi_select options as strings. Stored shapes seen in prod: an array of strings, an
 * array of `{ value }` / `{ label }` objects, a JSON string holding an array, or a text blob with
 * one option per line.
 */
export function propertyOptions(property: Pick<LumiProperty, 'options'>): string[] {
  const raw = property.options
  if (Array.isArray(raw)) {
    return raw.map((item) => {
      if (typeof item === 'string') return item
      if (isJsonObject(item) && item.value != null) return String(item.value)
      if (isJsonObject(item) && item.label != null) return String(item.label)
      return String(item)
    })
  }
  if (typeof raw === 'string' && raw.trim()) {
    try {
      const parsed: unknown = JSON.parse(raw)
      if (Array.isArray(parsed)) {
        return parsed.map(String)
      }
    } catch {
      return raw
        .split('\n')
        .map((item) => item.trim())
        .filter(Boolean)
    }
  }
  return []
}

/** The display title of a record: the primary property's value, else the record id. */
export function recordPrimaryValue(record: Pick<LumiRecord, 'id' | 'values'>, object: Pick<LumiObject, 'primary_property'>): string {
  const key = object.primary_property || 'name'
  const value = record.values[key]
  if (value == null) return record.id
  if (typeof value === 'string' && value.trim()) return value
  return String(value)
}
