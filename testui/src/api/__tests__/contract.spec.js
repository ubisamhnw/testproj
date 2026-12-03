import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { createUser, listUsers, resetUserPassword, setUserActive } from '../admin'
import { changePassword, getMe, login, logout } from '../auth'
import { streamChat } from '../chat'
import { request, requestStream } from '../client'
import { getHealth } from '../health'
import {
  deleteSettings,
  getSettings,
  listModels,
  listProviders,
  saveSettings,
} from '../llm'

vi.mock('../client', () => ({
  request: vi.fn().mockResolvedValue({}),
  requestStream: vi.fn().mockResolvedValue({
    body: new ReadableStream({
      start(controller) {
        controller.close()
      },
    }),
  }),
}))

// new URL('상대경로', import.meta.url) 리터럴은 Vite가 에셋 참조로 변환하므로 path.resolve를 쓴다.
const CONTRACT_PATH = resolve(
  dirname(fileURLToPath(import.meta.url)),
  '../../../../contracts/openapi.json',
)
const contract = JSON.parse(readFileSync(CONTRACT_PATH, 'utf-8'))

// client.js 는 요청 경로 앞에 '/api'를 붙인다.
const API_BASE = '/api'

function isInContract(path, method = 'GET') {
  const operations = contract.paths[path]
  return Boolean(operations && operations[method.toLowerCase()])
}

// 호출한 구체 경로(`/api/v1/admin/users/7/active`)를 계약의 `{user_id}` 형태와 비교한다.
function matchesContract(path, method = 'GET') {
  const wanted = path.split('/')
  return Object.keys(contract.paths).some((template) => {
    const parts = template.split('/')
    if (parts.length !== wanted.length) return false
    const same = parts.every((part, i) => part.startsWith('{') || part === wanted[i])
    return same && Boolean(contract.paths[template][method.toLowerCase()])
  })
}

describe('api contract', () => {
  beforeEach(() => {
    vi.mocked(request).mockClear()
    vi.mocked(requestStream).mockClear()
  })

  it('has a valid OpenAPI 3.x document', () => {
    expect(contract.openapi.startsWith('3.')).toBe(true)
    expect(contract.paths).toBeTypeOf('object')
  })

  it('getHealth calls GET /api/v1/health, which exists in the contract', async () => {
    await getHealth()

    expect(request).toHaveBeenCalledTimes(1)
    const [path, options = {}] = vi.mocked(request).mock.calls[0]
    const method = options.method ?? 'GET'

    expect(isInContract(`${API_BASE}${path}`, method)).toBe(true)
  })

  it('streamChat calls POST /api/v1/chat/stream, which exists in the contract', async () => {
    for await (const _event of streamChat({ question: 'q' })) {
      // 이벤트는 사용하지 않는다. 호출 경로와 메서드만 검증한다.
    }

    expect(requestStream).toHaveBeenCalledTimes(1)
    const [path, options = {}] = vi.mocked(requestStream).mock.calls[0]
    const method = options.method ?? 'GET'

    expect(method).toBe('POST')
    expect(isInContract(`${API_BASE}${path}`, method)).toBe(true)
  })

  describe('auth, admin and llm calls', () => {
    const calls = [
      ['login', () => login('a', 'pw')],
      ['logout', () => logout()],
      ['getMe', () => getMe()],
      ['changePassword', () => changePassword('old-pw', 'new-password')],
      ['listUsers', () => listUsers()],
      ['createUser', () => createUser({ username: 'u', password: 'temp-password', role: 'user' })],
      ['setUserActive', () => setUserActive(7, false)],
      ['resetUserPassword', () => resetUserPassword(7, 'temp-password')],
      ['listProviders', () => listProviders()],
      ['getSettings', () => getSettings()],
      [
        'saveSettings',
        () => saveSettings({ provider: 'p', model: 'm', apiKey: 'k', baseUrl: 'http://x/v1' }),
      ],
      ['deleteSettings', () => deleteSettings()],
      ['listModels', () => listModels({ provider: 'p', apiKey: 'k', baseUrl: 'http://x/v1' })],
    ]

    it.each(calls)('%s calls a method and path that exist in the contract', async (_name, call) => {
      await call()

      expect(request).toHaveBeenCalledTimes(1)
      const [path, options = {}] = vi.mocked(request).mock.calls[0]
      expect(matchesContract(`${API_BASE}${path}`, options.method ?? 'GET')).toBe(true)
    })

    it('login and getMe do not trigger the session-expired redirect', async () => {
      await login('a', 'pw')
      await getMe()

      for (const [, options] of vi.mocked(request).mock.calls) {
        expect(options.skipAuthRedirect).toBe(true)
      }
    })

    it('sends passwords and keys only in the request body, never in the URL', async () => {
      await login('alice', 'pw-secret-1')
      await changePassword('old-secret-2', 'new-secret-3')
      await createUser({ username: 'u', password: 'temp-secret-4', role: 'user' })
      await resetUserPassword(7, 'temp-secret-5')
      await saveSettings({ provider: 'openai', model: 'm', apiKey: 'sk-secret-6' })
      await listModels({ provider: 'openai', apiKey: 'sk-secret-7' })

      for (const [path] of vi.mocked(request).mock.calls) {
        expect(path).not.toMatch(/secret/)
      }
    })

    it('omits api_key from the body when the key is empty or missing', async () => {
      await saveSettings({ provider: 'custom', model: 'm', baseUrl: 'http://x/v1' })
      await saveSettings({ provider: 'custom', model: 'm', apiKey: '', baseUrl: 'http://x/v1' })
      await listModels({ provider: 'custom', baseUrl: 'http://x/v1' })
      await listModels({ provider: 'custom', apiKey: '', baseUrl: 'http://x/v1' })

      for (const [, options] of vi.mocked(request).mock.calls) {
        expect(JSON.parse(options.body)).not.toHaveProperty('api_key')
      }
    })

    it('sends api_key and base_url when given, and omits base_url when absent', async () => {
      await saveSettings({ provider: 'openai', model: 'm', apiKey: 'sk-1' })
      await saveSettings({ provider: 'custom', model: 'm', baseUrl: 'http://x/v1' })

      const [first, second] = vi.mocked(request).mock.calls.map(([, o]) => JSON.parse(o.body))
      expect(first).toEqual({ provider: 'openai', model: 'm', api_key: 'sk-1' })
      expect(second).toEqual({ provider: 'custom', model: 'm', base_url: 'http://x/v1' })
    })
  })

  it('rejects calls that are not defined in the contract', () => {
    expect(isInContract('/api/v1/unknown')).toBe(false)
    expect(isInContract('/api/v1/health', 'POST')).toBe(false)
    expect(isInContract('/api/v1/chat/stream', 'GET')).toBe(false)
  })
})
