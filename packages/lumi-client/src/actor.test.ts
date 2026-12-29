// Modified for the standalone source preview; see CHANGES.md.
import { describe, expect, it } from 'vitest'
import { classifyActivityActor, parseAgentActorId } from './actor.js'

describe('parseAgentActorId', () => {
  it('accepts exactly three strict segments', () => {
    expect(parseAgentActorId('demo.example.knowledge')).toBe('demo.example.knowledge')
    expect(parseAgentActorId('demo.lumi.tools-1')).toBe('demo.lumi.tools-1')
  })

  it('refuses other shapes', () => {
    expect(parseAgentActorId('demo.example')).toBeNull()
    expect(parseAgentActorId('demo.example.knowledge.extra')).toBeNull()
    expect(parseAgentActorId('other.example.knowledge')).toBeNull()
    expect(parseAgentActorId('demo.example.knowledge ')).toBeNull()
    expect(parseAgentActorId('demo.ex--ample.knowledge')).toBeNull()
    expect(parseAgentActorId('demo.exam-ple.knowledge-')).toBeNull()
    expect(parseAgentActorId('')).toBeNull()
    expect(parseAgentActorId('demo.example.Knowledge')).toBeNull()
  })
})

describe('classifyActivityActor', () => {
  it('keeps human rows human and drops a sentinel id', () => {
    expect(classifyActivityActor({ actor_kind: 'human', actor_id: '00000000-0000-4000-8000-0000000000aa' })).toEqual({
      kind: 'human',
      id: '00000000-0000-4000-8000-0000000000aa',
    })
    expect(classifyActivityActor({ actor_kind: 'human', actor_id: 'unknown' })).toEqual({ kind: 'human', id: '' })
  })

  it('splits signed, legacy and unsigned agents', () => {
    expect(classifyActivityActor({ actor_kind: 'agent', actor_id: 'demo.example.knowledge' })).toEqual({
      kind: 'signed-agent',
      id: 'demo.example.knowledge',
    })
    expect(classifyActivityActor({ actor_kind: 'agent', actor_id: 'legacy-id' })).toEqual({
      kind: 'legacy-agent',
      id: 'legacy-id',
    })
    expect(classifyActivityActor({ actor_kind: 'agent', actor_id: 'unknown' })).toEqual({ kind: 'unsigned' })
    expect(classifyActivityActor({ actor_kind: 'agent', actor_id: '' })).toEqual({ kind: 'unsigned' })
  })

  it('treats any other kind as system, with or without a sentinel id', () => {
    expect(classifyActivityActor({ actor_kind: 'system', actor_id: 'al1' })).toEqual({ kind: 'system', id: 'al1' })
    expect(classifyActivityActor({ actor_kind: null, actor_id: null })).toEqual({ kind: 'system', id: '' })
    expect(classifyActivityActor({ actor_kind: 'system', actor_id: 'unknown' })).toEqual({ kind: 'system', id: '' })
  })
})
