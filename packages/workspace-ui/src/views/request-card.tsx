// Modified for the standalone source preview; see CHANGES.md.
// One item of `requests`, for the transcript card and the "Needs you" list
// (the original interface specification section 12.2). The list passes no `onResume`: that page
// belongs to no chat. A transcript card passes one; the host sends the
// sentence of section 12.3 and reports whether the chat took it.
import {
  aboutRecordIds,
  recordPrimaryValue,
  REQUESTS_OBJECT_SLUG,
  toRequestItem,
  type JsonObject,
  type RequestItem
} from '@lumi/client'
import { Badge, Button, Codicon, Markdown, RowButton, Skeleton, Textarea } from '@lumi/kit'
import { useId, useState, type FormEvent, type ReactNode } from 'react'

import { useAnswerRequest, useDismissRequest, useRecordDetail } from '../data'
import { errorSentence } from '../errors'
import { formatWhen } from '../format'
import { REQUEST_HELD_NOTE, requestCardLabel, requestResumeText } from '../request-resume'
import type { OnOpenRecord } from '../types'
import { WriteError } from './states'

const KIND_LABEL = { question: 'Question', approval: 'Approval', '': 'Request' } as const

/** What the host does with the sentence of section 12.3. `false`: the chat did not take it. */
export type RequestResume = (text: string) => boolean | Promise<boolean>

function itemTitle(item: RequestItem): string {
  return item.title.trim() || 'Untitled request'
}

function askedBy(item: RequestItem): string {
  return item.askedBy ? `Asked by ${item.askedBy}` : 'Asked by an agent that gave no id'
}

/** A date-only value is shown as stored. A timestamp is shown in the viewer's zone. */
function whenLabel(value: string): string {
  return /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : formatWhen(value)
}

function Note({ children }: { children: ReactNode }) {
  return (
    <div className="lumi-card lumi-card-error" role="note">
      <Codicon name="warning" />
      <span className="lumi-card-message">{children}</span>
    </div>
  )
}

/** While a transcript directive is still streaming, or a card has not loaded. Sends nothing. */
export function RequestCardPending() {
  return (
    <div className="lumi-card" role="status" aria-label="Loading question">
      <Skeleton className="lumi-skeleton" />
      <Skeleton className="lumi-skeleton lumi-skeleton-short" />
    </div>
  )
}

/** A directive whose `id` is not a UUID. Shown instead of a card. Makes no request. */
export function RequestCardInvalid({ source }: { source: string }) {
  return (
    <Note>
      Not a Lumi question reference: <span className="lumi-mono">{source}</span>
    </Note>
  )
}

/** The record an item is about. A missing record is plain text; a live one is a link. */
function AboutRecord({ id, onOpenRecord }: { id: string; onOpenRecord: OnOpenRecord }) {
  const detail = useRecordDetail(id)

  if (detail.isPending) {
    return <Skeleton className="lumi-skeleton lumi-skeleton-chip" role="status" aria-label="Loading the record this is about" />
  }

  const { record, object } = detail

  if (detail.isError || !record || !object) {
    return <span className="lumi-muted">{detail.isError ? errorSentence(detail.error) : 'Record not found'}</span>
  }

  const title = recordPrimaryValue(record, object)

  return (
    <RowButton role="link" className="lumi-link" onClick={() => onOpenRecord(record.id)}>
      {title}
    </RowButton>
  )
}

function Settled({ item }: { item: RequestItem }) {
  if (item.status === 'dismissed') {
    return (
      <div className="lumi-request-resolved">
        <span>Dismissed</span>
      </div>
    )
  }

  return (
    <div className="lumi-request-resolved">
      <span aria-hidden="true">
        <Codicon name="check" />
      </span>
      <span>Answered: {item.answer}</span>
      {item.answeredAt ? (
        <time className="lumi-muted" dateTime={item.answeredAt}>
          {whenLabel(item.answeredAt)}
        </time>
      ) : null}
    </div>
  )
}

/**
 * The open, answered or dismissed item. One component for the list and the card:
 * choices submit on click, a free answer uses the text field, dismiss writes every
 * field with `status` set to `dismissed`.
 */
