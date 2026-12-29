import { recordPrimaryValue } from '@lumi/client'
import { Badge, Button, Codicon, RowButton, Skeleton } from '@lumi/kit'

import { useRecordDetail } from '../data'
import { errorSentence } from '../errors'
import { formatValue, isEmptyValue } from '../format'
import type { OnOpenRecord } from '../types'

const CARD_FIELDS = 3

/** A record as a compact card, for a chat transcript. Clicking it opens the record. */
export function RecordCard({
  objectSlug,
  recordId,
  onOpenRecord
}: {
  objectSlug: string
  recordId: string
  onOpenRecord: OnOpenRecord
}) {
  const detail = useRecordDetail(recordId)

  if (detail.isPending) {
    return (
      <div className="lumi-card" role="status" aria-label={`Loading ${objectSlug} record`}>
        <Skeleton className="lumi-skeleton" />
        <Skeleton className="lumi-skeleton lumi-skeleton-short" />
      </div>
    )
  }

  const { record, object } = detail

  if (detail.isError || !record || !object) {
    return (
      <div className="lumi-card lumi-card-error" role="alert">
        <Codicon name="warning" />
        <span className="lumi-card-message">
          Lumi record ({objectSlug}) did not load.{' '}
          {detail.isError ? errorSentence(detail.error) : 'It was not found, or it is not visible to you.'}
        </span>
        <Button variant="outline" size="xs" onClick={() => void detail.refetch()}>
          Retry
        </Button>
      </div>
    )
  }

  const title = recordPrimaryValue(record, object)
  const fields = object.properties
    .filter(property => property.slug !== object.primary_property && !isEmptyValue(record.values[property.slug]))
    .slice(0, CARD_FIELDS)

  return (
    <RowButton className="lumi-card lumi-card-button" onClick={() => onOpenRecord(record.id)} aria-label={`Open ${title}`}>
      <span className="lumi-card-head">
        <Codicon name="database" className="lumi-muted" />
        <span className="lumi-row-title">{title}</span>
        <Badge variant="outline">{object.name}</Badge>
      </span>
      {fields.length === 0 ? (
        <span className="lumi-muted">No fields set.</span>
      ) : (
        <span className="lumi-card-fields">
          {fields.map(property => (
            <span key={property.id}>
              <span className="lumi-muted">{property.name}</span> {formatValue(record.values[property.slug], property)}
            </span>
          ))}
        </span>
      )}
    </RowButton>
  )
}

/** A directive whose attributes do not name a record. Shown instead of a card. */
export function RecordCardInvalid({ source }: { source: string }) {
  return (
    <div className="lumi-card lumi-card-error" role="note">
      <Codicon name="warning" />
      <span className="lumi-card-message">
        Not a Lumi record reference: <span className="lumi-mono">{source}</span>
      </span>
    </div>
  )
}
