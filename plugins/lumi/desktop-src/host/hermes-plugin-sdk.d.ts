// The slice of `@hermes/plugin-sdk` this plugin uses, typed by hand.
//
// Upstream ships no types package: in its own tree the specifier is a tsconfig
// path to apps/desktop/src/sdk/index.ts. Each declaration below was read from
// hermes-agent v0.23.2. Add a name here only after reading its source, and
// only if it also exists at the oldest tag the plugin must load on (v0.23.1:
// apps/desktop/src/components/ui and sdk/areas.ts are identical at both tags).
declare module '@hermes/plugin-sdk' {
  import type {
    ButtonHTMLAttributes,
    FunctionComponent,
    HTMLAttributes,
    InputHTMLAttributes,
    ReactNode,
    TextareaHTMLAttributes
  } from 'react'

  // --- Contribution areas (apps/desktop/src/sdk/areas.ts, app/routes.ts, …) ---
  export const PANES_AREA: string
  export const ROUTES_AREA: string
  export const SIDEBAR_NAV_AREA: string
  export const SIDEBAR_NAV_PREFS_AREA: string
  export const PALETTE_AREA: string
  export const TRANSCRIPT_DIRECTIVE_AREA: string
  /** A contribution with `render` here is mounted in the status bar. */
  export const STATUSBAR_AREAS: { readonly left: string; readonly right: string }

  export interface PluginContribution {
    /** Unique within the plugin; the host namespaces it to `<pluginId>:<id>`. */
    id: string
    area: string
    title?: string
    order?: number
    render?: () => ReactNode
    data?: unknown
  }

  export interface TranscriptDirectiveProps {
    /** Untrusted model output. */
    attrs: Readonly<Record<string, string>>
    source: string
    streaming: boolean
    sessionId?: null | string
  }

  export interface PluginSettingsPage {
    id: string
    title: string
    /** Codicon name. */
    icon?: string
    order?: number
    render: () => ReactNode
  }

  export interface PluginRestOptions {
    method?: string
    body?: unknown
    timeoutMs?: number
  }

  export interface GatewayEvent {
    type: string
    payload?: unknown
  }

  /** JSON under `hermes.plugin.<id>.<key>` in the app's localStorage. */
  export interface PluginStorage {
    get<T>(key: string, fallback: T): T
    set(key: string, value: unknown): void
    remove(key: string): void
  }

  // --- Plugin contract (apps/desktop/src/contrib/plugin.ts) -------------------
  export interface PluginContext {
    readonly source: string
    register: (contribution: PluginContribution) => () => void
    /** Feature-detect: older hosts have no settings pages. */
    registerSettingsPage?: (page: PluginSettingsPage) => () => void
    onDispose: (fn: () => void) => void
    setInterval: (fn: () => void, ms: number) => () => void
    /** REST to `/api/plugins/<id>`; `path` is relative ('/health'). Returns the parsed body only. */
    rest: <T>(path: string, opts?: PluginRestOptions) => Promise<T>
    /** Present at v0.23.1 and v0.23.2. Feature-detect all the same: it is where the position is kept. */
    storage?: PluginStorage
  }

  export interface HermesPlugin {
    id: string
    name?: string
    description?: string
    defaultEnabled?: boolean
    register: (ctx: PluginContext) => void
  }

  // --- Host API (apps/desktop/src/sdk/index.ts, `host`) -----------------------
  export const host: {
    /** Navigate the app's hash router, e.g. '/lumi'. */
    navigate: (path: string) => void
    /** Reveal a contributed pane; the id is `<pluginId>:<contributionId>`. */
    revealPane: (paneId: string) => void
    /** Hear the gateway event stream by type. Returns a disposer. */
    onEvent: (type: string, listener: (event: GatewayEvent) => void) => () => void
    /**
     * Send a message in a chat. Present at v0.23.1 and v0.23.2 (`sdk/composer.ts`).
     * Optional in the type so a host that lacks it does not fail the plugin load:
     * the resume path reads it off the namespace and skips the send when it is missing.
     * `submit` returns false when that chat has no visible composer.
     */
    composer?: {
      submit?: (sessionId: string, text: string) => boolean
    }
  }

  // --- State (nanostores) ----------------------------------------------------
  export interface ReadableAtom<T> {
    get: () => T
  }
  export interface WritableAtom<T> extends ReadableAtom<T> {
    set: (value: T) => void
  }
  export function atom<T>(initial: T): WritableAtom<T>
  export function useValue<T>(store: ReadableAtom<T>): T

