// Modified for the standalone source preview; see CHANGES.md.
// @vitest-environment node
// The pure helpers the views render and decide through.
import { LumiError, lumiKeys, type LumiErrorKind } from '@lumi/client'
import { describe, expect, it } from 'vitest'

import { backendStateFromHealth } from '../src/backend'
import { errorDetail, errorSentence, lumiErrorKind } from '../src/errors'
import { actorLabel, changeSummary, formatValue, formatWhen, knownType, relationIds } from '../src/format'
import { ALL_LUMI_KEYS, changedKeys } from '../src/live'
import { draftProblem, lookupConfig, parseNumber, readOnlyReason, relationValue, sameValue } from '../src/record-values'
import { REQUEST_HELD_NOTE, requestCardLabel, requestResumeText } from '../src/request-resume'
import { HOME, parseTarget } from '../src/types'

const of = (type: string) => ({ type })

describe('formatValue', () => {
  it('reads a relation value as one record id or a list of ids', () => {
    expect(relationIds(['a', 'b'])).toEqual(['a', 'b'])
    expect(relationIds('a')).toEqual(['a'])
    expect(relationIds(['a', 7, null, ''])).toEqual(['a'])

    for (const none of [null, undefined, '', [], {}, 7]) {
      expect(relationIds(none)).toEqual([])
    }

    expect(formatValue(['a', 'b'], of('relation'))).toBe('2 linked')
    expect(formatValue('a', of('relation'))).toBe('1 linked')
    expect(formatValue([], of('relation'))).toBe('—')
    expect(formatValue({ id: 'a' }, of('relation'))).toBe('{"id":"a"}')
  })

  it('formats every property type, and the empty value', () => {
    for (const type of ['text', 'email', 'select', 'multi_select', 'date', 'number', 'boolean', 'relation', 'lookup', 'phone']) {
      for (const empty of [null, undefined, '', []]) {
        expect(formatValue(empty, of(type))).toBe('—')
      }
    }

    expect(formatValue('plain', of('text'))).toBe('plain')
    expect(formatValue({ a: 1 }, of('text'))).toBe('{"a":1}')
    expect(formatValue(true, of('boolean'))).toBe('Yes')
    expect(formatValue(false, of('boolean'))).toBe('No')
    expect(formatValue(1000, of('number'))).toBe((1000).toLocaleString())
    expect(formatValue('12', of('number'))).toBe('12')
    expect(formatValue(['x', 'y'], of('multi_select'))).toBe('x, y')
    expect(formatValue('2026-11-20', of('date'))).toBe('2026-11-20')
  })

  it('shows a type the views do not know as text, never throws', () => {
    expect(knownType('phone')).toBeNull()
    expect(knownType('select')).toBe('select')
    expect(formatValue('+33 1', of('phone'))).toBe('+33 1')
    expect(formatValue({ a: 1 }, of('system'))).toBe('{"a":1}')
  })

  it('keeps text that is not a date as it is', () => {
    expect(formatWhen('soon')).toBe('soon')
    expect(formatWhen('2026-11-20T10:05:00')).toBe('2026-11-20 10:05')
  })
})

