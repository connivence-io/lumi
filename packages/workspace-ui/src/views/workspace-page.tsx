import { recordPrimaryValue } from '@lumi/client'
import { Button, Codicon, RowButton } from '@lumi/kit'
import type { ReactNode } from 'react'

import { useObjects, useRecordDetail, useWorkspace } from '../data'
import type { LumiTarget, OnNavigate, OnOpenRecord } from '../types'
import { Missions } from './missions'
import { Home } from './home'
import { NeedsYouView } from './needs-you'
import { NewRecord } from './new-record'
import { RecordView } from './record-view'
import { RecordsTable } from './records-table'

interface Crumb {
  label: string
  target?: LumiTarget
}

function useCrumbs(target: LumiTarget): Crumb[] {
  const workspace = useWorkspace()
  const objects = useObjects()
  // Called on every view so the hook order never changes; null fetches nothing.
  const detail = useRecordDetail(target.view === 'record' ? target.id : null)
  const root: Crumb = { label: workspace.data?.name ?? 'Lumi', target: { view: 'home' } }

  switch (target.view) {
    case 'home':
      return [{ label: root.label }]
    case 'records': {
      const object = objects.data?.find(candidate => candidate.slug === target.object)

      return [root, { label: object?.name ?? target.object }]
    }
    case 'record': {
      const { record, object } = detail

      if (!record || !object) {
        return [root, { label: 'Record' }]
      }

      return [
        root,
        { label: object.name, target: { view: 'records', object: object.slug } },
        { label: recordPrimaryValue(record, object) }
      ]
    }
    case 'new-record': {
      const object = objects.data?.find(candidate => candidate.slug === target.object)

      return [root, { label: object?.name ?? target.object, target: { view: 'records', object: target.object } }, { label: 'New record' }]
    }
    case 'missions': return [root, { label: 'Missions' }]
    case 'needs-you':
      return [root, { label: 'Needs you' }]
    default: {
      const unhandled: never = target

      return unhandled
    }
  }
}

function Body({
  target,
  onNavigate,
  onOpenRecord
}: {
  target: LumiTarget
  onNavigate: OnNavigate
  onOpenRecord: OnOpenRecord
}): ReactNode {
  switch (target.view) {
    case 'home':
      return <Home onNavigate={onNavigate} />
    case 'records':
      // Keyed by object: what was typed for one object never shows on another.
      return (
        <RecordsTable
          key={target.object}
          objectSlug={target.object}
          query={target.query ?? {}}
          onQueryChange={query => onNavigate({ view: 'records', object: target.object, query })}
          onOpenRecord={onOpenRecord}
          onNewRecord={() => onNavigate({ view: 'new-record', object: target.object })}
        />
      )
    case 'record':
      return <RecordView key={target.id} recordId={target.id} onOpenRecord={onOpenRecord} />
    case 'new-record':
      return (
        <NewRecord
          key={target.object}
          objectSlug={target.object}
          onCreated={onOpenRecord}
          onCancel={() => onNavigate({ view: 'records', object: target.object })}
        />
      )
    case 'missions': return <Missions onOpenRecord={onOpenRecord} />
    case 'needs-you':
      return <NeedsYouView onOpenRecord={onOpenRecord} />
    default: {
      const unhandled: never = target

      return unhandled
    }
  }
}

/**
 * The Lumi page. The host says where the page is (`target`) and hears where
 * the person wants to go (`onNavigate`): the page holds no position itself.
 */
export function WorkspacePage({
  target,
  onNavigate,
  onShowInPane
}: {
  target: LumiTarget
  onNavigate: OnNavigate
  /** Hosts with a side pane pass this; the record view then offers it. */
  onShowInPane?: OnOpenRecord
}) {
  const crumbs = useCrumbs(target)
  const openRecord: OnOpenRecord = id => onNavigate({ view: 'record', id })

  return (
    <section className="lumi-page" aria-label="Lumi workspace">
      <header className="lumi-header">
        <Codicon name="database" className="lumi-muted" />
        <nav className="lumi-crumbs" aria-label="Breadcrumb">
          {crumbs.map((crumb, index) => {
            const to = crumb.target

            return (
              <span key={index} className="lumi-crumb">
                {index > 0 && <span className="lumi-muted">/</span>}
                {to ? (
                  <RowButton className="lumi-link" onClick={() => onNavigate(to)}>
                    {crumb.label}
                  </RowButton>
                ) : (
                  <span aria-current="page">{crumb.label}</span>
                )}
              </span>
            )
          })}
        </nav>
        {target.view === 'record' && onShowInPane && (
          <Button variant="ghost" size="xs" className="lumi-header-action" onClick={() => onShowInPane(target.id)}>
            Show in side pane
          </Button>
        )}
      </header>
      <div className="lumi-body">
        <Body target={target} onNavigate={onNavigate} onOpenRecord={openRecord} />
      </div>
    </section>
  )
}
