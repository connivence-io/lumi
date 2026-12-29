// `@lumi/kit` on Hermes: the SDK kit under the names and props the Lumi views
// are written against (packages/workspace-ui/src/host/contract.ts), and the
// theme tokens. Add a component here when a view needs one; a view never
// imports the SDK.
import * as sdk from '@hermes/plugin-sdk'
import type {
  LumiCheckboxProps,
  LumiKit,
  LumiMarkdownProps,
  LumiSearchFieldProps,
  LumiSelectProps,
  LumiTokens
} from '@lumi/workspace-ui'

// Read off the namespace, never `export … from`: the built file then names no
// SDK export in its import statement, so an export an older host lacks is
// `undefined` when used, not a load failure of the whole plugin.
export const Badge = sdk.Badge
export const Button = sdk.Button
export const Codicon = sdk.Codicon
export const EmptyState = sdk.EmptyState
export const ErrorState = sdk.ErrorState
export const Input = sdk.Input
export const RowButton = sdk.RowButton
export const Skeleton = sdk.Skeleton
export const Textarea = sdk.Textarea

/** The SDK checkbox is Radix: its change carries `'indeterminate'` too. */
export function Checkbox({ onCheckedChange, ...rest }: LumiCheckboxProps) {
  return <sdk.Checkbox {...rest} onCheckedChange={checked => onCheckedChange(checked === true)} />
}

export function SearchField(props: LumiSearchFieldProps) {
  return <sdk.SearchField {...props} />
}

// A Radix item cannot have the empty value the contract uses for "nothing
// chosen": the item that clears the choice carries this one instead.
const NONE = '__lumi_none__'

/** One component for the views, the SDK's select parts underneath. */
export function Select({ value, onValueChange, options, placeholder, disabled, id, className, ...rest }: LumiSelectProps) {
  return (
    <sdk.Select value={value} onValueChange={next => onValueChange(next === NONE ? '' : next)} disabled={disabled}>
      <sdk.SelectTrigger id={id} className={className} aria-label={rest['aria-label']}>
        <sdk.SelectValue placeholder={placeholder} />
      </sdk.SelectTrigger>
      <sdk.SelectContent>
        <sdk.SelectItem value={NONE}>{placeholder || 'None'}</sdk.SelectItem>
        {options
          .filter(option => option.value !== '')
          .map(option => (
            <sdk.SelectItem key={option.value} value={option.value}>
              {option.label}
            </sdk.SelectItem>
          ))}
      </sdk.SelectContent>
    </sdk.Select>
  )
}

/** The renderer the chat uses, on finished text: no streaming repair, no copy controls. */
export function Markdown({ children, className }: LumiMarkdownProps) {
  return (
    <div className={className}>
      <sdk.Streamdown controls={false} mode="static" parseIncompleteMarkdown={false}>
        {children}
      </sdk.Streamdown>
    </div>
  )
}

// The contract, checked: a view is typed against it, this file must supply it.
void ({
  Badge,
  Button,
  Checkbox,
  Codicon,
  EmptyState,
  ErrorState,
  Input,
  Markdown,
  RowButton,
  SearchField,
  Select,
  Skeleton,
  Textarea
} satisfies LumiKit)

/** Theme tokens: the only colours a view may use. Each is a host CSS variable,
 *  so light, dark and custom themes follow without a plugin change. */
export const tokens: LumiTokens = {
  text: 'var(--ui-text-primary)',
  textSecondary: 'var(--ui-text-secondary)',
  textTertiary: 'var(--ui-text-tertiary)',
  stroke: 'var(--ui-stroke-secondary)',
  strokeSubtle: 'var(--ui-stroke-tertiary)',
  accent: 'var(--ui-accent)',
  danger: 'var(--ui-red)',
  rowHover: 'var(--ui-row-hover-background)',
  fontMono: 'var(--font-mono, monospace)'
}
