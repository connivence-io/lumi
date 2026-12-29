// Where the Lumi page is, and which record the side pane shows. Hermes routes
// are one segment with no params (`/lumi`), so the place inside the page is
// plugin state: an SDK atom, shared by the page, the pane and the chat cards.
//
// The position survives a reload through `ctx.storage` (JSON in the app's
// localStorage under `hermes.plugin.lumi.*`, present at v0.23.1 and v0.23.2).
// On a host without it the position stays in memory and starts at the home.
import * as sdk from '@hermes/plugin-sdk'
import { atom, host, type PluginContext, type PluginStorage } from '@hermes/plugin-sdk'
import { HOME, parseTarget, type LumiTarget } from '@lumi/workspace-ui'

export const PAGE_PATH = '/lumi'
/** Contribution ids. The host namespaces them to `lumi:<id>`. */
export const NAV_ID = 'nav'
export const PANE_ID = 'record'
export const STATUS_ID = 'needs-you'
export const PLUGIN_ID = 'lumi'

/** The status bar, right side. Read off the namespace: a host without the name still loads the plugin. */
export const STATUS_AREA: string = sdk.STATUSBAR_AREAS?.right ?? 'statusBar.right'

export const $target = atom<LumiTarget>(HOME)
export const $paneRecord = atom<string | null>(null)

const POSITION_KEY = 'position'
const PANE_KEY = 'pane-record'

let storage: PluginStorage | null = null

/**
 * Take up the position the person left, and keep what they do from here on.
 * What was stored is checked field by field (`parseTarget`): anything else is the home.
 */
export function keepPosition(ctx: PluginContext): void {
  storage = ctx.storage ?? null

  const pane = storage?.get<unknown>(PANE_KEY, null)

  $target.set(storage ? parseTarget(storage.get<unknown>(POSITION_KEY, null)) : HOME)
  $paneRecord.set(typeof pane === 'string' && pane !== '' ? pane : null)
  ctx.onDispose(() => {
    storage = null
  })
}

/** Move inside the page. */
export function navigate(target: LumiTarget): void {
  $target.set(target)
  storage?.set(POSITION_KEY, target)
}

/** Open the page on its home, from anywhere in the app. */
export function openWorkspace(): void {
  navigate(HOME)
  host.navigate(PAGE_PATH)
}

/** Open the page on one record, from anywhere in the app (a chat card, the pane). */
export function openRecord(recordId: string): void {
  navigate({ view: 'record', id: recordId })
  host.navigate(PAGE_PATH)
}

/** Open the page on what needs the person, from anywhere in the app (the status bar entry). */
export function openNeedsYou(): void {
  navigate({ view: 'needs-you' })
  host.navigate(PAGE_PATH)
}

/** Show one record in the side pane and bring the pane forward. */
export function showInPane(recordId: string): void {
  $paneRecord.set(recordId)
  storage?.set(PANE_KEY, recordId)
  host.revealPane(`${PLUGIN_ID}:${PANE_ID}`)
}
