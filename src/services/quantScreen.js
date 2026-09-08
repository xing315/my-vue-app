import { supabase } from '../supabase.js'
import { fetchJson } from './quantApi.js'
import { fetchSupabaseScreen } from './screener.js'

const SCREEN_GROUPS = [
  {
    name: '模型指标',
    fields: [
      ['score', '综合评分'],
      ['confidence', '置信度'],
      ['quality', '质量分'],
      ['growth', '成长分'],
      ['valuation', '估值分'],
      ['trend', '趋势分'],
      ['risk', '风险分'],
      ['liquidity', '流动性分'],
    ],
  },
  {
    name: '估值财务',
    fields: [
      ['pe', 'PE'],
      ['pb', 'PB'],
      ['roe', 'ROE %'],
      ['grossMargin', '毛利率 %'],
      ['revenueGrowth', '营收增长 %'],
      ['profitGrowth', '利润增长 %'],
      ['cashflowPerShare', '每股经营现金流'],
    ],
  },
  {
    name: '行情趋势',
    fields: [
      ['price', '最新价'],
      ['change', '当日涨跌 %'],
      ['return1y', '近一年收益'],
      ['ma20Ratio', 'MA20 偏离'],
      ['ma60Ratio', 'MA60 偏离'],
    ],
  },
  {
    name: '风险流动性',
    fields: [
      ['maxDrawdown', '最大回撤'],
      ['volatility', '年化波动'],
      ['averageAmount20', '20日平均成交额'],
    ],
  },
]
const RANGE_LABELS = Object.fromEntries(SCREEN_GROUPS.flatMap((g) => g.fields))
const COLUMN_OPTIONS = [
  ['industry', '行业'],
  ['score', '综合分'],
  ['confidence', '置信度'],
  ['pe', 'PE'],
  ['roe', 'ROE'],
  ['return1y', '近一年收益'],
  ['flags', '风险标签'],
  ['quality', '质量'],
  ['growth', '成长'],
  ['valuation', '估值'],
  ['trend', '趋势'],
  ['volatility', '波动率'],
  ['averageAmount20', '成交额'],
]
const DEFAULT_COLUMNS = ['industry', 'quality', 'valuation', 'pe', 'roe', 'flags']
const PRESETS = [
  {
    id: 'quality-growth',
    name: '高质量成长',
    ranges: {
      quality: [18, null],
      growth: [14, null],
      confidence: [70, null],
      revenueGrowth: [0.000001, null],
      profitGrowth: [0.000001, null],
    },
  },
  {
    id: 'value-quality',
    name: '低估值质量',
    ranges: {
      quality: [15, null],
      valuation: [14, null],
      pe: [0.000001, 20],
      pb: [0.000001, 3],
      confidence: [70, null],
    },
  },
  {
    id: 'medium-trend',
    name: '中期趋势',
    ranges: { trend: [11, null], return1y: [0, null], ma20Ratio: [0, null] },
  },
  {
    id: 'low-volatility',
    name: '低波稳健',
    ranges: {
      risk: [7, null],
      volatility: [null, 0.3],
      maxDrawdown: [-0.25, null],
      confidence: [70, null],
    },
  },
  {
    id: 'research',
    name: '重点研究',
    ranges: { score: [80, null], confidence: [80, null], positionMax: [0.000001, null] },
  },
]
export function emptyScreen() {
  return {
    query: '',
    industries: [],
    boards: [],
    onlyWatchlist: false,
    includeExcluded: false,
    ranges: {},
    sortField: 'score',
    sortDirection: 'desc',
    columns: [...DEFAULT_COLUMNS],
  }
}

