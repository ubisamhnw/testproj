import { ref } from 'vue'

import { streamChat } from '@/api/chat'
import { ApiError } from '@/api/client'

const ERROR_MESSAGE_SERVER = '답변을 생성하는 중 문제가 발생했습니다. 다시 시도해 주세요.'
const ERROR_MESSAGE_NETWORK = '서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.'
const ERROR_MESSAGE_AUTH_KEY = 'LLM 설정에서 API 키를 확인해 주세요. 제공자가 키를 거부했습니다.'
const ERROR_MESSAGE_SETTINGS_UNUSABLE =
  '저장된 LLM 설정을 사용할 수 없습니다. 설정을 다시 확인해 저장해 주세요.'
const ERROR_MESSAGE_REQUEST = '요청을 처리하지 못했습니다. 다시 시도해 주세요.'

// 스트림이 `error` 이벤트로 끝났을 때의 안내. `llm_error` 만 서버 문구(시간 초과, 연결 실패 등을 구분해 준다)를 그대로 쓴다.
// 서버 문구는 키와 주소를 담지 않는 고정 문구이며, 화면은 텍스트로만 출력한다.
function guidanceForErrorEvent(data) {
  if (data?.code === 'llm_auth_error') {
    return { message: ERROR_MESSAGE_AUTH_KEY, action: 'settings' }
  }
  if (data?.code === 'llm_error' && typeof data.message === 'string' && data.message.trim()) {
    return { message: data.message, action: null }
  }
  return { message: ERROR_MESSAGE_SERVER, action: null }
}

// 스트림을 시작하기 전에 받은 오류 응답(또는 네트워크 오류)의 안내.
// 401 은 인증 스토어가 로그인 화면으로 보내므로 여기서는 연결 실패로 보이지 않게만 한다.
function guidanceForFailure(error) {
  if (error instanceof ApiError) {
    if (error.status === 409 && error.code === 'llm_settings_unusable') {
      return { message: ERROR_MESSAGE_SETTINGS_UNUSABLE, action: 'settings' }
    }
    return { message: ERROR_MESSAGE_REQUEST, action: null }
  }
  return { message: ERROR_MESSAGE_NETWORK, action: null }
}

export function useChat() {
  const messages = ref([])
  const conversationId = ref(null)
  const isStreaming = ref(false)

  let nextId = 1
  let controller = null

  function addMessage(message) {
    messages.value.push({ id: nextId++, ...message })
    // 반응형 프록시를 돌려받아야 이후 변경이 화면에 반영된다.
    return messages.value[messages.value.length - 1]
  }

  async function run(assistant, question) {
    controller = new AbortController()
    const { signal } = controller
    isStreaming.value = true

    try {
      const stream = streamChat({
        question,
        conversationId: conversationId.value ?? undefined,
        signal,
      })

      for await (const { event, data } of stream) {
        if (event === 'start') {
          conversationId.value = data.conversation_id ?? conversationId.value
        } else if (event === 'sources') {
          assistant.sources = data.sources ?? []
        } else if (event === 'token') {
          assistant.text += data.text ?? ''
        } else if (event === 'done') {
          assistant.status = 'done'
          return
        } else if (event === 'error') {
          const guidance = guidanceForErrorEvent(data)
          assistant.status = 'error'
          assistant.errorMessage = guidance.message
          assistant.errorAction = guidance.action
          return
        }
      }

      // done/error 없이 스트림이 끝난 경우는 비정상 종료로 본다.
      if (assistant.status === 'streaming') {
        assistant.status = 'error'
        assistant.errorMessage = ERROR_MESSAGE_SERVER
      }
    } catch (error) {
      if (error?.name === 'AbortError') {
        assistant.status = 'aborted'
      } else {
        const guidance = guidanceForFailure(error)
        assistant.status = 'error'
        assistant.errorMessage = guidance.message
        assistant.errorAction = guidance.action
      }
    } finally {
      isStreaming.value = false
      controller = null
    }
  }

  async function send(question) {
    const text = (question ?? '').trim()
    if (!text || isStreaming.value) return

    addMessage({ role: 'user', text })
    const assistant = addMessage({
      role: 'assistant',
      text: '',
      status: 'streaming',
      sources: [],
      errorMessage: null,
      errorAction: null,
      question: text,
    })

    await run(assistant, text)
  }

  async function retry(messageId) {
    if (isStreaming.value) return

    const assistant = messages.value.find((m) => m.id === messageId && m.role === 'assistant')
    if (!assistant || !assistant.question) return

    assistant.text = ''
    assistant.sources = []
    assistant.errorMessage = null
    assistant.errorAction = null
    assistant.status = 'streaming'

    await run(assistant, assistant.question)
  }

  function stop() {
    controller?.abort()
  }

  function reset() {
    stop()
    messages.value = []
    conversationId.value = null
  }

  return { messages, conversationId, isStreaming, send, stop, retry, reset }
}
