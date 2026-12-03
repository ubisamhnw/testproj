import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import ChatSources from '../ChatSources.vue'

describe('ChatSources', () => {
  it('shows the title and snippet of every source', () => {
    const wrapper = mount(ChatSources, {
      props: {
        sources: [
          { id: 'd1', title: '문서1', snippet: '발췌1' },
          { id: 'd2', title: '문서2', snippet: '발췌2' },
        ],
      },
    })

    const root = wrapper.get('[data-testid="chat-sources"]')
    expect(root.text()).toContain('문서1')
    expect(root.text()).toContain('발췌1')
    expect(root.text()).toContain('문서2')
    expect(root.text()).toContain('발췌2')
    expect(root.findAll('li')).toHaveLength(2)
  })

  it('renders nothing for an empty list', () => {
    const wrapper = mount(ChatSources, { props: { sources: [] } })

    expect(wrapper.find('[data-testid="chat-sources"]').exists()).toBe(false)
    expect(wrapper.html()).toBe('<!--v-if-->')
  })

  it('does not interpret source text as HTML', () => {
    const wrapper = mount(ChatSources, {
      props: { sources: [{ id: 'd1', title: '<i>t</i>', snippet: '<script>x</script>' }] },
    })

    expect(wrapper.text()).toContain('<i>t</i>')
    expect(wrapper.find('i').exists()).toBe(false)
    expect(wrapper.find('script').exists()).toBe(false)
  })
})
