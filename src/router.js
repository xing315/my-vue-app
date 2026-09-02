import { createRouter, createWebHistory } from 'vue-router'
import { supabase } from './supabase.js'

import Home from './Home.vue'
import Accounting from './Accounting.vue'
import Auth from './Auth.vue'
import Download from './Download.vue'
import Blog from './Blog.vue'
import News from './News.vue'
import Analytics from './Analytics.vue'
import Toolkit from './Toolkit.vue'
import Quant from './Quant.vue'
import Members from './Members.vue'
import PrivateLibrary from './PrivateLibrary.vue'

export const isOwner = user => user?.app_metadata?.role === 'owner'

export function safeRedirect(value) {
  if (typeof value !== 'string' || !value.startsWith('/') || value.startsWith('//')) return '/'
  return value
}

export const routes = [
  { path:'/', name:'home', component:Home, meta:{nav:'home'} },
  { path:'/blog', name:'blog', component:Blog, meta:{nav:'blog'} },
  { path:'/news', name:'news', component:News, meta:{nav:'news'} },
  { path:'/quant', name:'quant', component:Quant, meta:{nav:'quant'} },
  { path:'/quant/stocks/:symbol(\\d{6})', name:'quant-stock', component:Quant, props:true, meta:{nav:'quant'} },
  { path:'/members', name:'members', component:Members, meta:{nav:'members', requiresAuth:true} },
  { path:'/analytics', name:'analytics', component:Analytics, meta:{nav:'analytics', requiresAuth:true, ownerOnly:true} },
  { path:'/toolkit', name:'toolkit', component:Toolkit, meta:{nav:'toolkit'} },
  { path:'/private-library', name:'private-library', component:PrivateLibrary, meta:{nav:'private-library', requiresAuth:true, ownerOnly:true} },
  { path:'/accounting', name:'accounting', component:Accounting, meta:{requiresAuth:true} },
  { path:'/auth', name:'auth', component:Auth },
  { path:'/download', name:'download', component:Download },
  { path:'/:pathMatch(.*)*', redirect:'/' },
]

export function createAppRouter(history = createWebHistory()) {
  const router = createRouter({
    history,
    routes,
    scrollBehavior: () => ({ top:0 }),
  })
  router.beforeEach(async to => {
    if (!to.meta.requiresAuth && !to.meta.ownerOnly) return true
    const { data:{ session } } = await supabase.auth.getSession()
    const user = session?.user || null
    if (!user) return { name:'auth', query:{ redirect:to.fullPath } }
    if (to.meta.ownerOnly && !isOwner(user)) return { name:'home' }
    return true
  })
  return router
}

export default createAppRouter()
