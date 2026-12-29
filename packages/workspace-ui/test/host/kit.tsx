// `@lumi/kit` for the tests and the preview: plain HTML, no library. It is
// also the smallest second host: if the views mount on this, they depend on
// nothing a host does not declare in src/host/contract.ts.
import type {
  LumiBadgeProps,
  LumiButtonProps,
  LumiCheckboxProps,
  LumiCodiconProps,
  LumiEmptyStateProps,
  LumiErrorStateProps,
  LumiInputProps,
  LumiKit,
  LumiMarkdownProps,
  LumiSearchFieldProps,
  LumiSelectProps,
  LumiTextareaProps
} from '@lumi/workspace-ui/host'
import type { ButtonHTMLAttributes, HTMLAttributes } from 'react'

const cx = (...names: (string | undefined | false)[]) => names.filter(Boolean).join(' ')

export function Badge({ variant = 'default', className, children, ...rest }: LumiBadgeProps) {
  return (
    <span {...rest} className={cx('kit-badge', `kit-badge-${variant}`, className)}>
      {children}
    </span>
  )
}

// No default `type`, as in the Hermes SDK: a view that puts a Button in a form says `type="button"` itself.
export function Button({ variant = 'default', size = 'default', className, ...rest }: LumiButtonProps) {
  return <button {...rest} className={cx('kit-button', `kit-button-${variant}`, `kit-button-${size}`, className)} />
}

export function Checkbox({ checked, onCheckedChange, ...rest }: LumiCheckboxProps) {
  return (
    <input {...rest} type="checkbox" className="kit-checkbox" checked={checked} onChange={event => onCheckedChange(event.target.checked)} />
  )
}

export function Codicon({ name, className }: LumiCodiconProps) {
  return <span aria-hidden="true" data-icon={name} className={cx('kit-icon', className)} />
}

export function EmptyState({ title, description, className }: LumiEmptyStateProps) {
  return (
    <div className={cx('kit-empty', className)}>
      <strong>{title}</strong>
      {description && <p>{description}</p>}
    </div>
  )
}

export function ErrorState({ title, description, children, className }: LumiErrorStateProps) {
  return (
    <div className={cx('kit-error', className)}>
      <strong>{title}</strong>
      {description && <div>{description}</div>}
      {children}
    </div>
  )
}

export function Input({ className, ...rest }: LumiInputProps) {
  return <input {...rest} className={cx('kit-input', className)} />
}

/** No markdown library here: the source in a block that keeps its line breaks. A real host renders it. */
export function Markdown({ children, className }: LumiMarkdownProps) {
  return (
    <div data-markdown="" className={cx('kit-markdown', className)}>
      {children}
    </div>
  )
}

export function RowButton({ type = 'button', ...rest }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button {...rest} type={type} />
}

export function SearchField({ value, onChange, placeholder, loading, ...rest }: LumiSearchFieldProps) {
  return (
    <input
      {...rest}
      type="search"
      className="kit-input kit-search"
      value={value}
      placeholder={placeholder}
      aria-busy={loading || undefined}
      onChange={event => onChange(event.target.value)}
    />
  )
}

export function Select({ value, onValueChange, options, placeholder, className, ...rest }: LumiSelectProps) {
  return (
    <select {...rest} className={cx('kit-select', className)} value={value} onChange={event => onValueChange(event.target.value)}>
      <option value="">{placeholder ?? ''}</option>
      {options.map(option => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  )
}

export function Skeleton({ className, ...rest }: HTMLAttributes<HTMLDivElement>) {
  return <div {...rest} className={cx('kit-skeleton', className)} />
}

export function Textarea({ className, ...rest }: LumiTextareaProps) {
  return <textarea {...rest} className={cx('kit-textarea', className)} />
}

const kit: LumiKit = {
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
}

export default kit
