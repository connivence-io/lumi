import {
  BODY_PROPERTY_KEYS,
  recordBody,
  recordPrimaryValue,
  type JsonObject,
  type LumiObjectDetail,
  type LumiProperty,
  type LumiRecord
} from '@lumi/client'
import { Badge, Button } from '@lumi/kit'
import { useId, useState, type FormEvent } from 'react'

import { useRecordDetail, useRecordWrite } from '../data'
import { lumiErrorKind } from '../errors'
import { formatWhen } from '../format'
import { sameValue } from '../record-values'
import type { OnOpenRecord } from '../types'
import { ActivityTrail } from './activity-trail'
import { LongText } from './field-editor'
import { firstProblem, RecordFields } from './record-fields'
import { Empty, LoadError, LoadingRows, WriteError } from './states'

/** A doc is a record of this object; its text is the property `body`, read with `recordBody` (SPEC section 11). */
const DOCS_OBJECT_SLUG = 'docs'
// `recordBody` also reads the older key, for a doc written before `body` was the one name.
const [DOC_BODY, LEGACY_DOC_BODY] = BODY_PROPERTY_KEYS

/** The property holding a doc's text. A `docs` object whose schema lacks it still gets a text to edit. */
function docBodyProperty(object: LumiObjectDetail): LumiProperty | null {
  if (object.slug !== DOCS_OBJECT_SLUG) {
    return null
  }

  return (
    object.properties.find(property => property.slug === DOC_BODY) ?? {
      id: DOC_BODY,
      object_id: object.id,
      slug: DOC_BODY,
      name: 'Body',
      type: 'text',
      options: null,
      relation_object_id: null,
      position: 0,
      archived_at: null
    }
  )
}

/**
 * One record, every field editable in place. A doc opens as a page: its text
 * first, rendered, and its other fields under it.
 *
 * The edits are kept apart from the record they were made on (`base`). A save
 * sends every field of `base` with the edits over them, because
 * `records.update` replaces `values` whole, and it names `base.updated_at`:
 * the core refuses the write when the record changed since. The page then
 * says so and offers to reload; it never writes over the other change.
 */
