import { mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import PaperPortfolio from './PaperPortfolio.vue'

it('shows waiting state for old snapshots and demo without writing local trades', () => {
  const setItem = vi.fn()
  vi.stubGlobal('localStorage', { getItem: () => null, setItem })
  const wrapper = mount(PaperPortfolio)
  expect(wrapper.text()).toContain('待生成')
  wrapper.unmount()
  const demo = mount(PaperPortfolio, { props: { demo: true } })
  expect(demo.text()).toContain('演示模式不生成')
  expect(setItem).not.toHaveBeenCalled()
  demo.unmount()
})

it('renders official dated valuation, paused reason and legacy records separately', async () => {
  vi.stubGlobal('localStorage', {
    getItem: () =>
      JSON.stringify({
        operations: [
          { date: '2026-08-01', action: '模拟买入', name: '旧股票', shares: 100, price: 10 },
        ],
      }),
  })
  const wrapper = mount(PaperPortfolio, {
    props: {
      account: {
        status: 'paused',
        message: '缺少行情',
        asOfDate: '2026-09-01',
        value: 100000,
        cash: 100000,
        initialCash: 100000,
        positions: [],
        operations: [],
      },
    },
  })
  await wrapper.vm.$nextTick()
  expect(wrapper.text()).toContain('缺少行情')
  expect(wrapper.text()).toContain('2026-09-01')
  expect(wrapper.text()).toContain('旧股票')
  wrapper.unmount()
})
