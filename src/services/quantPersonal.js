import {
  loadResearchState,
  syncHoldings,
  ensureDefaultAlertRules,
  toggleWatchlist,
  markAlertRead,
} from '../research.js'
import { createRequestScope, readPersonal, writePersonal } from './personalCache.js'

export default {
  data: () => ({ personalScope: createRequestScope(), personalLoading: false }),
  beforeUnmount() {
    this.personalScope.invalidate()
  },
  methods: {
    async loadPersonal() {
      const user = this.user
      const active = this.personalScope.start()
      this.watchlist = []
      this.holdings = []
      this.alerts = []
      this.selectedHolding = null
      this.researchError = ''
      this.cloudResearchAvailable = false
      this.personalLoading = true
      try {
        this.holdings = readPersonal('holdings', user).filter((row) => !row.deleted)
        const state = await loadResearchState(user)
        if (!active()) return
        this.watchlist = state.watchlist
        this.alerts = state.alerts
        this.cloudResearchAvailable = Boolean(state.cloudHoldingsAvailable)
        if (user && state.cloudHoldingsAvailable) {
          const result = await syncHoldings(user, state.holdings, active)
          if (!active() || !result) return
          this.holdings = result.holdings
          this.researchError = result.syncError
        } else {
          this.holdings = state.holdings
          if (user)
            this.researchError =
              '云端持仓表暂不可用，当前保留该账号的本机记录，请部署或恢复后重试同步'
        }
        await this.hydratePersonalStocks(active)
        if (!active()) return
        if (user && state.cloudWatchlistAvailable) {
          try {
            await ensureDefaultAlertRules(user)
          } catch (error) {
            if (error.code !== 'PGRST205') throw error
          }
        }
        if (active()) await this.refreshLiveQuotes(active)
      } catch (error) {
        if (active()) this.researchError = `个人投研数据读取失败：${error.message}`
      } finally {
        if (active()) this.personalLoading = false
      }
    },
    async addHolding() {
      if (this.personalLoading) return
      const matched = this.stocks.find((stock) => stock.code === this.form.code.trim())
      const holding = {
        code: this.form.code.trim(),
        name: matched?.name || '',
        cost: Number(this.form.cost),
        shares: Number(this.form.shares),
        user_id: this.user?.id || null,
        pending: true,
      }
      if (!matched) {
        this.researchError = '请从股票库候选中选择有效的 A 股代码或名称'
        return
      }
      if (
        !Number.isFinite(holding.cost) ||
        holding.cost <= 0 ||
        !Number.isFinite(holding.shares) ||
        holding.shares <= 0 ||
        holding.shares % 100
      ) {
        this.researchError = '请输入正数持仓成本和 100 股的正整数倍数量'
        return
      }
      try {
        const rows = readPersonal('holdings', this.user).filter((row) => row.code !== holding.code)
        writePersonal('holdings', this.user, [...rows, holding])
        this.form = { code: '', name: '', cost: '', shares: '' }
        this.holdingLookupField = ''
        await this.loadPersonal()
      } catch (error) {
        this.researchError = `本机保存失败：${error.message}`
      }
    },
    async removeHolding(index) {
      if (this.personalLoading) return
      const holding = this.holdings[index]
      try {
        const rows = readPersonal('holdings', this.user).filter((row) => row.code !== holding.code)
        if (this.user) rows.push({ ...holding, deleted: true, pending: true })
        writePersonal('holdings', this.user, rows)
        await this.loadPersonal()
      } catch (error) {
        this.researchError = `删除失败：${error.message}`
      }
    },
    async toggleWatch(stock) {
      const user = this.user
      const watched = this.watchlist.includes(stock.code)
      try {
        await toggleWatchlist(user, stock.code, watched)
        if (this.user?.id !== user?.id || this._disposed) return
        this.watchlist = watched
          ? this.watchlist.filter((code) => code !== stock.code)
          : [...this.watchlist, stock.code]
      } catch (error) {
        if (this.user?.id === user?.id && !this._disposed) this.researchError = error.message
      }
    },
    async readAlert(item) {
      const user = this.user
      if (!user || !item.signalId || item.readAt) return
      try {
        await markAlertRead(user, item.signalId)
        if (this.user?.id !== user.id || this._disposed) return
        const found = this.alerts.find((alert) => alert.signalId === item.signalId)
        if (found) found.readAt = new Date().toISOString()
      } catch (error) {
        if (this.user?.id === user.id && !this._disposed) this.researchError = error.message
      }
    },
  },
}
