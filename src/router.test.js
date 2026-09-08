import { describe, expect, it, vi } from 'vitest'
import { isOwner, safeRedirect } from './auth.js'

describe('route authorization helpers', () => {
  it('accepts only trusted app metadata for owner access', () => {
    expect(isOwner({ app_metadata: { role: 'owner' } })).toBe(true)
    expect(isOwner({ user_metadata: { role: 'owner' } })).toBe(false)
  })
  it('rejects external and malformed redirects', () => {
    expect(safeRedirect('/quant/stocks/600036')).toBe('/quant/stocks/600036')
    expect(safeRedirect('//evil.example')).toBe('/')
    expect(safeRedirect('https://evil.example')).toBe('/')
  })
})

import { createMemoryHistory } from 'vue-router'
import { createAppRouter } from './router.js'

it('redirects guests and denies non-owner access while preserving stock deep links', async () => {
  vi.stubGlobal('scrollTo', vi.fn())
  let user = null
  const client = {
    auth: { getSession: async () => ({ data: { session: user ? { user } : null } }) },
  }
  const router = createAppRouter(createMemoryHistory(), client)
  await router.push('/accounting')
  expect(router.currentRoute.value.name).toBe('auth')
  expect(router.currentRoute.value.query.redirect).toBe('/accounting')
  user = { id: 'A', app_metadata: {} }
  await router.push('/private-library')
  expect(router.currentRoute.value.name).toBe('home')
  await router.push('/quant/stocks/600036')
  expect(router.currentRoute.value.name).toBe('quant-stock')
  expect(router.currentRoute.value.params.symbol).toBe('600036')
  user.app_metadata.role = 'owner'
  await router.push('/analytics')
  expect(router.currentRoute.value.name).toBe('analytics')
})
