import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import { writePersonal } from '../services/personalCache.js'

const control = vi.hoisted(() => ({ requests: [] }))
vi.mock('../services/tradeJournal.js', async (importOriginal) => ({
  ...(await importOriginal()),
  syncJournal: vi.fn((client, user) =>
    user
      ? new Promise((resolve) => control.requests.push({ user, resolve }))
      : Promise.resolve({ rows: [], cloudAvailable: false, error: '' }),
  ),
}))
import TradeJournal from './TradeJournal.vue'

beforeEach(() => {
  const values = new Map()
  vi.stubGlobal('localStorage', {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
  })
  control.requests = []
})

it('clears account A immediately, rejects its late response and clears account B on logout', async () => {
  const a = { id: 'A' },
    b = { id: 'B' }
  writePersonal('journal', a, [
    {
      id: 'a',
      symbol: '600036',
      name: 'A记录',
      price: 10,
      shares: 100,
      trade_date: '2026-09-01',
      side: 'buy',
    },
  ])
  const wrapper = mount(TradeJournal, { props: { user: a } })
  await wrapper.vm.$nextTick()
  expect(wrapper.text()).toContain('A记录')
  await wrapper.setProps({ user: b })
  expect(wrapper.text()).not.toContain('A记录')
  control.requests[0].resolve({ rows: [{ name: 'A迟到记录' }], cloudAvailable: true, error: '' })
  await flushPromises()
  expect(wrapper.text()).not.toContain('A迟到记录')
  control.requests[1].resolve({
    rows: [{ id: 'b', name: 'B记录', price: 10, shares: 100, symbol: '600036', side: 'buy' }],
    cloudAvailable: true,
    error: '',
  })
  await flushPromises()
  expect(wrapper.text()).toContain('B记录')
  await wrapper.setProps({ user: null })
  await flushPromises()
  expect(wrapper.text()).not.toContain('B记录')
  wrapper.unmount()
})
