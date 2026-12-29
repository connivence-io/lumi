// One field of a record, edited with the editor of its type.
import { isLongFormProperty, propertyOptions, type JsonObject, type LumiProperty } from '@lumi/client'
import { Button, Checkbox, Input, Markdown, Select, Textarea } from '@lumi/kit'
import { useState } from 'react'

import { EMPTY, formatValue, isEmptyValue, knownType, multiValues } from '../format'
import { parseNumber } from '../record-values'
import type { OnOpenRecord } from '../types'
import { LinkedRecords, LookupValue, RelationEditor } from './relation-editor'

export interface FieldEditorProps {
  /** The DOM id the field's label points at. */
  id: string
  property: LumiProperty
  value: unknown
  /** The whole record: a lookup reads another field of it. */
  values: JsonObject
  /** `null` clears the field. */
  onChange: (value: unknown) => void
  /** A sentence while what is typed cannot be stored, `null` once it can. */
  onProblem: (problem: string | null) => void
  /** Long text opens as a text box instead of rendered markdown: a new record has nothing to read yet. */
  startInEdit?: boolean
  onOpenRecord?: OnOpenRecord
}

const DAY = /^\d{4}-\d{2}-\d{2}$/

const asText = (value: unknown): string =>
  typeof value === 'string' ? value : isEmptyValue(value) ? '' : JSON.stringify(value)

const textOrNull = (text: string): string | null => (text === '' ? null : text)

/** Long text: read as rendered markdown, edited as plain text. `page` gives it the room of a document. */
export function LongText({
  id,
  name,
  value,
  onChange,
  startInEdit,
  page = false
}: {
  id: string
  name: string
  value: unknown
  onChange: (value: unknown) => void
  startInEdit: boolean
  page?: boolean
}) {
  const [editing, setEditing] = useState(startInEdit)
  const text = asText(value)

  if (editing) {
    return (
      <div className="lumi-long">
        <Textarea
          id={id}
          aria-label={page ? 'Text' : undefined}
          className="lumi-textarea"
          rows={Math.min(page ? 40 : 24, Math.max(page ? 16 : 6, text.split('\n').length + 1))}
          value={text}
          onChange={event => onChange(textOrNull(event.target.value))}
        />
        <div className="lumi-long-actions">
          <Button type="button" variant="ghost" size="xs" onClick={() => setEditing(false)} aria-label={`Preview ${name}`}>
            Preview
          </Button>
          <span className="lumi-muted">Markdown</span>
        </div>
      </div>
    )
  }

  return (
    <div className="lumi-long">
      {text.trim() ? (
        <Markdown className={page ? 'lumi-markdown lumi-doc' : 'lumi-markdown'}>{text}</Markdown>
      ) : (
        <span className="lumi-muted">{page ? 'This doc has no text yet.' : EMPTY}</span>
      )}
      <div className="lumi-long-actions">
        <Button type="button" id={id} variant="ghost" size="xs" onClick={() => setEditing(true)} aria-label={`Edit ${name}`}>
          Edit
        </Button>
      </div>
    </div>
  )
}

function TextField({ id, property, value, onChange, startInEdit }: FieldEditorProps) {
  // Decided once: a line that grows past the long-text length while it is typed must not change editor under the cursor.
  const [long] = useState(() => isLongFormProperty(property, value))

  if (long) {
    return <LongText id={id} name={property.name} value={value} onChange={onChange} startInEdit={startInEdit === true} />
  }

  return <Input id={id} type="text" value={asText(value)} onChange={event => onChange(textOrNull(event.target.value))} />
}

function NumberField({ id, value, onChange, onProblem }: FieldEditorProps) {
  // What was typed is kept only while it says the same as the stored value (`1.50` for 1.5)
  // or cannot be stored yet: a value that changes from outside shows at once.
  const [typed, setTyped] = useState<string | null>(null)
  const parsed = typed === null ? null : parseNumber(typed)
  const keepTyped = typed !== null && (parsed === undefined || parsed === (isEmptyValue(value) ? null : value))
  const text = keepTyped ? typed : typeof value === 'number' ? String(value) : asText(value)

  return (
    <Input
      id={id}
      type="text"
      inputMode="decimal"
      className="lumi-num"
      value={text}
      onChange={event => {
        const next = parseNumber(event.target.value)

        setTyped(event.target.value)

        if (next === undefined) {
          onProblem('This is not a number.')
        } else {
          onProblem(null)
          onChange(next)
        }
      }}
    />
  )
}

