import { host, queryClient, type PluginContext } from '@hermes/plugin-sdk'
import { changedKeys } from '@lumi/workspace-ui'

/** The wire name of `broadcast_plugin_event('lumi', 'changed', …)`. */
export const CHANGED_EVENT = 'plugin.lumi.changed'

/**
 * Live updates: after a write the backend pushes `plugin.lumi.changed` with
 * `{object_id, record_id, object}`, every field optional. The queries the
 * payload names refetch at once; a payload that cannot be placed refetches
 * every Lumi query. The push is an accelerator only: every query also polls
 * (packages/workspace-ui/src/data.ts), because some backends never deliver
 * events.
 */
export function watchChanges(ctx: Pick<PluginContext, 'onDispose'>, workspace: () => string | null): void {
  const stop = host.onEvent(CHANGED_EVENT, event => {
    for (const queryKey of changedKeys(event.payload, workspace())) {
      void queryClient.invalidateQueries({ queryKey })
    }
  })

  ctx.onDispose(stop)
}
