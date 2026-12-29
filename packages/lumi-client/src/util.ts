export type JsonObject = Record<string, unknown>

export type BrainRecord = Record<string, unknown>

export function isJsonObject(value: unknown): value is JsonObject {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

export function asString(value: unknown): string {
  return typeof value === 'string' ? value : value == null ? '' : String(value)
}

export function asStringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : []
}

const UUID_TEXT = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

export function isUuidText(value: string): boolean {
  return UUID_TEXT.test(value.trim())
}

export function asTextOrNull(value: unknown): string | null {
  if (typeof value !== 'string') return null
  const trimmed = value.trim()
  return trimmed || null
}

/** Timestamps arrive as ISO strings from PostgREST; tolerate a Date from drivers that parse. */
export function asTimestamp(value: unknown): string {
  if (value instanceof Date) return value.toISOString()
  return asString(value)
}
