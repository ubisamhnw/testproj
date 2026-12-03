import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'

import { streamChat } from '@/api/chat'
import { ApiError } from '@/api/client'
import { useChat } from '../useChat'

vi.mock('@/api/chat', () => ({
  streamChat: vi.fn(),
}))

// 테스트가 이벤트를 직접 밀어 넣고 끝낼 수 있는 가짜 스트림.
function controlledStream() {
  const queue = []
  let wake = null
  let finished = false
  let failure = null

  const notify = () => {
    if (wake) {
      const resolve = wake
      wake = null
      resolve()
    }
  }

  async function* generate({ signal } = {}) {
    while (true) {
      if (signal?.aborted) throw new DOMException('Aborted', 'AbortError')
      if (queue.length) {
        yield queue.shift()
        continue
      }
      if (failure) throw failure
      if (finished) return
      await new Promise((resolve) => {
        wake = resolve
        signal?.addEventListener('abort', notify, { once: true })
      })
    }
  }

  return {
    generate,
    push(event, data = {}) {
      queue.push({ event, data })
      notify()
    },
    end() {
      finished = true
      notify()
    },
    fail(error) {
      failure = error
      notify()
    },
  }
}

function useScriptedStream(events) {
  const stream = controlledStream()
  for (const [event, data] of events) stream.push(event, data)
  stream.end()
  vi.mocked(streamChat).mockImplementationOnce((args) => stream.generate(args))
  return stream
}

function useControlledStream() {
  const stream = controlledStream()
  vi.mocked(streamChat).mockImplementationOnce((args) => stream.generate(args))
  return stream
}

const fullAnswer = [
  ['start', { conversation_id: 'c1' }],
  ['sources', { sources: [{ id: 'd1', title: '문서1', snippet: '발췌' }] }],
  ['token', { text: '안' }],
  ['token', { text: '녕' }],
  ['done', {}],
]

