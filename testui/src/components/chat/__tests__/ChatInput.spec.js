import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import ChatInput from '../ChatInput.vue'

describe('ChatInput', () => {
  it('emits send with the text on Enter and clears the input', async () => {
    const wrapper = mount(ChatInput)
    const input = wrapper.get('[data-testid="chat-input"]')

    await input.setValue('안녕하세요')
    await input.trigger('keydown', { key: 'Enter' })

    expect(wrapper.emitted('send')).toEqual([['안녕하세요']])
    expect(input.element.value).toBe('')
  })

  it('emits send when the send button is clicked', async () => {
    const wrapper = mount(ChatInput)

    await wrapper.get('[data-testid="chat-input"]').setValue('질문')
    await wrapper.get('[data-testid="chat-send"]').trigger('click')

    expect(wrapper.emitted('send')).toEqual([['질문']])
  })

  it('does not send on Shift+Enter and keeps the text', async () => {
    const wrapper = mount(ChatInput)
    const input = wrapper.get('[data-testid="chat-input"]')

    await input.setValue('줄1')
    await input.trigger('keydown', { key: 'Enter', shiftKey: true })

    expect(wrapper.emitted('send')).toBeUndefined()
    expect(input.element.value).toBe('줄1')
  })

  it('does not send blank text', async () => {
    const wrapper = mount(ChatInput)
    const input = wrapper.get('[data-testid="chat-input"]')

    await input.setValue('   ')
    await input.trigger('keydown', { key: 'Enter' })
    await wrapper.get('[data-testid="chat-send"]').trigger('click')

    expect(wrapper.emitted('send')).toBeUndefined()
  })

  it('does not send while an IME composition is in progress', async () => {
    const wrapper = mount(ChatInput)
    const input = wrapper.get('[data-testid="chat-input"]')

    await input.setValue('한')
    await input.trigger('keydown', { key: 'Enter', isComposing: true })

    expect(wrapper.emitted('send')).toBeUndefined()
  })

  it('disables sending and shows the stop button while streaming', async () => {
    const wrapper = mount(ChatInput, { props: { streaming: true } })

    expect(wrapper.find('[data-testid="chat-send"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="chat-stop"]').exists()).toBe(true)

    await wrapper.get('[data-testid="chat-input"]').setValue('다음 질문')
    await wrapper.get('[data-testid="chat-input"]').trigger('keydown', { key: 'Enter' })

    expect(wrapper.emitted('send')).toBeUndefined()
  })

  it('emits stop when the stop button is clicked', async () => {
    const wrapper = mount(ChatInput, { props: { streaming: true } })

    await wrapper.get('[data-testid="chat-stop"]').trigger('click')

    expect(wrapper.emitted('stop')).toHaveLength(1)
  })

  it('shows the send button and hides the stop button when idle', () => {
    const wrapper = mount(ChatInput)

    expect(wrapper.find('[data-testid="chat-send"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="chat-stop"]').exists()).toBe(false)
  })
})
