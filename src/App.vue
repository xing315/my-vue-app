<script>
import { supabase } from './supabase.js'
import { refreshSiteFeatures, siteFeatures } from './services/siteFeatures.js'
import { isOwner, safeRedirect } from './auth.js'

export default {
  data() {
    return {
      user: null,
      loading: true,
      mobileOpen: false,
      clickedNav: null,
      nav: [
        { name: 'home', label: '首页', icon: '⌂' },
        { name: 'blog', label: '博客', icon: '✦' },
        { name: 'news', label: '资讯', icon: '◫' },
        { name: 'quant', label: '量化分析', icon: '∿' },
        { name: 'members', label: '会员管理', icon: '◎' },
        { name: 'analytics', label: 'App 观测', icon: '⌁', ownerOnly: true },
        { name: 'toolkit', label: '工具', icon: '◇' },
        { name: 'private-library', label: '私人资料库', icon: '▣', ownerOnly: true },
      ],
    }
  },
  computed: {
    accountName() {
      const metadata = this.user?.user_metadata || {}
      return (
        metadata.display_name ||
        metadata.full_name ||
        metadata.name ||
        this.user?.email?.split('@')[0] ||
        '已登录用户'
      )
    },
    activeNav() {
      return this.$route.meta.nav || ''
    },
    signedInOnAuthPage() {
      return Boolean(this.user && this.$route.name === 'auth')
    },
  },
  watch: {
    signedInOnAuthPage(signedIn) {
      if (signedIn) void this.leaveAuthPage()
    },
  },
  mounted() {
    refreshSiteFeatures(supabase)
    this.initializeAuth()
  },
  beforeUnmount() {
    this.authSubscription?.unsubscribe()
  },
  methods: {
    featureEnabled(name) {
      return name === 'home' || siteFeatures[name]?.enabled !== false
    },
    initializeAuth() {
      try {
        const {
          data: { subscription },
        } = supabase.auth.onAuthStateChange((_event, session) => {
          this.user = session?.user || null
          this.loading = false
          if (!this.user && this.$route.meta.requiresAuth)
            this.$router.replace({ name: 'auth', query: { redirect: this.$route.fullPath } })
          else if (this.$route.meta.ownerOnly && !isOwner(this.user))
            this.$router.replace({ name: 'home' })
        })
        this.authSubscription = subscription
      } catch {
        this.user = null
        this.loading = false
      }
    },
    navigateTo(name) {
      this.$router.push({ name })
      this.mobileOpen = false
    },
    async navigateFromNav(name) {
      await this.$router.push({ name })
      if (this.activeNav === name) this.clickedNav = name
      this.mobileOpen = false
    },
    isOwner(user = this.user) {
      return isOwner(user)
    },
    goBack() {
      if (window.history.length > 1) this.$router.back()
      else this.$router.push({ name: 'home' })
    },
    handleAuthSuccess(user) {
      this.user = user
      this.loading = false
    },
    async leaveAuthPage() {
      const target = safeRedirect(this.$route.query.redirect)
      try {
        await this.$router.replace(
          this.$router.resolve(target).name === 'auth' ? { name: 'home' } : target,
        )
      } catch (error) {
        console.warn('登录后跳转失败', error)
      }
      if (this.user && this.$route.name === 'auth') {
        await this.$router.replace({ name: 'home' })
      }
    },
    openStock(symbol) {
      this.$router.push({ name: 'quant-stock', params: { symbol } })
    },
    async logout() {
      if (!confirm('确定要退出登录吗？')) return
      await supabase.auth.signOut()
      this.user = null
      this.$router.push({ name: 'home' })
    },
  },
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
        <button
          v-for="item in nav.filter(
            (item) => featureEnabled(item.name) && (!item.ownerOnly || isOwner()),
          )"
          :key="item.name"
          :class="{
            active: activeNav === item.name,
            'active-filled': activeNav === item.name && clickedNav === item.name,
          }"
          :aria-current="activeNav === item.name ? 'page' : undefined"
          @click="navigateFromNav(item.name)"
        >
          <span>{{ item.icon }}</span
          >{{ item.label }}
        </button>
      </nav>
      <div class="account-actions">
        <button
          v-if="user"
          class="account-chip"
          :title="`${user.email} · 点击退出登录`"
          @click="logout"
        >
          <span>{{ accountName.slice(0, 1).toUpperCase() }}</span
          ><i
            ><b>{{ accountName }}</b
            ><small>{{ user.email }}</small></i
          >
        </button>
        <button v-else class="login-btn" @click="navigateTo('auth')">登录</button>
        <button class="menu-btn" @click="mobileOpen = !mobileOpen" aria-label="打开菜单">☰</button>
      </div>
    </header>

    <main class="page-content">
      <div
        v-if="loading && ($route.meta.requiresAuth || $route.meta.ownerOnly)"
        class="loading-screen"
      >
        <span></span>
        <p>正在抵达数字空间…</p>
      </div>
      <router-view v-else v-slot="{ Component }">
        <component
          :is="Component"
          :key="user?.id || 'guest'"
          :user="user"
          @navigate="navigateTo"
          @login="navigateTo('auth')"
          @back="goBack"
          @open-stock="openStock"
          @auth-success="handleAuthSuccess"
        />
      </router-view>
    </main>
  </div>
</template>

