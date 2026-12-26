import { type KeyboardEvent, useState } from 'react'

export function MessageBox({ busy, onSend }: { busy: boolean; onSend: (text: string) => Promise<boolean> }) {
  const [text, setText] = useState('')
  const ready = !busy && text.trim() !== ''

  async function send() {
    if (!ready) return
    setText('')
    if (!(await onSend(text.trim()))) setText((newer) => newer || text) // not sent: give it back
  }

  function onKeyDown(event: KeyboardEvent) {
    // isComposing: this Enter only picks a word, for example while typing Hindi.
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    send()
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        send()
      }}
      className="flex items-end gap-2 rounded-[26px] border border-field bg-card p-1.5 focus-within:border-main focus-within:ring-1 focus-within:ring-main"
    >
      <textarea
        aria-label="Message to Genie"
        rows={1}
        maxLength={1000}
        placeholder="Ask Genie for food"
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
        className="field-sizing-content max-h-32 min-h-10 min-w-0 flex-1 resize-none px-4 py-2 text-base outline-none placeholder:text-soft"
      />
      <button
        disabled={!ready}
        className="h-10 rounded-full bg-main px-5 text-sm font-bold text-white hover:bg-main-dark disabled:cursor-default disabled:opacity-60"
      >
        Send
      </button>
    </form>
  )
}
