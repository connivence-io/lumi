// One plain sentence for each kind of failure the typed client reports.
import type { LumiErrorKind } from '@lumi/client'

const KINDS: readonly LumiErrorKind[] = ['auth', 'forbidden', 'not_found', 'conflict', 'validation', 'network', 'server']

/** The kind of a `LumiError`, read by shape: two copies of the client in one
 *  page must not make an error unreadable. `null` for anything else. */
export function lumiErrorKind(error: unknown): LumiErrorKind | null {
  if (typeof error !== 'object' || error === null) {
    return null
  }

  const kind = (error as { kind?: unknown }).kind

  return (KINDS as readonly unknown[]).includes(kind) ? (kind as LumiErrorKind) : null
}

/** What happened, in words a person can act on. */
export function errorSentence(error: unknown): string {
  const kind = lumiErrorKind(error)

  if (kind === null) {
    return 'Something went wrong in Lumi.'
  }

  switch (kind) {
    case 'auth':
      return 'Lumi refused the sign-in it was given. Check the member credential, then try again.'
    case 'forbidden':
      return 'You do not have permission to do this in this workspace.'
    case 'not_found':
      return 'This was not found. It may have been removed, or it is not visible to you.'
    case 'conflict':
      return 'Someone else changed this first. Nothing was overwritten.'
    case 'validation':
      return 'Lumi did not accept this value.'
    case 'network':
      return 'The Lumi backend did not answer. Check that it is running, then try again.'
    case 'server':
      return 'The Lumi core failed to answer. Try again in a moment.'
    default: {
      const unhandled: never = kind

      return String(unhandled)
    }
  }
}

/** The failure's own text, for the line under the sentence. Empty when there is none. */
export function errorDetail(error: unknown): string {
  if (error instanceof Error) {
    return error.message
  }

  return typeof error === 'string' ? error : ''
}
