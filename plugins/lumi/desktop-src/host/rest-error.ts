// What a failed `ctx.rest` call says, in words. Pure, no SDK.
//
// `ctx.rest` returns the parsed body and throws on an answer that is not 2xx.
// In the Webapp the thrown text is `<status>: <body>` (hermes-agent v0.23.2,
// apps/desktop/src/lib/browser-transport.ts). The Electron path was not read:
// anything that does not match is passed on as it is.

const STATUS_AND_BODY = /^(\d{3}):\s*([\s\S]*)$/

/** FastAPI answers `{"detail": "…"}`; a validation refusal answers a list of `{msg}`. */
function detailOf(body: string): string {
  try {
    const parsed: unknown = JSON.parse(body)

    if (typeof parsed === 'object' && parsed !== null && 'detail' in parsed) {
      const { detail } = parsed as { detail: unknown }

      if (typeof detail === 'string') {
        return detail
      }

      if (Array.isArray(detail)) {
        const messages = detail.flatMap(item =>
          typeof item === 'object' && item !== null && typeof (item as { msg?: unknown }).msg === 'string'
            ? [(item as { msg: string }).msg]
            : []
        )

        if (messages.length > 0) {
          return messages.join('; ')
        }
      }
    }
  } catch {
    // Not JSON: the body is the text.
  }

  return body.trim()
}

export interface RestFailure {
  /** The HTTP status when the thrown text carried one. */
  status: number | null
  /** What the route said, without the JSON around it. */
  detail: string
}

export function readRestFailure(error: unknown): RestFailure {
  const text = error instanceof Error ? error.message : typeof error === 'string' ? error : ''
  const match = STATUS_AND_BODY.exec(text)

  if (!match) {
    return { status: null, detail: text.trim() }
  }

  return { status: Number(match[1]), detail: detailOf(match[2] ?? '') }
}

/** The gateway's own answer for a plugin that is not enabled. */
const PLUGIN_OFF = /plugin not found/i

/**
 * The message for a `/core` call that threw. A 404 or 405 that is not "plugin
 * not found" is a gateway that runs an older backend half, one without the
 * route: the two halves are installed separately, so this is said in words.
 */
export function coreFailureMessage(error: unknown): string {
  const { status, detail } = readRestFailure(error)

  if (status === 404 && PLUGIN_OFF.test(detail)) {
    return 'The Lumi backend is off: the gateway does not have the plugin enabled.'
  }

  if (status === 404 || status === 405) {
    return 'The Lumi backend on the gateway has no /core route: the backend half must be updated.'
  }

  if (detail) {
    return status === null ? detail : `${detail} (${status})`
  }

  return status === null ? 'The Lumi backend did not answer.' : `The Lumi backend answered ${status}.`
}

/** `/core` answers `{status, data, headers}`. Anything else is not this contract. */
export function isCoreEnvelope(value: unknown): value is { status: number; data: unknown; headers?: Record<string, string> } {
  return typeof value === 'object' && value !== null && typeof (value as { status?: unknown }).status === 'number'
}
