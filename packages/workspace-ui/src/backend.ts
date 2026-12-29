// Modified for the standalone source preview; see CHANGES.md.
// What the backend half says about itself, and what the views make of it.
// Pure: the host fetches `/health`, this file reads the answer.

/** `GET /health`, the original interface specification section 11. Names of settings only, never values. */
export interface LumiHealth {
  ok: boolean
  plugin: string
  version: string
  configured: boolean
  /** Names of the settings that are not set. */
  missing: string[]
  /** The slug or id the client is created with. */
  workspace: string | null
  /** Whether one read of the workspace row succeeded with the stored credential. */
  core: 'ok' | 'unreachable' | 'refused' | 'not_configured'
}

/** Under `['lumi']`, so "invalidate every Lumi key" asks the backend again too. */
export const HEALTH_KEY = ['lumi', 'health'] as const

export type LumiBackendState =
  /** The views can read and write. */
  | { status: 'ready'; workspace: string; health: LumiHealth }
  /** The backend answers `configured: false`. */
  | { status: 'not_configured'; missing: string[]; health: LumiHealth }
  /** The backend answers, the core does not: unreachable, or it refused the credential. */
  | { status: 'core_down'; core: 'unreachable' | 'refused'; health: LumiHealth }
  /** An older backend: it answers `/health` without `configured`, and has no `/core` route. */
  | { status: 'outdated'; version: string | null }

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function coreOf(value: unknown): LumiHealth['core'] {
  return value === 'ok' || value === 'unreachable' || value === 'refused' ? value : 'not_configured'
}

/**
 * Read one `/health` answer. The two halves of the plugin are installed
 * separately, so an answer in an older shape is a normal case: the spine's
 * `/health` has no `configured` field, and that backend has no `/core` route.
 */
export function backendStateFromHealth(raw: unknown): LumiBackendState {
  if (!isObject(raw) || typeof raw.configured !== 'boolean') {
    return { status: 'outdated', version: isObject(raw) && typeof raw.version === 'string' ? raw.version : null }
  }

  const health: LumiHealth = {
    ok: raw.ok === true,
    plugin: typeof raw.plugin === 'string' ? raw.plugin : '',
    version: typeof raw.version === 'string' ? raw.version : '',
    configured: raw.configured,
    missing: Array.isArray(raw.missing) ? raw.missing.filter((name): name is string => typeof name === 'string') : [],
    workspace: typeof raw.workspace === 'string' && raw.workspace.trim() ? raw.workspace.trim() : null,
    core: coreOf(raw.core)
  }

  if (!health.configured || health.workspace === null) {
    return { status: 'not_configured', missing: health.missing, health }
  }

  if (health.core === 'unreachable' || health.core === 'refused') {
    return { status: 'core_down', core: health.core, health }
  }

  return { status: 'ready', workspace: health.workspace, health }
}