function RecordEditor({
  record,
  object,
  onOpenRecord,
  onReload
}: {
  record: LumiRecord
  object: LumiObjectDetail
  onOpenRecord?: OnOpenRecord
  onReload: () => void
}) {
  const idPrefix = useId()
  const [base, setBase] = useState<LumiRecord | null>(null)
  const [edits, setEdits] = useState<JsonObject>({})
  const [problems, setProblems] = useState<Record<string, string>>({})
  // Bumped to drop what the editors hold themselves (typed number text, an open text box).
  const [generation, setGeneration] = useState(0)
  const save = useRecordWrite(object)
  const lifecycle = useRecordWrite(object)

  const loaded = base ?? record
  const values: JsonObject = { ...loaded.values, ...edits }
  const dirty = base !== null
  const archived = record.archived_at !== null
  const title = recordPrimaryValue(record, object)
  const changedMeanwhile = (base !== null && base.updated_at !== record.updated_at) || lumiErrorKind(save.error) === 'conflict'
  const problem = firstProblem(problems, object.properties)
  const body = docBodyProperty(object)
  const fields = body ? object.properties.filter(property => property.slug !== body.slug) : object.properties

  const clear = () => {
    setBase(null)
    setEdits({})
    setProblems({})
    setGeneration(count => count + 1)
    save.reset()
  }

  const edit = (slug: string, value: unknown) => {
    const next = { ...edits }

    if (sameValue(loaded.values[slug], value)) {
      delete next[slug]
    } else {
      next[slug] = value as JsonObject[string]
    }

    setEdits(next)
    setBase(Object.keys(next).length > 0 ? loaded : null)
  }

  // The text of a doc that has none under `body`: what the older key holds, or ''.
  const legacyText = body && recordBody({ [DOC_BODY]: loaded.values[DOC_BODY] ?? null }) === '' ? recordBody(loaded.values) : ''
  const docText = DOC_BODY in edits ? edits[DOC_BODY] : recordBody(loaded.values)

  const editDocText = (value: unknown) => {
    if (legacyText === '') {
      edit(DOC_BODY, value)

      return
    }

    // A doc has one text. The first edit of an older doc moves it to `body` and empties the older key in the same save.
    const { [DOC_BODY]: _body, [LEGACY_DOC_BODY]: _legacy, ...next } = edits
    const moved: JsonObject = sameValue(legacyText, value)
      ? next
      : { ...next, [DOC_BODY]: value as JsonObject[string], [LEGACY_DOC_BODY]: null }

    setEdits(moved)
    setBase(Object.keys(moved).length > 0 ? loaded : null)
  }

  const setProblem = (slug: string, next: string | null) =>
    setProblems(current => {
      const { [slug]: _dropped, ...rest } = current

      return next === null ? rest : { ...rest, [slug]: next }
    })

  const submit = (event: FormEvent) => {
    event.preventDefault()

    if (!base || problem || save.isPending) {
      return
    }

    save
      .mutateAsync({ kind: 'update', id: base.id, values, expectedUpdatedAt: base.updated_at })
      .then(clear, () => undefined)
  }

  const reload = () => {
    clear()
    lifecycle.reset()
    onReload()
  }

  return (
    <article className="lumi-record" aria-label={title}>
      <header className="lumi-record-head">
        <h2 className="lumi-record-title">{title}</h2>
        <Badge variant="outline">{object.name}</Badge>
        {archived && <Badge variant="muted">Archived</Badge>}
        <span className="lumi-record-actions">
          {archived ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={dirty || lifecycle.isPending}
              onClick={() => lifecycle.mutate({ kind: 'unarchive', id: record.id, expectedUpdatedAt: record.updated_at })}
            >
              Restore
            </Button>
          ) : (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={dirty || lifecycle.isPending}
              title={dirty ? 'Save or discard your edits first' : undefined}
              onClick={() => lifecycle.mutate({ kind: 'archive', id: record.id, expectedUpdatedAt: record.updated_at })}
            >
              Archive
            </Button>
          )}
        </span>
      </header>
      {lifecycle.error !== null && lifecycle.error !== undefined && (
        <WriteError error={lifecycle.error}>
          <Button type="button" variant="outline" size="xs" onClick={reload}>
            Reload the record
          </Button>
        </WriteError>
      )}
      <form className="lumi-form" onSubmit={submit} aria-label={`Fields of ${title}`}>
        {body && (
          <section className="lumi-doc-text" aria-label="Text">
            <LongText
              key={generation}
              id={`${idPrefix}-${body.slug}`}
              name="the text"
              value={docText}
              onChange={editDocText}
              startInEdit={false}
              page
            />
          </section>
        )}
        {body && fields.length > 0 && <h3 className="lumi-section-title">Properties</h3>}
        {object.properties.length === 0 && !body ? (
          <Empty title="No fields" description="This object has no property yet." />
        ) : (
          <RecordFields
            key={generation}
            idPrefix={idPrefix}
            properties={fields}
            values={values}
            problems={problems}
            onChange={edit}
            onProblem={setProblem}
            onOpenRecord={onOpenRecord}
          />
        )}
        {(dirty || changedMeanwhile || problem !== null) && (
          <div className="lumi-savebar" role="group" aria-label="Unsaved changes">
            {changedMeanwhile ? (
              <div className="lumi-write-error" role="alert">
                <span>
                  This record was changed by someone else while you were editing. Your edits are not saved, and nothing
                  was overwritten. Reload to see the record as it is now; your edits here will be dropped.
                </span>
                <Button type="button" variant="outline" size="xs" onClick={reload}>
                  Reload the record
                </Button>
              </div>
            ) : (
              save.error !== null && save.error !== undefined && <WriteError error={save.error} />
            )}
            {problem && !changedMeanwhile && (
              <span className="lumi-field-problem" role="status">
                {problem}
              </span>
            )}
            <div className="lumi-savebar-actions">
              <Button type="submit" size="sm" disabled={!dirty || changedMeanwhile || save.isPending || problem !== null}>
                {save.isPending ? 'Saving…' : 'Save'}
              </Button>
              <Button type="button" variant="ghost" size="sm" disabled={save.isPending} onClick={clear}>
                Discard
              </Button>
            </div>
          </div>
        )}
      </form>
      <ActivityTrail recordId={record.id} />
      <footer className="lumi-record-foot lumi-muted">
        <span className="lumi-mono">{record.id}</span>
        <span>Updated {formatWhen(record.updated_at)}</span>
      </footer>
    </article>
  )
}

/** One record: its title, every property of its object as an editable field, and its activity. */
export function RecordView({ recordId, onOpenRecord }: { recordId: string; onOpenRecord?: OnOpenRecord }) {
  const detail = useRecordDetail(recordId)

  const { record, object } = detail

  // A record on screen stays on screen when a later poll fails: the edits in it are the person's.
  if (!record || !object) {
    if (detail.isPending) {
      return <LoadingRows rows={6} label="Loading the record" />
    }

    if (detail.isError) {
      return <LoadError title="The record did not load" error={detail.error} onRetry={() => void detail.refetch()} />
    }

    return <Empty title="No such record" description="It may have been removed, or it is not visible to you." />
  }

  return <RecordEditor record={record} object={object} onOpenRecord={onOpenRecord} onReload={() => void detail.refetch()} />
}
