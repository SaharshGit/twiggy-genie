// Reading a stream of events from our API.

/** The browser's own EventSource can't send a message or a token, so we read the stream ourselves. */
export async function* events(body: ReadableStream<Uint8Array<ArrayBuffer>>) {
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
