// Modified for the standalone source preview; see CHANGES.md.
// @lumi/workspace-ui: the Lumi workspace views, the same in every host
// (the original interface specification section 6). A host supplies `@lumi/kit` and `@lumi/query`
// (src/host/contract.ts), a `LumiClient`, and the callbacks of each view.

export type {
  LumiBadgeProps,
  LumiBadgeVariant,
  LumiButtonProps,
  LumiCheckboxProps,
  LumiCodiconProps,
  LumiComponent,
  LumiEmptyStateProps,
  LumiErrorStateProps,
  LumiInputProps,
  LumiKit,
  LumiMarkdownProps,
  LumiMutationOptions,
  LumiMutationResult,
  LumiQuery,
  LumiQueryClient,
  LumiQueryKey,
  LumiQueryOptions,
  LumiQueryResult,
  LumiSearchFieldProps,
  LumiSelectOption,
  LumiSelectProps,
  LumiTextareaProps,
  LumiTokens
} from './host/contract'

export { backendStateFromHealth, HEALTH_KEY } from './backend'
export type { LumiBackendState, LumiHealth } from './backend'
export { LumiClientProvider, LumiHostProvider, useLumiClient, useLumiHost } from './context'
export type { LumiHost } from './context'
export { PAGE_SIZE, POLL_MS } from './data'
export { errorDetail, errorSentence, lumiErrorKind } from './errors'
export { REQUEST_HELD_NOTE, requestCardLabel, requestResumeText } from './request-resume'
export { ALL_LUMI_KEYS, changedKeys } from './live'
export { viewCss } from './styles'
export { HOME, parseTarget } from './types'
export type { LumiTarget, OnNavigate, OnOpenRecord, TableFilter, TableQuery } from './types'

export { BackendGate, useBackend } from './views/backend-gate'
export { NeedsYouCount, NeedsYouView } from './views/needs-you'
export { RecordCard, RecordCardInvalid } from './views/record-card'
export { RequestCard, RequestCardInvalid, RequestCardPending } from './views/request-card'
export { RecordPane } from './views/record-pane'
export { RecordView } from './views/record-view'
export { SettingsPage } from './views/settings-page'
export { WorkspacePage } from './views/workspace-page'
