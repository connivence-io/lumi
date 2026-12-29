// Every read and write of the views, through the client from context and the
// query keys of @lumi/client. Every query polls: an event only makes a refresh
// sooner. `retry: false` shows a failure at once; the poll keeps asking, so a
// view recovers by itself when the backend returns.
import {
  lumiKeys,
  REQUESTS_OBJECT_SLUG,
  type JsonObject,
  type LumiObject,
  type LumiObjectDetail,
  type LumiRecord,
  type RecordsQuery
} from '@lumi/client'
import { useMutation, useQuery, useQueryClient } from '@lumi/query'

import { useLumiClient } from './context'
import { lumiErrorKind } from './errors'

/** The fallback feed. Events are an accelerator; this always runs. */
export const POLL_MS = 15_000

export const PAGE_SIZE = 25

const POLLED = { refetchInterval: POLL_MS, retry: false } as const

export function useWorkspace() {
  const client = useLumiClient()

  return useQuery({
    ...POLLED,
    queryKey: lumiKeys.workspace(client.workspaceRef),
    queryFn: () => client.workspace()
  })
}

export function useObjects() {
  const client = useLumiClient()

  return useQuery({
    ...POLLED,
    queryKey: lumiKeys.objects(client.workspaceRef),
    queryFn: () => client.objects.list()
  })
}

/** One object with its properties, by slug or id. `null` asks for nothing. The data is `null` when there is no such object. */
export function useObject(slugOrId: string | null) {
  const client = useLumiClient()

  return useQuery({
    ...POLLED,
    queryKey: lumiKeys.object(client.workspaceRef, slugOrId ?? ''),
    queryFn: () => client.objects.get(slugOrId ?? ''),
    enabled: slugOrId !== null
  })
}

/** How many live records an object holds. The client has no count call: a one-row page carries the total. */
export function useRecordCount(object: LumiObject) {
  const client = useLumiClient()
  const query: RecordsQuery = { pageSize: 1 }

  return useQuery({
    ...POLLED,
    queryKey: lumiKeys.recordsQuery(client.workspaceRef, object.slug, query),
    queryFn: async () => (await client.records.query(object, query)).total
  })
}

/** One page of an object's records. `undefined` asks for nothing yet. */
export function useRecords(object: LumiObjectDetail | null | undefined, query: RecordsQuery, enabled = true) {
  const client = useLumiClient()

  return useQuery({
    ...POLLED,
    queryKey: lumiKeys.recordsQuery(client.workspaceRef, object?.slug ?? '', query),
    queryFn: () => client.records.query(object as LumiObjectDetail, query),
    enabled: enabled && !!object,
    placeholderData: previous => previous
  })
}

/** One record. `null` asks for nothing. The data is `null` when the record does not exist. */
export function useRecord(recordId: string | null) {
  const client = useLumiClient()

  return useQuery({
    ...POLLED,
    queryKey: lumiKeys.record(client.workspaceRef, recordId ?? ''),
    queryFn: () => client.records.get(recordId ?? ''),
    enabled: recordId !== null
  })
}

/** One record with the object that types it. `record` is `null` when it does not exist. */
export function useRecordDetail(recordId: string | null) {
  const record = useRecord(recordId)
  const object = useObject(record.data?.object_id ?? null)
  const waitingForObject = !!record.data && object.isPending

  return {
    record: record.data,
    object: object.data,
    isPending: record.isPending || waitingForObject,
    error: record.error ?? object.error,
    isError: record.isError || object.isError,
    refetch: () => Promise.all([record.refetch(), object.refetch()])
  }
}

export function useActivity(recordId: string) {
  const client = useLumiClient()

  return useQuery({
    ...POLLED,
    queryKey: lumiKeys.recordActivity(client.workspaceRef, recordId),
    queryFn: () => client.activity.forRecord(recordId)
  })
}

const REQUESTS_PAGE_SIZE = 100

/** The open "Needs you" items. `enabled` is false until the workspace is known to have the object. */
export function useOpenRequests(enabled: boolean) {
  const client = useLumiClient()

  return useQuery({
    ...POLLED,
    queryKey: lumiKeys.requestsList(client.workspaceRef, 'open', 1, REQUESTS_PAGE_SIZE),
    queryFn: () => client.requests.list({ status: 'open', pageSize: REQUESTS_PAGE_SIZE }),
    enabled
  })
}

