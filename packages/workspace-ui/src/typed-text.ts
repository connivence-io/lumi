import { useEffect, useRef, useState } from 'react'

const TYPING_PAUSE_MS = 250

/**
 * Text the person types, sent on after a pause: one request per word, not one
 * per key. A value that changes from outside (a reset, a restored position)
 * replaces the draft.
 */
export function useTypedText(value: string, commit: (next: string) => void): [string, (next: string) => void] {
  const [draft, setDraft] = useState(value)
  const sent = useRef(value)
  const commitRef = useRef(commit)

  commitRef.current = commit

  useEffect(() => {
    if (value !== sent.current) {
      sent.current = value
      setDraft(value)
    }
  }, [value])

  useEffect(() => {
    if (draft === sent.current) {
      return
    }

    const timer = setTimeout(() => {
      sent.current = draft
      commitRef.current(draft)
    }, TYPING_PAUSE_MS)

    return () => clearTimeout(timer)
  }, [draft])

  return [draft, setDraft]
}
