// `@lumi/query` for the tests and the preview: React Query itself. The
// assignments check that its hooks have the shape the contract asks for.
import * as reactQuery from '@tanstack/react-query'
import type { LumiQuery } from '@lumi/workspace-ui/host'

export const useQuery: LumiQuery['useQuery'] = reactQuery.useQuery
export const useMutation: LumiQuery['useMutation'] = reactQuery.useMutation
export const useQueryClient: LumiQuery['useQueryClient'] = reactQuery.useQueryClient