describe('activity', () => {
  it('names the actor as the trail stores it', () => {
    expect(actorLabel({ actor_kind: 'human', actor_id: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa' })).toBe('Member aaaaaaaa…')
    expect(actorLabel({ actor_kind: 'agent', actor_id: 'demo.example.knowledge' })).toBe('Agent demo.example.knowledge')
    expect(actorLabel({ actor_kind: 'agent', actor_id: 'scout' })).toBe('Agent scout (unsigned id)')
    expect(actorLabel({ actor_kind: 'agent', actor_id: 'unknown' })).toBe('An agent that did not sign')
    expect(actorLabel({ actor_kind: 'system', actor_id: 'al1' })).toBe('System (al1)')
    expect(actorLabel({ actor_kind: null, actor_id: null })).toBe('System')
  })

  it('says what a change did, from the trigger payload', () => {
    expect(changeSummary({ action: 'create', payload: { keys: ['id', 'values'] } })).toBe('Created')
    expect(changeSummary({ action: 'update', payload: { changed: ['values'], values_keys: ['status', 'name'] } })).toBe(
      'Changed status, name'
    )
    expect(
      changeSummary({
        action: 'update',
        payload: { changed: ['archived_at', 'values'], values_keys: ['status', 'status_before_archive'], archive: true }
      })
    ).toBe('Archived · changed status')
    expect(changeSummary({ action: 'update', payload: { changed: ['archived_at'] } })).toBe('Restored')
    expect(changeSummary({ action: 'update', payload: null })).toBe('Updated')
    expect(changeSummary({ action: null, payload: null })).toBe('Changed')
  })
})

describe('errors', () => {
  const sentences: Record<LumiErrorKind, RegExp> = {
    auth: /refused the sign-in/,
    forbidden: /do not have permission/,
    not_found: /was not found/,
    conflict: /Someone else changed this first/,
    validation: /did not accept this value/,
    network: /backend did not answer/,
    server: /core failed to answer/
  }

  it('has one plain sentence for each kind of LumiError', () => {
    for (const [kind, sentence] of Object.entries(sentences) as [LumiErrorKind, RegExp][]) {
      const error = new LumiError(kind, `raw ${kind}`)

      expect(lumiErrorKind(error)).toBe(kind)
      expect(errorSentence(error)).toMatch(sentence)
      expect(errorDetail(error)).toBe(`raw ${kind}`)
    }

    expect(new Set(Object.keys(sentences).map(kind => errorSentence(new LumiError(kind as LumiErrorKind, 'x')))).size).toBe(7)
  })

  it('does not call a thrown value that is not a LumiError one', () => {
    expect(lumiErrorKind(new Error('boom'))).toBeNull()
    expect(errorSentence(new Error('boom'))).toBe('Something went wrong in Lumi.')
    expect(errorDetail(new Error('boom'))).toBe('boom')
    expect(errorDetail(undefined)).toBe('')
  })
})

describe('backendStateFromHealth', () => {
  const health = { ok: true, plugin: 'lumi', version: '0.2.0', configured: true, missing: [], workspace: 'personal', core: 'ok' }

  it('is ready when configured and the core answers', () => {
    expect(backendStateFromHealth(health)).toMatchObject({ status: 'ready', workspace: 'personal' })
  })

  it('is not configured when the backend says so, and carries the names only', () => {
    const state = backendStateFromHealth({
      ...health,
      configured: false,
      missing: ['LUMI_CORE_URL', 'LUMI_TOKEN', 7],
      workspace: null,
      core: 'not_configured'
    })

    expect(state).toMatchObject({ status: 'not_configured', missing: ['LUMI_CORE_URL', 'LUMI_TOKEN'] })
  })

  it('is not configured when no workspace is named, whatever else it says', () => {
    expect(backendStateFromHealth({ ...health, workspace: null })).toMatchObject({ status: 'not_configured' })
  })

  it('says which way the core is down', () => {
    expect(backendStateFromHealth({ ...health, core: 'unreachable' })).toMatchObject({ status: 'core_down', core: 'unreachable' })
    expect(backendStateFromHealth({ ...health, core: 'refused' })).toMatchObject({ status: 'core_down', core: 'refused' })
  })

  it('reads the health of the spine, and anything else without `configured`, as an older backend', () => {
    const spine = { ok: true, plugin: 'lumi', version: '0.1.0', source: 'fixture', workspace: { id: 'w', name: 'Fixture', slug: 'fixture' } }

    expect(backendStateFromHealth(spine)).toEqual({ status: 'outdated', version: '0.1.0' })
    expect(backendStateFromHealth(null)).toEqual({ status: 'outdated', version: null })
    expect(backendStateFromHealth('ok')).toEqual({ status: 'outdated', version: null })
  })
})

describe('changedKeys', () => {
  const ws = 'personal'

  it('invalidates one object and one record when the payload names both', () => {
    expect(changedKeys({ object: 'tasks', record_id: 'r1', object_id: 'o1' }, ws)).toEqual([
      lumiKeys.records(ws, 'tasks'),
      lumiKeys.record(ws, 'r1'),
      lumiKeys.recordActivity(ws, 'r1')
    ])
  })

  it('adds the "Needs you" lists for the requests object', () => {
    expect(changedKeys({ object: 'requests', record_id: 'r1' }, ws)).toContainEqual(lumiKeys.requests(ws))
  })

  it('invalidates every open record of the workspace when the record is not named', () => {
    expect(changedKeys({ object: 'tasks' }, ws)).toEqual([
      lumiKeys.records(ws, 'tasks'),
      ['lumi', 'record', ws],
      ['lumi', 'activity', ws]
    ])
  })

  it('invalidates every Lumi key when the payload cannot be placed', () => {
    for (const payload of [undefined, null, {}, 'x', { record_id: 'r1' }, { object_id: 'o1' }, { object: 7 }, { object: ' ' }]) {
      expect(changedKeys(payload, ws)).toEqual([ALL_LUMI_KEYS])
    }

    expect(changedKeys({ object: 'tasks', record_id: 'r1' }, null)).toEqual([ALL_LUMI_KEYS])
  })
})

describe('parseTarget', () => {
  it('keeps a valid position and drops what is not one', () => {
    expect(parseTarget({ view: 'record', id: 'r1' })).toEqual({ view: 'record', id: 'r1' })
    expect(parseTarget({ view: 'new-record', object: 'tasks' })).toEqual({ view: 'new-record', object: 'tasks' })
    expect(
      parseTarget({
        view: 'records',
        object: 'tasks',
        query: { search: 'a', sort: { field: 'name', dir: 'desc' }, filters: [{ field: 'status', value: 'open' }, 7], page: 2, junk: 1 }
      })
    ).toEqual({
      view: 'records',
      object: 'tasks',
      query: { search: 'a', sort: { field: 'name', dir: 'desc' }, filters: [{ field: 'status', value: 'open' }], page: 2 }
    })

    for (const junk of [null, 'home', 7, [], { view: 'record' }, { view: 'records', object: '' }, { view: 'elsewhere' }]) {
      expect(parseTarget(junk)).toEqual(HOME)
    }
  })
})

describe('record values', () => {
  it('says which fields are read only, and why', () => {
    for (const type of ['text', 'email', 'select', 'multi_select', 'date', 'number', 'boolean']) {
      expect(readOnlyReason({ type, relation_object_id: null })).toBeNull()
    }

    expect(readOnlyReason({ type: 'relation', relation_object_id: 'o1' })).toBeNull()
    expect(readOnlyReason({ type: 'relation', relation_object_id: null })).toMatch(/names no target object/)
    expect(readOnlyReason({ type: 'lookup', relation_object_id: null })).toMatch(/computed from a linked record/)
    // The schema stores the type as text: a type this version does not know is shown, not edited.
    expect(readOnlyReason({ type: 'phone', relation_object_id: null })).toMatch(/no editor for the type "phone"/)
  })

  it('treats a cleared field and a field never set as the same', () => {
    expect(sameValue(null, undefined)).toBe(true)
    expect(sameValue('', null)).toBe(true)
    expect(sameValue([], undefined)).toBe(true)
    expect(sameValue(['a', 'b'], ['a', 'b'])).toBe(true)
    expect(sameValue(['a', 'b'], ['b', 'a'])).toBe(false)
    expect(sameValue({ a: 1 }, { a: 1 })).toBe(true)
    expect(sameValue(false, null)).toBe(false)
    expect(sameValue(0, null)).toBe(false)
    expect(sameValue('1', 1)).toBe(false)
  })

  it('reads a number, an empty number, and what is not a number', () => {
    expect(parseNumber(' 41.5 ')).toBe(41.5)
    expect(parseNumber('-3')).toBe(-3)
    expect(parseNumber('')).toBeNull()
    expect(parseNumber('forty')).toBeUndefined()
    expect(parseNumber('1,5')).toBeUndefined()
    expect(parseNumber('Infinity')).toBeUndefined()
  })

  it('keeps the stored shape of a relation', () => {
    expect(relationValue([], ['a'])).toBeNull()
    expect(relationValue(['a'], 'b')).toBe('a')
    expect(relationValue(['a', 'b'], 'b')).toEqual(['a', 'b'])
    expect(relationValue(['a'], ['b'])).toEqual(['a'])
    expect(relationValue(['a'], null)).toEqual(['a'])
  })

  it('reads a lookup config, or none', () => {
    expect(lookupConfig({ options: { relation_property: 'company', target_property: 'city' } })).toEqual({
      relationProperty: 'company',
      targetProperty: 'city'
    })

    for (const options of [null, [], {}, { relation_property: 'company' }, { relation_property: '', target_property: 'city' }]) {
      expect(lookupConfig({ options })).toBeNull()
    }
  })

  it('names the question card and the sentence that resumes the agent', () => {
    expect(requestCardLabel('question', 'Which name')).toBe('Question: Which name')
    expect(requestCardLabel('approval', 'Ship it')).toBe('Approval: Ship it')
    expect(requestCardLabel('', '  ')).toBe('Request: Untitled request')
    expect(requestResumeText('11111111-1111-4111-8111-111111111111', 'answered', 'Ship it')).toBe(
      '[Lumi] Request 11111111-1111-4111-8111-111111111111 answered: Ship it'
    )
    expect(requestResumeText('11111111-1111-4111-8111-111111111111', 'dismissed')).toBe(
      '[Lumi] Request 11111111-1111-4111-8111-111111111111 dismissed.'
    )
    expect(REQUEST_HELD_NOTE).toContain('The answer is saved')
    expect(REQUEST_HELD_NOTE).toContain('when it next looks')
  })

  it('asks for the primary field before a record is created', () => {
    const name = { slug: 'name', name: 'Name' } as never

    expect(draftProblem({ primary_property: 'name' }, [name], {})).toBe('Give it a name first.')
    expect(draftProblem({ primary_property: 'name' }, [name], { name: '  ' })).toBe('Give it a name first.')
    expect(draftProblem({ primary_property: 'name' }, [name], { name: 'A' })).toBeNull()
    expect(draftProblem({ primary_property: null }, [name], {})).toBeNull()
  })
})
