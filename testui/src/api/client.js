const BASE_URL = '/api'

/**
 * 서버가 오류로 응답했다. 요청 본문(비밀번호, 키)은 담지 않는다.
 * `code`는 서버가 `detail: { code, message }` 로 준 값이고, 그렇지 않으면 null 이다.
 */
export class ApiError extends Error {
  constructor(status, code, message) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

let unauthorizedHandler = null

// 401 을 받으면 호출된다. api 계층이 스토어와 라우터를 import 하지 않도록 바깥에서 등록한다.
export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler
}

async function toApiError(response) {
  const fallback = `Request failed: ${response.status} ${response.statusText}`.trim()
  let code = null
  let message = fallback

  try {
    const body = await response.json()
    const detail = body?.detail
    // FastAPI 기본 422 는 detail 이 배열이라 서버가 정한 문구가 아니다.
    if (detail && typeof detail === 'object' && !Array.isArray(detail)) {
      if (typeof detail.code === 'string') code = detail.code
      if (typeof detail.message === 'string' && detail.message) message = detail.message
    }
  } catch {
    // 본문이 없거나 JSON 이 아니면 기본 문구를 쓴다.
  }

  return new ApiError(response.status, code, message)
}

async function send(path, options, accept) {
  const { skipAuthRedirect = false, ...fetchOptions } = options

  const response = await fetch(`${BASE_URL}${path}`, {
    ...fetchOptions,
    headers: {
      Accept: accept,
      ...fetchOptions.headers,
    },
  })

  if (!response.ok) {
    const error = await toApiError(response)
    if (response.status === 401 && !skipAuthRedirect && unauthorizedHandler) {
      unauthorizedHandler()
    }
    throw error
  }

  return response
}

export async function request(path, options = {}) {
  const response = await send(path, options, 'application/json')

  if (response.status === 204) return null
  return response.json()
}

export async function requestStream(path, options = {}) {
  return send(path, options, 'text/event-stream')
}
