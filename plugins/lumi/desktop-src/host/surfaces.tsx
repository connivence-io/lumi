// One small component per Hermes surface. Each gives a view its host, its ids
// and its callbacks; the view itself knows nothing about Hermes. Every surface
// that reads data sits behind `BackendGate`: it asks `/health` first and says
// why when the views cannot run.
import { useValue, type TranscriptDirectiveProps } from '@hermes/plugin-sdk'
import { isUuidText } from '@lumi/client'
import {
  BackendGate,
  LumiHostProvider,
  NeedsYouCount,
  RecordCard,
  RecordCardInvalid,
  RecordPane,
  RequestCard,
  RequestCardInvalid,
  RequestCardPending,
  SettingsPage,
  WorkspacePage,
  type LumiHost
} from '@lumi/workspace-ui'

import { $paneRecord, $target, navigate, openNeedsYou, openRecord, showInPane } from './navigation'
import { resumeInChat } from './resume'

interface SurfaceProps {
  host: LumiHost
}

/** The full page at `/lumi`. */
export function PageSurface({ host }: SurfaceProps) {
  const target = useValue($target)

  return (
    <LumiHostProvider host={host}>
      <BackendGate>
        <WorkspacePage target={target} onNavigate={navigate} onShowInPane={showInPane} />
      </BackendGate>
    </LumiHostProvider>
  )
}

/** The side pane: one record. */
export function PaneSurface({ host }: SurfaceProps) {
  const recordId = useValue($paneRecord)

  return (
    <LumiHostProvider host={host}>
      <BackendGate>
        <RecordPane recordId={recordId} onOpenRecord={openRecord} />
      </BackendGate>
    </LumiHostProvider>
  )
}

/**
 * The status bar entry: how many "Needs you" items wait. Silent while the
 * backend cannot be used: the page says why, the status bar stays quiet.
 */
export function StatusSurface({ host }: SurfaceProps) {
  return (
    <LumiHostProvider host={host}>
      <BackendGate variant="silent">
        <NeedsYouCount onOpen={openNeedsYou} />
      </BackendGate>
    </LumiHostProvider>
  )
}

// Directive attributes are model output: never trusted, always checked.
const OBJECT_SLUG = /^[a-z0-9_-]{1,64}$/
const RECORD_ID = /^[A-Za-z0-9-]{1,64}$/

/** `::lumi-record{object="…" id="…"}` in a chat transcript. */
export function CardSurface({ host, attrs, source }: SurfaceProps & Pick<TranscriptDirectiveProps, 'attrs' | 'source'>) {
  const { object = '', id = '' } = attrs

  if (!OBJECT_SLUG.test(object) || !RECORD_ID.test(id)) {
    return <RecordCardInvalid source={source} />
  }

  return (
    <LumiHostProvider host={host}>
      <BackendGate variant="compact">
        <RecordCard objectSlug={object} recordId={id} onOpenRecord={openRecord} />
      </BackendGate>
    </LumiHostProvider>
  )
}

/**
 * `::lumi-request{id="…"}` in a chat transcript. One attribute, a UUID.
 * While the message is still streaming, the card shows its loading state and
 * sends nothing. A bad id is a note and sends nothing. An answer or a dismissal
 * resumes that chat with the sentence of section 12.3, or says the answer is
 * saved when the chat will not take it.
 */
export function RequestSurface({
  host,
  attrs,
  source,
  streaming,
  sessionId
}: SurfaceProps & Pick<TranscriptDirectiveProps, 'attrs' | 'source' | 'streaming' | 'sessionId'>) {
  if (streaming) {
    return <RequestCardPending />
  }

  const id = attrs.id ?? ''

  if (!isUuidText(id)) {
    return <RequestCardInvalid source={source} />
  }

  return (
    <LumiHostProvider host={host}>
      <BackendGate variant="compact">
        <RequestCard id={id} onOpenRecord={openRecord} onResume={text => resumeInChat(sessionId, text)} />
      </BackendGate>
    </LumiHostProvider>
  )
}

/** Settings ▸ Plugins ▸ Lumi: what `/health` says. Not behind the gate: it is the page that explains it. */
export function SettingsSurface({ host }: SurfaceProps) {
  return (
    <LumiHostProvider host={host}>
      <SettingsPage />
    </LumiHostProvider>
  )
}
