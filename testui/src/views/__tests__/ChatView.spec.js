import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'

import * as authApi from '@/api/auth'
import { streamChat } from '@/api/chat'
import { ApiError } from '@/api/client'
import App from '@/App.vue'
import { createAppRouter } from '@/router'
import { useAuthStore } from '@/stores/auth'
import ChatView from '../ChatView.vue'

vi.mock('@/api/chat', () => ({
  streamChat: vi.fn(),
}))

vi.mock('@/api/auth', () => ({
  login: vi.fn(),
  logout: vi.fn(),
  getMe: vi.fn(),
  changePassword: vi.fn(),
}))

// App 은 로그인 상태에 따라 내비게이션을 그린다. 이 파일의 App 테스트는 로그인한 사용자를 전제로 한다.
async function mountApp(router) {
  const pinia = createPinia()
  setActivePinia(pinia)
  authApi.getMe.mockResolvedValue({ username: 'alice', role: 'user', must_change_password: false })
  const wrapper = mount(App, { global: { plugins: [pinia, router] } })
  await flushPromises()
  return wrapper
}

// api/health는 App 렌더링과 무관하지만 HomeView 경로를 거치지 않도록 라우터를 단순하게 둔다.
function createTestRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div data-testid="home" />' } },
      { path: '/chat', component: ChatView },
    ],
  })
}

function scriptedStream(events) {
  return async function* () {
    for (const [event, data] of events) yield { event, data }
  }
}

function hangingStream() {
  return ({ signal }) => ({
    [Symbol.asyncIterator]() {
      return {
        next: () =>
          new Promise((resolve, reject) => {
            signal.addEventListener(
              'abort',
              () => reject(new DOMException('Aborted', 'AbortError')),
              { once: true },
            )
          }),
      }
    },
  })
}

const answer = [
  ['start', { conversation_id: 'c1' }],
  ['sources', { sources: [{ id: 'd1', title: '문서1', snippet: '발췌1' }] }],
  ['token', { text: '안녕' }],
  ['done', {}],
]

async function ask(wrapper, question) {
  const input = wrapper.get('[data-testid="chat-input"]')
  await input.setValue(question)
  await input.trigger('keydown', { key: 'Enter' })
  await flushPromises()
}

describe('ChatView', () => {
  beforeEach(() => {
    vi.mocked(streamChat).mockReset()
  })

  it('reflects stream events in the bubbles and shows the sources', async () => {
    vi.mocked(streamChat).mockImplementation(scriptedStream(answer))
    const wrapper = mount(ChatView)

    await ask(wrapper, '질문')

    expect(wrapper.get('[data-testid="chat-message-user"]').text()).toContain('질문')
    expect(wrapper.get('[data-testid="chat-message-assistant"]').text()).toContain('안녕')
    expect(wrapper.get('[data-testid="chat-sources"]').text()).toContain('문서1')
    expect(wrapper.get('[data-testid="chat-sources"]').text()).toContain('발췌1')
    expect(wrapper.find('[data-testid="chat-streaming"]').exists()).toBe(false)
  })

  it('clears the conversation when "새 대화" is selected', async () => {
    vi.mocked(streamChat).mockImplementation(scriptedStream(answer))
    const wrapper = mount(ChatView)

    await ask(wrapper, '질문')
    expect(wrapper.find('[data-testid="chat-message-user"]').exists()).toBe(true)

    await wrapper.get('[data-testid="chat-new"]').trigger('click')

    expect(wrapper.find('[data-testid="chat-message-user"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="chat-message-assistant"]').exists()).toBe(false)

    await ask(wrapper, '다음 질문')
    expect(vi.mocked(streamChat).mock.calls.at(-1)[0].conversationId).toBeUndefined()
  })

  it('aborts the in-flight request when unmounted', async () => {
    vi.mocked(streamChat).mockImplementation(hangingStream())
    const wrapper = mount(ChatView)

    await ask(wrapper, '질문')
    const { signal } = vi.mocked(streamChat).mock.calls[0][0]
    expect(signal.aborted).toBe(false)

    wrapper.unmount()

    expect(signal.aborted).toBe(true)
  })

  it('aborts the in-flight request when navigating away from /chat', async () => {
    vi.mocked(streamChat).mockImplementation(hangingStream())
    const router = createTestRouter()
    router.push('/chat')
    await router.isReady()
    const wrapper = await mountApp(router)

    await ask(wrapper, '질문')
    const { signal } = vi.mocked(streamChat).mock.calls[0][0]

    await router.push('/')
    await flushPromises()

    expect(signal.aborted).toBe(true)
  })

  it('the navigation chatbot link in App points to /chat', async () => {
    const router = createTestRouter()
    router.push('/')
    await router.isReady()
    const wrapper = await mountApp(router)

    const hrefs = wrapper.findAll('nav a').map((a) => a.attributes('href'))
    expect(hrefs).toContain('/chat')
  })
})

