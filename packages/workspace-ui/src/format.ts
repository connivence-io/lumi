// How a stored value reads on screen. Pure.
import {
  classifyActivityActor,
  type LumiActivityEvent,
  type LumiProperty,
  type LumiPropertyType
} from '@lumi/client'

export const EMPTY = '—'

const KNOWN_TYPES: readonly LumiPropertyType[] = [
  'text',
  'email',
  'select',
  'multi_select',
  'date',
  'number',
  'boolean',
  'relation',
  'lookup'
]

/** The property's type when it is one the views know, else `null`: the schema stores the type as text. */
export function knownType(type: string): LumiPropertyType | null {
  return (KNOWN_TYPES as readonly string[]).includes(type) ? (type as LumiPropertyType) : null
}

export function isEmptyValue(value: unknown): boolean {
  return value === null || value === undefined || value === '' || (Array.isArray(value) && value.length === 0)
}

/** The ids a relation value links to: the stored value is one record id or a list of ids. */
export function relationIds(value: unknown): string[] {
  const ids = Array.isArray(value) ? value : [value]

  return ids.filter((id): id is string => typeof id === 'string' && id !== '')
}

/** The choices of a multi-select value: a list of strings, or one string. */
export function multiValues(value: unknown): string[] {
  const items = Array.isArray(value) ? value : [value]

  return items.filter((item): item is string => typeof item === 'string' && item !== '')
}

/** One value as text, by the property's type. Shapes the type does not expect fall back to JSON. */
export function formatValue(value: unknown, property: Pick<LumiProperty, 'type'>): string {
  if (isEmptyValue(value)) {
    return EMPTY
  }

  const type = knownType(property.type)

  if (type === null) {
    return typeof value === 'string' ? value : JSON.stringify(value)
  }

  switch (type) {
    case 'boolean':
      return value === true ? 'Yes' : 'No'
    case 'number':
      return typeof value === 'number' ? value.toLocaleString() : String(value)
    case 'multi_select':
      return Array.isArray(value) ? value.join(', ') : String(value)
    case 'relation': {
      const linked = relationIds(value).length

      return linked > 0 ? `${linked} linked` : JSON.stringify(value)
    }
    case 'date':
      return typeof value === 'string' ? formatDate(value) : JSON.stringify(value)
    case 'text':
    case 'email':
    case 'select':
    case 'lookup':
      return typeof value === 'string' ? value : JSON.stringify(value)
    default: {
      const unhandled: never = type

      return String(unhandled)
    }
  }
}

const two = (n: number) => String(n).padStart(2, '0')

/** A stored date: the calendar day as written, with the time when the value carries one. */
export function formatDate(value: string): string {
  return /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : formatWhen(value)
}

/** An instant in the viewer's zone, `2026-11-20 14:05`. Text that is not a date stays as it is. */
export function formatWhen(iso: string): string {
  const date = new Date(iso)

  if (Number.isNaN(date.getTime())) {
    return iso
  }

  return `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())} ${two(date.getHours())}:${two(date.getMinutes())}`
}

/** The first line of a long text, cut for a table cell. */
export function excerpt(text: string, max = 80): string {
  const line = text.split('\n', 1)[0] ?? ''

  return line.length > max ? `${line.slice(0, max - 1)}…` : line
}

const shortId = (id: string) => (id.length > 12 ? `${id.slice(0, 8)}…` : id)

/** Who made a change, as the trail stores it. A human is known by the member id only. */
export function actorLabel(event: Pick<LumiActivityEvent, 'actor_kind' | 'actor_id'>): string {
  const actor = classifyActivityActor(event)

  switch (actor.kind) {
    case 'human':
      return actor.id ? `Member ${shortId(actor.id)}` : 'A member'
    case 'signed-agent':
      return `Agent ${actor.id}`
    case 'legacy-agent':
      return `Agent ${actor.id} (unsigned id)`
    case 'unsigned':
      return 'An agent that did not sign'
    case 'system':
      return actor.id ? `System (${actor.id})` : 'System'
    default: {
      const unhandled: never = actor

      return String(unhandled)
    }
  }
}

const strings = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : []

/**
 * What a change did, from the payload `private.activity_log_mutation()` writes:
 * `values_keys` names the fields of `values` that differ, `changed` the row
 * columns, `archive` marks an archive. A restore is a change of `archived_at`
 * without that mark.
 */
export function changeSummary(event: Pick<LumiActivityEvent, 'action' | 'payload'>): string {
  const payload = event.payload ?? {}

  switch (event.action) {
    case 'create':
      return 'Created'
    case 'delete':
      return 'Deleted'
    case 'update': {
      const fields = strings(payload.values_keys).filter(key => key !== 'status_before_archive')
      const parts: string[] = []

      if (payload.archive === true) {
        parts.push('Archived')
      } else if (strings(payload.changed).includes('archived_at')) {
        parts.push('Restored')
      }

      if (fields.length > 0) {
        parts.push(`${parts.length ? 'changed' : 'Changed'} ${fields.join(', ')}`)
      }

      return parts.length > 0 ? parts.join(' · ') : 'Updated'
    }
    default:
      return event.action ?? 'Changed'
  }
}
