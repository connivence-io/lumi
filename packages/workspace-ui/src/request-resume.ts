// The two sentences a transcript card sends after the person acts (SPEC section 12.3).
// Card A1 teaches the agent to read them and card V2 checks them: the text is a contract.

/** Shown when the write was stored and the chat did not take the resume message. */
export const REQUEST_HELD_NOTE = 'The answer is saved. The agent will read it when it next looks.'

/** Accessible name of the card (SPEC section 12.2). */
export function requestCardLabel(kind: string, title: string): string {
  const name = title.trim() || 'Untitled request'

  switch (kind) {
    case 'approval':
      return `Approval: ${name}`
    case 'question':
      return `Question: ${name}`
    default:
      return `Request: ${name}`
  }
}

/**
 * The message `host.composer.submit` sends. `<answer>` is the stored answer, unchanged.
 * A dismissal has no answer.
 */
export function requestResumeText(id: string, action: 'answered' | 'dismissed', answer = ''): string {
  switch (action) {
    case 'answered':
      return `[Lumi] Request ${id} answered: ${answer}`
    case 'dismissed':
      return `[Lumi] Request ${id} dismissed.`
    default: {
      const unhandled: never = action

      return unhandled
    }
  }
}
