// Modified for the standalone source preview; see CHANGES.md.
// The two host aliases of the original interface specification section 6, as modules. Every name a
// view may import is listed here with its contract type from contract.ts. A
// host's bundler points the specifiers at the host's own files; its compiler
// includes this file, so the views are checked against the contract in every
// host.
declare module '@lumi/kit' {
  import type { LumiKit } from '@lumi/workspace-ui/host'

  export const Badge: LumiKit['Badge']
  export const Button: LumiKit['Button']
  export const Checkbox: LumiKit['Checkbox']
  export const Codicon: LumiKit['Codicon']
  export const EmptyState: LumiKit['EmptyState']
  export const ErrorState: LumiKit['ErrorState']
  export const Input: LumiKit['Input']
  export const Markdown: LumiKit['Markdown']
  export const RowButton: LumiKit['RowButton']
  export const SearchField: LumiKit['SearchField']
  export const Select: LumiKit['Select']
  export const Skeleton: LumiKit['Skeleton']
  export const Textarea: LumiKit['Textarea']
}

declare module '@lumi/query' {
  import type { LumiQuery } from '@lumi/workspace-ui/host'

  export const useQuery: LumiQuery['useQuery']
  export const useMutation: LumiQuery['useMutation']
  export const useQueryClient: LumiQuery['useQueryClient']
}
