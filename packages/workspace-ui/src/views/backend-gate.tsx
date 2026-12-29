// The one place that decides whether the views can run. Three cases are
// handled here and in no view: the backend is off, it is not configured, or it
// is an older backend without the `/core` route. The two halves of the plugin
// are installed separately, on two machines, so each of them is a normal case.
import { Badge, Button, Codicon, ErrorState } from '@lumi/kit'
import { useQuery } from '@lumi/query'
import type { ReactNode } from 'react'

import { backendStateFromHealth, HEALTH_KEY, type LumiBackendState } from '../backend'
import { LumiClientProvider, useLumiHost } from '../context'
import { POLL_MS } from '../data'
import { errorDetail } from '../errors'
import { LoadingRows } from './states'

/** `/health`, polled. Shared by the gate and the settings page. */
export function useBackend() {
  const host = useLumiHost()
  const health = useQuery({
    queryKey: HEALTH_KEY,
    queryFn: () => host.readHealth(),
    refetchInterval: POLL_MS,
    retry: false
  })

  return { health, state: health.data === undefined ? null : backendStateFromHealth(health.data) }
}

interface Problem {
  title: string
  body: ReactNode
}

/** A state that keeps the views from running, in words. `null` when they can run. */
function problemOf(state: LumiBackendState): Problem | null {
  switch (state.status) {
    case 'ready':
      return null
    case 'outdated':
      return {
        title: 'The Lumi backend must be updated',
        body: (
          <span>
            The backend half on the gateway{state.version ? ` (version ${state.version})` : ''} is older than this
            desktop half: it has no <span className="lumi-mono">/core</span> route. Update the Lumi plugin on the
            gateway host, then restart the gateway.
          </span>
        )
      }
    case 'not_configured':
      return {
        title: 'Lumi is not configured on the gateway',
        body: (
          <span className="lumi-state-copy">
            <span>
              {state.missing.length > 0
                ? 'The backend half is missing these settings:'
                : 'The backend half names no workspace.'}
            </span>
            {state.missing.length > 0 && (
              <span className="lumi-badges" aria-label="Missing settings">
                {state.missing.map(name => (
                  <Badge key={name} variant="warn">
                    {name}
                  </Badge>
                ))}
              </span>
            )}
            <span>Set them on the gateway host. This page checks again by itself.</span>
          </span>
        )
      }
    case 'core_down':
      return state.core === 'refused'
        ? {
            title: 'The Lumi core refused the gateway',
            body: 'The backend half reached the Lumi core, and the core refused the stored member credential. Renew it on the gateway host.'
          }
        : {
            title: 'The gateway cannot reach the Lumi core',
            body: 'The backend half is configured, and the Lumi core did not answer it. Check that the core is running and that the gateway host can reach it.'
          }
    default: {
      const unhandled: never = state

      return unhandled
    }
  }
}

function Panel({ variant, title, body, onRetry }: Problem & { variant: 'page' | 'compact'; onRetry: () => void }) {
  if (variant === 'compact') {
    return (
      <div className="lumi-card lumi-card-error" role="alert">
        <Codicon name="warning" />
        <span className="lumi-card-message">
          {title}. {body}
        </span>
        <Button variant="outline" size="xs" onClick={onRetry}>
          Retry
        </Button>
      </div>
    )
  }

  return (
    <div className="lumi-state" role="alert">
      <ErrorState title={title} description={<span className="lumi-state-copy">{body}</span>}>
        <div className="lumi-state-actions">
          <Button variant="outline" size="sm" onClick={onRetry}>
            Retry
          </Button>
        </div>
      </ErrorState>
    </div>
  )
}

/**
 * Wrap a surface in this. It asks the host's backend whether the views can
 * run, shows why not when they cannot, and otherwise gives them their client.
 *
 * - `page`: a full panel, for a page, a pane or a settings page.
 * - `compact`: one line, for a card in a transcript.
 * - `silent`: nothing at all until the views can run, for a status-bar entry.
 */
export function BackendGate({ variant = 'page', children }: { variant?: 'page' | 'compact' | 'silent'; children: ReactNode }) {
  const host = useLumiHost()
  const { health, state } = useBackend()
  const retry = () => void health.refetch()

  if (state === null) {
    if (variant === 'silent') {
      return null
    }

    if (health.isError) {
      return (
        <Panel
          variant={variant}
          title="The Lumi backend is off"
          body={
            <span className="lumi-state-copy">
              <span>
                The backend half of the plugin did not answer. Enable the Lumi plugin on the gateway, or check that the
                gateway is running.
              </span>
              <span className="lumi-mono lumi-muted">{errorDetail(health.error)}</span>
            </span>
          }
          onRetry={retry}
        />
      )
    }

    return variant === 'compact' ? (
      <div className="lumi-card" role="status" aria-label="Loading Lumi" />
    ) : (
      <LoadingRows label="Connecting to Lumi" />
    )
  }

  const problem = problemOf(state)

  if (problem || state.status !== 'ready') {
    return variant === 'silent' || !problem ? null : <Panel variant={variant} {...problem} onRetry={retry} />
  }

  return (
    <LumiClientProvider client={host.clientFor(state.workspace)}>
      {/* The backend answered before and stopped: say so, and keep what is on screen, an unsaved edit included. */}
      {health.isError && variant === 'page' && (
        <div className="lumi-banner" role="alert">
          <Codicon name="warning" />
          <span>The Lumi backend stopped answering. What you see may be out of date; writes will fail until it is back.</span>
          <Button variant="outline" size="xs" onClick={retry}>
            Retry
          </Button>
        </div>
      )}
      {children}
    </LumiClientProvider>
  )
}
