<script>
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
import { supabase } from './supabase.js'

const PRIVATE_OWNER_EMAIL = (import.meta.env.VITE_PRIVATE_OWNER_EMAIL || '157338342@qq.com').trim().toLowerCase()

export default {
  components: { Home, Accounting, Auth, Download, Blog, News, Analytics, Toolkit, Quant, Members, PrivateLibrary },
  data() {
    return {
      currentPage: 'home',
      pendingPage: null,
      user: null,
      loading: true,
      mobileOpen: false,
      nav: [
        { id: 'home', label: '首页', icon: '⌂' },
        { id: 'blog', label: '博客', icon: '✦' },
        { id: 'news', label: '资讯', icon: '◫' },
        { id: 'quant', label: '量化分析', icon: '∿' },
        { id: 'members', label: '会员管理', icon: '◎' },
        { id: 'analytics', label: 'App 观测', icon: '⌁' },
        { id: 'toolkit', label: '工具', icon: '◇' },
        { id: 'private-library', label: '私人资料库', icon: '▣', ownerOnly: true }
      ]
    }
  },
  computed: {
    accountName() {
      const metadata=this.user?.user_metadata||{}
      return metadata.display_name||metadata.full_name||metadata.name||this.user?.email?.split('@')[0]||'已登录用户'
    }
  },
  mounted() {
    const knownPages = [...this.nav.map(item => item.id), 'accounting', 'auth', 'download']
    const statePage = window.history.state?.page
    if (knownPages.includes(statePage)) this.currentPage = statePage
    else window.history.replaceState({ page: this.currentPage }, '', window.location.href)
    window.addEventListener('popstate', this.handlePopState)
    this.initializeAuth()
  },
  beforeUnmount() { window.removeEventListener('popstate', this.handlePopState) },
  methods: {
    async initializeAuth() {
      try {
        const { data: { session } } = await supabase.auth.getSession()
        this.user = session?.user || null
        supabase.auth.onAuthStateChange((_event, session) => {
          this.user = session?.user || null
          if (this.currentPage === 'private-library' && !this.isOwner(this.user)) this.navigateTo('home')
        })
      } catch (error) {
        console.warn('认证服务暂不可用', error)
      } finally {
        if (!this.user && ['accounting', 'members', 'private-library'].includes(this.currentPage)) {
          this.pendingPage = this.currentPage
          this.currentPage = 'auth'
        } else if (this.currentPage === 'private-library' && !this.isOwner(this.user)) {
          this.pendingPage = null
          this.currentPage = 'home'
        }
        this.loading = false
      }
    },
    navigateTo(page) {
      const protectedPages = ['accounting', 'members']
      if (page === 'private-library' && !this.isOwner(this.user)) {
        this.pendingPage = this.user ? null : page
        page = this.user ? 'home' : 'auth'
      }
      if (protectedPages.includes(page) && !this.user) this.pendingPage = page
      const target = protectedPages.includes(page) && !this.user ? 'auth' : page
      if (target !== this.currentPage) {
        window.history.pushState({ page: target, from: this.currentPage }, '', window.location.href)
        this.currentPage = target
      }
      this.mobileOpen = false
      document.querySelector('.page-content')?.scrollTo(0, 0)
    },
    handlePopState(event) {
      const page = event.state?.page || 'home'
      if (['accounting', 'members'].includes(page) && !this.user) {
        this.pendingPage = page
        this.currentPage = 'auth'
      } else if (page === 'private-library' && !this.isOwner(this.user)) {
        this.pendingPage = this.user ? null : page
        this.currentPage = this.user ? 'home' : 'auth'
      } else this.currentPage = page
      this.mobileOpen = false
      document.querySelector('.page-content')?.scrollTo(0, 0)
    },
    isOwner(user = this.user) { return user?.email?.trim().toLowerCase() === PRIVATE_OWNER_EMAIL },
    goBack() {
      if (window.history.state?.from) window.history.back()
      else this.navigateTo('home')
    },
    handleAuthSuccess(user) {
      this.user = user
      const target = this.pendingPage || 'home'
      this.pendingPage = null
      this.navigateTo(target)
    },
    openStock(symbol) { sessionStorage.setItem('quant-open-symbol',symbol); this.navigateTo('quant') },
    async logout() {
      if (!confirm('确定要退出登录吗？')) return
      await supabase.auth.signOut()
      this.user = null
      this.navigateTo('home')
    }
  }
}
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <button class="brand" @click="navigateTo('home')" aria-label="返回首页">
        <span class="brand-mark">Z</span>
        <span><b>ZHANG SPACE</b><small>张红星的数字花园</small></span>
      </button>
      <nav :class="{ open: mobileOpen }">
        <button v-for="item in nav.filter(item => !item.ownerOnly || isOwner())" :key="item.id" :class="{ active: currentPage === item.id }" @click="navigateTo(item.id)">
          <span>{{ item.icon }}</span>{{ item.label }}
        </button>
      </nav>
      <div class="account-actions">
        <button v-if="user" class="account-chip" :title="`${user.email} · 点击退出登录`" @click="logout"><span>{{accountName.slice(0,1).toUpperCase()}}</span><i><b>{{accountName}}</b><small>{{user.email}}</small></i></button>
        <button v-else class="login-btn" @click="navigateTo('auth')">登录</button>
        <button class="menu-btn" @click="mobileOpen = !mobileOpen" aria-label="打开菜单">☰</button>
      </div>
    </header>

    <main class="page-content">
      <div v-if="loading" class="loading-screen"><span></span><p>正在抵达数字空间…</p></div>
      <Home v-else-if="currentPage === 'home'" @navigate="navigateTo" />
      <Blog v-else-if="currentPage === 'blog'" :user="user" @login="navigateTo('auth')" />
      <News v-else-if="currentPage === 'news'" :user="user" @back="goBack" @open-stock="openStock" />
      <Quant v-else-if="currentPage === 'quant'" :user="user" />
      <Members v-else-if="currentPage === 'members'" :user="user" />
      <Analytics v-else-if="currentPage === 'analytics'" />
      <Toolkit v-else-if="currentPage === 'toolkit'" />
      <PrivateLibrary v-else-if="currentPage === 'private-library' && isOwner()" />
      <Accounting v-else-if="currentPage === 'accounting'" />
      <Auth v-else-if="currentPage === 'auth'" @auth-success="handleAuthSuccess" />
      <Download v-else-if="currentPage === 'download'" />
    </main>
  </div>
