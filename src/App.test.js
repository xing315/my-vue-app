import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import App from './App.vue'
import Home from './Home.vue'

const { authListener } = vi.hoisted(() => ({ authListener: { callback: null } }))

vi.mock('./supabase.js', () => ({
  supabase: {
    auth: {
      getSession: () => new Promise(() => {}),
      onAuthStateChange: (callback) => {
        authListener.callback = callback
        return { data: { subscription: { unsubscribe() {} } } }
      },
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

it('leaves the login page when a session is established through an auth event', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'home', component: Home },
      { path: '/auth', name: 'auth', component: { template: '<p>登录表单</p>' } },
    ],
  })
  await router.push('/auth?redirect=/auth')
  const wrapper = mount(App, { global: { plugins: [router] } })
  authListener.callback('SIGNED_IN', { user: { id: 'test-user' } })
  await flushPromises()
  expect(router.currentRoute.value.name).toBe('home')
  expect(wrapper.text()).not.toContain('登录表单')
  wrapper.unmount()
})
