// What an edit does to a record's `values`, and which fields take one. Pure.
import { isJsonObject, type JsonObject, type LumiObject, type LumiProperty } from '@lumi/client'

import { isEmptyValue, knownType } from './format'

/** Deep equality of two stored values: `values` is JSON. */
export function sameValue(a: unknown, b: unknown): boolean {
  if (a === b) {
    return true
  }

  // A cleared field and a field that was never set are the same to the person.
  if (isEmptyValue(a) && isEmptyValue(b)) {
    return true
  }

  if (Array.isArray(a) && Array.isArray(b)) {
    return a.length === b.length && a.every((item, index) => sameValue(item, b[index]))
  }

  if (isJsonObject(a) && isJsonObject(b)) {
    const keys = new Set([...Object.keys(a), ...Object.keys(b)])

    return [...keys].every(key => sameValue(a[key], b[key]))
  }

  return false
}

/**
 * Why a field cannot be edited here, or `null` when it can. Three cases: a
 * lookup is computed from a linked record and stored nowhere; a relation that
 * names no target object gives nothing to search; and a type outside
 * `LumiPropertyType` (the schema stores the type as text) has no editor. The
 * value is shown and saved back as it is.
 */
export function readOnlyReason(property: Pick<LumiProperty, 'type' | 'relation_object_id'>): string | null {
  const type = knownType(property.type)

  if (type === null) {
    return `This version has no editor for the type "${property.type}". The value is kept as it is.`
  }

  if (type === 'lookup') {
    return 'A lookup is computed from a linked record. Change it on that record.'
  }

  if (type === 'relation' && !property.relation_object_id) {
    return 'This relation names no target object, so there are no records to search. Its links are shown and kept.'
  }

  return null
}

/** What a number field stores for the text typed: a number, `null` when empty, or `undefined` when it is not a number. */
export function parseNumber(text: string): number | null | undefined {
  const trimmed = text.trim()

  if (trimmed === '') {
    return null
  }

  const value = Number(trimmed)

  return Number.isFinite(value) ? value : undefined
}

/**
 * The value a relation field stores for a list of record ids. A relation is
 * one record id or a list of ids: the shape already stored is kept, so a field
 * that held one id as text still does, and everything else is a list.
 */
export function relationValue(ids: readonly string[], stored: unknown): string | string[] | null {
  if (ids.length === 0) {
    return null
  }

  return typeof stored === 'string' && ids.length === 1 ? ids[0]! : [...ids]
}

/** `{ relation_property, target_property }` of a lookup, or `null` when the property is not configured. */
export function lookupConfig(property: Pick<LumiProperty, 'options'>): { relationProperty: string; targetProperty: string } | null {
  const options = property.options

  if (!isJsonObject(options)) {
    return null
  }

  const { relation_property: relation, target_property: target } = options

  return typeof relation === 'string' && relation && typeof target === 'string' && target
    ? { relationProperty: relation, targetProperty: target }
    : null
}

/** What keeps a draft from being saved, as a sentence, or `null`. */
export function draftProblem(object: Pick<LumiObject, 'primary_property'>, properties: readonly LumiProperty[], draft: JsonObject): string | null {
  const primary = properties.find(property => property.slug === object.primary_property)

  if (primary && isEmptyValue(typeof draft[primary.slug] === 'string' ? (draft[primary.slug] as string).trim() : draft[primary.slug])) {
    return `Give it a ${primary.name.toLowerCase()} first.`
  }

  return null
}
