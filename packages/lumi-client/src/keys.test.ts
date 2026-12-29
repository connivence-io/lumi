// Modified for the standalone source preview; see CHANGES.md.
import { describe, expect, it } from 'vitest'
import { lumiKeys } from './keys.js'

describe('lumiKeys', () => {
  it('namespaces every key under lumi and the workspace', () => {
    expect(lumiKeys.workspace('example')).toEqual(['lumi', 'workspace', 'example'])
    expect(lumiKeys.objects('example')).toEqual(['lumi', 'objects', 'example', 'live'])
    expect(lumiKeys.objects('example', true)).toEqual(['lumi', 'objects', 'example', 'with-archived'])
    expect(lumiKeys.object('example', 'tasks')).toEqual(['lumi', 'object', 'example', 'tasks'])
    expect(lumiKeys.records('example', 'tasks')).toEqual(['lumi', 'records', 'example', 'tasks'])
    expect(lumiKeys.record('example', 'r1')).toEqual(['lumi', 'record', 'example', 'r1'])
    expect(lumiKeys.recordActivity('example', 'r1')).toEqual(['lumi', 'activity', 'example', 'record', 'r1'])
    expect(lumiKeys.requests('example')).toEqual(['lumi', 'requests', 'example'])
    expect(lumiKeys.requestsList('example')).toEqual(['lumi', 'requests', 'example', 'open', '1', '25'])
    expect(lumiKeys.requestsList('example', 'all', 2, 10)).toEqual(['lumi', 'requests', 'example', 'all', '2', '10'])
    expect(lumiKeys.me('example')).toEqual(['lumi', 'me', 'example'])
  })

  it('makes record lists a prefix of the object family so one invalidation covers every query', () => {
    const oneQuery = lumiKeys.recordsQuery('example', 'tasks', { page: 2, search: 'fix' })
    expect(oneQuery.slice(0, lumiKeys.records('example', 'tasks').length)).toEqual(lumiKeys.records('example', 'tasks'))
    const allRequests = lumiKeys.requests('example')
    expect(lumiKeys.requestsList('example', 'answered').slice(0, allRequests.length)).toEqual(allRequests)
  })

  it('never gives one object the key of the object list', () => {
    expect(lumiKeys.object('w', 'live')).not.toEqual(lumiKeys.objects('w'))
    expect(lumiKeys.object('w', 'with-archived')).not.toEqual(lumiKeys.objects('w', true))
  })

  it('keys two pages of the "Needs you" list differently', () => {
    expect(lumiKeys.requestsList('w', 'open', 2)).not.toEqual(lumiKeys.requestsList('w', 'open', 1))
    expect(lumiKeys.requestsList('w', 'open', 1, 10)).not.toEqual(lumiKeys.requestsList('w', 'open', 1, 25))
    expect(lumiKeys.requestsList('w', 'open', 0)).toEqual(lumiKeys.requestsList('w', 'open', 1))
  })

  it('keys two queries of the same object differently when the query differs', () => {
    expect(lumiKeys.recordsQuery('w', 'tasks', { search: 'fix' })).not.toEqual(lumiKeys.recordsQuery('w', 'tasks', {}))
  })
})
