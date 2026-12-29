import type { JsonObject, LumiObjectDetail } from '@lumi/client'
import { Badge, Button } from '@lumi/kit'
import { useId, useState, type FormEvent } from 'react'

import { useObject, useRecordWrite } from '../data'
import { isEmptyValue } from '../format'
import { draftProblem } from '../record-values'
import type { OnOpenRecord } from '../types'
import { firstProblem, RecordFields } from './record-fields'
import { Empty, LoadError, LoadingRows, WriteError } from './states'

function NewRecordForm({
  object,
  onCreated,
  onCancel
}: {
  object: LumiObjectDetail
  onCreated: OnOpenRecord
  onCancel: () => void
}) {
  const idPrefix = useId()
  const [values, setValues] = useState<JsonObject>({})
  const [problems, setProblems] = useState<Record<string, string>>({})
  const create = useRecordWrite(object)
  const problem = firstProblem(problems, object.properties) ?? draftProblem(object, object.properties, values)

  const edit = (slug: string, value: unknown) =>
    setValues(current => {
      const { [slug]: _dropped, ...rest } = current

      return isEmptyValue(value) ? rest : { ...rest, [slug]: value as JsonObject[string] }
    })

  const setProblem = (slug: string, next: string | null) =>
    setProblems(current => {
      const { [slug]: _dropped, ...rest } = current

      return next === null ? rest : { ...rest, [slug]: next }
    })

  const submit = (event: FormEvent) => {
    event.preventDefault()

    if (problem || create.isPending) {
      return
    }

    create.mutateAsync({ kind: 'create', values }).then(
      record => onCreated(record.id),
      () => undefined
    )
  }

  return (
    <article className="lumi-record" aria-label={`New ${object.name} record`}>
      <header className="lumi-record-head">
        <h2 className="lumi-record-title">New record</h2>
        <Badge variant="outline">{object.name}</Badge>
      </header>
      <form className="lumi-form" onSubmit={submit} aria-label="Fields of the new record">
        {object.properties.length === 0 ? (
          <Empty title="No fields" description="This object has no property yet. The record is created empty." />
        ) : (
          <RecordFields
            idPrefix={idPrefix}
            properties={object.properties}
            values={values}
            problems={problems}
            onChange={edit}
            onProblem={setProblem}
            startInEdit
          />
        )}
        <div className="lumi-savebar" role="group" aria-label="New record">
          {create.error !== null && create.error !== undefined && <WriteError error={create.error} />}
          {problem && (
            <span className="lumi-field-problem" role="status">
              {problem}
            </span>
          )}
          <div className="lumi-savebar-actions">
            <Button type="submit" size="sm" disabled={create.isPending || problem !== null}>
              {create.isPending ? 'Creating…' : 'Create'}
            </Button>
            <Button type="button" variant="ghost" size="sm" disabled={create.isPending} onClick={onCancel}>
              Cancel
            </Button>
          </div>
        </div>
      </form>
    </article>
  )
}

/** A record that does not exist yet: the fields of its object, empty, and Create. */
export function NewRecord({
  objectSlug,
  onCreated,
  onCancel
}: {
  objectSlug: string
  onCreated: OnOpenRecord
  onCancel: () => void
}) {
  const object = useObject(objectSlug)

  if (object.data) {
    return <NewRecordForm object={object.data} onCreated={onCreated} onCancel={onCancel} />
  }

  if (object.isPending) {
    return <LoadingRows rows={6} label="Loading the fields" />
  }

  if (object.isError) {
    return <LoadError title="The object did not load" error={object.error} onRetry={() => void object.refetch()} />
  }

  return <Empty title="No such object" description={`This workspace has no object "${objectSlug}".`} />
}
