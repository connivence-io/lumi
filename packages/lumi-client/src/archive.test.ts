import { describe, expect, it } from 'vitest'
import {
  archivePatch,
  assertArchiveStatusAllowed,
  countsAsArchived,
  objectHasStatusProperty,
  unarchivePatch,
} from './archive.js'
import { LumiError } from './errors.js'

const now = '2026-11-20T18:00:00.000Z'

describe('objectHasStatusProperty', () => {
  it('needs a property with slug status', () => {
    expect(objectHasStatusProperty([{ slug: 'name' }, { slug: 'status' }])).toBe(true)
    expect(objectHasStatusProperty([{ slug: 'name' }])).toBe(false)
    expect(objectHasStatusProperty([])).toBe(false)
  })
})

describe('archivePatch', () => {
  it('pairs status with archived_at for a status-bearing row and stashes the previous status', () => {
    const patch = archivePatch({ name: 'Fix login', status: 'doing' }, now, true)
    expect(patch).toEqual({
      archived_at: now,
      values: { name: 'Fix login', status: 'archived', status_before_archive: 'doing' },
    })
  })

  it('does not stash the archive status itself', () => {
    const patch = archivePatch({ status: 'archived' }, now, true)
    expect(patch).toEqual({ archived_at: now, values: { status: 'archived' } })
  })

  it('leaves a row without a status (journal, status-less) on archived_at alone', () => {
    expect(archivePatch({ title: 'Week 47' }, now, false)).toEqual({ archived_at: now })
    expect(archivePatch({ title: 'Week 47', status: '' }, now, true)).toEqual({ archived_at: now })
  })
})

describe('unarchivePatch', () => {
  it('restores the stashed status and clears the stamp', () => {
    const patch = unarchivePatch({ status: 'archived', status_before_archive: 'doing' }, undefined, true)
    expect(patch).toEqual({ archived_at: null, values: { status: 'doing' } })
  })

  it('falls back to active when nothing was stashed', () => {
    const patch = unarchivePatch({ status: 'archived' }, undefined, true)
    expect(patch).toEqual({ archived_at: null, values: { status: 'active' } })
  })

  it('an explicit status wins over the stash', () => {
    const patch = unarchivePatch({ status: 'archived', status_before_archive: 'doing' }, 'paused', true)
    expect(patch).toEqual({ archived_at: null, values: { status: 'paused' } })
  })

  it('leaves a status-less row on the stamp alone', () => {
    expect(unarchivePatch({ title: 'Week 47' }, undefined, false)).toEqual({ archived_at: null })
  })
})

describe('countsAsArchived', () => {
  it('pairs like the write does', () => {
    expect(countsAsArchived({ values: { status: 'archived' }, archivedAt: null, hasStatusProperty: true })).toBe(true)
    expect(countsAsArchived({ values: { status: 'doing' }, archivedAt: now, hasStatusProperty: true })).toBe(true)
    expect(countsAsArchived({ values: { status: 'doing' }, archivedAt: null, hasStatusProperty: true })).toBe(false)
    expect(countsAsArchived({ values: { title: 'Week 47' }, archivedAt: now, hasStatusProperty: false })).toBe(true)
    expect(countsAsArchived({ values: { title: 'Week 47' }, archivedAt: null, hasStatusProperty: false })).toBe(false)
    expect(countsAsArchived({ values: { status: '' }, archivedAt: now, hasStatusProperty: true })).toBe(true)
  })
})

describe('assertArchiveStatusAllowed', () => {
  it('allows a listed status and any empty option list', () => {
    expect(() => assertArchiveStatusAllowed('archived', ['open', 'archived'], 'tasks')).not.toThrow()
    expect(() => assertArchiveStatusAllowed('archived', [], 'tasks')).not.toThrow()
  })

  it('refuses an unlisted status', () => {
    expect(() => assertArchiveStatusAllowed('archived', ['open', 'doing'], 'tasks')).toThrow(LumiError)
    try {
      assertArchiveStatusAllowed('archived', ['open'], 'tasks')
      expect.unreachable()
    } catch (error) {
      expect(error).toBeInstanceOf(LumiError)
      expect((error as LumiError).kind).toBe('validation')
    }
  })
})
