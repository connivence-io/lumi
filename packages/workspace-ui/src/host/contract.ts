// Modified for the standalone source preview; see CHANGES.md.
// What a host must supply for the Lumi views to mount (the original interface specification section 6).
//
// A view imports UI primitives from `@lumi/kit` and data hooks from
// `@lumi/query`. Those two specifiers are aliases: each host points them at a
// file of its own. `LumiKit` and `LumiQuery` are the shapes those files must
// have. `aliases.d.ts` declares the two modules from these types, so a view is
// always checked against the contract, never against one host's richer props.
//
// A host checks its files with `satisfies`:
//
//   import * as kit from './kit'
//   kit satisfies LumiKit
import type {
  ButtonHTMLAttributes,
  FunctionComponent,
  HTMLAttributes,
  InputHTMLAttributes,
  ReactNode,
  TextareaHTMLAttributes
} from 'react'

// --- @lumi/kit ----------------------------------------------------------------

/** A kit primitive: a function component. A host's richer component fits as long as it accepts these props. */
export type LumiComponent<P> = FunctionComponent<P>

export type LumiBadgeVariant = 'default' | 'muted' | 'success' | 'warn' | 'destructive' | 'outline'

export interface LumiBadgeProps {
  variant?: LumiBadgeVariant
  className?: string
  title?: string
  'aria-label'?: string
  children?: ReactNode
}

/** A `<button>`: inside a form it submits unless the view passes `type="button"`. A host adds no default. */
export interface LumiButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'default' | 'destructive' | 'outline' | 'secondary' | 'ghost' | 'link'
  size?: 'default' | 'xs' | 'sm'
}

export interface LumiCodiconProps {
  /** A VS Code codicon name, e.g. `database`. A host without codicons draws its nearest glyph. */
  name: string
  className?: string
}

export interface LumiEmptyStateProps {
  title: string
  description?: string
  className?: string
}

export interface LumiErrorStateProps {
  title: ReactNode
  description?: ReactNode
  /** Actions under the copy. */
  children?: ReactNode
  className?: string
}

export type LumiInputProps = Omit<InputHTMLAttributes<HTMLInputElement>, 'size' | 'prefix'>

export type LumiTextareaProps = TextareaHTMLAttributes<HTMLTextAreaElement>

export interface LumiCheckboxProps {
  checked: boolean
  onCheckedChange: (checked: boolean) => void
  disabled?: boolean
  id?: string
  'aria-label'?: string
  'aria-labelledby'?: string
}

export interface LumiSelectOption {
  value: string
  label: string
}

/** One choice out of a list. `value: ''` means nothing chosen; the host shows `placeholder`. */
export interface LumiSelectProps {
  value: string
  onValueChange: (value: string) => void
  options: readonly LumiSelectOption[]
  placeholder?: string
  disabled?: boolean
  id?: string
  className?: string
  'aria-label'?: string
}

export interface LumiSearchFieldProps {
  value: string
  onChange: (value: string) => void
  placeholder: string
  loading?: boolean
  'aria-label'?: string
}

export interface LumiMarkdownProps {
  /** Markdown source. The host renders it; a view never builds HTML from it. */
  children: string
  className?: string
}

/** The primitives behind `@lumi/kit`. */
export interface LumiKit {
  Badge: LumiComponent<LumiBadgeProps>
  Button: LumiComponent<LumiButtonProps>
  Checkbox: LumiComponent<LumiCheckboxProps>
  Codicon: LumiComponent<LumiCodiconProps>
  EmptyState: LumiComponent<LumiEmptyStateProps>
  ErrorState: LumiComponent<LumiErrorStateProps>
  Input: LumiComponent<LumiInputProps>
  Markdown: LumiComponent<LumiMarkdownProps>
  /** A real `<button>` with no styling of its own: row, card and link targets. */
  RowButton: LumiComponent<ButtonHTMLAttributes<HTMLButtonElement>>
  SearchField: LumiComponent<LumiSearchFieldProps>
  Select: LumiComponent<LumiSelectProps>
  Skeleton: LumiComponent<HTMLAttributes<HTMLDivElement>>
  Textarea: LumiComponent<LumiTextareaProps>
}

// --- @lumi/query --------------------------------------------------------------
// The subset of @tanstack/react-query (v5) the views use. A host that runs
// React Query re-exports its hooks; another host implements this subset.

export type LumiQueryKey = readonly unknown[]

export interface LumiQueryOptions<T> {
  queryKey: LumiQueryKey
  queryFn: () => Promise<T>
  enabled?: boolean
  /** Poll interval in ms; `false` turns polling off. */
  refetchInterval?: number | false
  retry?: boolean | number
  staleTime?: number
  /** Keep showing the previous result while the next one loads. */
  placeholderData?: (previous: T | undefined) => T | undefined
}

export interface LumiQueryResult<T> {
  data: T | undefined
  error: unknown
  /** No data yet. */
  isPending: boolean
  isError: boolean
  isFetching: boolean
  refetch: () => Promise<unknown>
}

export interface LumiMutationOptions<T, V> {
  mutationFn: (variables: V) => Promise<T>
  onSuccess?: (data: T, variables: V) => void
}

export interface LumiMutationResult<T, V> {
  mutate: (variables: V) => void
  mutateAsync: (variables: V) => Promise<T>
  isPending: boolean
  error: unknown
  reset: () => void
}

export interface LumiQueryClient {
  invalidateQueries: (filters?: { queryKey?: LumiQueryKey }) => Promise<void>
  setQueryData: (queryKey: LumiQueryKey, data: unknown) => unknown
}

/** The hooks behind `@lumi/query`. */
export interface LumiQuery {
  useQuery: <T>(options: LumiQueryOptions<T>) => LumiQueryResult<T>
  useMutation: <T, V = void>(options: LumiMutationOptions<T, V>) => LumiMutationResult<T, V>
  useQueryClient: () => LumiQueryClient
}

// --- Theme --------------------------------------------------------------------

/** The only colours and fonts a view uses. A host maps each to a value of its theme. */
export interface LumiTokens {
  text: string
  textSecondary: string
  textTertiary: string
  stroke: string
  strokeSubtle: string
  accent: string
  danger: string
  rowHover: string
  fontMono: string
}
