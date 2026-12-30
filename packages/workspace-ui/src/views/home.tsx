import type { LumiObject } from '@lumi/client'
import { Badge, Codicon, RowButton, Skeleton } from '@lumi/kit'

import { useObjects, useRecordCount } from '../data'
import type { OnNavigate } from '../types'
import { NeedsYouRow } from './needs-you'
import { Empty, LoadError, LoadingRows } from './states'

function ObjectRow({ object, onNavigate }: { object: LumiObject; onNavigate: OnNavigate }) {
  const count = useRecordCount(object)

  return (
    <li>
      <RowButton className="lumi-row" onClick={() => onNavigate({ view: 'records', object: object.slug })}>
        <Codicon name="table" className="lumi-muted" />
        <span className="lumi-row-title">{object.name}</span>
        <span className="lumi-mono lumi-muted">{object.slug}</span>
        {count.isPending ? (
          <Skeleton className="lumi-skeleton-count" />
        ) : count.isError || count.data === undefined ? (
          <Badge variant="warn" title="The record count did not load" aria-label="Record count unavailable">
            ?
          </Badge>
        ) : (
          <Badge variant="muted" aria-label={`${count.data} records`}>
            {count.data}
          </Badge>
        )}
      </RowButton>
    </li>
  )
}

/** The home of the workspace: what needs the person, then every object with its record count. */
export function Home({ onNavigate }: { onNavigate: OnNavigate }) {
  const objects = useObjects()

  if (objects.isPending) {
    return <LoadingRows />
  }

  if (objects.isError || !objects.data) {
    return <LoadError title="The workspace did not load" error={objects.error} onRetry={() => void objects.refetch()} />
  }

  return (
    <div className="lumi-home">
      <RowButton className="lumi-row" onClick={() => onNavigate({ view: 'missions' })}>
        <span className="lumi-row-title">Missions</span><span className="lumi-muted">Progress &amp; evidence →</span>
      </RowButton>
      <NeedsYouRow onOpen={() => onNavigate({ view: 'needs-you' })} />
      {objects.data.length === 0 ? (
        <Empty title="No objects yet" description="This workspace holds no object." />
      ) : (
        <ul className="lumi-list" aria-label="Objects">
          {objects.data.map(object => (
            <ObjectRow key={object.id} object={object} onNavigate={onNavigate} />
          ))}
        </ul>
      )}
    </div>
  )
}