/** The object "Needs you" items are records of. Its data is `null` in a workspace without it. */
export function useRequestsObject() {
  return useObject(REQUESTS_OBJECT_SLUG)
}

/** After a write: put the saved record in the cache and refetch what lists it. */
function useRecordWritten() {
  const client = useLumiClient()
  const queryClient = useQueryClient()
  const workspace = client.workspaceRef

  return (record: LumiRecord, objectSlug: string) => {
    queryClient.setQueryData(lumiKeys.record(workspace, record.id), record)
    void queryClient.invalidateQueries({ queryKey: lumiKeys.records(workspace, objectSlug) })
    void queryClient.invalidateQueries({ queryKey: lumiKeys.recordActivity(workspace, record.id) })

    if (objectSlug === REQUESTS_OBJECT_SLUG) {
      void queryClient.invalidateQueries({ queryKey: lumiKeys.requests(workspace) })
    }
  }
}

export type RecordWrite =
  | { kind: 'create'; values: JsonObject }
  /** `values` replaces the stored object whole: send every field. */
  | { kind: 'update'; id: string; values: JsonObject; expectedUpdatedAt: string }
  | { kind: 'archive'; id: string; expectedUpdatedAt: string }
  | { kind: 'unarchive'; id: string; expectedUpdatedAt: string }

/** Create, save, archive or restore one record of `object`. */
export function useRecordWrite(object: LumiObject) {
  const client = useLumiClient()
  const written = useRecordWritten()

  return useMutation<LumiRecord, RecordWrite>({
    mutationFn: write => {
      switch (write.kind) {
        case 'create':
          return client.records.create(object, write.values)
        case 'update':
          return client.records.update(write.id, { values: write.values }, { expectedUpdatedAt: write.expectedUpdatedAt })
        case 'archive':
          return client.records.archive(write.id, { expectedUpdatedAt: write.expectedUpdatedAt })
        case 'unarchive':
          return client.records.unarchive(write.id, { expectedUpdatedAt: write.expectedUpdatedAt })
        default: {
          const unhandled: never = write

          return unhandled
        }
      }
    },
    onSuccess: record => written(record, object.slug)
  })
}

/** The item and every list that shows it. A conflict calls this before the error reaches the card, so the card reads what is stored now. */
function useRefreshRequest() {
  const client = useLumiClient()
  const queryClient = useQueryClient()
  const workspace = client.workspaceRef

  return (id: string) =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: lumiKeys.requests(workspace) }),
      queryClient.invalidateQueries({ queryKey: lumiKeys.records(workspace, REQUESTS_OBJECT_SLUG) }),
      queryClient.invalidateQueries({ queryKey: lumiKeys.record(workspace, id) }),
      queryClient.invalidateQueries({ queryKey: lumiKeys.recordActivity(workspace, id) })
    ])
}

/** Answer one "Needs you" item. A conflict refreshes the item and writes nothing. */
export function useAnswerRequest() {
  const client = useLumiClient()
  const refresh = useRefreshRequest()

  return useMutation({
    mutationFn: async ({ id, answer, expectedUpdatedAt }: { id: string; answer: string; expectedUpdatedAt: string }) => {
      try {
        return await client.requests.answer(id, answer, { expectedUpdatedAt })
      } catch (error) {
        if (lumiErrorKind(error) === 'conflict') {
          await refresh(id)
        }

        throw error
      }
    },
    onSuccess: item => {
      void refresh(item.id)
    }
  })
}

/** Set an item aside: every stored field, with `status` set to `dismissed`, guarded by the loaded `updated_at`. */
export function useDismissRequest() {
  const client = useLumiClient()
  const written = useRecordWritten()
  const refresh = useRefreshRequest()

  return useMutation({
    mutationFn: async ({ id, values, expectedUpdatedAt }: { id: string; values: JsonObject; expectedUpdatedAt: string }) => {
      try {
        return await client.records.update(id, { values }, { expectedUpdatedAt })
      } catch (error) {
        if (lumiErrorKind(error) === 'conflict') {
          await refresh(id)
        }

        throw error
      }
    },
    onSuccess: record => written(record, REQUESTS_OBJECT_SLUG)
  })
}