</template>

<style>
:root { --ink:#16201d; --muted:#66736f; --cream:#f5f2ea; --paper:#fffdf8; --green:#174f42; --lime:#c8f560; --line:#dcded5; }
* { box-sizing:border-box; }
body { margin:0; background:var(--cream); color:var(--ink); font-family:Inter, "PingFang SC", "Microsoft YaHei", sans-serif; }
button,input,textarea { font:inherit; }
button { color:inherit; }
.app-shell { min-height:100vh; }
.topbar { height:74px; padding:0 4vw; display:flex; align-items:center; justify-content:space-between; position:fixed; inset:0 0 auto; z-index:100; background:rgba(245,242,234,.92); border-bottom:1px solid var(--line); backdrop-filter:blur(18px); }
.brand { display:flex; align-items:center; gap:10px; border:0; background:none; cursor:pointer; text-align:left; }
.brand-mark { width:38px;height:38px;display:grid;place-items:center;background:var(--green);color:var(--lime);border-radius:12px;font-family:Georgia;font-size:22px; }
.brand b { display:block;font-size:12px;letter-spacing:1.8px; }.brand small{display:block;color:var(--muted);font-size:11px;margin-top:2px}
.topbar nav { display:flex;gap:2px; }
.topbar nav button { border:0;background:none;padding:10px 12px;border-radius:9px;cursor:pointer;color:var(--muted);font-size:14px; }
.topbar nav button span { margin-right:5px }.topbar nav button:hover,.topbar nav button.active{background:#e5e9de;color:var(--green)}
.account-actions { display:flex;align-items:center;gap:8px }.login-btn{border:0;background:var(--green);color:white;padding:9px 18px;border-radius:999px;cursor:pointer}.account-chip{display:flex;align-items:center;gap:8px;border:1px solid #d5ddd3;background:#fffdf9;border-radius:999px;padding:4px 11px 4px 4px;cursor:pointer;text-align:left;max-width:230px;transition:.2s}.account-chip:hover{border-color:#92ad9d;box-shadow:0 7px 18px #174f4212}.account-chip>span{display:grid;place-content:center;flex:0 0 34px;height:34px;border-radius:50%;background:var(--lime);color:var(--green);font-weight:800}.account-chip i{display:block;min-width:0;font-style:normal}.account-chip b,.account-chip small{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.account-chip b{font-size:10px;color:#233b34}.account-chip small{max-width:160px;margin-top:2px;font-size:8px;color:var(--muted)}.menu-btn{display:none;border:0;background:none;font-size:22px}
.page-content { padding-top:74px;min-height:100vh; }
.loading-screen{height:calc(100vh - 74px);display:grid;place-content:center;text-align:center;color:var(--muted)}.loading-screen span{width:34px;height:34px;border:3px solid #d4d9cc;border-top-color:var(--green);border-radius:50%;animation:spin 1s linear infinite;margin:auto}@keyframes spin{to{transform:rotate(360deg)}}
.page-wrap{max-width:1180px;margin:auto;padding:48px 24px 80px}.eyebrow{font-size:12px;letter-spacing:2px;text-transform:uppercase;color:var(--green);font-weight:800}.page-title{font-family:Georgia,"Songti SC",serif;font-size:clamp(38px,5vw,68px);line-height:1.04;margin:10px 0 14px;letter-spacing:-2px}.page-lead{color:var(--muted);font-size:17px;max-width:650px;line-height:1.8}
.pill{border:1px solid var(--line);background:var(--paper);padding:8px 14px;border-radius:999px;cursor:pointer}.pill.active{background:var(--green);color:white;border-color:var(--green)}
@media(max-width:1120px){.menu-btn{display:block}.topbar nav{display:none;position:absolute;top:74px;left:0;right:0;padding:12px;background:var(--paper);border-bottom:1px solid var(--line);grid-template-columns:repeat(2,1fr)}.topbar nav.open{display:grid}.topbar nav button{text-align:left}.brand small{display:none}.page-wrap{padding:32px 18px 60px}}@media(max-width:620px){.account-chip i{display:none}.account-chip{padding:3px;border:0;background:transparent}.account-chip>span{width:36px;height:36px}.brand b{font-size:10px}}
</style>
