import { recordPrimaryValue, type JsonObject, type LumiProperty } from '@lumi/client'
import { Button, Codicon, RowButton, SearchField, Skeleton } from '@lumi/kit'
import { useState } from 'react'

import { useObject, useRecordDetail, useRecords } from '../data'
import { errorSentence } from '../errors'
import { EMPTY, formatValue, relationIds } from '../format'
import { lookupConfig, relationValue } from '../record-values'
import { useTypedText } from '../typed-text'
import type { OnOpenRecord } from '../types'

const RESULTS = 8

/** One linked record, by its title. The link stores an id only: the title is read from the record. */
function LinkedRecord({ id, onOpenRecord, onRemove }: { id: string; onOpenRecord?: OnOpenRecord; onRemove?: () => void }) {
  const detail = useRecordDetail(id)

  if (detail.isPending) {
    return <Skeleton className="lumi-skeleton lumi-skeleton-chip" role="status" aria-label="Loading a linked record" />
  }

  const { record, object } = detail
  const label = record && object ? recordPrimaryValue(record, object) : `${id.slice(0, 8)}… (not found)`

  return (
    <span className="lumi-chip">
      {onOpenRecord && record ? (
        <RowButton className="lumi-link" onClick={() => onOpenRecord(id)} aria-label={`Open ${label}`}>
          {label}
        </RowButton>
      ) : (
        <span>{label}</span>
      )}
      {onRemove && (
        <Button type="button" variant="ghost" size="xs" onClick={onRemove} aria-label={`Unlink ${label}`}>
          <Codicon name="close" />
        </Button>
      )}
    </span>
  )
}

/** The records a relation links to, read only. */
export function LinkedRecords({ value, onOpenRecord }: { value: unknown; onOpenRecord?: OnOpenRecord }) {
  const ids = relationIds(value)

  if (ids.length === 0) {
    return <span className="lumi-muted">{EMPTY}</span>
  }

  return (
    <span className="lumi-links">
      {ids.map(id => (
        <LinkedRecord key={id} id={id} onOpenRecord={onOpenRecord} />
      ))}
    </span>
  )
}

/**
 * A relation whose property names its target object: the linked records, and a
 * search over the records of that object to link another.
 */
export function RelationEditor({
  id,
  property,
  value,
  onChange,
  onOpenRecord
}: {
  id: string
  property: LumiProperty
  value: unknown
  onChange: (value: unknown) => void
  onOpenRecord?: OnOpenRecord
}) {
  const ids = relationIds(value)
  const target = useObject(property.relation_object_id)
  const [term, setTerm] = useState('')
  const [typed, setTyped] = useTypedText(term, setTerm)
  const search = term.trim()
  const found = useRecords(target.data, { search, pageSize: RESULTS }, search !== '')
  const set = (next: string[]) => onChange(relationValue(next, value))

  if (target.isPending) {
    return <Skeleton className="lumi-skeleton" role="status" aria-label={`Loading ${property.name}`} />
  }

  const object = target.data

  if (target.isError || !object) {
    return (
      <div className="lumi-relation">
        <LinkedRecords value={value} onOpenRecord={onOpenRecord} />
        <span className="lumi-note lumi-muted" role="note">
          {target.isError
            ? `The object this relation points at did not load. ${errorSentence(target.error)}`
            : 'The object this relation points at was not found, so there is nothing to search.'}
        </span>
      </div>
    )
  }

  const candidates = (found.data?.rows ?? []).filter(record => !ids.includes(record.id))

  return (
    <div className="lumi-relation" id={id} role="group" aria-label={property.name}>
      {ids.length > 0 && (
        <span className="lumi-links">
          {ids.map(linked => (
            <LinkedRecord
              key={linked}
              id={linked}
              onOpenRecord={onOpenRecord}
              onRemove={() => set(ids.filter(other => other !== linked))}
            />
          ))}
        </span>
      )}
      <SearchField
        value={typed}
        onChange={setTyped}
        placeholder={`Search ${object.name} to link`}
        aria-label={`Search ${object.name} to link`}
        loading={search !== '' && found.isFetching}
      />
      {search !== '' &&
        (found.isError ? (
          <span className="lumi-field-problem" role="alert">
            The search did not run. {errorSentence(found.error)}
          </span>
        ) : found.isPending ? (
          <Skeleton className="lumi-skeleton" role="status" aria-label="Searching" />
        ) : candidates.length === 0 ? (
          <span className="lumi-muted">
            No other {object.name.toLowerCase()} record matches “{search}”.
          </span>
        ) : (
          <ul className="lumi-list" aria-label={`${object.name} records to link`}>
            {candidates.map(record => {
              const title = recordPrimaryValue(record, object)

              return (
                <li key={record.id}>
                  <RowButton
                    className="lumi-row"
                    aria-label={`Link ${title}`}
                    onClick={() => {
                      set([...ids, record.id])
                      setTyped('')
                    }}
                  >
                    <Codicon name="add" className="lumi-muted" />
                    <span className="lumi-row-title">{title}</span>
                  </RowButton>
                </li>
              )
            })}
          </ul>
        ))}
    </div>
  )
}

function LookupItem({ id, targetProperty }: { id: string; targetProperty: string }) {
  const detail = useRecordDetail(id)

  if (detail.isPending) {
    return <Skeleton className="lumi-skeleton lumi-skeleton-chip" role="status" aria-label="Loading a looked-up value" />
  }

  const { record, object } = detail

  if (!record || !object) {
    return <span className="lumi-muted">{EMPTY}</span>
  }

  const property = object.properties.find(candidate => candidate.slug === targetProperty)

  return <span>{formatValue(record.values[targetProperty], property ?? { type: 'text' })}</span>
}

/** A lookup: the value of `target_property` on each record the record's own `relation_property` links to. */
export function LookupValue({ property, values }: { property: LumiProperty; values: JsonObject }) {
  const config = lookupConfig(property)

  if (!config) {
    return <span className="lumi-muted">Lookup not configured</span>
  }

  const ids = relationIds(values[config.relationProperty])

  if (ids.length === 0) {
    return <span className="lumi-muted">{EMPTY}</span>
  }

  return (
    <span className="lumi-links">
      {ids.map(id => (
        <LookupItem key={id} id={id} targetProperty={config.targetProperty} />
      ))}
    </span>
  )
}
