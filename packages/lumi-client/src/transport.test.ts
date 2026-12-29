import { afterEach, describe, expect, it, vi } from 'vitest'
import { fetchTransport, forwardTransport, type LumiTransportRequest } from './transport.js'

type Recorded = { input: RequestInfo | URL; init?: RequestInit }

function stubFetch(status: number, body: unknown, headers: Record<string, string> = {}) {
  const calls: Recorded[] = []
  const mock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    calls.push({ input, init })
    return new Response(JSON.stringify(body), {
      status,
      headers: { 'content-type': 'application/json', ...headers },
    })
  })
  vi.stubGlobal('fetch', mock)
  return { calls, mock }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('fetchTransport', () => {
  it('builds the URL, the query string, the auth header and the request headers', async () => {
    const { calls } = stubFetch(200, [{ id: 'a' }], { 'content-range': '0-0/1' })
    const transport = fetchTransport('https://lumi.example/rest/v1/', async () => 'token-1')
    const response = await transport.send({
      method: 'GET',
      path: 'workspace_records',
      query: [
        ['select', 'id'],
        ['values->>status', 'eq.open'],
        ['values->>status', 'lt.2026-12-01'],
      ],
      headers: { 'x-lumi-source': 'ui' },
    })
    expect(String(calls[0]?.input)).toBe(
      'https://lumi.example/rest/v1/workspace_records?select=id&values-%3E%3Estatus=eq.open&values-%3E%3Estatus=lt.2026-12-01',
    )
    const init = calls[0]?.init
    expect(init?.method).toBe('GET')
    const headers = new Headers(init?.headers)
    expect(headers.get('authorization')).toBe('Bearer token-1')
    expect(headers.get('x-lumi-source')).toBe('ui')
    expect(headers.get('accept')).toBe('application/json')
    expect(response.status).toBe(200)
    expect(response.data).toEqual([{ id: 'a' }])
    expect(response.headers.get('content-range')).toBe('0-0/1')
  })

  it('sends a JSON body with a content type and skips auth without a token', async () => {
    const { calls } = stubFetch(201, [{ id: 'a' }])
    const transport = fetchTransport('http://127.0.0.1:3000/rest/v1')
    await transport.send({
      method: 'POST',
      path: 'workspace_records',
      body: { object_id: 'o', values: {} },
      headers: { prefer: 'return=representation' },
    })
    const init = calls[0]?.init
    expect(init?.method).toBe('POST')
    expect(init?.body).toBe('{"object_id":"o","values":{}}')
    const headers = new Headers(init?.headers)
    expect(headers.get('content-type')).toBe('application/json')
    expect(headers.get('authorization')).toBeNull()
  })

  it('parses an empty or non-JSON body as null or text', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(null, { status: 204 })),
    )
    const transport = fetchTransport('http://127.0.0.1:1/rest/v1')
    expect((await transport.send({ method: 'DELETE', path: 'workspace_views', query: [['id', 'eq.x']] })).data).toBeNull()
  })

  it('propagates fetch failures for the client to wrap as network errors', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Promise.reject(new TypeError('fetch failed'))))
    const transport = fetchTransport('http://127.0.0.1:1/rest/v1')
    await expect(transport.send({ method: 'GET', path: 'workspaces' })).rejects.toThrow('fetch failed')
  })
})

describe('forwardTransport', () => {
  it('passes the PostgREST-shaped request through and normalizes plain-object headers', async () => {
    const requests: LumiTransportRequest[] = []
    const transport = forwardTransport(async (request) => {
      requests.push(request)
      return { status: 200, data: [], headers: { 'Content-Range': '0-24/57' } }
    })
    const response = await transport.send({ method: 'GET', path: 'workspaces', query: [['slug', 'eq.personal']] })
    expect(requests[0]?.path).toBe('workspaces')
    expect(response.headers.get('content-range')).toBe('0-24/57')
    expect(response.headers.get('CONTENT-RANGE')).toBe('0-24/57')
  })

  it('accepts a synchronous sender and a headers object with get', async () => {
    const transport = forwardTransport(() => ({
      status: 201,
      data: [{ id: 'a' }],
      headers: { get: (name: string) => (name.toLowerCase() === 'content-range' ? '0-0/1' : null) },
    }))
    const response = await transport.send({ method: 'POST', path: 'workspace_records', body: {} })
    expect(response.status).toBe(201)
    expect(response.headers.get('content-range')).toBe('0-0/1')
  })

  it('tolerates a missing headers object', async () => {
    const transport = forwardTransport(() => ({ status: 200, data: [] }))
    const response = await transport.send({ method: 'GET', path: 'workspaces' })
    expect(response.headers.get('anything')).toBeNull()
  })
})
