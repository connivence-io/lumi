import { describe, expect, it } from 'vitest'
import { errorKindFromStatus, isLumiError, LumiError, lumiErrorFromResponse } from './errors.js'

describe('errorKindFromStatus', () => {
  it('maps the documented statuses', () => {
    expect(errorKindFromStatus(401, null)).toBe('auth')
    expect(errorKindFromStatus(403, null)).toBe('forbidden')
    expect(errorKindFromStatus(404, null)).toBe('not_found')
    expect(errorKindFromStatus(409, null)).toBe('conflict')
    expect(errorKindFromStatus(400, null)).toBe('validation')
    expect(errorKindFromStatus(422, null)).toBe('validation')
    expect(errorKindFromStatus(500, null)).toBe('server')
    expect(errorKindFromStatus(502, null)).toBe('server')
    expect(errorKindFromStatus(429, null)).toBe('server')
  })

  it('maps a unique violation to conflict whatever the status', () => {
    expect(errorKindFromStatus(400, '23505')).toBe('conflict')
    expect(errorKindFromStatus(409, '23505')).toBe('conflict')
  })

  it('maps an RLS refusal to forbidden by its body code, except on a 401', () => {
    expect(errorKindFromStatus(400, '42501')).toBe('forbidden')
    expect(errorKindFromStatus(500, '42501')).toBe('forbidden')
    expect(errorKindFromStatus(401, '42501')).toBe('auth')
  })

  it('maps the other statuses a list or a write can meet', () => {
    expect(errorKindFromStatus(416, 'PGRST103')).toBe('validation')
    expect(errorKindFromStatus(406, 'PGRST116')).toBe('validation')
  })

  it('keeps PGRST codes attached without changing the kind beyond the status', () => {
    expect(errorKindFromStatus(404, 'PGRST202')).toBe('not_found')
    expect(errorKindFromStatus(404, 'PGRST205')).toBe('not_found')
    expect(errorKindFromStatus(403, '42501')).toBe('forbidden')
  })
})

describe('lumiErrorFromResponse', () => {
  it('carries the body message, code and status', () => {
    const error = lumiErrorFromResponse({
      status: 409,
      data: { code: '23505', message: 'duplicate key value violates unique constraint' },
    })
    expect(error).toBeInstanceOf(LumiError)
    expect(error.kind).toBe('conflict')
    expect(error.status).toBe(409)
    expect(error.code).toBe('23505')
    expect(error.message).toBe('duplicate key value violates unique constraint')
  })

  it('falls back to a status line when the body has no message', () => {
    const error = lumiErrorFromResponse({ status: 404, data: null })
    expect(error.kind).toBe('not_found')
    expect(error.message).toBe('PostgREST request failed with status 404')
    expect(error.code).toBeNull()
  })

  it('maps a gateway-style body without a code', () => {
    const error = lumiErrorFromResponse({ status: 502, data: { message: 'postgrest unreachable: ECONNREFUSED' } })
    expect(error.kind).toBe('server')
    expect(error.message).toBe('postgrest unreachable: ECONNREFUSED')
  })
})

describe('isLumiError', () => {
  it('recognises only LumiError', () => {
    expect(isLumiError(new LumiError('network', 'down'))).toBe(true)
    expect(isLumiError(new Error('down'))).toBe(false)
    expect(isLumiError(null)).toBe(false)
  })

  it('keeps the cause of a network error', () => {
    const cause = new Error('fetch failed')
    const error = new LumiError('network', 'The request did not reach the server.', { cause })
    expect(error.cause).toBe(cause)
  })
})
