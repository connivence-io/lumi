// Modified for the standalone source preview; see CHANGES.md.
import { describe, expect, it } from 'vitest'
import {
  clampPage,
  clampPageSize,
  containsParam,
  eqParam,
  filterValue,
  gteParam,
  inListParam,
  isNullParam,
  ltParam,
  orderExpression,
  parseContentRange,
  quoteFilterValue,
  rangeHeader,
} from './postgrest.js'
import { LumiError } from './errors.js'

describe('quoteFilterValue', () => {
  it('leaves plain values bare', () => {
    expect(quoteFilterValue('active')).toBe('active')
    expect(quoteFilterValue('2026-11-20')).toBe('2026-11-20')
    expect(quoteFilterValue('00000000-0000-4000-8000-000000000001')).toBe('00000000-0000-4000-8000-000000000001')
    expect(quoteFilterValue(42)).toBe('42')
    expect(quoteFilterValue(-3)).toBe('-3')
    expect(quoteFilterValue(true)).toBe('true')
  })

  it('quotes list elements with reserved characters as JSON strings', () => {
    expect(quoteFilterValue('Hello, world')).toBe('"Hello, world"')
    expect(quoteFilterValue('a(b)')).toBe('"a(b)"')
    expect(quoteFilterValue('say "hi"')).toBe('"say \\"hi\\""')
    expect(quoteFilterValue('back\\slash')).toBe('"back\\\\slash"')
    expect(quoteFilterValue('')).toBe('""')
  })
})

describe('filterValue', () => {
  it('passes a top-level filter value through verbatim', () => {
    expect(filterValue('in progress')).toBe('in progress')
    expect(filterValue('Quinn, Alex')).toBe('Quinn, Alex')
    expect(filterValue('say "hi" (now)')).toBe('say "hi" (now)')
    expect(filterValue(42)).toBe('42')
    expect(filterValue(false)).toBe('false')
  })
})

describe('params', () => {
  it('builds eq, is-null, contains, gte and lt params', () => {
    expect(eqParam('status', 'done')).toEqual(['status', 'eq.done'])
    expect(isNullParam('archived_at')).toEqual(['archived_at', 'is.null'])
    expect(gteParam('values->>due_at', '2026-11-01')).toEqual(['values->>due_at', 'gte.2026-11-01'])
    expect(ltParam('values->>due_at', '2026-12-01')).toEqual(['values->>due_at', 'lt.2026-12-01'])
  })

  // PostgREST reads double quotes only inside in.(…) and or=(…). On a top-level filter they
  // are compared as text: `eq."Ann Lee"` matches nothing (seen against PostgREST 16.6).
  it('never quotes a top-level filter value', () => {
    expect(eqParam('values->>name', 'Ann Lee')).toEqual(['values->>name', 'eq.Ann Lee'])
    expect(eqParam('values->>owner', 'Quinn, Alex')).toEqual(['values->>owner', 'eq.Quinn, Alex'])
    expect(eqParam('values->>owner', 'Ro "M"')).toEqual(['values->>owner', 'eq.Ro "M"'])
    expect(containsParam('values->>body', 'hello, world')).toEqual(['values->>body', 'ilike.*hello, world*'])
    expect(gteParam('values->>due_at', '2026-11-01 00:00')).toEqual(['values->>due_at', 'gte.2026-11-01 00:00'])
    expect(ltParam('values->>due_at', '2026-12-01 00:00')).toEqual(['values->>due_at', 'lt.2026-12-01 00:00'])
  })

  it('builds an in list and quotes each value', () => {
    expect(inListParam('values->>status', ['open', 'doing'])).toEqual(['values->>status', 'in.(open,doing)'])
    expect(inListParam('values->>status', ['open', 'a,b'])).toEqual(['values->>status', 'in.(open,"a,b")'])
  })

  it('refuses an in list with quotes or backslashes', () => {
    expect(() => inListParam('values->>status', ['ok', 'bad"quote'])).toThrow(LumiError)
    expect(() => inListParam('values->>status', [])).toThrow(LumiError)
  })
})

describe('orderExpression', () => {
  it('uses the row column for system fields and a values path otherwise', () => {
    expect(orderExpression('updated_at', 'desc')).toBe('updated_at.desc')
    expect(orderExpression('name', 'asc')).toBe('values->>name.asc')
  })

  it('rejects a field that would break the wire format', () => {
    expect(() => orderExpression('drop table--', 'asc')).toThrow(LumiError)
  })
})

describe('content-range', () => {
  it('parses totals', () => {
    expect(parseContentRange('0-24/57')).toBe(57)
    expect(parseContentRange('*/57')).toBe(57)
    expect(parseContentRange('0-0/1')).toBe(1)
  })

  it('returns null for a missing or unknown total', () => {
    expect(parseContentRange('0-24/*')).toBeNull()
    expect(parseContentRange('')).toBeNull()
    expect(parseContentRange(null)).toBeNull()
  })
})

describe('clamps', () => {
  it('keeps pages in range', () => {
    expect(clampPage(0)).toBe(1)
    expect(clampPage(-4)).toBe(1)
    expect(clampPage(2.9)).toBe(2)
    expect(clampPage(Number.NaN)).toBe(1)
    expect(clampPageSize(0)).toBe(25)
    expect(clampPageSize(5000)).toBe(1000)
    expect(clampPageSize(10)).toBe(10)
  })

  it('builds the Range header window', () => {
    expect(rangeHeader(1, 25)).toBe('0-24')
    expect(rangeHeader(3, 10)).toBe('20-29')
  })
})