function ChoiceField({ id, property, value, onChange }: FieldEditorProps) {
  const options = propertyOptions(property)
  const current = asText(value)

  // The schema gives a select without choices (the seeded `status`): the value is free text.
  if (options.length === 0) {
    return <Input id={id} type="text" value={current} onChange={event => onChange(textOrNull(event.target.value))} />
  }

  // A stored value that is no longer a choice stays pickable, so opening the list never loses it.
  const all = current && !options.includes(current) ? [...options, current] : options

  return (
    <Select
      id={id}
      aria-label={property.name}
      value={current}
      onValueChange={next => onChange(textOrNull(next))}
      options={all.map(option => ({ value: option, label: option }))}
      placeholder="Not set"
    />
  )
}

function MultiChoiceField({ id, property, value, onChange }: FieldEditorProps) {
  const options = propertyOptions(property)
  const chosen = multiValues(value)

  if (options.length === 0) {
    return (
      <Input
        id={id}
        type="text"
        placeholder="Comma-separated"
        value={chosen.join(', ')}
        onChange={event => {
          const next = event.target.value
            .split(',')
            .map(item => item.trim())
            .filter(Boolean)

          onChange(next.length > 0 ? next : null)
        }}
      />
    )
  }

  const all = [...options, ...chosen.filter(item => !options.includes(item))]

  return (
    <div className="lumi-choices" id={id} role="group" aria-label={property.name}>
      {all.map(option => (
        <label key={option} className="lumi-check">
          <Checkbox
            aria-label={`${property.name}: ${option}`}
            checked={chosen.includes(option)}
            onCheckedChange={checked => {
              const next = all.filter(item => (item === option ? checked : chosen.includes(item)))

              onChange(next.length > 0 ? next : null)
            }}
          />
          {option}
        </label>
      ))}
    </div>
  )
}

function DateField({ id, value, onChange }: FieldEditorProps) {
  const text = asText(value)

  // A stored instant (a day with a time) is edited as its text: a day picker would drop the time.
  if (text !== '' && !DAY.test(text)) {
    return <Input id={id} type="text" value={text} onChange={event => onChange(textOrNull(event.target.value))} />
  }

  return <Input id={id} type="date" value={text} onChange={event => onChange(textOrNull(event.target.value))} />
}

/**
 * The editor of one field. A type the views cannot edit is shown read only;
 * `readOnlyReason` (record-values.ts) says why, and the caller prints it.
 */
export function FieldEditor(props: FieldEditorProps) {
  const { id, property, value, values, onChange, onOpenRecord } = props
  const type = knownType(property.type)

  if (type === null) {
    return <span className="lumi-prewrap">{formatValue(value, property)}</span>
  }

  switch (type) {
    case 'text':
      return <TextField {...props} />
    case 'email':
      return <Input id={id} type="email" value={asText(value)} onChange={event => onChange(textOrNull(event.target.value))} />
    case 'select':
      return <ChoiceField {...props} />
    case 'multi_select':
      return <MultiChoiceField {...props} />
    case 'date':
      return <DateField {...props} />
    case 'number':
      return <NumberField {...props} />
    case 'boolean':
      return <Checkbox id={id} aria-label={property.name} checked={value === true} onCheckedChange={onChange} />
    case 'relation':
      return property.relation_object_id ? (
        <RelationEditor id={id} property={property} value={value} onChange={onChange} onOpenRecord={onOpenRecord} />
      ) : (
        <LinkedRecords value={value} onOpenRecord={onOpenRecord} />
      )
    case 'lookup':
      return <LookupValue property={property} values={values} />
    default: {
      const unhandled: never = type

      return unhandled
    }
  }
}