export function RequestItemCard({
  item,
  onOpenRecord,
  onResume,
  inline = false
}: {
  item: RequestItem
  onOpenRecord: OnOpenRecord
  onResume?: RequestResume
  /** The transcript card is a narrow column. The list uses the page width. */
  inline?: boolean
}) {
  const answerId = useId()
  const [text, setText] = useState('')
  const [settled, setSettled] = useState<RequestItem | null>(null)
  const [held, setHeld] = useState(false)
  const answer = useAnswerRequest()
  const dismiss = useDismissRequest()
  const shown = settled && item.status === 'open' ? settled : item
  const open = shown.status !== 'answered' && shown.status !== 'dismissed'
  const title = itemTitle(shown)
  const aboutId = aboutRecordIds(shown.about)[0]
  const failure = answer.error ?? dismiss.error
  const busy = answer.isPending || dismiss.isPending
  const classes = ['lumi-request', inline ? 'lumi-request-inline' : '', open ? '' : 'lumi-request-settled'].filter(Boolean).join(' ')

  const tell = async (action: 'answered' | 'dismissed', saved: RequestItem) => {
    setSettled(saved)

    if (!onResume) {
      return
    }

    try {
      const sent = await onResume(requestResumeText(saved.id, action, saved.answer))

      if (!sent) {
        setHeld(true)
      }
    } catch {
      setHeld(true)
    }
  }

  const send = (value: string) => {
    if (busy || !value.trim()) {
      return
    }

    void answer
      .mutateAsync({ id: item.id, answer: value, expectedUpdatedAt: item.updatedAt })
      .then(saved => tell('answered', saved), () => undefined)
  }

  const dismissItem = () => {
    if (busy) {
      return
    }

    const values: JsonObject = { ...item.values, status: 'dismissed' }

    void dismiss.mutateAsync({ id: item.id, values, expectedUpdatedAt: item.updatedAt }).then(
      record => tell('dismissed', toRequestItem(record)),
      () => undefined
    )
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    send(text)
  }

  return (
    <div className={classes} role="group" aria-label={requestCardLabel(shown.kind, shown.title)} aria-busy={busy || undefined}>
      {open ? (
        <>
          <div className="lumi-request-head">
            <Badge variant={shown.kind === 'approval' ? 'warn' : 'default'}>{KIND_LABEL[shown.kind]}</Badge>
            <span className="lumi-request-title">{title}</span>
          </div>
          <div className="lumi-request-meta lumi-muted">
            <span>{askedBy(shown)}</span>
            <time dateTime={shown.createdAt}>{formatWhen(shown.createdAt)}</time>
          </div>
          {shown.detail.trim() && <Markdown className="lumi-markdown">{shown.detail}</Markdown>}
          {aboutId && (
            <div className="lumi-request-about">
              <span className="lumi-muted">About</span>
              <AboutRecord id={aboutId} onOpenRecord={onOpenRecord} />
            </div>
          )}
          {shown.choices.length > 0 ? (
            <div className="lumi-request-choices">
              {shown.choices.map((choice, index) => (
                <Button
                  key={choice}
                  type="button"
                  variant={index === 0 ? 'default' : 'outline'}
                  size="sm"
                  disabled={busy}
                  onClick={() => send(choice)}
                >
                  {choice}
                </Button>
              ))}
            </div>
          ) : (
            <form className="lumi-request-answer" onSubmit={submit}>
              <label className="lumi-muted" htmlFor={answerId}>
                Your answer
              </label>
              <Textarea
                id={answerId}
                className="lumi-textarea"
                rows={2}
                value={text}
                disabled={busy}
                onChange={event => setText(event.target.value)}
              />
              <div className="lumi-request-actions">
                <Button type="submit" size="sm" disabled={busy || text.trim() === ''}>
                  Send answer
                </Button>
              </div>
            </form>
          )}
          <div className="lumi-request-actions">
            <Button type="button" variant="outline" size="sm" disabled={busy} onClick={dismissItem}>
              Dismiss
            </Button>
          </div>
        </>
      ) : (
        <Settled item={shown} />
      )}
      {held && !open && <p className="lumi-note lumi-muted">{REQUEST_HELD_NOTE}</p>}
      {failure != null && <WriteError error={failure} />}
    </div>
  )
}

/**
 * The transcript card: one item, by id. A missing record, or a record of another
 * object, is a note. An open item is answered or dismissed here.
 */
export function RequestCard({
  id,
  onOpenRecord,
  onResume
}: {
  id: string
  onOpenRecord: OnOpenRecord
  onResume?: RequestResume
}) {
  const detail = useRecordDetail(id)

  if (detail.isPending) {
    return <RequestCardPending />
  }

  if (detail.isError) {
    return (
      <div className="lumi-card lumi-card-error" role="alert">
        <Codicon name="warning" />
        <span className="lumi-card-message">This question did not load. {errorSentence(detail.error)}</span>
        <Button type="button" variant="outline" size="xs" onClick={() => void detail.refetch()}>
          Retry
        </Button>
      </div>
    )
  }

  const { record, object } = detail

  if (!record || !object) {
    return <Note>This question was not found, or it is not visible to you.</Note>
  }

  if (object.slug !== REQUESTS_OBJECT_SLUG) {
    return <Note>This record is not a question or an approval.</Note>
  }

  return <RequestItemCard item={toRequestItem(record)} onOpenRecord={onOpenRecord} onResume={onResume} inline />
}
