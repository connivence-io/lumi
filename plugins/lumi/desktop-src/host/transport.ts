// Modified for the standalone source preview; see CHANGES.md.
import type { PluginContext } from '@hermes/plugin-sdk'
import { createLumiClient, forwardTransport, type LumiClient, type LumiTransport } from '@lumi/client'
import type { LumiHost } from '@lumi/workspace-ui'

import { coreFailureMessage, isCoreEnvelope } from './rest-error'

type Rest = Pick<PluginContext, 'rest'>

/**
 * The Lumi transport on Hermes (the original interface specification section 11). `ctx.rest` takes
 * a method and a body and returns the parsed body: no request headers, no
 * status. So one client request travels as one JSON document to `POST /core`,
 * and the answer comes back as one: `{status, data, headers}`. The app scopes
 * the call to `/api/plugins/lumi` and authenticates it; the renderer holds no
 * credential and names no origin.
 */
export function coreTransport(ctx: Rest): LumiTransport {
  return forwardTransport(async request => {
    let answer: unknown

    try {
      answer = await ctx.rest<unknown>('/core', { method: 'POST', body: request })
    } catch (error) {
      // What the route itself refused. The client reports it as a `network` error with this text.
      throw new Error(coreFailureMessage(error), { cause: error })
    }

    if (!isCoreEnvelope(answer)) {
      throw new Error('The Lumi backend answered /core in a shape this desktop half does not know: the backend half must be updated.')
    }

    return answer
  })
}

export interface HermesLumiHost extends LumiHost {
  /** The workspace the views run on, once `/health` named it. `null` before. */
  workspace: () => string | null
}

/**
 * What the views' gate needs: `/health`, and the client. The client is
 * created once, with the workspace `/health` names, and kept: a second one
 * exists only if the backend later names another workspace.
 */
export function createHost(ctx: Rest): HermesLumiHost {
  const transport = coreTransport(ctx)
  const clients = new Map<string, LumiClient>()
  let current: string | null = null

  return {
    readHealth: () => ctx.rest<unknown>('/health'),
    clientFor(workspace) {
      let client = clients.get(workspace)

      if (!client) {
        client = createLumiClient(transport, { workspace })
        clients.set(workspace, client)
      }

      current = client.workspaceRef

      return client
    },
    workspace: () => current
  }
}