  // --- Data (@tanstack/react-query, the app's shared client) ------------------
  export interface QueryFilters {
    queryKey?: readonly unknown[]
  }
  export interface QueryClient {
    invalidateQueries: (filters?: QueryFilters) => Promise<void>
    setQueryData: (queryKey: readonly unknown[], data: unknown) => unknown
  }
  export const queryClient: QueryClient
  export function useQueryClient(): QueryClient

  export interface UseQueryOptions<T> {
    queryKey: readonly unknown[]
    queryFn: () => Promise<T>
    enabled?: boolean
    /** Poll interval in ms; `false` turns polling off. */
    refetchInterval?: number | false
    retry?: boolean | number
    staleTime?: number
    /** Keep showing the previous page while the next one loads. */
    placeholderData?: (previous: T | undefined) => T | undefined
  }
  export interface UseQueryResult<T> {
    data: T | undefined
    error: unknown
    /** No data yet and a fetch is running. */
    isPending: boolean
    isError: boolean
    isFetching: boolean
    refetch: () => Promise<unknown>
  }
  export function useQuery<T>(options: UseQueryOptions<T>): UseQueryResult<T>

  export interface UseMutationOptions<T, V> {
    mutationFn: (variables: V) => Promise<T>
    onSuccess?: (data: T, variables: V) => void
  }
  export interface UseMutationResult<T, V> {
    mutate: (variables: V) => void
    mutateAsync: (variables: V) => Promise<T>
    isPending: boolean
    error: unknown
    reset: () => void
  }
  export function useMutation<T, V = void>(options: UseMutationOptions<T, V>): UseMutationResult<T, V>

  // --- Kit (apps/desktop/src/components/ui/*) --------------------------------
  export const Badge: FunctionComponent<
    HTMLAttributes<HTMLSpanElement> & {
      variant?: 'default' | 'muted' | 'success' | 'warn' | 'destructive' | 'outline' | 'solid'
      size?: 'default' | 'xs'
    }
  >
  export const Button: FunctionComponent<
    ButtonHTMLAttributes<HTMLButtonElement> & {
      variant?: 'default' | 'destructive' | 'outline' | 'secondary' | 'ghost' | 'link' | 'text'
      size?: 'default' | 'xs' | 'sm' | 'lg' | 'icon' | 'icon-xs' | 'icon-sm'
    }
  >
  export const Codicon: FunctionComponent<HTMLAttributes<HTMLElement> & { name: string; size?: number | string }>
  export const EmptyState: FunctionComponent<{ title: string; description?: string; className?: string }>
  export const ErrorState: FunctionComponent<{
    title: ReactNode
    description?: ReactNode
    icon?: ReactNode
    /** Actions under the copy. */
    children?: ReactNode
    className?: string
  }>
  /** A real `<button>` with no styling of its own: row and card click targets. */
  export const RowButton: FunctionComponent<ButtonHTMLAttributes<HTMLButtonElement>>
  export const Skeleton: FunctionComponent<HTMLAttributes<HTMLDivElement>>
  export const Input: FunctionComponent<Omit<InputHTMLAttributes<HTMLInputElement>, 'size' | 'prefix'>>
  export const Textarea: FunctionComponent<TextareaHTMLAttributes<HTMLTextAreaElement>>
  /** Radix checkbox: a `<button role="checkbox">`. */
  export const Checkbox: FunctionComponent<{
    checked?: boolean | 'indeterminate'
    onCheckedChange?: (checked: boolean | 'indeterminate') => void
    disabled?: boolean
    id?: string
    className?: string
    'aria-label'?: string
    'aria-labelledby'?: string
  }>
  export const SearchField: FunctionComponent<{
    placeholder: string
    value: string
    onChange: (value: string) => void
    loading?: boolean
    containerClassName?: string
    'aria-label'?: string
  }>
  // Radix select, in parts. An item's value is never the empty string.
  export const Select: FunctionComponent<{
    value?: string
    onValueChange?: (value: string) => void
    disabled?: boolean
    children?: ReactNode
  }>
  export const SelectTrigger: FunctionComponent<ButtonHTMLAttributes<HTMLButtonElement>>
  export const SelectValue: FunctionComponent<{ placeholder?: ReactNode }>
  export const SelectContent: FunctionComponent<{ children?: ReactNode; className?: string }>
  export const SelectItem: FunctionComponent<{ value: string; children?: ReactNode; disabled?: boolean }>
  /** The markdown renderer the chat uses (the `streamdown` package, re-exported). */
  export const Streamdown: FunctionComponent<{
    children?: string
    className?: string
    mode?: 'static' | 'streaming'
    controls?: boolean
    parseIncompleteMarkdown?: boolean
  }>
}
