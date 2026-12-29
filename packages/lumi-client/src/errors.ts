/**
 * One error type for the whole client. `kind` is the discriminant hosts switch on;
 * `status` and `code` carry what PostgREST actually answered when a response existed.
 */

export type LumiErrorKind =
  | 'auth'
  | 'forbidden'
  | 'not_found'
  | 'conflict'
  | 'validation'
  | 'network'
  | 'server'

export type LumiErrorDetails = {
  /** HTTP status, when a response was received. */
  status?: number
  /** PostgREST/Postgres error code when the response carried one (`23505`, `PGRST205`, …). */
  code?: string | null
  /** The parsed error body. */
  body?: unknown
  /** The underlying failure for `network` errors. */
  cause?: unknown
}

export class LumiError extends Error {
  readonly kind: LumiErrorKind
  readonly status: number | null
  readonly code: string | null
  readonly body: unknown

  constructor(kind: LumiErrorKind, message: string, details: LumiErrorDetails = {}) {
    super(message, { cause: details.cause })
    this.name = 'LumiError'
    this.kind = kind
    this.status = details.status ?? null
    this.code = details.code ?? null
    this.body = details.body
  }
}

export function isLumiError(error: unknown): error is LumiError {
  return error instanceof LumiError
}

/** PostgREST error body: `{ code, details, hint, message }`. */
export type PostgrestErrorBody = {
  code?: string | number | null
  message?: string
  details?: unknown
  hint?: unknown
}

function asErrorBody(data: unknown): PostgrestErrorBody | null {
  if (typeof data !== 'object' || data === null || Array.isArray(data)) return null
  const body = data as Record<string, unknown>
  if (typeof body.message !== 'string' && !('code' in body)) return null
  return body as unknown as PostgrestErrorBody
}

export function errorKindFromStatus(status: number, code: string | null): LumiErrorKind {
  if (status === 401) return 'auth'
  // 42501 is insufficient_privilege (an RLS refusal). PostgREST sends it as 403 for a signed-in
  // caller; a forwarding host that flattens the status still hands back the body code.
  if (status === 403 || code === '42501') return 'forbidden'
  if (status === 404) return 'not_found'
  if (status === 409) return 'conflict'
  if (code === '23505') return 'conflict'
  if (status === 400 || status === 422) return 'validation'
  if (status >= 500 || status === 429) return 'server'
  return 'validation'
}

/**
 * Map one PostgREST response onto {@link LumiError}. The status decides first; two Postgres
 * codes in the body decide when the status does not: `42501` is `forbidden` (unless the status
 * is 401, which stays `auth`) and a `23505` unique violation is `conflict`.
 */
export function lumiErrorFromResponse(response: { status: number; data: unknown }): LumiError {
  const body = asErrorBody(response.data)
  const code = body?.code != null ? String(body.code) : null
  const message =
    typeof body?.message === 'string' && body.message.trim()
      ? body.message
      : `PostgREST request failed with status ${response.status}`
  return new LumiError(errorKindFromStatus(response.status, code), message, {
    status: response.status,
    code,
    body: response.data,
  })
}
