import { mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import App from './App.vue'
import Home from './Home.vue'

vi.mock('./supabase.js', () => ({
  supabase: {
    auth: {
      getSession: () => new Promise(() => {}),
      onAuthStateChange: () => ({ data: { subscription: { unsubscribe() {} } } }),
    },
  },
}))
vi.mock('./services/siteFeatures.js', () => ({
  refreshSiteFeatures: () => new Promise(() => {}),
  siteFeatures: {},
}))

it('renders the public homepage before auth and site configuration resolve', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', name: 'home', component: Home }],
  })
  await router.push('/')
  const wrapper = mount(App, { global: { plugins: [router] } })
  expect(wrapper.find('.hero').exists()).toBe(true)
  expect(wrapper.find('.loading-screen').exists()).toBe(false)
  wrapper.unmount()
})
