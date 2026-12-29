// `@lumi/query` on Hermes: the app's shared React Query hooks. A web host
// maps the alias to its own file with the same three exports.
import * as sdk from '@hermes/plugin-sdk'
import type { LumiQuery } from '@lumi/workspace-ui'

// Read off the namespace: see the note in kit.tsx.
export const useQuery = sdk.useQuery
export const useMutation = sdk.useMutation
export const useQueryClient = sdk.useQueryClient

void ({ useQuery, useMutation, useQueryClient } satisfies LumiQuery)