describe('useChat', () => {
  beforeEach(() => {
    vi.mocked(streamChat).mockReset()
  })

  it('send adds a user message and a streaming assistant message', async () => {
    useControlledStream()
    const chat = useChat()

    chat.send('질문')
    await flushPromises()

    expect(chat.messages.value).toHaveLength(2)
    expect(chat.messages.value[0]).toMatchObject({ role: 'user', text: '질문' })
    expect(chat.messages.value[1]).toMatchObject({ role: 'assistant', text: '', status: 'streaming' })
    expect(chat.isStreaming.value).toBe(true)
  })

  it('appends token events to the assistant text', async () => {
    const stream = useControlledStream()
    const chat = useChat()

    chat.send('q')
    stream.push('token', { text: '안' })
    await flushPromises()
    expect(chat.messages.value[1].text).toBe('안')

    stream.push('token', { text: '녕' })
    await flushPromises()
    expect(chat.messages.value[1].text).toBe('안녕')
  })

  it('stores sources events on the assistant message', async () => {
    useScriptedStream(fullAnswer)
    const chat = useChat()

    await chat.send('q')

    expect(chat.messages.value[1].sources).toEqual([{ id: 'd1', title: '문서1', snippet: '발췌' }])
  })

  it('keeps the conversation_id from start and sends it with the next question', async () => {
    useScriptedStream(fullAnswer)
    useScriptedStream(fullAnswer)
    const chat = useChat()

    await chat.send('first')
    expect(chat.conversationId.value).toBe('c1')
    expect(vi.mocked(streamChat).mock.calls[0][0].conversationId).toBeUndefined()

    await chat.send('second')
    expect(vi.mocked(streamChat).mock.calls[1][0].conversationId).toBe('c1')
  })

  it('marks the message done and stops streaming on done', async () => {
    useScriptedStream(fullAnswer)
    const chat = useChat()

    await chat.send('q')

    expect(chat.messages.value[1]).toMatchObject({ text: '안녕', status: 'done' })
    expect(chat.isStreaming.value).toBe(false)
  })

  it('ignores send while streaming', async () => {
    useControlledStream()
    const chat = useChat()

    chat.send('first')
    await flushPromises()
    await chat.send('second')

    expect(streamChat).toHaveBeenCalledTimes(1)
    expect(chat.messages.value).toHaveLength(2)
  })

  it('does not call streamChat for a blank question', async () => {
    const chat = useChat()

    await chat.send('   ')
    await chat.send('')

    expect(streamChat).not.toHaveBeenCalled()
    expect(chat.messages.value).toHaveLength(0)
  })

  it('turns an error event into an error state without leaking server details', async () => {
    useScriptedStream([
      ['start', { conversation_id: 'c1' }],
      ['error', { code: 'llm_failed', message: 'secret internal detail' }],
    ])
    const chat = useChat()

    await chat.send('q')

    const assistant = chat.messages.value[1]
    expect(assistant.status).toBe('error')
    expect(assistant.errorMessage).toBeTruthy()
    expect(assistant.errorMessage).not.toContain('secret internal detail')
    expect(chat.isStreaming.value).toBe(false)
  })

  it('turns a network failure into an error state', async () => {
    const stream = useControlledStream()
    stream.fail(new TypeError('Failed to fetch'))
    const chat = useChat()

    await chat.send('q')

    const assistant = chat.messages.value[1]
    expect(assistant.status).toBe('error')
    expect(assistant.errorMessage).toBeTruthy()
    expect(assistant.errorMessage).not.toContain('Failed to fetch')
    expect(chat.isStreaming.value).toBe(false)
  })

  describe('error guidance by cause', () => {
    async function failWithEvent(code, message = '서버 문구') {
      useScriptedStream([
        ['start', { conversation_id: 'c1' }],
        ['error', { code, message }],
      ])
      const chat = useChat()
      await chat.send('q')
      return chat.messages.value[1]
    }

    async function failBeforeStream(error) {
      const stream = useControlledStream()
      stream.fail(error)
      const chat = useChat()
      await chat.send('q')
      return chat.messages.value[1]
    }

    it('llm_auth_error asks to check the key in settings and links to settings', async () => {
      const assistant = await failWithEvent('llm_auth_error')

      expect(assistant.status).toBe('error')
      expect(assistant.errorMessage).toMatch(/키/)
      expect(assistant.errorMessage).toMatch(/설정/)
      expect(assistant.errorAction).toBe('settings')
    })

    it('llm_error shows the message the server sent as it is', async () => {
      const assistant = await failWithEvent(
        'llm_error',
        'LLM 서버에 연결할 수 없습니다. 설정의 주소와 서버 상태를 확인해 주세요.',
      )

      expect(assistant.errorMessage).toBe(
        'LLM 서버에 연결할 수 없습니다. 설정의 주소와 서버 상태를 확인해 주세요.',
      )
      expect(assistant.errorAction).toBeFalsy()
    })

    it('llm_error without a usable message falls back to the general guidance', async () => {
      const assistant = await failWithEvent('llm_error', '')

      expect(assistant.errorMessage).toBeTruthy()
    })

    it('any other code gets the general guidance, not the server message', async () => {
      const assistant = await failWithEvent('retrieval_error', 'internal detail')

      expect(assistant.errorMessage).toBeTruthy()
      expect(assistant.errorMessage).not.toContain('internal detail')
      expect(assistant.errorAction).toBeFalsy()
    })

    it('409 llm_settings_unusable asks to re-check the settings and links to them', async () => {
      const assistant = await failBeforeStream(
        new ApiError(409, 'llm_settings_unusable', '저장된 LLM 설정을 사용할 수 없습니다.'),
      )

      expect(assistant.status).toBe('error')
      expect(assistant.errorMessage).toMatch(/설정/)
      expect(assistant.errorMessage).toMatch(/다시/)
      expect(assistant.errorAction).toBe('settings')
    })

    it('404 conversation_not_found is a normal error and not a connection failure', async () => {
      const assistant = await failBeforeStream(new ApiError(404, 'conversation_not_found', 'x'))

      expect(assistant.status).toBe('error')
      expect(assistant.errorMessage).not.toMatch(/연결할 수 없/)
    })

    it('401 is not reported as a connection failure', async () => {
      const assistant = await failBeforeStream(new ApiError(401, 'unauthorized', 'x'))

      expect(assistant.status).toBe('error')
      expect(assistant.errorMessage).not.toMatch(/연결할 수 없/)
    })

    it('a network error still shows the connection guidance', async () => {
      const assistant = await failBeforeStream(new TypeError('Failed to fetch'))

      expect(assistant.errorMessage).toMatch(/연결할 수 없/)
      expect(assistant.errorAction).toBeFalsy()
    })

    it('retry clears the previous error action', async () => {
      useScriptedStream([['error', { code: 'llm_auth_error', message: 'x' }]])
      useScriptedStream(fullAnswer)
      const chat = useChat()
      await chat.send('q')
      const failed = chat.messages.value[1]
      expect(failed.errorAction).toBe('settings')

      await chat.retry(failed.id)

      expect(chat.messages.value[1].errorAction).toBeFalsy()
      expect(chat.messages.value[1].status).toBe('done')
    })
  })

  it('retry resends the same question after an error', async () => {
    useScriptedStream([['error', { code: 'x', message: 'y' }]])
    useScriptedStream(fullAnswer)
    const chat = useChat()

    await chat.send('같은 질문')
    const failed = chat.messages.value[1]
    expect(failed.status).toBe('error')

    await chat.retry(failed.id)

    expect(streamChat).toHaveBeenCalledTimes(2)
    expect(vi.mocked(streamChat).mock.calls[1][0].question).toBe('같은 질문')
    expect(chat.messages.value).toHaveLength(2)
    expect(chat.messages.value[1]).toMatchObject({ text: '안녕', status: 'done' })
    expect(chat.messages.value[1].errorMessage).toBeFalsy()
  })

  it('stop aborts the signal, keeps the received text and marks aborted', async () => {
    const stream = useControlledStream()
    const chat = useChat()

    chat.send('q')
    stream.push('token', { text: '안' })
    await flushPromises()

    const { signal } = vi.mocked(streamChat).mock.calls[0][0]
    expect(signal.aborted).toBe(false)

    chat.stop()
    await flushPromises()

    expect(signal.aborted).toBe(true)
    expect(chat.messages.value[1]).toMatchObject({ text: '안', status: 'aborted' })
    expect(chat.isStreaming.value).toBe(false)
  })

  it('can send again after stop', async () => {
    const stream = useControlledStream()
    useScriptedStream(fullAnswer)
    const chat = useChat()

    chat.send('first')
    stream.push('token', { text: '안' })
    await flushPromises()
    chat.stop()
    await flushPromises()

    await chat.send('second')

    expect(streamChat).toHaveBeenCalledTimes(2)
    expect(chat.messages.value.at(-1)).toMatchObject({ text: '안녕', status: 'done' })
  })

  it('reset clears the messages and the conversation_id', async () => {
    useScriptedStream(fullAnswer)
    useScriptedStream(fullAnswer)
    const chat = useChat()

    await chat.send('q')
    chat.reset()

    expect(chat.messages.value).toEqual([])
    expect(chat.conversationId.value).toBeNull()

    await chat.send('q2')
    expect(vi.mocked(streamChat).mock.calls[1][0].conversationId).toBeUndefined()
  })
})
