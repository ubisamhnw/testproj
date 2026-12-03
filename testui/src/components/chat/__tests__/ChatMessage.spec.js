import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'

import ChatMessage from '../ChatMessage.vue'

function message(overrides = {}) {
  return { id: 1, role: 'assistant', text: '', status: 'done', sources: [], ...overrides }
}

describe('ChatMessage', () => {
  it('renders a user message with the user test id', () => {
    const wrapper = mount(ChatMessage, { props: { message: message({ role: 'user', text: '질문' }) } })

    expect(wrapper.find('[data-testid="chat-message-user"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="chat-message-assistant"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('질문')
  })

  it('renders an assistant message with the assistant test id', () => {
    const wrapper = mount(ChatMessage, { props: { message: message({ text: '답변' }) } })

    expect(wrapper.find('[data-testid="chat-message-assistant"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="chat-message-user"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('답변')
  })

  it('shows the streaming indicator only while streaming', () => {
    const streaming = mount(ChatMessage, { props: { message: message({ status: 'streaming' }) } })
    const done = mount(ChatMessage, { props: { message: message({ status: 'done' }) } })

    expect(streaming.find('[data-testid="chat-streaming"]').exists()).toBe(true)
    expect(done.find('[data-testid="chat-streaming"]').exists()).toBe(false)
  })

  it('shows the error notice and a retry button on error, and emits retry', async () => {
    const wrapper = mount(ChatMessage, {
      props: { message: message({ id: 7, status: 'error', errorMessage: '서버에 연결할 수 없습니다.' }) },
    })

    expect(wrapper.get('[data-testid="chat-error"]').text()).toContain('서버에 연결할 수 없습니다.')

    await wrapper.get('[data-testid="chat-retry"]').trigger('click')

    expect(wrapper.emitted('retry')).toEqual([[7]])
  })

  it('does not show error UI when the message is fine', () => {
    const wrapper = mount(ChatMessage, { props: { message: message() } })

    expect(wrapper.find('[data-testid="chat-error"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="chat-retry"]').exists()).toBe(false)
  })

  it('does not interpret text as HTML', () => {
    const wrapper = mount(ChatMessage, { props: { message: message({ text: '<b>x</b>' }) } })

    expect(wrapper.text()).toContain('<b>x</b>')
    expect(wrapper.find('b').exists()).toBe(false)
  })

  it('renders sources under an assistant message', () => {
    const wrapper = mount(ChatMessage, {
      props: {
        message: message({ text: '답변', sources: [{ id: 'd1', title: '문서1', snippet: '발췌1' }] }),
      },
    })

    expect(wrapper.find('[data-testid="chat-sources"]').exists()).toBe(true)
  })

  describe('error action link', () => {
    function errorMessage(overrides = {}) {
      return message({
        status: 'error',
        errorMessage: '설정에서 API 키를 확인해 주세요.',
        errorAction: 'settings',
        ...overrides,
      })
    }

    function mountWithRouter(props) {
      const router = createRouter({
        history: createMemoryHistory(),
        routes: [
          { path: '/', component: { template: '<div />' } },
          { path: '/settings', component: { template: '<div />' } },
        ],
      })
      return mount(ChatMessage, { props, global: { plugins: [router] } })
    }

    it('shows a link to /settings when the error action is settings', () => {
      const wrapper = mountWithRouter({ message: errorMessage() })

      const link = wrapper.get('[data-testid="chat-error-settings"]')
      expect(link.attributes('href')).toBe('/settings')
    })

    it('shows no link for an error without an action', () => {
      const wrapper = mountWithRouter({ message: errorMessage({ errorAction: null }) })

      expect(wrapper.find('[data-testid="chat-error-settings"]').exists()).toBe(false)
      expect(wrapper.find('[data-testid="chat-retry"]').exists()).toBe(true)
    })

    it('keeps the retry action next to the link', () => {
      const wrapper = mountWithRouter({ message: errorMessage() })

      expect(wrapper.find('[data-testid="chat-retry"]').exists()).toBe(true)
    })

    it('prints the server message as text, never as HTML', () => {
      const wrapper = mountWithRouter({
        message: errorMessage({ errorMessage: '<img src=x onerror=alert(1)>', errorAction: null }),
      })

      expect(wrapper.get('[data-testid="chat-error"]').text()).toContain('<img src=x')
      expect(wrapper.find('img').exists()).toBe(false)
    })
  })
})
