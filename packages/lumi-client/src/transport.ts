/**
 * The transport is the only environment-dependent part of the client. A web host passes
 * {@link fetchTransport}; a host that forwards PostgREST-shaped requests through its own
 * channel (the Hermes desktop plugin passes a `ctx.rest` adapter) passes
 * {@link forwardTransport}. The client never imports a database SDK, React, or a router.
 */

export type LumiTransportMethod = 'GET' | 'POST' | 'PATCH' | 'DELETE' | 'HEAD'

/** One PostgREST-shaped request, relative to the API root (e.g. `https://host/rest/v1`). */
export type LumiTransportRequest = {
  method: LumiTransportMethod
  /** Table path (`workspace_records`) or RPC path (`rpc/lumi_workspace_role`). No leading slash. */
  path: string
  /** PostgREST query parameters in order. Repeated keys are two bounds on one column. */
  query?: readonly (readonly [string, string])[]
  /** JSON request body. */
  body?: unknown
  /** Headers for this request; they win over the transport's defaults. */
  headers?: Record<string, string>
}

export type LumiTransportHeaders = {
  get(name: string): string | null
}

export type LumiTransportResponse = {
  status: number
  /** Parsed body; `null` for 204 or an empty body. */
  data: unknown
  headers: LumiTransportHeaders
}

export interface LumiTransport {
  send(request: LumiTransportRequest): Promise<LumiTransportResponse>
}

export type GetToken = () => string | null | Promise<string | null>

/** Talk to PostgREST directly with `fetch`. `baseUrl` is the API root (`…/rest/v1`). */
export function fetchTransport(baseUrl: string, getToken: GetToken = () => null): LumiTransport {
  const base = baseUrl.replace(/\/+$/, '')
  return {
    async send(request) {
      const url = new URL(`${base}/${request.path.replace(/^\/+/, '')}`)
      for (const [name, value] of request.query ?? []) {
        url.searchParams.append(name, value)
      }
      const headers: Record<string, string> = { accept: 'application/json' }
      const token = await getToken()
      if (token) headers.authorization = `Bearer ${token}`
      if (request.body !== undefined) headers['content-type'] = 'application/json'
      Object.assign(headers, request.headers)
      const response = await fetch(url, {
        method: request.method,
        headers,
        body: request.body === undefined ? undefined : JSON.stringify(request.body),
      })
      return { status: response.status, data: await readBody(response), headers: wrapHeaders(response.headers) }
    },
  }
}

async function readBody(response: Response): Promise<unknown> {
  if (response.status === 204 || response.status === 205) return null
  const text = await response.text()
  if (!text) return null
  try {
    return JSON.parse(text) as unknown
  } catch {
    return text
  }
}

function wrapHeaders(headers: Headers): LumiTransportHeaders {
  return {
    get: (name: string) => headers.get(name),
  }
}

/** Anything a forwarder may hand back for `headers`: a `get`-able object, a plain map, or `Headers`. */
export type LumiHeadersLike = LumiTransportHeaders | Record<string, string> | Headers

export type ForwardedResponse = {
  status: number
  data: unknown
  headers?: LumiHeadersLike
}

/** The function a forwarding host supplies: take the request, return the response. */
export type LumiSend = (request: LumiTransportRequest) => ForwardedResponse | Promise<ForwardedResponse>

/**
 * Wrap a forwarding channel as a {@link LumiTransport}. The Hermes desktop half turns
 * `ctx.rest('/rest/…')` into this shape; nothing here is Hermes-specific.
 */
export function forwardTransport(send: LumiSend): LumiTransport {
  return {
    async send(request) {
      const response = await send(request)
      return { status: response.status, data: response.data, headers: normalizeHeaders(response.headers) }
    },
  }
}

export function normalizeHeaders(headers: LumiHeadersLike | undefined): LumiTransportHeaders {
  if (headers && typeof headers === 'object' && typeof (headers as LumiTransportHeaders).get === 'function') {
    return headers as LumiTransportHeaders
  }
  const map = new Map<string, string>()
  if (headers && typeof headers === 'object') {
    for (const [name, value] of Object.entries(headers as Record<string, string>)) {
      map.set(name.toLowerCase(), value)
    }
  }
  return {
    get: (name: string) => map.get(name.toLowerCase()) ?? null,
  }
}
