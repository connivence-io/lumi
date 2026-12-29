import type { JsonObject, LumiProperty } from '@lumi/client'

import { readOnlyReason } from '../record-values'
import type { OnOpenRecord } from '../types'
import { FieldEditor } from './field-editor'

export type FieldProblems = Readonly<Record<string, string>>

/** The first thing typed that cannot be stored, as a sentence naming its field. */
export function firstProblem(problems: FieldProblems, properties: readonly LumiProperty[]): string | null {
  const property = properties.find(candidate => problems[candidate.slug])

  return property ? `${property.name}: ${problems[property.slug]}` : null
}

/** Every property of an object as a labelled field with the editor of its type. */
export function RecordFields({
  idPrefix,
  properties,
  values,
  problems,
  onChange,
  onProblem,
  startInEdit,
  onOpenRecord
}: {
  /** Makes the field ids unique when two records are on screen (page and side pane). */
  idPrefix: string
  properties: readonly LumiProperty[]
  values: JsonObject
  problems: FieldProblems
  onChange: (slug: string, value: unknown) => void
  onProblem: (slug: string, problem: string | null) => void
  startInEdit?: boolean
  onOpenRecord?: OnOpenRecord
}) {
  return (
    <div className="lumi-fields">
      {properties.map(property => {
        const fieldId = `${idPrefix}-${property.slug}`
        const reason = readOnlyReason(property)
        const problem = problems[property.slug]

        return (
          <div key={property.id} className="lumi-field">
            {reason ? (
              <span className="lumi-field-name">{property.name}</span>
            ) : (
              <label className="lumi-field-name" htmlFor={fieldId}>
                {property.name}
              </label>
            )}
            <div className="lumi-field-value">
              <FieldEditor
                id={fieldId}
                property={property}
                value={values[property.slug]}
                values={values}
                onChange={value => onChange(property.slug, value)}
                onProblem={next => onProblem(property.slug, next)}
                startInEdit={startInEdit}
                onOpenRecord={onOpenRecord}
              />
              {reason && (
                <span className="lumi-note lumi-muted" role="note">
                  {reason}
                </span>
              )}
              {problem && (
                <span className="lumi-field-problem" role="alert">
                  {problem}
                </span>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}
