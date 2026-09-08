import { createRouter, createWebHistory } from 'vue-router'
import { supabase } from './supabase.js'

import Home from './Home.vue'
import { isOwner } from './auth.js'

export const routes = [
  { path: '/', name: 'home', component: Home, meta: { nav: 'home' } },
  { path: '/blog', name: 'blog', component: () => import('./Blog.vue'), meta: { nav: 'blog' } },
  { path: '/news', name: 'news', component: () => import('./News.vue'), meta: { nav: 'news' } },
  { path: '/quant', name: 'quant', component: () => import('./Quant.vue'), meta: { nav: 'quant' } },
  {
    path: '/quant/stocks/:symbol(\\d{6})',
    name: 'quant-stock',
    component: () => import('./Quant.vue'),
    props: true,
    meta: { nav: 'quant' },
  },
  {
    path: '/members',
    name: 'members',
    component: () => import('./Members.vue'),
    meta: { nav: 'members', requiresAuth: true },
  },
  {
    path: '/analytics',
    name: 'analytics',
    component: () => import('./Analytics.vue'),
    meta: { nav: 'analytics', requiresAuth: true, ownerOnly: true },
  },
  {
    path: '/toolkit',
    name: 'toolkit',
    component: () => import('./Toolkit.vue'),
    meta: { nav: 'toolkit' },
  },
  {
    path: '/private-library',
    name: 'private-library',
    component: () => import('./PrivateLibrary.vue'),
    meta: { nav: 'private-library', requiresAuth: true, ownerOnly: true },
  },
  {
    path: '/accounting',
    name: 'accounting',
    component: () => import('./Accounting.vue'),
    meta: { requiresAuth: true },
  },
  { path: '/auth', name: 'auth', component: () => import('./Auth.vue') },
  { path: '/download', name: 'download', component: () => import('./Download.vue') },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

export function createAppRouter(history = createWebHistory(), client = supabase) {
  const router = createRouter({
    history,
    routes,
    scrollBehavior: () => ({ top: 0 }),
  })
  router.beforeEach(async (to) => {
    if (!to.meta.requiresAuth && !to.meta.ownerOnly) return true
    const {
      data: { session },
    } = await client.auth.getSession()
    const user = session?.user || null
    if (!user) return { name: 'auth', query: { redirect: to.fullPath } }
    if (to.meta.ownerOnly && !isOwner(user)) return { name: 'home' }
    return true
  })
  return router
}

export default createAppRouter()
