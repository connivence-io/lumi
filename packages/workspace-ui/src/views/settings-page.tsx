import { Badge, Button } from '@lumi/kit'
import type { ReactNode } from 'react'

import type { LumiBackendState, LumiHealth } from '../backend'
import { errorDetail } from '../errors'
import type { LumiBadgeVariant } from '../host/contract'
import { useBackend } from './backend-gate'
import { LoadingRows } from './states'

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="lumi-field">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

const CORE: Record<LumiHealth['core'], { label: string; variant: LumiBadgeVariant }> = {
  ok: { label: 'reachable', variant: 'success' },
  unreachable: { label: 'unreachable', variant: 'destructive' },
  refused: { label: 'refused the credential', variant: 'destructive' },
  not_configured: { label: 'not configured', variant: 'warn' }
}

function HealthRows({ state }: { state: LumiBackendState }) {
  if (state.status === 'outdated') {
    return (
      <>
        <Row label="Backend">
          <Badge variant="warn">must be updated</Badge>{' '}
          {state.version && <span className="lumi-muted">version {state.version}</span>}
        </Row>
        <Row label="What to do">
          The backend half on the gateway is older than this desktop half. Update the Lumi plugin on the gateway host,
          then restart the gateway.
        </Row>
      </>
    )
  }

  const { health } = state
  const core = CORE[health.core]

  return (
    <>
      <Row label="Backend">
        <Badge variant="success">answers</Badge> <span className="lumi-muted">version {health.version || 'unknown'}</span>
      </Row>
      <Row label="Configured">
        <Badge variant={health.configured ? 'success' : 'warn'}>{health.configured ? 'yes' : 'no'}</Badge>
      </Row>
      {health.missing.length > 0 && (
        <Row label="Missing settings">
          <span className="lumi-links">
            {health.missing.map(name => (
              <Badge key={name} variant="warn">
                {name}
              </Badge>
            ))}
          </span>
        </Row>
      )}
      <Row label="Workspace">{health.workspace ?? <span className="lumi-muted">none</span>}</Row>
      <Row label="Lumi core">
        <Badge variant={core.variant}>{core.label}</Badge>
      </Row>
    </>
  )
}

/**
 * What the backend half says about itself: every field of `/health`. It names
 * the settings that are missing and never shows a value; the settings live on
 * the gateway host, so nothing is edited here.
 */
export function SettingsPage() {
  const { health, state } = useBackend()

  return (
    <section className="lumi-settings" aria-label="Lumi settings">
      {state === null && health.isPending ? (
        <LoadingRows rows={3} label="Asking the Lumi backend" />
      ) : (
        <dl className="lumi-fields">
          {state === null || health.isError ? (
            <Row label="Backend">
              <Badge variant="destructive">off</Badge>{' '}
              <span className="lumi-mono lumi-muted">{errorDetail(health.error)}</span>
            </Row>
          ) : (
            <HealthRows state={state} />
          )}
        </dl>
      )}
      <div>
        <Button variant="outline" size="sm" onClick={() => void health.refetch()}>
          Check again
        </Button>
      </div>
      <p className="lumi-muted">Lumi is configured on the gateway host. This page only reports what the backend half answers.</p>
    </section>
  )
}