<style>
:root {
  --ink: #e5f4f0;
  --muted: #66736f;
  --cream: #071215;
  --paper: #101f24;
  --green: #174f42;
  --lime: #c8f560;
  --line: #dcded5;
}
* {
  box-sizing: border-box;
}
body {
  margin: 0;
  background: var(--cream);
  color: var(--ink);
  font-family: Inter, 'PingFang SC', 'Microsoft YaHei', sans-serif;
}
button,
input,
textarea {
  font: inherit;
}
button {
  color: inherit;
}
.app-shell {
  min-height: 100vh;
}
.topbar {
  height: 74px;
  padding: 0 4vw;
  display: flex;
  align-items: center;
  justify-content: space-between;
  position: fixed;
  inset: 0 0 auto;
  z-index: 100;
  background: #0a171af2;
  border-bottom: 1px solid var(--line);
  backdrop-filter: blur(18px);
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  border: 0;
  background: none;
  cursor: pointer;
  text-align: left;
}
.brand-mark {
  width: 38px;
  height: 38px;
  display: grid;
  place-items: center;
  background: var(--green);
  color: var(--lime);
  border-radius: 12px;
  font-family: Georgia;
  font-size: 22px;
}
.brand b {
  display: block;
  font-size: 12px;
  letter-spacing: 1.8px;
}
.brand small {
  display: block;
  color: var(--muted);
  font-size: 11px;
  margin-top: 2px;
}
.topbar nav {
  display: flex;
  gap: 2px;
}
.topbar nav button {
  border: 0;
  background: none;
  padding: 10px 12px;
  border-radius: 9px;
  cursor: pointer;
  color: var(--muted);
  font-size: 14px;
}
.topbar nav button span {
  margin-right: 5px;
}
.topbar nav button:hover,
.topbar nav button.active {
  background: #e5e9de;
  color: var(--green);
}
.account-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.login-btn {
  border: 0;
  background: var(--green);
  color: white;
  padding: 9px 18px;
  border-radius: 999px;
  cursor: pointer;
}
.account-chip {
  display: flex;
  align-items: center;
  gap: 8px;
  border: 1px solid #d5ddd3;
  background: var(--paper);
  border-radius: 999px;
  padding: 4px 11px 4px 4px;
  cursor: pointer;
  text-align: left;
  max-width: 230px;
  transition: 0.2s;
}
.account-chip:hover {
  border-color: #92ad9d;
  box-shadow: 0 7px 18px #174f4212;
}
.account-chip > span {
  display: grid;
  place-content: center;
  flex: 0 0 34px;
  height: 34px;
  border-radius: 50%;
  background: var(--lime);
  color: var(--green);
  font-weight: 800;
}
.account-chip i {
  display: block;
  min-width: 0;
  font-style: normal;
}
.account-chip b,
.account-chip small {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.account-chip b {
  font-size: 10px;
  color: #233b34;
}
.account-chip small {
  max-width: 160px;
  margin-top: 2px;
  font-size: 8px;
  color: var(--muted);
}
.menu-btn {
  display: none;
  border: 0;
  background: none;
  font-size: 22px;
}
.page-content {
  padding-top: 74px;
  min-height: 100vh;
}
.loading-screen {
  height: calc(100vh - 74px);
  display: grid;
  place-content: center;
  text-align: center;
  color: var(--muted);
}
.loading-screen span {
  width: 34px;
  height: 34px;
  border: 3px solid #d4d9cc;
  border-top-color: var(--green);
  border-radius: 50%;
  animation: spin 1s linear infinite;
  margin: auto;
}
@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
.page-wrap {
  max-width: 1180px;
  margin: auto;
  padding: 48px 24px 80px;
}
.eyebrow {
  font-size: 12px;
  letter-spacing: 2px;
  text-transform: uppercase;
  color: var(--green);
  font-weight: 800;
}
.page-title {
  font-family: Georgia, 'Songti SC', serif;
  font-size: clamp(38px, 5vw, 68px);
  line-height: 1.04;
  margin: 10px 0 14px;
  letter-spacing: -2px;
}
.page-lead {
  color: var(--muted);
  font-size: 17px;
  max-width: 650px;
  line-height: 1.8;
}
.pill {
  border: 1px solid var(--line);
  background: var(--paper);
  padding: 8px 14px;
  border-radius: 999px;
  cursor: pointer;
}
.pill.active {
  background: var(--green);
  color: white;
  border-color: var(--green);
}
@media (max-width: 1120px) {
  .menu-btn {
    display: block;
  }
  .topbar nav {
    display: none;
    position: absolute;
    top: 74px;
    left: 0;
    right: 0;
    padding: 12px;
    background: var(--paper);
    border-bottom: 1px solid var(--line);
    grid-template-columns: repeat(2, 1fr);
  }
  .topbar nav.open {
    display: grid;
  }
  .topbar nav button {
    text-align: left;
  }
  .brand small {
    display: none;
  }
  .page-wrap {
    padding: 32px 18px 60px;
  }
}
@media (max-width: 620px) {
  .account-chip i {
    display: none;
  }
  .account-chip {
    padding: 3px;
    border: 0;
    background: transparent;
  }
  .account-chip > span {
    width: 36px;
    height: 36px;
  }
  .brand b {
    font-size: 10px;
  }
}
</style>
