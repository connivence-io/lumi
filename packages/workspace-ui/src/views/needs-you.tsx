// Modified for the standalone source preview; see CHANGES.md.
// "Needs you": the open questions and approvals agents left for the person
// (the original interface specification section 10). They are records of the object `requests`;
// a workspace without that object has nothing to read, and the view says so.
import type { RequestItem } from '@lumi/client'
import { Badge, Codicon, RowButton, Skeleton } from '@lumi/kit'

import { useOpenRequests, useRequestsObject } from '../data'
import type { OnOpenRecord } from '../types'
import { RequestItemCard } from './request-card'
import { Empty, LoadError, LoadingRows } from './states'

export type NeedsYou =
  | { status: 'loading' }
  /** The workspace has no `requests` object. */
  | { status: 'unavailable' }
  | { status: 'error'; error: unknown; retry: () => void }
  | { status: 'ready'; items: RequestItem[]; total: number; retry: () => void }

/** The open items, or why there are none to read. */
export function useNeedsYou(): NeedsYou {
  const object = useRequestsObject()
  const open = useOpenRequests(!!object.data)
  const retry = () => void Promise.all([object.refetch(), open.refetch()])

  if (open.data) {
    return { status: 'ready', items: open.data.items, total: open.data.total, retry }
  }

  if (object.isError) {
    return { status: 'error', error: object.error, retry }
  }

  if (object.isPending) {
    return { status: 'loading' }
  }

  if (object.data === null) {
    return { status: 'unavailable' }
  }

  return open.isError ? { status: 'error', error: open.error, retry } : { status: 'loading' }
}

/** The open "Needs you" items. Each row is the same card the transcript shows. */
export function NeedsYouView({ onOpenRecord }: { onOpenRecord: OnOpenRecord }) {
  const needs = useNeedsYou()

  switch (needs.status) {
    case 'loading':
      return <LoadingRows rows={4} label="Loading what needs you" />
    case 'unavailable':
      return (
        <Empty
          title="Needs you is not set up in this workspace"
          description={
            'This workspace has no "requests" object, so agents have nowhere to leave a question. Adding that object is a workspace task: nothing here creates it.'
          }
        />
      )
    case 'error':
      return <LoadError title="What needs you did not load" error={needs.error} onRetry={needs.retry} />
    case 'ready':
      if (needs.items.length === 0) {
        return <Empty title="Nothing needs you" description="No agent is waiting for an answer or an approval." />
      }

      return (
        <div className="lumi-needs">
          <ul className="lumi-requests" aria-label="Needs you">
            {needs.items.map(item => (
              <li key={item.id} aria-label={item.title || 'Untitled request'}>
                <RequestItemCard item={item} onOpenRecord={onOpenRecord} />
              </li>
            ))}
          </ul>
          {needs.total > needs.items.length && (
            <p className="lumi-muted">
              Showing the {needs.items.length} oldest of {needs.total}. The rest show as these are answered.
            </p>
          )}
        </div>
      )
    default: {
      const unhandled: never = needs

      return unhandled
    }
  }
}

/** How many items wait, as words for a badge. `null` while it is not known. */
function waitingLabel(needs: NeedsYou): string | null {
  return needs.status === 'ready' ? `${needs.total} waiting` : null
}

/** The home's first row: how many items wait, and the way to them. */
export function NeedsYouRow({ onOpen }: { onOpen: () => void }) {
  const needs = useNeedsYou()

  return (
    <RowButton className="lumi-row lumi-row-lead" onClick={onOpen} aria-label="Needs you">
      <Codicon name="bell" className="lumi-muted" />
      <span className="lumi-row-title">Needs you</span>
      {needs.status === 'loading' ? (
        <Skeleton className="lumi-skeleton-count" />
      ) : needs.status === 'ready' ? (
        <Badge variant={needs.total > 0 ? 'warn' : 'muted'} aria-label={`${needs.total} waiting`}>
          {needs.total}
        </Badge>
      ) : needs.status === 'unavailable' ? (
        <Badge variant="muted">Not set up</Badge>
      ) : (
        <Badge variant="warn" title="The count did not load" aria-label="Count unavailable">
          ?
        </Badge>
      )}
    </RowButton>
  )
}

/**
 * A compact entry for a host's status bar or sidebar: how many items wait, and
 * a click that opens them. It shows nothing until the count is known, and
 * nothing in a workspace without the `requests` object.
 */
export function NeedsYouCount({ onOpen }: { onOpen: () => void }) {
  const label = waitingLabel(useNeedsYou())

  if (label === null) {
    return null
  }

  return (
    <RowButton className="lumi-status" onClick={onOpen} aria-label={`Lumi needs you: ${label}`} title="Open what needs you in Lumi">
      <Codicon name="bell" />
      <span>{label}</span>
    </RowButton>
  )
}
