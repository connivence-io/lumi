import { describe, expect, it } from 'vitest'
import { recordMatchesQuery, recordSearchFilter, sanitizeSearchTerm } from './search.js'

describe('sanitizeSearchTerm', () => {
  it('strips wildcards, quotes and backslashes, and collapses whitespace', () => {
    expect(sanitizeSearchTerm('a*b%c\\d"e')).toBe('a b c d e')
    expect(sanitizeSearchTerm('  a   b  ')).toBe('a b')
    expect(sanitizeSearchTerm('')).toBe('')
  })
})

describe('recordSearchFilter', () => {
  it('searches title, name and slug, then the primary property and extra keys', () => {
    expect(recordSearchFilter('fix', 'name')).toBe('values->>title.ilike."*fix*",values->>name.ilike."*fix*",values->>slug.ilike."*fix*"')
    expect(recordSearchFilter('fix', 'title', ['body'])).toBe(
      'values->>title.ilike."*fix*",values->>name.ilike."*fix*",values->>slug.ilike."*fix*",values->>body.ilike."*fix*"',
    )
  })

  it('is null when there is nothing to search', () => {
    expect(recordSearchFilter('')).toBeNull()
    expect(recordSearchFilter('   ')).toBeNull()
    expect(recordSearchFilter('*%')).toBeNull()
  })

  it('drops unsafe keys instead of building a broken filter', () => {
    expect(recordSearchFilter('fix', 'name', ['bad-key', 'ok_key'])).toBe(
      'values->>title.ilike."*fix*",values->>name.ilike."*fix*",values->>slug.ilike."*fix*",values->>ok_key.ilike."*fix*"',
    )
  })

  it('sanitizes the term inside the filter', () => {
    expect(recordSearchFilter('a"b')).toBe('values->>title.ilike."*a b*",values->>name.ilike."*a b*",values->>slug.ilike."*a b*"')
  })
})

describe('recordMatchesQuery', () => {
  it('matches in memory the same way the server ilike does', () => {
    const values = { title: 'Fix the login flow', name: '', slug: 'fix-login' }
    expect(recordMatchesQuery(values, 'login')).toBe(true)
    expect(recordMatchesQuery(values, 'LOGIN')).toBe(true)
    expect(recordMatchesQuery(values, 'nope')).toBe(false)
    expect(recordMatchesQuery(values, '')).toBe(true)
    expect(recordMatchesQuery(values, 'fix-login', 'title')).toBe(true)
  })
})
