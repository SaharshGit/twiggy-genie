// Keeps the conversation: loads it, sends messages, and catches up if the page was reloaded or the connection broke.
import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, messageOf } from '../api'
import { ask, chat, type Said } from './genie'

const ASK_AGAIN_AFTER = 1500 // milliseconds

export function useChat({ onExpired, onToolUsed }: { onExpired: () => void; onToolUsed: () => void }) {
  const [messages, setMessages] = useState<Said[] | null>(null) // null: not loaded yet
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState('')
  const [outOfDate, setOutOfDate] = useState(false) // loading failed, so there may be more than the page shows
  const page = useRef<AbortController>(null) // stopped when the user leaves the page

  const failed = useCallback((error: unknown) => {
    if (error instanceof ApiError && error.status === 401) onExpired()
    else setProblem(messageOf(error))
  }, [])

  /** Loads the conversation. If Genie is still busy with an answer, waits for it. */
  const load = useCallback(async (signal: AbortSignal) => {
    setBusy(true)
    setProblem('')
    setOutOfDate(false)
    try {
      while (!signal.aborted) {
        const conversation = await chat.load()
        if (signal.aborted) return
        // While Genie is busy, the server doesn't have the newest message yet, so don't lose what's on the screen.
        setMessages((shown) => (conversation.answering && shown ? shown : conversation.messages))
        onToolUsed() // it may have used some while this page wasn't listening
        if (!conversation.answering) break
        await new Promise((resolve) => setTimeout(resolve, ASK_AGAIN_AFTER))
      }
    } catch (error) {
      if (!signal.aborted) {
        setOutOfDate(true)
        failed(error)
      }
    }
    if (!signal.aborted) setBusy(false)
  }, [])

  useEffect(() => {
    page.current = new AbortController()
    load(page.current.signal)
    return () => page.current?.abort()
  }, [])

  /** Returns false if the message wasn't sent, so that the user can try again without typing it again. */
  async function send(text: string): Promise<boolean> {
    const signal = page.current!.signal
    const before = messages ?? []
    const now: Said[] = [...before, { by: 'user', text, steps: [] }]
    setMessages(now)
    setBusy(true)
    setProblem('')
    try {
      const complete = await ask(text, (answer, event) => {
        if (signal.aborted) return
        setMessages([...now, answer])
        if (event === 'tool_finished') onToolUsed()
      }, signal)
      if (signal.aborted) return true
      if (complete) setBusy(false)
      else await load(signal)
      return true
    } catch (error) {
      if (signal.aborted) return true
      setMessages(before)
      setBusy(false)
      failed(error)
      return false
    }
  }

  async function startAgain() {
    setBusy(true)
    setProblem('')
    try {
      await chat.clear()
      setMessages([])
    } catch (error) {
      failed(error)
    }
    setBusy(false)
  }

  return { messages, busy, problem, outOfDate, send, startAgain, reload: () => load(page.current!.signal) }
}
