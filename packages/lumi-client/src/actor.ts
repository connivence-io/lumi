// Modified for the standalone source preview; see CHANGES.md.
// The demo namespace is illustrative, not an authentication or authorization check.
/**
 * Display-only actor labels, ported from the original application (`src/lib/agent-actor-id.ts`,
 * `src/lib/activity.ts`): an agent actor id in canon form is exactly three segments
 * `demo.<brain>.<slug>`; the AL1 `agent`/`unknown` sentinel is its own "unsigned" class,
 * not "system".
 */

import { asString } from './util.js'

declare const agentActorIdBrand: unique symbol

export type AgentActorId = string & { readonly [agentActorIdBrand]: true }

const SEGMENT = /^[a-z][a-z0-9-]{0,79}$/

function isStrictSegment(value: string): boolean {
  return SEGMENT.test(value) && !value.endsWith('-') && !value.includes('--')
}

/** `demo.<brain>.<slug>`, or null. Bare, 2-seg and 4-seg ids are null. */
export function parseAgentActorId(raw: string): AgentActorId | null {
  if (typeof raw !== 'string' || raw.length === 0 || raw !== raw.trim() || /\s/.test(raw)) return null
  const parts = raw.split('.')
  if (parts.length !== 3) return null
  const [user, brain, slug] = parts
  if (user !== 'demo' || !brain || !slug) return null
  if (!isStrictSegment(brain) || !isStrictSegment(slug)) return null
  return raw as AgentActorId
}

export type ActivityActorClass =
  | { kind: 'signed-agent'; id: AgentActorId }
  | { kind: 'legacy-agent'; id: string }
  | { kind: 'unsigned' }
  | { kind: 'system'; id: string }
  | { kind: 'human'; id: string }

export type ActorRow = {
  actor_kind?: string | null
  actor_id?: string | null
}

function isUnsignedSentinel(id: string): boolean {
  return !id.trim() || id.trim().toLowerCase() === 'unknown'
}

/**
 * One classification for an activity actor.
 * Signed agent: `actor_kind = agent` and the id is canon `demo.<brain>.<slug>`.
 * Legacy agent: `actor_kind = agent` with some other non-empty id.
 * Unsigned: `actor_kind = agent` and the AL1 sentinel (`unknown` or blank).
 * System: any other kind, including a missing kind.
 * Human stays human, including a sentinel id, which is dropped rather than called unsigned.
 */
export function classifyActivityActor(row: ActorRow): ActivityActorClass {
  const kind = asString(row.actor_kind).toLowerCase()
  const id = asString(row.actor_id).trim()
  if (kind === 'human') return { kind: 'human', id: isUnsignedSentinel(id) ? '' : id }
  if (kind === 'agent') {
    if (isUnsignedSentinel(id)) return { kind: 'unsigned' }
    const signed = parseAgentActorId(id)
    if (signed) return { kind: 'signed-agent', id: signed }
    return { kind: 'legacy-agent', id }
  }
  return { kind: 'system', id: isUnsignedSentinel(id) ? '' : id }
}