export default {
  data: () => ({
    screen: emptyScreen(),
    screenGroups: SCREEN_GROUPS,
    columnOptions: COLUMN_OPTIONS,
    presets: PRESETS,
    activePreset: '',
    screenItems: [],
    screenTotal: 0,
    screenPage: 1,
    screenPageSize: 50,
    screenLoading: false,
    screenError: '',
    screenTradeDate: '',
    filterOpen: false,
    savedScreens: [],
    selectedScreenId: '',
    saveError: '',
    screenTimer: null,
    screenRequest: 0,
  }),
  computed: {
    screenPages() {
      return Math.max(1, Math.ceil(this.screenTotal / this.screenPageSize))
    },
    activeChips() {
      const chips = []
      if (this.screen.query) chips.push({ key: 'query', label: `搜索：${this.screen.query}` })
      if (this.screen.industries.length)
        chips.push({ key: 'industries', label: `行业：${this.screen.industries.join('、')}` })
      if (this.screen.boards.length)
        chips.push({
          key: 'boards',
          label: `市场：${this.screen.boards.map((v) => ({ sh: '沪市', sz: '深市', chinext: '创业板' })[v]).join('、')}`,
        })
      if (this.screen.onlyWatchlist) chips.push({ key: 'onlyWatchlist', label: '仅自选股' })
      if (this.screen.includeExcluded) chips.push({ key: 'includeExcluded', label: '包含风险股' })
      for (const [key, bounds] of Object.entries(this.screen.ranges)) {
        if (bounds?.[0] != null || bounds?.[1] != null)
          chips.push({
            key: `range:${key}`,
            label: `${RANGE_LABELS[key] || key} ${bounds[0] != null ? `≥${bounds[0]}` : ''}${bounds[0] != null && bounds[1] != null ? ' · ' : ''}${bounds[1] != null ? `≤${bounds[1]}` : ''}`,
          })
      }
      return chips
    },
    visibleScreenColumns() {
      return COLUMN_OPTIONS.filter(([key]) => this.screen.columns.includes(key))
    },
  },
  methods: {
    candidateInput() {
      this.openSearch('candidate')
      this.screenChanged()
    },
    toggleScreenSort() {
      this.screen.sortDirection = this.screen.sortDirection === 'desc' ? 'asc' : 'desc'
      this.screenChanged()
    },
    setScreenRange(field, index, value) {
      this.range(field)[index] = value === '' ? null : Number(value)
      this.screenChanged()
    },
    range(key) {
      if (!this.screen.ranges[key]) this.screen.ranges[key] = [null, null]
      return this.screen.ranges[key]
    },
    screenChanged() {
      this.activePreset = this.activePreset ? 'custom' : ''
      this.screenPage = 1
      clearTimeout(this.screenTimer)
      this.screenTimer = setTimeout(() => this.runScreener(), 350)
    },
    applyPreset(preset) {
      this.screen = emptyScreen()
      this.screen.ranges = JSON.parse(JSON.stringify(preset.ranges))
      this.activePreset = preset.id
      this.screenPage = 1
      this.runScreener()
    },
    resetScreen() {
      this.screen = emptyScreen()
      this.activePreset = ''
      this.screenPage = 1
      this.selectedScreenId = ''
      this.runScreener()
    },
    removeChip(chip) {
      if (chip.key.startsWith('range:')) delete this.screen.ranges[chip.key.slice(6)]
      else if (Array.isArray(this.screen[chip.key])) this.screen[chip.key] = []
      else if (typeof this.screen[chip.key] === 'boolean') this.screen[chip.key] = false
      else this.screen[chip.key] = ''
      this.screenChanged()
    },
    toggleMulti(key, value) {
      const values = this.screen[key]
      this.screen[key] = values.includes(value)
        ? values.filter((v) => v !== value)
        : [...values, value]
      this.screenChanged()
    },
    changePage(page) {
      if (page < 1 || page > this.screenPages) return
      this.screenPage = page
      this.runScreener()
      window.scrollTo({ top: 430, behavior: 'smooth' })
    },
    async loadSavedScreens() {
      const user = this.user
      this.savedScreens = []
      if (!user || this._disposed) return
      const { data, error } = await supabase
        .from('quant_saved_screens')
        .select('*')
        .eq('user_id', user.id)
        .order('updated_at', { ascending: false })
      if (this._disposed || this.user?.id !== user.id) return
      if (!error) this.savedScreens = data || []
      else if (error.code !== 'PGRST205') this.saveError = error.message
    },
    async saveScreen() {
      this.saveError = ''
      if (!this.user) {
        this.saveError = '请先登录后保存筛选策略'
        return
      }
      const current = this.savedScreens.find((s) => s.id === this.selectedScreenId)
      const name = window.prompt(
        current ? '策略名称（同名将覆盖）' : '为策略命名',
        current?.name || '',
      )
      if (!name?.trim()) return
      const payload = {
        user_id: this.user.id,
        name: name.trim().slice(0, 40),
        filters: { ...this.screen, sortField: undefined, sortDirection: undefined },
        sort_field: this.screen.sortField,
        sort_direction: this.screen.sortDirection,
      }
      const same = this.savedScreens.find((s) => s.name === payload.name)
      const id = current?.id || same?.id
      const result = id
        ? await supabase.from('quant_saved_screens').update(payload).eq('id', id).select().single()
        : await supabase.from('quant_saved_screens').insert(payload).select().single()
      if (result.error) {
        this.saveError = result.error.message
        return
      }
      this.selectedScreenId = result.data.id
      await this.loadSavedScreens()
    },
    loadSavedScreen(id) {
      const saved = this.savedScreens.find((s) => s.id === id)
      if (!saved) return
      this.screen = {
        ...emptyScreen(),
        ...(saved.filters || {}),
        sortField: saved.sort_field,
        sortDirection: saved.sort_direction,
        columns: saved.filters?.columns || [...DEFAULT_COLUMNS],
      }
      this.selectedScreenId = id
      this.activePreset = ''
      this.screenPage = 1
      this.runScreener()
    },
    async renameSavedScreen() {
      const saved = this.savedScreens.find((s) => s.id === this.selectedScreenId)
      if (!saved) return
      const name = window.prompt('新的策略名称', saved.name)
      if (!name?.trim()) return
      const { error } = await supabase
        .from('quant_saved_screens')
        .update({ name: name.trim().slice(0, 40) })
        .eq('id', saved.id)
      if (error) this.saveError = error.message
      else await this.loadSavedScreens()
    },
    async deleteSavedScreen() {
      const saved = this.savedScreens.find((s) => s.id === this.selectedScreenId)
      if (!saved || !window.confirm(`删除策略“${saved.name}”？`)) return
      const { error } = await supabase.from('quant_saved_screens').delete().eq('id', saved.id)
      if (error) this.saveError = error.message
      else {
        this.selectedScreenId = ''
        await this.loadSavedScreens()
      }
    },
    screenValue(stock, key) {
      const metrics = stock.metrics || {}
      if (key === 'industry') return stock.industry || '—'
      if (key === 'score') return stock.score ?? '—'
      if (key === 'confidence') return stock.confidence == null ? '—' : `${stock.confidence}%`
      if (key === 'flags') return stock.flags?.join(' · ') || '暂无'
      if (key === 'pe') return stock.pe == null ? '—' : Number(stock.pe).toFixed(2)
      if (key === 'roe') return metrics.roe == null ? '—' : `${Number(metrics.roe).toFixed(2)}%`
      if (key === 'return1y') return metrics.return1y == null ? '—' : this.percent(metrics.return1y)
      if (key === 'volatility')
        return metrics.volatility == null ? '—' : this.percent(metrics.volatility)
      if (key === 'averageAmount20') return this.compactMoney(metrics.averageAmount20)
      return stock[key] ?? '—'
    },
    async runScreener() {
      const requestId = (this.screenRequest = (this.screenRequest || 0) + 1)
      const active = () => !this._disposed && this.screenRequest === requestId
      const context = {
        screen: JSON.parse(JSON.stringify(this.screen)),
        watchlist: [...this.watchlist],
        screenPage: this.screenPage,
        screenPageSize: this.screenPageSize,
        data: this.data,
      }
      this.screenLoading = true
      this.screenError = ''
      try {
        if (context.screen.onlyWatchlist && !context.watchlist.length) {
          this.screenItems = []
          this.screenTotal = 0
          return
        }
        const params = new URLSearchParams({
          page: String(context.screenPage),
          page_size: String(context.screenPageSize),
          sort_field: context.screen.sortField,
          sort_direction: context.screen.sortDirection,
          industries: context.screen.industries.join(','),
          boards: context.screen.boards.join(','),
          symbols: context.screen.onlyWatchlist ? context.watchlist.join(',') : '',
          include_excluded: String(context.screen.includeExcluded),
          query: context.screen.query,
          ranges: JSON.stringify(context.screen.ranges),
        })
        let payload
        try {
          payload = await fetchJson(`/api/quant/screener?${params}`, { timeout: 5000 })
        } catch {
          if (!active()) return
          payload = await fetchSupabaseScreen(context)
        }
        if (!active()) return
        this.screenItems = payload.items || []
        this.screenTotal = payload.total || 0
        this.screenTradeDate = payload.tradeDate
      } catch (error) {
        if (active()) {
          this.screenError = `筛选服务暂不可用：${error.message}`
          this.screenItems = []
          this.screenTotal = 0
        }
      } finally {
        if (active()) this.screenLoading = false
      }
    },
  },
}
