// The two things a host hands the views: a client to read and write through,
// and, for a host with a backend half of its own, a way to ask whether that
// half is there. A view never builds either (SPEC section 6).
import type { LumiClient } from '@lumi/client'
import { createContext, useContext, type ReactNode } from 'react'

const LumiClientContext = createContext<LumiClient | null>(null)

/** Gives the views below their client. `BackendGate` does this for a host that has one. */
export function LumiClientProvider({ client, children }: { client: LumiClient; children: ReactNode }) {
  return <LumiClientContext.Provider value={client}>{children}</LumiClientContext.Provider>
}

/** The only way a view reaches data. */
export function useLumiClient(): LumiClient {
  const client = useContext(LumiClientContext)

  if (!client) {
    throw new Error('useLumiClient: no LumiClientProvider or BackendGate above this view')
  }

  return client
}

/** What `BackendGate` needs from a host whose data goes through a backend half. */
export interface LumiHost {
  /** The backend's `/health` answer, as it came. Rejects when the backend does not answer. */
  readHealth: () => Promise<unknown>
  /** The client for one workspace. Called on every render: the same workspace gets the same client. */
  clientFor: (workspace: string) => LumiClient
}

const LumiHostContext = createContext<LumiHost | null>(null)

export function LumiHostProvider({ host, children }: { host: LumiHost; children: ReactNode }) {
  return <LumiHostContext.Provider value={host}>{children}</LumiHostContext.Provider>
}

export function useLumiHost(): LumiHost {
  const host = useContext(LumiHostContext)

  if (!host) {
    throw new Error('useLumiHost: no LumiHostProvider above this view')
  }

  return host
}
