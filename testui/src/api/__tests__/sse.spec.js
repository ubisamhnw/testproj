import { describe, expect, it } from 'vitest'

import { parseSseStream } from '../sse'

function streamOf(chunks) {
  const encoder = new TextEncoder()
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(typeof chunk === 'string' ? encoder.encode(chunk) : chunk)
      }
      controller.close()
    },
  })
}

async function collect(body) {
  const events = []
  for await (const event of parseSseStream(body)) {
    events.push(event)
  }
  return events
}

describe('parseSseStream', () => {
  it('parses event/data blocks in order', async () => {
    const body = streamOf([
      'event: start\ndata: {"conversation_id":"c1"}\n\n',
      'event: token\ndata: {"text":"hi"}\n\n',
      'event: done\ndata: {}\n\n',
    ])

    expect(await collect(body)).toEqual([
      { event: 'start', data: '{"conversation_id":"c1"}' },
      { event: 'token', data: '{"text":"hi"}' },
      { event: 'done', data: '{}' },
    ])
  })

  it('joins an event that is split in the middle across chunks', async () => {
    const body = streamOf(['event: tok', 'en\ndata: {"te', 'xt":"a"}\n', '\nevent: done\ndata: {}\n\n'])

    expect(await collect(body)).toEqual([
      { event: 'token', data: '{"text":"a"}' },
      { event: 'done', data: '{}' },
    ])
  })

  it('does not corrupt multibyte characters split at a chunk boundary', async () => {
    const bytes = new TextEncoder().encode('event: token\ndata: {"text":"안녕"}\n\n')
    const cut = bytes.indexOf(0xec) + 1 // 첫 한글 문자(3바이트)의 중간
    const body = streamOf([bytes.slice(0, cut), bytes.slice(cut)])

    expect(await collect(body)).toEqual([{ event: 'token', data: '{"text":"안녕"}' }])
  })

  it('joins multi-line data with a newline', async () => {
    const body = streamOf(['event: token\ndata: line1\ndata: line2\n\n'])

    expect(await collect(body)).toEqual([{ event: 'token', data: 'line1\nline2' }])
  })

  it('emits a complete event even when the stream ends without a trailing blank line', async () => {
    const body = streamOf(['event: done\ndata: {}\n'])

    expect(await collect(body)).toEqual([{ event: 'done', data: '{}' }])
  })

  it('handles CRLF line endings', async () => {
    const body = streamOf(['event: token\r\ndata: x\r\n\r\n'])

    expect(await collect(body)).toEqual([{ event: 'token', data: 'x' }])
  })
})
