// The states every surface has besides its content: loading, failed, empty,
// and the line a write shows where the person made it.
import { Button, EmptyState, ErrorState, Skeleton } from '@lumi/kit'
import type { ReactNode } from 'react'

import { errorDetail, errorSentence } from '../errors'

export function LoadingRows({ rows = 4, label = 'Loading' }: { rows?: number; label?: string }) {
  return (
    <div className="lumi-loading" role="status" aria-label={label}>
      {Array.from({ length: rows }, (_, index) => (
        <Skeleton key={index} className="lumi-skeleton" />
      ))}
    </div>
  )
}

/** A read that failed: what it was, why in a sentence, the failure's own text, and a way to ask again. */
export function LoadError({ title, error, onRetry }: { title: string; error: unknown; onRetry: () => void }) {
  const detail = errorDetail(error)

  return (
    <div className="lumi-state" role="alert">
      <ErrorState
        title={title}
        description={
          <span className="lumi-state-copy">
            <span>{errorSentence(error)}</span>
            {detail && <span className="lumi-mono lumi-muted">{detail}</span>}
          </span>
        }
      >
        <div className="lumi-state-actions">
          <Button variant="outline" size="sm" onClick={onRetry}>
            Retry
          </Button>
        </div>
      </ErrorState>
    </div>
  )
}

export function Empty({ title, description, children }: { title: string; description?: string; children?: ReactNode }) {
  return (
    <div className="lumi-state">
      <EmptyState title={title} description={description} />
      {children && <div className="lumi-state-actions">{children}</div>}
    </div>
  )
}

/** A write that failed, shown beside the control that made it. */
export function WriteError({ error, children }: { error: unknown; children?: ReactNode }) {
  const detail = errorDetail(error)

  return (
    <div className="lumi-write-error" role="alert">
      <span>{errorSentence(error)}</span>
      {detail && <span className="lumi-mono">{detail}</span>}
      {children}
    </div>
  )
}
