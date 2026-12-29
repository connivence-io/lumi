// Lumi, desktop half. The entry Hermes loads (built to desktop/plugin.js).
// It only wires: every surface is a view of packages/workspace-ui behind a
// host surface (host/surfaces.tsx).
import {
  PALETTE_AREA,
  PANES_AREA,
  ROUTES_AREA,
  SIDEBAR_NAV_AREA,
  SIDEBAR_NAV_PREFS_AREA,
  TRANSCRIPT_DIRECTIVE_AREA,
  type HermesPlugin,
  type TranscriptDirectiveProps
} from '@hermes/plugin-sdk'

import { watchChanges } from './host/live'
import { keepPosition, NAV_ID, openWorkspace, PAGE_PATH, PANE_ID, PLUGIN_ID, STATUS_AREA, STATUS_ID } from './host/navigation'
import { mountStyles } from './host/styles'
import { CardSurface, PageSurface, PaneSurface, RequestSurface, SettingsSurface, StatusSurface } from './host/surfaces'
import { createHost } from './host/transport'

const plugin: HermesPlugin = {
  id: PLUGIN_ID,
  name: 'Lumi',
  description: 'Your Lumi workspace: objects, records, docs, and record and question cards in chat.',

  register(ctx) {
    // `/health` and `/core` of the backend half. The client is created by the
    // first surface that learns the workspace from `/health`, once.
    const lumi = createHost(ctx)

    mountStyles(ctx)
    keepPosition(ctx)
    watchChanges(ctx, lumi.workspace)

    // The full page, and its row in the sidebar.
    ctx.register({
      id: 'page',
      area: ROUTES_AREA,
      title: 'Lumi',
      data: { path: PAGE_PATH },
      render: () => <PageSurface host={lumi} />
    })
    ctx.register({
      id: NAV_ID,
      area: SIDEBAR_NAV_AREA,
      data: { path: PAGE_PATH, label: 'Lumi', codicon: 'database' }
    })
    // A preference, not a setting: the Lumi row goes first, the rest keep their order.
    ctx.register({
      id: 'nav-first',
      area: SIDEBAR_NAV_PREFS_AREA,
      data: { order: [`${PLUGIN_ID}:${NAV_ID}`] }
    })

    // How many "Needs you" items wait. A sidebar row carries no count, so the entry is in the status bar.
    ctx.register({
      id: STATUS_ID,
      area: STATUS_AREA,
      order: 20,
      render: () => <StatusSurface host={lumi} />
    })

    ctx.register({
      id: 'open-workspace',
      area: PALETTE_AREA,
      data: {
        id: 'lumi.open-workspace',
        label: 'Lumi: open workspace',
        keywords: ['lumi', 'workspace', 'objects', 'records'],
        run: openWorkspace
      }
    })

    ctx.register({
      id: PANE_ID,
      area: PANES_AREA,
      title: 'Lumi record',
      data: { placement: 'right', width: '320px' },
      render: () => <PaneSurface host={lumi} />
    })

    // The agent writes `::lumi-record{object="projects" id="…"}`; the transcript shows a card.
    ctx.register({
      id: 'record-directive',
      area: TRANSCRIPT_DIRECTIVE_AREA,
      data: {
        name: 'lumi-record',
        render: ({ attrs, source }: TranscriptDirectiveProps) => (
          <CardSurface host={lumi} attrs={attrs} source={source} />
        )
      }
    })

    // The agent writes `::lumi-request{id="…"}`; the transcript shows the question card.
    ctx.register({
      id: 'request-directive',
      area: TRANSCRIPT_DIRECTIVE_AREA,
      data: {
        name: 'lumi-request',
        render: ({ attrs, source, streaming, sessionId }: TranscriptDirectiveProps) => (
          <RequestSurface host={lumi} attrs={attrs} source={source} streaming={streaming} sessionId={sessionId} />
        )
      }
    })

    // Older hosts have no settings pages: feature-detect, never assume.
    ctx.registerSettingsPage?.({
      id: 'settings',
      title: 'Lumi',
      icon: 'database',
      render: () => <SettingsSurface host={lumi} />
    })
  }
}

export default plugin
