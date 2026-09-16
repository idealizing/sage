/** Consume SSE without retaining the response after DONE, failure, or cancellation. */
export async function consumeEventStream(stream: ReadableStream<Uint8Array>, onData: (data: string) => void) {
  const reader = stream.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let complete = false
  const frame = (text: string) => {
    const data = text.split(/\r?\n/)
      .filter(line => line.startsWith('data:'))
      .map(line => line.slice(5).replace(/^ /, ''))
      .join('\n')
    if (data === '[DONE]') complete = true
    else if (data) onData(data)
  }
  try {
    while (!complete) {
      const { done, value } = await reader.read()
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true })
      const frames = buffer.split(/\r?\n\r?\n/)
      buffer = frames.pop() ?? ''
      for (const item of frames) {
        frame(item)
        if (complete) break
      }
      if (done) {
        if (!complete && buffer.trim()) frame(buffer)
        if (!complete) throw new Error('连接中断，回复可能未完成')
        break
      }
    }
  } finally {
    try { await reader.cancel() } catch { /* The transport may already be aborted. */ }
    reader.releaseLock()
  }
}
