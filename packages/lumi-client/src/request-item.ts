/**
 * "Needs you" items (SPEC section 10): records of the object with slug `requests`. No table is
 * added, and a workspace without the object gets a clear error — never an implicit schema change.
 */

import { asString, asStringArray, asTextOrNull, type JsonObject } from './util.js'
import { LumiError } from './errors.js'
import type { LumiRecord, LumiRequestKind, LumiRequestStatus, RequestItem } from './types.js'

export const REQUESTS_OBJECT_SLUG = 'requests'

/** `values` keys the SPEC section 10 table names. */
export const REQUEST_FIELD_KEYS = {
  title: 'title',
  kind: 'kind',
  status: 'status',
  detail: 'detail',
  choices: 'choices',
  answer: 'answer',
  askedBy: 'asked_by',
  about: 'about',
  answeredAt: 'answered_at',
} as const

/** One allowed answer per line; empty means a free answer. */
export function requestChoices(values: JsonObject): string[] {
  const raw = values[REQUEST_FIELD_KEYS.choices]
  const text = typeof raw === 'string' ? raw : ''
  return text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
}

/** Relation values are a record id or a list of ids; anything else is kept as its string form. */
export function aboutRecordIds(about: unknown): string[] {
  if (typeof about === 'string') return about.trim() ? [about.trim()] : []
  return asStringArray(about).map((id) => id.trim()).filter(Boolean)
}

/** The stored `about` value as the item type carries it. */
function aboutValue(about: unknown): string | string[] | null {
  if (typeof about === 'string') return asTextOrNull(about)
  const ids = asStringArray(about)
  return ids.length > 0 ? ids : null
}

function requestKind(value: unknown): LumiRequestKind | '' {
  const raw = asString(value).trim()
  return raw === 'question' || raw === 'approval' ? raw : ''
}

function requestStatus(value: unknown): LumiRequestStatus | '' {
  const raw = asString(value).trim()
  return raw === 'open' || raw === 'answered' || raw === 'dismissed' ? raw : ''
}

/** Map one `requests` record onto the SPEC section 10 item shape. Lenient: missing fields are empty. */
export function toRequestItem(record: LumiRecord): RequestItem {
  const values = record.values
  return {
    id: record.id,
    title: asString(values[REQUEST_FIELD_KEYS.title]).trim(),
    kind: requestKind(values[REQUEST_FIELD_KEYS.kind]),
    status: requestStatus(values[REQUEST_FIELD_KEYS.status]),
    detail: asString(values[REQUEST_FIELD_KEYS.detail]),
    choices: requestChoices(values),
    answer: asString(values[REQUEST_FIELD_KEYS.answer]),
    askedBy: asString(values[REQUEST_FIELD_KEYS.askedBy]).trim(),
    about: aboutValue(values[REQUEST_FIELD_KEYS.about]),
    answeredAt: asString(values[REQUEST_FIELD_KEYS.answeredAt]),
    createdAt: record.created_at,
    updatedAt: record.updated_at,
    archivedAt: record.archived_at,
    values,
  }
}

/**
 * Check an answer before writing it: non-empty, and one of the listed choices when the item has
 * any. Returns the normalized (trimmed) answer.
 */
export function normalizeRequestAnswer(item: Pick<RequestItem, 'choices'>, answer: string): string {
  const normalized = answer.trim()
  if (!normalized) {
    throw new LumiError('validation', 'An answer cannot be empty.')
  }
  if (item.choices.length > 0 && !item.choices.includes(normalized)) {
    throw new LumiError('validation', `Answer with one of the listed choices: ${item.choices.join(', ')}.`)
  }
  return normalized
}

/** The `answered_at` date value the answer write stamps: the UTC calendar date, ISO `YYYY-MM-DD`. */
export function requestAnsweredAt(now: Date = new Date()): string {
  return now.toISOString().slice(0, 10)
}
