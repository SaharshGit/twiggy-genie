// Talking to Genie: the shapes that /api/chat sends, and reading its answer while it's being written.
import { api } from '../api'

export type OrderLine = { dish_id: string; name: string; quantity: number; line_total: number }

export type Preview = {
  confirmation_id: string
  expires_at: string
  restaurant_name: string
  items: OrderLine[]
  total: number
  address: string
  eta_minutes: number
  warnings: string[]
}

export type Step = {
  name: string
  arguments: Record<string, unknown>
  ok: boolean | null // null: still working on it
  // What the tool answered. Each tool has its own shape: see twiggy/mcp_server/server.py.
  data: any
}

export type Said = { by: 'user' | 'genie'; text: string; steps: Step[] }

export type Conversation = { messages: Said[]; answering: boolean }

export const chat = {
  load: () => api.request('GET', '/chat').then((response) => response.json() as Promise<Conversation>),
  clear: () => api.request('DELETE', '/chat'),
}

/** Sends a message, and calls onChange with Genie's answer each time there is more of it.
 *  Returns true once it's complete, or false if the connection broke halfway: then Genie still finishes on its own. */
export async function ask(message: string, onChange: (answer: Said) => void, signal: AbortSignal): Promise<boolean> {
  const response = await api.request('POST', '/chat', { message }, signal)
  let answer: Said = { by: 'genie', text: '', steps: [] }
  onChange(answer)
  try {
    for await (const { name, data } of events(response.body!)) {
      answer = withEvent(answer, name, data)
      onChange(answer)
      if (name === 'answer') return true
    }
  } catch {
    // The connection broke. The caller asks for the finished answer instead.
  }
  return false
}

function withEvent(answer: Said, name: string, data: any): Said {
  switch (name) {
    case 'text': // no piece: forget what was written so far
      return { ...answer, text: data.piece === null ? '' : answer.text + data.piece }
    case 'tool_started':
      return { ...answer, steps: [...answer.steps, { name: data.name, arguments: data.arguments, ok: null, data: null }] }
    case 'tool_finished': // tools run one at a time, so it's always the last one
      return { ...answer, steps: [...answer.steps.slice(0, -1), { ...answer.steps.at(-1)!, ok: data.ok, data: data.data }] }
    case 'answer':
      return { ...answer, text: data.text }
  }
  return answer
}

/** The browser's own EventSource can't send a message or a token, so we read the stream ourselves. */
async function* events(body: ReadableStream<Uint8Array<ArrayBuffer>>) {
  const reader = body.pipeThrough(new TextDecoderStream()).getReader()
  let waiting = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) return
    const blocks = (waiting + value).split('\n\n')
    waiting = blocks.pop()! // the last one may not have arrived completely
    for (const block of blocks) {
      const [first, second] = block.split('\n')
      yield { name: first.slice('event: '.length), data: JSON.parse(second.slice('data: '.length)) }
    }
  }
}
