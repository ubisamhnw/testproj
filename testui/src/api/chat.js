import { requestStream } from './client'
import { parseSseStream } from './sse'

export async function* streamChat({ question, conversationId, signal }) {
  const payload = { question }
  if (conversationId) payload.conversation_id = conversationId

  const response = await requestStream('/v1/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  })

  for await (const { event, data } of parseSseStream(response.body)) {
    let parsed
    try {
      parsed = JSON.parse(data)
    } catch {
      throw new Error(`Invalid JSON in "${event}" event`)
    }
    yield { event, data: parsed }
  }
}
