import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError, request, requestStream, setUnauthorizedHandler } from '../client'

function jsonResponse(status, body, extra = {}) {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
    ...extra,
  })
}

describe('api client', () => {
  let unauthorized

  beforeEach(() => {
    unauthorized = vi.fn()
    setUnauthorizedHandler(unauthorized)
  })

  afterEach(() => {
    setUnauthorizedHandler(null)
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  function stubFetch(response) {
    const fetchMock = vi.fn().mockResolvedValue(response)
    vi.stubGlobal('fetch', fetchMock)
    return fetchMock
  }

  it('wraps a {code, message} detail in ApiError', async () => {
    stubFetch(jsonResponse(409, { detail: { code: 'cannot_deactivate', message: '자기 자신' } }))

    const error = await request('/v1/x').catch((e) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(409)
    expect(error.code).toBe('cannot_deactivate')
    expect(error.message).toBe('자기 자신')
  })

  it('falls back to a default message when detail is an array (FastAPI 422)', async () => {
    stubFetch(jsonResponse(422, { detail: [{ type: 'missing', loc: ['body'], msg: 'x' }] }))

    const error = await request('/v1/x').catch((e) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(422)
    expect(error.code).toBeNull()
    expect(error.message).toMatch(/^Request failed: 422/)
  })

  it('falls back when the body is empty or not JSON', async () => {
    stubFetch(new Response('<html>oops</html>', { status: 500 }))
    const html = await request('/v1/x').catch((e) => e)
    expect(html.code).toBeNull()
    expect(html.message).toMatch(/^Request failed: 500/)

    stubFetch(new Response(null, { status: 502 }))
    const empty = await request('/v1/x').catch((e) => e)
    expect(empty.status).toBe(502)
    expect(empty.code).toBeNull()
  })

  it('returns null for 204', async () => {
    stubFetch(new Response(null, { status: 204 }))

    expect(await request('/v1/x', { method: 'POST' })).toBeNull()
  })

  it('returns parsed JSON for 200', async () => {
    stubFetch(jsonResponse(200, { ok: 1 }))

    expect(await request('/v1/x')).toEqual({ ok: 1 })
  })

  it('rethrows network errors as they are (no status)', async () => {
    const networkError = new TypeError('Failed to fetch')
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(networkError))

    const error = await request('/v1/x').catch((e) => e)

    expect(error).toBe(networkError)
    expect(error).not.toBeInstanceOf(ApiError)
  })

  it('calls the unauthorized handler once on 401 and still throws', async () => {
    stubFetch(jsonResponse(401, { detail: { code: 'unauthorized', message: '로그인이 필요합니다.' } }))

    const error = await request('/v1/x').catch((e) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(401)
    expect(unauthorized).toHaveBeenCalledTimes(1)
  })

  it('does not call the unauthorized handler when skipAuthRedirect is set', async () => {
    stubFetch(jsonResponse(401, { detail: { code: 'invalid_credentials', message: 'x' } }))

    const error = await request('/v1/x', { skipAuthRedirect: true }).catch((e) => e)

    expect(error.status).toBe(401)
    expect(unauthorized).not.toHaveBeenCalled()
  })

  it('does not forward skipAuthRedirect to fetch', async () => {
    const fetchMock = stubFetch(jsonResponse(200, {}))

    await request('/v1/x', { skipAuthRedirect: true })

    expect(fetchMock.mock.calls[0][1]).not.toHaveProperty('skipAuthRedirect')
  })

  it('requestStream throws the same ApiError and calls the handler on 401', async () => {
    stubFetch(jsonResponse(409, { detail: { code: 'llm_settings_unusable', message: '다시 저장' } }))
    const conflict = await requestStream('/v1/chat/stream').catch((e) => e)
    expect(conflict).toBeInstanceOf(ApiError)
    expect(conflict.code).toBe('llm_settings_unusable')

    stubFetch(jsonResponse(401, { detail: { code: 'unauthorized', message: 'x' } }))
    const expired = await requestStream('/v1/chat/stream').catch((e) => e)
    expect(expired.status).toBe(401)
    expect(unauthorized).toHaveBeenCalledTimes(1)
  })

  it('never puts the request body (password) in the error or in logs', async () => {
    const log = vi.spyOn(console, 'log').mockImplementation(() => {})
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const err = vi.spyOn(console, 'error').mockImplementation(() => {})
    stubFetch(jsonResponse(401, { detail: { code: 'invalid_credentials', message: '틀림' } }))

    const error = await request('/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username: 'a', password: 'super-secret-pw' }),
      skipAuthRedirect: true,
    }).catch((e) => e)

    expect(JSON.stringify({ message: error.message, code: error.code })).not.toContain(
      'super-secret-pw',
    )
    expect(Object.values(error).join(' ')).not.toContain('super-secret-pw')
    for (const spy of [log, warn, err]) expect(spy).not.toHaveBeenCalled()
  })
})
