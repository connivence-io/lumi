// Modified for the standalone source preview; see CHANGES.md.
// After an answer or a dismissal on a transcript card, one message in that chat
// (the original interface specification section 12.3). The view builds the sentence. This file only
// asks the host to send it, and says so when the host will not.
import * as sdk from '@hermes/plugin-sdk'

/**
 * `host.composer.submit(sessionId, text)`. False when there is no session, the
 * host has no composer (read at run time, so an older host still loads), or
 * `submit` returns false. Nothing is sent anywhere else.
 */
export function resumeInChat(sessionId: string | null | undefined, text: string): boolean {
  if (!sessionId) {
    return false
  }

  const submit = sdk.host.composer?.submit

  if (typeof submit !== 'function') {
    return false
  }

  try {
    return submit(sessionId, text) === true
  } catch {
    return false
  }
}
