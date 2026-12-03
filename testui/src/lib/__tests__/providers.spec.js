import { describe, expect, it } from 'vitest'

import { describeProvider } from '../providers'

function provider(overrides = {}) {
  return {
    id: 'x',
    display_name: 'X',
    api_key: 'none',
    base_url: 'none',
    base_url_hint: null,
    ...overrides,
  }
}

describe('describeProvider', () => {
  it('hides the key input when the key is not used (none)', () => {
    const d = describeProvider(provider({ api_key: 'none' }))

    expect(d.showKey).toBe(false)
    expect(d.keyRequired).toBe(false)
  })

  it('shows an optional key input that is not required', () => {
    const d = describeProvider(provider({ api_key: 'optional' }))

    expect(d.showKey).toBe(true)
    expect(d.keyRequired).toBe(false)
  })

  it('shows a required key input', () => {
    const d = describeProvider(provider({ api_key: 'required' }))

    expect(d.showKey).toBe(true)
    expect(d.keyRequired).toBe(true)
  })

  it('shows the address input and hint when the address is required', () => {
    const d = describeProvider(provider({ base_url: 'required', base_url_hint: '예: http://x/v1' }))

    expect(d.showBaseUrl).toBe(true)
    expect(d.baseUrlRequired).toBe(true)
    expect(d.baseUrlHint).toBe('예: http://x/v1')
  })

  it.each(['fixed', 'none'])('hides the address input when the address is %s', (requirement) => {
    const d = describeProvider(provider({ base_url: requirement }))

    expect(d.showBaseUrl).toBe(false)
    expect(d.baseUrlRequired).toBe(false)
  })

  it('has no hint when the server sent none', () => {
    expect(describeProvider(provider({ base_url: 'required' })).baseUrlHint).toBeNull()
  })

  it('computes the same way for an id and a combination it has never seen', () => {
    const d = describeProvider(
      provider({ id: 'brand-new', api_key: 'required', base_url: 'required', base_url_hint: 'h' }),
    )

    expect(d).toEqual({
      showKey: true,
      keyRequired: true,
      showBaseUrl: true,
      baseUrlRequired: true,
      baseUrlHint: 'h',
    })
  })

  it('does not branch on the provider id', () => {
    const a = describeProvider(provider({ id: 'aaa', api_key: 'optional', base_url: 'fixed' }))
    const b = describeProvider(provider({ id: 'zzz', api_key: 'optional', base_url: 'fixed' }))

    expect(a).toEqual(b)
  })

  it('returns a safe empty description when no provider is selected', () => {
    expect(describeProvider(null)).toEqual({
      showKey: false,
      keyRequired: false,
      showBaseUrl: false,
      baseUrlRequired: false,
      baseUrlHint: null,
    })
  })
})