describe('ChatView with the real router and guard', () => {
  beforeEach(() => {
    vi.mocked(streamChat).mockReset()
    authApi.getMe.mockReset()
    authApi.logout.mockReset()
    authApi.login.mockReset()
  })

  async function mountReal(user) {
    const pinia = createPinia()
    setActivePinia(pinia)
    if (user) authApi.getMe.mockResolvedValue(user)
    else authApi.getMe.mockRejectedValue(new ApiError(401, 'unauthorized', 'x'))
    const router = createAppRouter(createMemoryHistory())
    await router.push('/chat')
    await router.isReady()
    const wrapper = mount(App, { global: { plugins: [pinia, router] } })
    await flushPromises()
    return { wrapper, router }
  }

  const ALICE = { username: 'alice', role: 'user', must_change_password: false }
  const BOB = { username: 'bob', role: 'user', must_change_password: false }

  it('opens /chat with the input for a logged-in user', async () => {
    const { wrapper, router } = await mountReal(ALICE)

    expect(router.currentRoute.value.name).toBe('chat')
    expect(wrapper.find('[data-testid="chat-input"]').exists()).toBe(true)
  })

  it('sends a logged-out user to /login and never shows the chat input', async () => {
    const { wrapper, router } = await mountReal(null)

    expect(router.currentRoute.value.name).toBe('login')
    expect(wrapper.find('[data-testid="chat-input"]').exists()).toBe(false)
    expect(streamChat).not.toHaveBeenCalled()
  })

  it('logging out aborts the stream and the next user does not see the old conversation', async () => {
    vi.mocked(streamChat).mockImplementation(hangingStream())
    authApi.logout.mockResolvedValue(null)
    const { wrapper, router } = await mountReal(ALICE)

    await ask(wrapper, 'alice 의 비밀 질문')
    const { signal } = vi.mocked(streamChat).mock.calls[0][0]
    expect(wrapper.text()).toContain('alice 의 비밀 질문')

    await wrapper.get('[data-testid="nav-logout"]').trigger('click')
    await vi.waitFor(() => expect(router.currentRoute.value.name).toBe('login'))
    await flushPromises()

    expect(signal.aborted).toBe(true)
    expect(wrapper.text()).not.toContain('alice 의 비밀 질문')

    // 다른 사용자가 같은 브라우저에서 로그인해 채팅 화면을 연다.
    authApi.login.mockResolvedValue(BOB)
    await useAuthStore().login('bob', 'pw')
    await router.push('/chat')
    await flushPromises()

    expect(router.currentRoute.value.name).toBe('chat')
    expect(wrapper.text()).not.toContain('alice 의 비밀 질문')
    expect(wrapper.find('[data-testid="chat-message-user"]').exists()).toBe(false)
  })

  it('a 401 from the stream start sends the user to /login without a connection error', async () => {
    vi.mocked(streamChat).mockImplementation(() => ({
      [Symbol.asyncIterator]() {
        return {
          next: async () => {
            // 실제로는 client.js 가 401 핸들러(스토어)를 먼저 부르고 예외를 던진다.
            useAuthStore().handleUnauthorized()
            throw new ApiError(401, 'unauthorized', '로그인이 필요합니다.')
          },
        }
      },
    }))
    const { wrapper, router } = await mountReal(ALICE)
    router.beforeEach((to) => {
      // main.js 의 연결을 흉내 낸다: 로그아웃 상태가 되면 로그인 화면으로 보낸다.
      if (to.name === 'chat' && !useAuthStore().isAuthenticated) return { name: 'login' }
      return true
    })

    await ask(wrapper, '질문')
    await router.push('/chat').catch(() => {})
    await flushPromises()

    expect(useAuthStore().status).toBe('anonymous')
    expect(useAuthStore().expiredNotice).toBe(true)
    expect(wrapper.text()).not.toContain('서버에 연결할 수 없습니다')
  })
})
