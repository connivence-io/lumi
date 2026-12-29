// Modified for the standalone source preview; see CHANGES.md.
import { describe, expect, it } from 'vitest'
import { aboutRecordIds, normalizeRequestAnswer, requestAnsweredAt, requestChoices, toRequestItem } from './request-item.js'
import { LumiError } from './errors.js'
import type { LumiRecord } from './types.js'

function record(values: Record<string, unknown>): LumiRecord {
  return {
    id: '00000000-0000-4000-8000-0000000000f1',
    object_id: '00000000-0000-4000-8000-0000000000b1',
    values,
    created_at: '2026-11-20T10:00:00.000Z',
    updated_at: '2026-11-20T10:00:00.000Z',
    archived_at: null,
  }
}

describe('toRequestItem', () => {
  it('maps the SPEC section 10 fields leniently', () => {
    const item = toRequestItem(
      record({
        title: 'Ship the plugin?',
        kind: 'question',
        status: 'open',
        detail: 'v0 acceptance asks for it',
        choices: 'yes\n no \n',
        asked_by: 'demo.example.knowledge',
        about: '00000000-0000-4000-8000-0000000000c1',
      }),
    )
    expect(item.title).toBe('Ship the plugin?')
    expect(item.kind).toBe('question')
    expect(item.status).toBe('open')
    expect(item.choices).toEqual(['yes', 'no'])
    expect(item.about).toBe('00000000-0000-4000-8000-0000000000c1')
    expect(item.askedBy).toBe('demo.example.knowledge')
    expect(item.answer).toBe('')
    expect(item.answeredAt).toBe('')
  })

  it('keeps unknown kind/status values as empty and a list about as a list', () => {
    const item = toRequestItem(record({ kind: 'urgent', status: 'parked', about: ['a', 'b'] }))
    expect(item.kind).toBe('')
    expect(item.status).toBe('')
    expect(item.about).toEqual(['a', 'b'])
  })

  it('empty choices mean a free answer', () => {
    expect(requestChoices({})).toEqual([])
    expect(requestChoices({ choices: '\n  \n' })).toEqual([])
  })

  it('reads relation about values as record ids', () => {
    expect(aboutRecordIds('00000000-0000-4000-8000-0000000000c1')).toEqual(['00000000-0000-4000-8000-0000000000c1'])
    expect(aboutRecordIds(['a', ' b ', ''])).toEqual(['a', 'b'])
    expect(aboutRecordIds(null)).toEqual([])
  })
})

describe('normalizeRequestAnswer', () => {
  it('accepts any non-empty answer when there are no choices', () => {
    expect(normalizeRequestAnswer({ choices: [] }, '  Later, please  ')).toBe('Later, please')
  })

  it('requires one of the listed choices when the item has any', () => {
    expect(normalizeRequestAnswer({ choices: ['yes', 'no'] }, ' yes ')).toBe('yes')
    expect(() => normalizeRequestAnswer({ choices: ['yes', 'no'] }, 'maybe')).toThrow(LumiError)
  })

  it('refuses an empty answer', () => {
    expect(() => normalizeRequestAnswer({ choices: [] }, '   ')).toThrow(LumiError)
  })
})

describe('requestAnsweredAt', () => {
  it('is the UTC calendar date, ISO formatted', () => {
    expect(requestAnsweredAt(new Date('2026-11-20T23:59:59.999Z'))).toBe('2026-11-20')
    expect(requestAnsweredAt(new Date('2026-01-01T00:00:00.001Z'))).toBe('2026-01-01')
  })
})
