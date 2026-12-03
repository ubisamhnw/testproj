import { afterEach, describe, expect, it, vi } from 'vitest'

import { streamChat } from '../chat'

function sseResponse(chunks, init = {}) {
  const encoder = new TextEncoder()
  const body = new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
      controller.close()
    },
  })
  return new Response(body, {
    status: 200,
    headers: { 'Content-Type': 'text/event-stream' },
    ...init,
  })
}

async function collect(iterable) {
  const events = []
  for await (const event of iterable) events.push(event)
  return events
}

describe('streamChat', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('POSTs the question and conversation_id as JSON to /api/v1/chat/stream', async () => {
    const fetchMock = vi.fn().mockResolvedValue(sseResponse(['event: done\ndata: {}\n\n']))
    vi.stubGlobal('fetch', fetchMock)

    await collect(streamChat({ question: '안녕', conversationId: 'c1' }))

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, options] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/chat/stream')
    expect(options.method).toBe('POST')
    expect(options.headers.Accept).toBe('text/event-stream')
    expect(options.headers['Content-Type']).toBe('application/json')
    expect(JSON.parse(options.body)).toEqual({ question: '안녕', conversation_id: 'c1' })
  })

  it('omits conversation_id when it is not given', async () => {
    const fetchMock = vi.fn().mockResolvedValue(sseResponse(['event: done\ndata: {}\n\n']))
    vi.stubGlobal('fetch', fetchMock)

    await collect(streamChat({ question: 'q' }))

    const body = JSON.parse(fetchMock.mock.calls[0][1].body)
    expect(body).toEqual({ question: 'q' })
    expect('conversation_id' in body).toBe(false)
  })

  it('yields events in order with data parsed as JSON', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        sseResponse([
          'event: start\ndata: {"conversation_id":"c1"}\n\n',
          'event: sources\ndata: {"sources":[]}\n\n',
          'event: token\ndata: {"text":"안"}\n\n',
          'event: done\ndata: {}\n\n',
        ]),
      ),
    )

    expect(await collect(streamChat({ question: 'q' }))).toEqual([
      { event: 'start', data: { conversation_id: 'c1' } },
      { event: 'sources', data: { sources: [] } },
      { event: 'token', data: { text: '안' } },
      { event: 'done', data: {} },
    ])
  })

  it('rejects with an Error on a non-2xx response', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response('{"detail":"bad"}', { status: 422 })),
    )

    await expect(collect(streamChat({ question: '' }))).rejects.toThrow(Error)
  })

  it('ends with an AbortError when the signal aborts', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((url, options) => {
        return new Promise((resolve, reject) => {
          options.signal.addEventListener('abort', () => {
            reject(new DOMException('Aborted', 'AbortError'))
          })
        })
      }),
    )
    const controller = new AbortController()

    const pending = collect(streamChat({ question: 'q', signal: controller.signal }))
    controller.abort()

    await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
  })

  it('treats non-JSON data as an error', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(sseResponse(['event: token\ndata: not-json\n\n'])),
    )

    await expect(collect(streamChat({ question: 'q' }))).rejects.toThrow(Error)
  })
})
