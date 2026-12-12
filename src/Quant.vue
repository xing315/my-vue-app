<script>
import { supabase } from './supabase.js'
import quantScreen from './services/quantScreen.js'
import quantPersonal from './services/quantPersonal.js'
import LegacyImport from './components/LegacyImport.vue'
import PaperPortfolio from './components/PaperPortfolio.vue'
import BacktestSimulator from './components/BacktestSimulator.vue'
import TradeJournal from './components/TradeJournal.vue'
import TradePlans from './components/TradePlans.vue'
import { readPersonal } from './services/personalCache.js'
import { reviewReasons, shanghaiToday } from './services/tradePlans.js'
import PortfolioRisk from './components/PortfolioRisk.vue'
import AlertCenter from './components/AlertCenter.vue'
import StockResearchWorkspace from './components/StockResearchWorkspace.vue'
import { fetchJson } from './services/quantApi.js'
import { loadRemoteDetail } from './services/quantStockDetail.js'

function holdingAdvice(stock, pnlRate, weight) {
  if (!stock)
    return {
      action: '数据待补齐',
      tone: 'neutral',
      reason: '当前股票库中缺少这只股票的最新评分，暂不建议调整。',
      summary: '缺少最新量化快照，任何买卖判断都不可靠。',
      positives: [],
      risks: ['无法核验财务质量、估值和风险指标'],
      conditions: ['等待下一次完整盘后快照'],
      execution: '暂不交易，先核对股票代码与数据日期。',
    }
  const flags = stock.flags || [],
    max = Number(stock.position?.[1] || 0)
  const metrics = stock.metrics || {},
    positives = [
      `财务质量 ${stock.quality ?? '—'}/25，成长 ${stock.growth ?? '—'}/20`,
      `估值 ${stock.valuation ?? '—'}/20；PE ${stock.pe ?? '—'}，PB ${stock.pb ?? '—'}`,
      `风险稳定 ${stock.risk ?? '—'}/10，模型置信度 ${stock.confidence ?? '—'}%`,
    ]
  const risks = [
    stock.counter || '需要跟踪下一期财报与公司公告',
    ...(flags.length ? [`风险标签：${flags.join('、')}`] : []),
    metrics.maxDrawdown != null
      ? `历史最大回撤 ${(metrics.maxDrawdown * 100).toFixed(1)}%`
      : '最大回撤数据暂缺',
  ]
  const common = {
    positives,
    risks,
    conditions: [
      '季度营收、净利润或经营现金流明显恶化时重新评估',
      '估值显著抬升或出现审计、监管、退市风险时停止加仓',
    ],
    score: stock.score,
    confidence: stock.confidence,
    target: `${stock.position?.[0] || 0}–${max}%`,
  }
  if (max === 0 || flags.some((flag) => /硬性|退市|审计|风险/.test(flag)))
    return {
      ...common,
      action: '建议减仓',
      tone: 'avoid',
      reason: `模型建议仓位为 0${flags.length ? `，风险标签：${flags.join('、')}` : ''}。`,
      summary: '风险约束已经覆盖潜在收益，当前不满足长期持有底线。',
      execution: '不追求一次卖在最高点，可结合流动性分批降低至 0；先核验最新公告。',
    }
  if (weight > 35)
    return {
      ...common,
      action: '降低集中度',
      tone: 'warn',
      reason: `该持仓占当前组合 ${weight.toFixed(1)}%，单股风险暴露偏高。`,
      summary: '公司本身未必变差，但组合对单一公司的依赖已经过高。',
      execution: `优先将单股权重降至 25%–30%以内；若不卖出，则暂停新增并用后续资金分散。`,
    }
  if (stock.score >= 80 && stock.confidence >= 75)
    return {
      ...common,
      action: pnlRate <= -0.08 ? '分批加仓' : '可择机加仓',
      tone: 'strong',
      reason: `综合评分 ${stock.score}、置信度 ${stock.confidence}%，模型建议仓位 ${stock.position[0]}–${max}%。避免一次性追涨。`,
      summary: '质量、估值和风险三项同时达到较高标准，具备继续研究或增配条件。',
      execution:
        pnlRate <= -0.08
          ? `浮亏 ${(pnlRate * 100).toFixed(1)}%，仅在基本面未恶化时分 2–3 次加仓，且总仓位不超过 ${max}%。`
          : `当前没有明显价格错杀信号，等待回撤或财报确认后分批买入，总仓位不超过 ${max}%。`,
    }
  if (stock.score >= 70)
    return {
      ...common,
      action: '持仓不动',
      tone: 'good',
      reason: `综合评分 ${stock.score}，中长期证据仍较充分，等待下一次财报或趋势信号。`,
      summary: '持有逻辑仍成立，但安全边际尚不足以支持主动增加风险。',
      execution: `维持现有仓位；只有估值改善且质量分不下降时，才考虑向模型上限 ${max}% 靠近。`,
    }
  if (stock.score >= 55)
    return {
      ...common,
      action: '观察持有',
      tone: 'neutral',
      reason: `综合评分 ${stock.score}，优势尚不突出，暂不加仓并关注基本面变化。`,
      summary: '现有证据不足以支持加仓，也未达到必须退出的风险阈值。',
      execution: '暂不加仓；设置下一财报为复核点，若评分跌破 55 或现金流转弱则减仓。',
    }
  return {
    ...common,
    action: '建议减仓',
    tone: 'warn',
    reason: `综合评分仅 ${stock.score}，风险收益比低于当前模型的持有标准。`,
    summary: '质量、估值或风险指标的组合未达到长期持有标准。',
    execution: '分批降低仓位，把资金留给评分和置信度更高、估值更合理的标的。',
  }
}

const DEMO = {
  mode: 'demo',
  updatedAt: '2026-08-01T15:30:00+08:00',
  modelVersion: 'cn-equity-v1.0',
  market: {
    indices: [
      { name: '上证指数', value: '3,559.95', change: 0.42 },
      { name: '沪深300', value: '4,181.73', change: 0.31 },
      { name: '中证500', value: '6,442.18', change: -0.18 },
    ],
    breadth: 56,
    valuation: 47,
    risk: '中性',
  },
  stocks: [
    {
      code: '600036',
      name: '招商银行',
      industry: '银行',
      price: 46.72,
      change: 0.86,
      score: 84,
      confidence: 91,
      quality: 23,
      growth: 15,
      valuation: 18,
      trend: 12,
      risk: 8,
      liquidity: 8,
      position: [4, 6],
      pe: 7.1,
      pb: 1.12,
      reportDate: '2026-04-29',
      reason: '盈利质量与资本充足率优于行业中位数，估值仍处历史中低区间。',
      counter: '净息差若持续收窄，当前盈利预期可能下修。',
      flags: [],
    },
    {
      code: '000333',
      name: '美的集团',
      industry: '家用电器',
      price: 81.36,
      change: -0.22,
      score: 79,
      confidence: 87,
      quality: 22,
      growth: 16,
      valuation: 14,
      trend: 11,
      risk: 8,
      liquidity: 8,
      position: [3, 5],
      pe: 14.8,
      pb: 3.25,
      reportDate: '2026-04-30',
      reason: '经营现金流稳定，海外业务与股东回报对中长期估值形成支撑。',
      counter: '海外需求、汇率与原材料价格可能压缩利润率。',
      flags: [],
    },
    {
      code: '600519',
      name: '贵州茅台',
      industry: '白酒',
      price: 1488.2,
      change: 1.04,
      score: 73,
      confidence: 83,
      quality: 24,
      growth: 14,
      valuation: 11,
      trend: 9,
      risk: 8,
      liquidity: 7,
      position: [3, 4],
      pe: 21.5,
      pb: 7.4,
      reportDate: '2026-04-28',
      reason: '品牌壁垒、现金流和盈利稳定性突出，但估值安全边际仅属中等。',
      counter: '批价与需求走弱会使高质量溢价下降。',
      flags: [],
    },
    {
      code: '300750',
      name: '宁德时代',
      industry: '电池',
      price: 263.4,
      change: -1.38,
      score: 68,
      confidence: 78,
      quality: 18,
      growth: 15,
      valuation: 13,
      trend: 8,
      risk: 6,
      liquidity: 8,
      position: [2, 4],
      pe: 19.7,
      pb: 4.1,
      reportDate: '2026-04-25',
      reason: '行业地位和研发能力较强，估值较历史高位回落。',
      counter: '产能竞争、价格下行与海外政策是主要压力。',
      flags: ['高波动'],
    },
    {
      code: '002594',
      name: '比亚迪',
      industry: '汽车',
      price: 112.68,
      change: -2.11,
      score: 52,
      confidence: 74,
      quality: 16,
      growth: 14,
      valuation: 8,
      trend: 6,
      risk: 4,
      liquidity: 4,
      position: [0, 2],
      pe: 24.3,
      pb: 5.2,
      reportDate: '2026-04-27',
      reason: '销量规模与产业链整合仍有优势。',
      counter: '价格战、资本开支与行业库存使风险收益比偏弱。',
      flags: ['估值压力', '行业竞争'],
    },
    {
      code: '600777',
      name: '演示风险股',
      industry: '综合',
      price: 3.18,
      change: -4.79,
      score: 25,
      confidence: 35,
      quality: 5,
      growth: 4,
      valuation: 6,
      trend: 2,
      risk: 2,
      liquidity: 6,
      position: [0, 0],
      pe: null,
      pb: 5.8,
      reportDate: '2026-04-30',
      reason: '暂无足够基本面证据支持中长线配置。',
      counter: '审计意见与持续经营指标异常，触发严格过滤。',
      flags: ['硬性排除', '数据不足'],
    },
  ],
  validation: {
    annualReturn: 12.8,
    maxDrawdown: -17.4,
    winRate: 58.2,
    excessReturn: 4.1,
    period: '2016–2025 滚动窗口',
  },
  sources: [
    { name: 'BaoStock', state: 'ready', detail: '历史日线·演示快照' },
    { name: 'AKShare', state: 'offline', detail: '后端未连接' },
    { name: '巨潮资讯', state: 'ready', detail: '公告日期·演示快照' },
  ],
}

export default {
  mixins: [quantPersonal, quantScreen],
  components: {
    LegacyImport,
    PaperPortfolio,
    BacktestSimulator,
    TradeJournal,
    TradePlans,
    PortfolioRisk,
    AlertCenter,
    StockResearchWorkspace,
  },
  props: { user: Object, symbol: String },
  data: () => ({
    data: null,
    loading: true,
    query: '',
    industry: 'all',
    minScore: 0,
    selected: null,
    selectedHolding: null,
    stockDetail: null,
    detailLoading: false,
    detailError: '',
    chartWindow: 120,
    budget: 100000,
    holdings: [],
    watchlist: [],
    alerts: [],
    researchError: '',
    cloudResearchAvailable: false,
    watchRisk: 'all',
    form: { code: '', name: '', cost: '', shares: '' },
    holdingLookupField: '',
    holdingSuggestionIndex: 0,
    lookupContext: '',
    lookupIndex: 0,
    tab: 'top5',
    planSeed: null,
    localPlans: [],
    error: '',
    snapshotSource: '',
    demo: false,
    coverageCount: 0,
    brief: '',
    briefLoading: false,
    briefError: '',
    quotaRemaining: null,
    pipelineStatus: null,
    pipelineLoading: false,
    pipelineError: '',
  }),
  computed: {
    stocks() {
      return this.data?.stocks || []
    },
    industries() {
      return [...new Set(this.stocks.map((s) => s.industry))]
    },
    filtered() {
      const q = this.query.trim().toLowerCase()
      return this.stocks
        .filter(
          (s) =>
            (!q || s.code.includes(q) || s.name.toLowerCase().includes(q)) &&
            (this.industry === 'all' || s.industry === this.industry) &&
            s.score >= this.minScore,
        )
        .slice(0, 200)
    },
    holdingSuggestions() {
      const field = this.holdingLookupField
      const query = String(this.form[field] || '')
        .trim()
        .toLowerCase()
      if (!field || !query) return []
      const key = field === 'code' ? 'code' : 'name'
      return this.stocks
        .filter((stock) =>
          String(stock[key] || '')
            .toLowerCase()
            .includes(query),
        )
        .sort((a, b) => {
          const av = String(a[key] || '').toLowerCase(),
            bv = String(b[key] || '').toLowerCase()
          return (
            Number(bv.startsWith(query)) - Number(av.startsWith(query)) ||
            av.localeCompare(bv, 'zh-CN')
          )
        })
        .slice(0, 8)
    },
    searchSuggestions() {
      const field = this.lookupContext
      const q = String(field === 'watch' ? this.query : this.screen.query || '')
        .trim()
        .toLowerCase()
      if (!field || !q) return []
      return this.stocks
        .filter((s) => s.code.includes(q) || s.name.toLowerCase().includes(q))
        .sort(
          (a, b) =>
            Number(b.code.startsWith(q) || b.name.startsWith(q)) -
              Number(a.code.startsWith(q) || a.name.startsWith(q)) ||
            Number(b.score || 0) - Number(a.score || 0),
        )
        .slice(0, 8)
    },
    selectedStock() {
      return this.selected || this.filtered[0] || this.stocks[0]
    },
    dailyRecommendations() {
      // 单一来源：只展示后端盘后模型发布的正式排名，不再与前端候选混合，
      // 避免两套评分口径并存；无正式排名时列表为空并给出说明。
      return (this.data?.recommendations || [])
        .map((item) => {
          const stock = this.stocks.find((s) => s.code === item.code)
          return { ...stock, ...item, rank: item.rank }
        })
        .slice(0, 30)
    },
    duePlans() {
      const stocks = new Map(this.stocks.map((stock) => [stock.code, stock]))
      const date = this.demo ? undefined : this.data?.asOfDate
      const today = shanghaiToday()
      return this.localPlans
        .map((plan) => {
          const stock = this.demo ? undefined : stocks.get(plan.code)
          return { plan, stock, reasons: reviewReasons(plan, stock, date, today) }
        })
        .filter((item) => item.reasons.length)
    },
    displayedRecommendations() {
      if (this.demo) return []
      return this.tab === 'top5' ? this.dailyRecommendations.slice(0, 5) : this.dailyRecommendations
    },
    quantity() {
      const s = this.selectedStock
      if (!s || !this.budget || !s.position?.[1] || !(s.price > 0)) return 0
      const ratio = (s.position[0] + s.position[1]) / 2 / 100
      return Math.floor((this.budget * ratio) / s.price / 100) * 100
    },
    invested() {
      return this.quantity * (this.selectedStock?.price || 0)
    },
    portfolio() {
      const rows = this.holdings.map((h) => {
        const stock = this.stocks.find((x) => x.code === h.code)
        const price = stock?.price || h.cost
        return {
          ...h,
          stock,
          price,
          value: price * h.shares,
          pnl: (price - h.cost) * h.shares,
          pnlRate: price / h.cost - 1,
          score: stock?.score,
        }
      })
      const total = rows.reduce((sum, row) => sum + row.value, 0)
      return rows.map((row) => {
        const weight = total ? (row.value / total) * 100 : 0
        return { ...row, weight, advice: holdingAdvice(row.stock, row.pnlRate, weight) }
      })
    },
    watchStocks() {
      return this.watchlist
        .map((code) => this.stocks.find((s) => s.code === code))
        .filter(Boolean)
        .filter(
          (s) =>
            this.watchRisk === 'all' ||
            (this.watchRisk === 'risk' ? s.score < 55 || s.flags?.length : s.score >= 70),
        )
    },
    unreadAlerts() {
      return this.alerts.filter((a) => !a.readAt)
    },
    timeline() {
      const date = this.data?.updatedAt?.slice(0, 10)
      const events = this.alerts.map((a) => ({
        type: 'signal',
        date: a.trade_date,
        title: a.title,
        detail: a.reason,
        severity: a.severity,
        symbol: a.symbol,
        source: a.source,
        signalId: a.signalId,
        readAt: a.readAt,
      }))
      const ranks = this.dailyRecommendations.slice(0, 6).map((r) => ({
        type: 'rank',
        date,
        title: `模型 Top30 第 ${r.rank} 名 · ${r.name}`,
        detail: `综合分 ${r.score}，置信度 ${r.confidence ?? '—'}%，PE ${r.pe ?? '—'}，建议仓位 ${r.position?.[0] || 0}–${r.position?.[1] || 0}%`,
        severity: 'info',
        symbol: r.code,
        source: '盘后正式排名',
      }))
      const market = [
        {
          type: 'market',
          date,
          title: `市场状态：${this.data?.market?.risk || '数据不足'}`,
          detail: `上涨宽度 ${this.data?.market?.breadth ?? '—'}%，估值温度 ${this.data?.market?.valuation ?? '—'}。${(this.data?.market?.breadth ?? 0) < 40 ? '市场偏弱，控制仓位并避免追涨。' : '继续以质量和安全边际筛选。'}`,
          severity: (this.data?.market?.breadth ?? 50) < 40 ? 'attention' : 'info',
          source: '全市场盘后快照',
        },
      ]
      return [...events, ...market, ...ranks]
        .sort((a, b) => String(b.date).localeCompare(String(a.date)))
        .slice(0, 20)
    },
    totalValue() {
      return this.portfolio.reduce((n, h) => n + h.value, 0)
    },
    breadthStyle() {
      return { width: `${this.data?.market.breadth || 0}%` }
    },
    latestFinancial() {
      const m = this.selectedStock?.metrics || {}
      return (
        this.stockDetail?.financials?.[0] ||
        (this.selectedStock
          ? {
              reportDate: this.selectedStock.reportDate,
              publishDate: '盘后快照',
              roe: m.roe,
              grossMargin: m.grossMargin,
              revenueGrowth: m.revenueGrowth,
              profitGrowth: m.profitGrowth,
              cashflowPerShare: m.cashflowPerShare,
            }
          : null)
      )
    },
    detailStats() {
      const m = this.selectedStock?.metrics || {}
      return (
        this.stockDetail?.stats || {
          return1y: m.return1y,
          maxDrawdown: m.maxDrawdown,
          annualVolatility: m.volatility,
          averageAmount20: m.averageAmount20,
          tradingDays: '快照',
          high: null,
          low: null,
        }
      )
    },
    cockpitStocks() {
      const codes = [...this.watchlist, ...this.holdings.map((h) => h.code)]
      const own = codes.map((code) => this.stocks.find((s) => s.code === code)).filter(Boolean)
      return own.length ? own : this.dailyRecommendations.slice(0, 8)
    },
    chart() {
      const rows = (this.stockDetail?.bars || []).slice(-this.chartWindow)
      if (!rows.length) return null
      const numbers = rows.flatMap((r) => [r.low, r.high, r.ma20, r.ma60]).filter(Number.isFinite)
      const min = Math.min(...numbers),
        max = Math.max(...numbers),
        range = Math.max(max - min, 0.01)
      const y = (v) => 285 - ((v - min) / range) * 255
      const step = 860 / Math.max(rows.length - 1, 1),
        width = Math.max(2, Math.min(7, step * 0.58))
      const maxVolume = Math.max(...rows.map((r) => Number(r.volume) || 0), 1)
      const candles = rows.map((r, i) => ({
        ...r,
        x: 20 + i * step,
        w: width,
        yo: y(r.open),
        yc: y(r.close),
        yh: y(r.high),
        yl: y(r.low),
        volumeHeight: ((Number(r.volume) || 0) / maxVolume) * 55,
        up: r.close >= r.open,
      }))
      const line = (key) =>
        rows
          .map((r, i) => (Number.isFinite(r[key]) ? `${20 + i * step},${y(r[key])}` : null))
          .filter(Boolean)
          .join(' ')
      return {
        candles,
        ma20: line('ma20'),
        ma60: line('ma60'),
        min,
        max,
        first: rows[0].date,
        last: rows.at(-1).date,
        periodReturn: rows.at(-1).close / rows[0].close - 1,
      }
    },
  },
  async mounted() {
    this.loadLocalPlans()
    await this.load()
    if (this._disposed) return
    await this.loadPersonal()
    if (this._disposed) return
    await this.loadSavedScreens()
    await this.runScreener()
    if (this.symbol) this.openRouteStock(this.symbol)
  },
  beforeUnmount() {
    this._disposed = true
    clearTimeout(this.screenTimer)
    this.screenRequest = (this.screenRequest || 0) + 1
  },
  watch: {
    user() {
      this.planSeed = null
      this.loadLocalPlans()
      this.form = { code: '', name: '', cost: '', shares: '' }
      this.brief = ''
      this.loadPersonal()
      this.loadSavedScreens()
    },
    symbol(value) {
      if (value) this.openRouteStock(value)
    },
  },
  methods: {
    loadLocalPlans() {
      try {
        this.localPlans = readPersonal('trade-plans', this.user)
      } catch {
        this.localPlans = []
      }
    },
    planStock(stock) {
      this.planSeed = { code: stock.code }
      this.openTab('plans')
    },
    openRouteStock(symbol) {
      const stock = this.stocks.find((s) => s.code === symbol)
      if (stock) this.select(stock)
    },
    scoreRowToStock(row) {
      return {
        ...row.detail,
        code: row.symbol,
        name: row.name,
        industry: row.industry,
        score: row.score,
        confidence: row.confidence,
        price: Number(row.price),
        change: Number(row.change_percent),
        position: [row.position_min, row.position_max],
        flags: row.excluded ? row.detail?.flags || ['严格过滤'] : row.detail?.flags || [],
      }
    },
    openSearch(context) {
      this.lookupContext = context
      this.lookupIndex = 0
    },
    chooseSearchStock(stock) {
      if (this.lookupContext === 'watch') {
        this.query = ''
        if (!this.isWatched(stock.code)) this.toggleWatch(stock)
      } else {
        this.screen.query = stock.code
        this.screenPage = 1
        this.runScreener()
      }
      this.lookupContext = ''
    },
    async loadSupabase() {
      const { data: snapshots, error: snapshotError } = await supabase
        .from('quant_market_snapshots')
        .select(
          'trade_date,updated_at,model_version,coverage_count,eligible_count,market,validation,sources',
        )
        .order('trade_date', { ascending: false })
        .limit(1)
      if (snapshotError) throw snapshotError
      const snapshot = snapshots?.[0]
      if (!snapshot) throw new Error('Supabase 尚无已发布的量化快照')
      const rows = []
      for (let from = 0; ; from += 1000) {
        const { data: page, error: scoresError } = await supabase
          .from('quant_latest_scores')
          .select(
            'symbol,name,industry,score,confidence,price,change_percent,position_min,position_max,excluded,detail,trade_date',
          )
          .order('excluded', { ascending: true })
          .order('score', { ascending: false })
          .order('confidence', { ascending: false })
          .order('symbol', { ascending: true })
          .range(from, from + 999)
        if (scoresError) throw scoresError
        rows.push(...(page || []))
        if (!page || page.length < 1000) break
      }
      const stocks = rows.map(this.scoreRowToStock)
      this.coverageCount = snapshot.coverage_count
      let recommendations = stocks.map((stock) => stock.recommendation).filter(Boolean)
      const { data: recommendationRows } = await supabase
        .from('quant_daily_recommendations')
        .select('*')
        .eq('trade_date', snapshot.trade_date)
        .order('rank', { ascending: true })
        .limit(30)
      if (recommendationRows?.length)
        recommendations = recommendationRows.map((row) => ({
          rank: row.rank,
          previousRank: row.previous_rank,
          rankChange: row.rank_change,
          code: row.symbol,
          name: row.name,
          industry: row.industry,
          score: row.score,
          confidence: row.confidence,
          price: Number(row.price),
          change: Number(row.change_percent),
          position: [row.position_min, row.position_max],
          explanation: row.explanation,
        }))
      return {
        mode: 'live',
        asOfDate: snapshot.trade_date,
        updatedAt: snapshot.updated_at,
        modelVersion: snapshot.model_version,
        market: snapshot.market,
        paperPortfolio: snapshot.validation?.paperPortfolio,
        validation: snapshot.validation,
        sources: snapshot.sources,
        stocks,
        recommendations,
      }
    },
    async load() {
      if (this.loading && this.snapshotSource) return
      this.loading = true
      this.error = ''
      try {
        let payload
        let source = '量化 API'
        try {
          payload = await fetchJson('/api/quant/dashboard', { timeout: 4000 })
          if (payload.mode !== 'live') throw new Error('本地 API 无正式快照')
        } catch {
          payload = await this.loadSupabase()
          source = '云端快照'
        }
        this.data = payload
        this.snapshotSource = source
        this.coverageCount = this.coverageCount || payload.stocks?.length || 0
        this.demo = false
      } catch (e) {
        if (!this.demo && this.snapshotSource) {
          this.error = '刷新失败，当前保留上一次可用的盘后快照。'
          return
        }
        this.data = DEMO
        this.coverageCount = DEMO.stocks.length
        this.demo = true
        this.error = `${e.message || '分析服务未连接'}，当前为演示快照，不可用于真实投资决策。`
      } finally {
        this.loading = false
      }
    },
    async refreshLiveQuotes(active = () => !this._disposed) {
      // 盘中只刷新用户真正关心的标的（自选+持仓），并在页面标注报价时点。
      if (!this.data || this.demo) return
      const codes = [...new Set([...this.watchlist, ...this.holdings.map((h) => h.code)])]
        .filter((c) => /^[036]\d{5}$/.test(c))
        .slice(0, 50)
      if (!codes.length) return
      try {
        const payload = await fetchJson(`/api/quant/dashboard?symbols=${codes.join(',')}`, {
          timeout: 4000,
        })
        if (!active() || payload.mode !== 'live') return
        const quotes = new Map((payload.stocks || []).map((s) => [s.code, s]))
        for (const stock of this.data.stocks) {
          const quote = quotes.get(stock.code)
          if (quote && quote.quoteAt) {
            stock.price = quote.price
            stock.change = quote.change
            stock.quoteAt = quote.quoteAt
          }
        }
      } catch (e) {
        if (active()) this.researchError = `盘中报价刷新失败：${e.message}`
      }
    },
    async hydratePersonalStocks(active = () => !this._disposed) {
      const codes = [...new Set([...this.watchlist, ...this.holdings.map((h) => h.code)])].filter(
        (code) => !this.stocks.some((s) => s.code === code),
      )
      if (!codes.length || !this.data) return
      const { data: rows, error } = await supabase
        .from('quant_latest_scores')
        .select(
          'symbol,name,industry,score,confidence,price,change_percent,position_min,position_max,excluded,detail,trade_date',
        )
        .in('symbol', codes)
      if (!active()) return
      if (error) throw error
      const existing = new Set(this.stocks.map((s) => s.code))
      this.data.stocks.push(
        ...(rows || []).filter((row) => !existing.has(row.symbol)).map(this.scoreRowToStock),
      )
    },
    async loadPipelineStatus() {
      this.pipelineLoading = true
      this.pipelineError = ''
      try {
        const response = await fetch('/api/quant/pipeline/status', {
          signal: AbortSignal.timeout(5000),
        })
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        this.pipelineStatus = await response.json()
      } catch (e) {
        this.pipelineError = `流水线状态读取失败：${e.message}`
        this.pipelineStatus = null
      } finally {
        this.pipelineLoading = false
      }
    },
    openTab(id) {
      this.tab = id
      if (id === 'validation' && !this.pipelineStatus && !this.pipelineLoading)
        this.loadPipelineStatus()
    },
    isWatched(code) {
      return this.watchlist.includes(code)
    },
    openTimeline(item) {
      this.readAlert(item)
      const stock = this.stocks.find((s) => s.code === item.symbol)
      if (stock) this.select(stock)
    },
    async generateBrief(stock = this.selectedStock) {
      if (!this.user) {
        this.briefError = '请先登录后生成研究简报'
        return
      }
      if (!stock) return
      this.brief = ''
      this.briefError = ''
      this.briefLoading = true
      try {
        const { data, error } = await supabase.functions.invoke('deepseek-chat', {
          body: { mode: 'research_brief', symbol: stock.code, selectedNewsIds: [] },
        })
        if (error) throw error
        if (!data?.answer) throw new Error('AI 未返回有效简报')
        this.brief = data.answer
        this.quotaRemaining = data.remaining
      } catch (e) {
        this.briefError = e.message?.includes('non-2xx')
          ? '研究简报服务未配置、额度不足或数据库迁移尚未执行'
          : e.message
      } finally {
        this.briefLoading = false
      }
    },
    rating(score) {
      return score >= 80
        ? '重点研究'
        : score >= 70
          ? '值得关注'
          : score >= 55
            ? '中性观察'
            : score >= 40
              ? '谨慎'
              : '回避'
    },
    tone(score) {
      return score >= 80
        ? 'strong'
        : score >= 70
          ? 'good'
          : score >= 55
            ? 'neutral'
            : score >= 40
              ? 'warn'
              : 'avoid'
    },
    money(v) {
      return Number(v || 0).toLocaleString('zh-CN', {
        style: 'currency',
        currency: 'CNY',
        maximumFractionDigits: 0,
      })
    },
    compactMoney(v) {
      if (v == null) return '—'
      return Number(v).toLocaleString('zh-CN', { notation: 'compact', maximumFractionDigits: 2 })
    },
    percent(v) {
      return v == null ? '—' : `${v >= 0 ? '+' : ''}${(Number(v) * 100).toFixed(2)}%`
    },
    metric(v, suffix = '') {
      return v == null ? '—' : `${Number(v).toFixed(2)}${suffix}`
    },
    exchange(code) {
      return code?.startsWith('6') ? '上海证券交易所' : '深圳证券交易所'
    },
    time(v) {
      return new Date(v).toLocaleString('zh-CN', {
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
      })
    },
    updateHoldingLookup(field) {
      this.holdingLookupField = field
      this.holdingSuggestionIndex = 0
      const query = String(this.form[field] || '').trim()
      const exact =
        field === 'code'
          ? this.stocks.find((s) => s.code === query)
          : this.stocks.find((s) => s.name === query)
      if (exact) {
        this.chooseHoldingStock(exact)
        return
      }
      if (field === 'name' && query.length >= 2) {
        const matches = this.stocks.filter((s) => String(s.name || '').includes(query))
        if (matches.length === 1) this.chooseHoldingStock(matches[0])
      }
    },
    chooseHoldingStock(stock) {
      this.form.code = stock.code
      this.form.name = stock.name
      this.holdingLookupField = ''
      this.holdingSuggestionIndex = 0
    },
    moveHoldingSuggestion(step) {
      if (!this.holdingSuggestions.length) return
      this.holdingSuggestionIndex =
        (this.holdingSuggestionIndex + step + this.holdingSuggestions.length) %
        this.holdingSuggestions.length
    },
    acceptHoldingSuggestion() {
      const stock = this.holdingSuggestions[this.holdingSuggestionIndex]
      if (stock) this.chooseHoldingStock(stock)
    },
    closeHoldingSuggestions() {
      setTimeout(() => {
        this.holdingLookupField = ''
      }, 120)
    },
    async select(s) {
      const request = (this.detailRequest || 0) + 1
      this.detailRequest = request
      const active = () => !this._disposed && this.detailRequest === request
      this.selected = s
      this.tab = 'detail'
      this.stockDetail = null
      this.detailError = ''
      this.detailLoading = true
      window.scrollTo({ top: 0, behavior: 'smooth' })
      try {
        const response = await fetch(`/api/quant/stocks/${s.code}`, {
          signal: AbortSignal.timeout(4000),
        })
        if (!response.ok) throw new Error(`详情接口 HTTP ${response.status}`)
        const detail = await response.json()
        if (active()) this.stockDetail = detail
      } catch (localError) {
        if (!active()) return
        try {
          const detail = await loadRemoteDetail(s.code)
          if (active()) this.stockDetail = detail
        } catch (remoteError) {
          if (!active()) return
          this.detailError = `个股详情暂时不可用：${remoteError.message}。本地可启动 npm run quant:server 查看。`
        }
      } finally {
        if (active()) this.detailLoading = false
      }
    },
  },
}
</script>

<template>
  <div class="quant-page" v-if="!loading">
    <div v-if="demo" class="demo-banner">
      <b>DEMO</b><span>{{ error || '当前使用演示快照' }}</span
      ><button @click="load">重新连接</button>
    </div>
    <div v-else-if="error" class="demo-banner personal-error" role="status">
      <span>{{ error }}</span
      ><button @click="load">重试</button>
    </div>
    <div v-if="researchError" class="demo-banner personal-error">
      <b>提示</b><span>{{ researchError }}</span
      ><button @click="researchError = ''">关闭</button>
    </div>
    <header class="q-hero">
      <div>
        <p class="eyebrow">QUANT RESEARCH / A-SHARES</p>
        <h1>看清数据，再做决定。</h1>
        <p>面向 3–12 个月周期的 A 股中长线研究看板。只提供分析，不执行交易。</p>
      </div>
      <div class="as-of">
        <span :class="{ demo }"></span>
        <div>
          <small
            >{{ demo ? '演示快照' : snapshotSource }} · {{ data.asOfDate || '快照日期未知' }}</small
          >
          <b>生成于 {{ time(data.updatedAt) }}</b>
        </div>
        <em>{{ data.modelVersion }}</em>
        <button v-if="!demo" type="button" @click="load">刷新快照</button>
      </div>
    </header>

    <nav class="q-tabs">
      <button
        v-for="t in [
          { id: 'top5', name: '今日精选 Top 5' },
          {
            id: 'cockpit',
            name: `投研驾驶舱${unreadAlerts.length ? ` · ${unreadAlerts.length}` : ''}`,
          },
          {
            id: 'alerts',
            name: `预警中心${unreadAlerts.length ? ` · ${unreadAlerts.length}` : ''}`,
          },
          { id: 'watchlist', name: '我的自选' },
          { id: 'plans', name: '交易计划' },
          { id: 'top30', name: '今日前30' },
          { id: 'candidates', name: '市场与候选' },
          { id: 'detail', name: '个股分析' },
          { id: 'portfolio', name: '我的持仓' },
          { id: 'journal', name: '交易复盘' },
          { id: 'simulator', name: '回测实验室' },
          { id: 'validation', name: '模型与数据' },
        ]"
        :key="t.id"
        :class="{ active: tab === t.id }"
        @click="openTab(t.id)"
      >
        {{ t.name }}
      </button>
    </nav>

    <TradePlans
      v-if="tab === 'plans'"
      :user="user"
      :stocks="demo ? [] : stocks"
      :snapshot-date="demo ? undefined : data.asOfDate"
      :seed="planSeed"
      @select="select"
      @changed="loadLocalPlans"
    />
    <template v-else-if="tab === 'cockpit'">
      <section class="cockpit-hero">
        <div>
          <span>PERSONAL RESEARCH COCKPIT</span>
          <h2>今天需要关注什么？</h2>
          <p>
            {{
              user
                ? '自选、持仓和盘后信号已连接云端。'
                : '公开市场数据可浏览；登录后启用自选、预警和 AI 简报。'
            }}
          </p>
        </div>
        <button
          :disabled="!user || briefLoading"
          @click="generateBrief(watchStocks[0] || selectedStock)"
        >
          {{ briefLoading ? '生成中…' : '生成首要标的简报' }}
        </button>
      </section>
      <section class="cockpit-metrics">
        <article>
          <span>市场上涨宽度</span><b>{{ data.market.breadth }}%</b
          ><small>风险状态 · {{ data.market.risk }}</small>
        </article>
        <article>
          <span>自选股票</span><b>{{ watchlist.length }}</b
          ><small>{{ watchStocks.filter((s) => s.score >= 70).length }} 只评分 ≥70</small>
        </article>
        <article>
          <span>待处理预警</span><b>{{ unreadAlerts.length }}</b
          ><small>仅展示盘后可解释信号</small>
        </article>
        <article>
          <span>模型日期</span><b>{{ data.updatedAt.slice(5, 10) }}</b
          ><small>{{ data.modelVersion }}</small>
        </article>
      </section>
      <section class="cockpit-grid">
        <article class="panel-q">
          <span>TODAY TIMELINE</span>
          <h3>今日发生了什么</h3>
          <div v-if="timeline.length" class="signal-list">
            <button
              v-for="item in timeline"
              :key="`${item.type}-${item.symbol}-${item.title}`"
              :class="[item.severity, { read: item.readAt }]"
              @click="openTimeline(item)"
            >
              <i></i
              ><span
                ><b>{{ item.title }}</b
                ><small>{{ item.detail }}</small
                ><em>{{ item.date }} · {{ item.source }}</em></span
              >
            </button>
          </div>
          <div v-else class="detail-state">
            {{ user ? '暂无新的盘后信号' : '登录后查看与你的自选和持仓相关的信号' }}
          </div>
        </article>
        <article class="panel-q">
          <span>LONG-TERM PULSE</span>
          <h3>{{ watchStocks.length ? '自选股脉搏' : '今日价值候选' }}</h3>
          <div class="watch-pulse">
            <button v-for="s in cockpitStocks" :key="s.code" @click="select(s)">
              <span
                ><b>{{ s.name }}</b
                ><small>{{ s.code }} · {{ s.industry }}</small></span
              ><strong :class="tone(s.score)">{{ s.score }}</strong
              ><em>综合分</em>
            </button>
          </div>
        </article>
      </section>
      <section v-if="brief || briefError" class="panel-q brief-card">
        <span>AI RESEARCH BRIEF</span>
        <h3>证据约束研究简报</h3>
        <p v-if="brief" class="brief-content">{{ brief }}</p>
        <p v-if="briefError" class="brief-error">{{ briefError }}</p>
        <footer v-if="quotaRemaining !== null">
          今日剩余 {{ quotaRemaining }} / 10 次 · AI 只解释，不参与评分
        </footer>
      </section>
    </template>

    <template v-else-if="tab === 'alerts'">
      <AlertCenter :user="user" :alerts="alerts" @read="readAlert" />
    </template>

    <template v-else-if="tab === 'watchlist'">
      <section class="section-head">
        <div>
          <span>CLOUD WATCHLIST</span>
          <h2>我的自选</h2>
        </div>
        <p>{{ user ? '跨设备同步 · 可直接筛选' : '请登录后使用云端自选股' }}</p>
      </section>
      <div class="watch-toolbar">
        <label class="smart-search watch-search"
          ><i aria-hidden="true">⌕</i
          ><span class="search-copy"
            ><small>智能检索</small
            ><input
              v-model="query"
              autocomplete="off"
              placeholder="输入 600 或 徐工机械"
              @focus="openSearch('watch')"
              @input="openSearch('watch')" /></span
          ><em>代码 / 名称</em
          ><span
            v-if="lookupContext === 'watch' && searchSuggestions.length"
            class="holding-suggestions"
            ><button
              v-for="stock in searchSuggestions"
              :key="stock.code"
              type="button"
              @mousedown.prevent="chooseSearchStock(stock)"
            >
              <b>{{ stock.code }}</b
              ><span>{{ stock.name }}</span
              ><small>综合分 {{ stock.score }}</small>
            </button></span
          ></label
        >
        <div class="watch-filters">
          <select v-model="industry">
            <option value="all">全部行业</option>
            <option v-for="i in industries" :key="i">{{ i }}</option></select
          ><select v-model="watchRisk">
            <option value="all">全部信号</option>
            <option value="strong">评分 ≥70</option>
            <option value="risk">风险关注</option>
          </select>
        </div>
      </div>
      <section class="stock-table">
        <div class="s-row s-head">
          <span>标的</span><span>评级</span><span>最新价</span><span>核心证据</span
          ><span>风险标签</span><span></span>
        </div>
        <div
          class="s-row"
          v-for="s in watchStocks.filter(
            (s) =>
              (industry === 'all' || s.industry === industry) &&
              (!query || `${s.code}${s.name}`.includes(query)),
          )"
          :key="s.code"
        >
          <span
            ><b>{{ s.name }}</b
            ><small>{{ s.code }} · {{ s.industry }}</small></span
          ><span
            ><i class="score" :class="tone(s.score)">{{ s.score }}</i
            ><small>置信 {{ s.confidence }}%</small></span
          ><span
            ><b>¥{{ s.price.toFixed(2) }}</b
            ><small :class="s.change >= 0 ? 'up' : 'down'"
              >{{ s.change >= 0 ? '+' : '' }}{{ s.change }}%</small
            ></span
          ><span
            ><b>{{ s.reason }}</b></span
          ><span
            ><small class="flags">{{ s.flags?.join(' · ') || '暂无' }}</small></span
          ><span
            ><button @click="select(s)">分析 →</button
            ><button @click="toggleWatch(s)">移除</button></span
          >
        </div>
        <div v-if="!watchStocks.length" class="empty-q">还没有自选股票</div>
      </section>
    </template>

    <template v-else-if="tab === 'top30' || tab === 'top5'">
      <section v-if="tab === 'top5'" class="panel-q">
        <h2>
          今日待复查 <small>{{ duePlans.length }} 项</small>
        </h2>
        <p v-if="!duePlans.length">当前没有触发复查条件的计划。</p>
        <ul v-else>
          <li v-for="{ plan, stock, reasons } in duePlans.slice(0, 5)" :key="plan.id">
            {{ stock?.name || plan.code }} · {{ reasons.join(' · ') }}
          </li>
        </ul>
        <button class="hero-action" type="button" @click="openTab('plans')">查看交易计划</button>
      </section>
      <section class="section-head top-head">
        <div>
          <h2>{{ tab === 'top5' ? '今日精选 Top 5' : '长期价值研究名单' }}</h2>
        </div>
        <p>质量优先 · 合理估值 · 正现金流 · 安全边际 · 不追逐短期涨幅</p>
      </section>
      <div class="experimental-note">
        <b>盘后快照 · {{ data.asOfDate || '交易日未知' }}</b
        ><span
          >名单只来自盘后模型的正式排名（同一来源、同一口径），不再混合前端候选；同步完成后点击“刷新当前数据”更新。本名单用于缩小研究范围，不构成购买建议。</span
        ><button @click="load" :disabled="loading">刷新当前数据</button>
      </div>
      <section v-if="displayedRecommendations.length" class="recommendation-grid">
        <article
          v-for="item in displayedRecommendations"
          :key="item.code"
          class="recommendation-card"
        >
          <header>
            <i>#{{ item.rank }}</i>
            <div>
              <b>{{ item.name }}</b
              ><span>{{ item.code }} · {{ item.industry }}</span>
            </div>
            <em>正式排名</em><strong :class="tone(item.score)">{{ item.score }}</strong>
          </header>
          <p>{{ item.explanation?.summary }}</p>
          <div v-if="tab === 'top5'" class="rec-risk">
            <b>技术指标</b>
            <span>收盘价 {{ item.price ?? '—' }}</span>
            <span v-for="period in [20, 60]" :key="period">
              偏离 MA{{ period }}
              {{
                Number.isFinite(item.metrics?.[`ma${period}Ratio`])
                  ? (item.metrics[`ma${period}Ratio`] * 100).toFixed(1) + '%'
                  : '暂无'
              }}
            </span>
            <span
              >RSI(14) {{ item.metrics?.rsi14?.toFixed(1) ?? '暂无' }} · 相对近 20 日均量
              {{ item.metrics?.volumeRatio20?.toFixed(2) ?? '暂无' }} 倍</span
            >
          </div>
          <ul>
            <li v-for="e in (item.explanation?.positiveEvidence || []).slice(0, 2)" :key="e">
              {{ e }}
            </li>
          </ul>
          <div class="rec-risk">
            <b>主要反证</b
            ><span>{{ item.explanation?.negativeEvidence?.[0] || '等待更多反面证据' }}</span>
          </div>
          <p v-if="tab === 'top5' && item.explanation?.invalidationConditions?.[0]">
            复查条件 · {{ item.explanation.invalidationConditions[0] }}
          </p>
          <footer>
            <span>置信 {{ item.confidence }}%</span
            ><span>建议仓位 {{ item.position?.[0] }}–{{ item.position?.[1] }}%</span
            ><button @click="toggleWatch(stocks.find((s) => s.code === item.code) || item)">
              {{ isWatched(item.code) ? '★ 已自选' : '☆ 加自选' }}</button
            ><button @click="select(stocks.find((s) => s.code === item.code) || item)">
              完整分析 →
            </button>
            <button type="button" @click="planStock(item)">建交易计划</button>
          </footer>
        </article>
      </section>
      <div v-else class="empty-q">暂无正式盘后排名，请在同步完成后刷新。</div>
    </template>

    <template v-else-if="tab === 'candidates'">
      <section class="market-grid">
        <article v-for="i in data.market.indices" :key="i.name">
          <span>{{ i.name }}</span
          ><b>{{ i.value }}</b
          ><em :class="i.change >= 0 ? 'up' : 'down'"
            >{{ i.change >= 0 ? '+' : '' }}{{ i.change }}%</em
          >
        </article>
        <article class="breadth">
          <span>上涨宽度</span><b>{{ data.market.breadth }}%</b>
          <div><i :style="breadthStyle"></i></div>
          <small>市场风险：{{ data.market.risk }}</small>
        </article>
      </section>
      <section class="section-head screener-title">
        <div>
          <span>PROFESSIONAL DAILY SCREEN</span>
          <h2>全 A 股专业选股</h2>
        </div>
        <p>
          {{ screenTradeDate || data.updatedAt.slice(0, 10) }} 盘后快照 · 覆盖
          {{ coverageCount }} 只 · 命中 {{ screenTotal }} 只
        </p>
      </section>
      <div class="preset-bar">
        <b>策略模板</b
        ><button
          v-for="p in presets"
          :key="p.id"
          :class="{ active: activePreset === p.id }"
          @click="applyPreset(p)"
        >
          {{ p.name }}</button
        ><em v-if="activePreset === 'custom'">已自定义</em>
      </div>
      <div class="screen-toolbar">
        <label class="smart-search"
          ><input
            v-model="screen.query"
            autocomplete="off"
            @focus="openSearch('candidate')"
            @input="candidateInput"
            placeholder="搜索股票代码或名称"
          /><span
            v-if="lookupContext === 'candidate' && searchSuggestions.length"
            class="holding-suggestions"
            ><button
              v-for="stock in searchSuggestions"
              :key="stock.code"
              type="button"
              @mousedown.prevent="chooseSearchStock(stock)"
            >
              <b>{{ stock.code }}</b
              ><span>{{ stock.name }}</span
              ><small>综合分 {{ stock.score }}</small>
            </button></span
          ></label
        >
        <select :value="selectedScreenId" @change="loadSavedScreen($event.target.value)">
          <option value="">我的策略</option>
          <option v-for="s in savedScreens" :key="s.id" :value="s.id">{{ s.name }}</option>
        </select>
        <button @click="saveScreen">{{ selectedScreenId ? '保存/覆盖' : '保存策略' }}</button
        ><button :disabled="!selectedScreenId" @click="renameSavedScreen">重命名</button
        ><button :disabled="!selectedScreenId" @click="deleteSavedScreen">删除</button>
        <button class="mobile-filter" @click="filterOpen = !filterOpen">
          {{ filterOpen ? '收起条件' : '筛选条件' }}
        </button>
      </div>
      <p v-if="saveError" class="screen-error">{{ saveError }}</p>
      <div class="filter-chips">
        <button v-for="chip in activeChips" :key="chip.key" @click="removeChip(chip)">
          {{ chip.label }} ×</button
        ><span v-if="!activeChips.length">尚未添加条件，默认展示全部合规股票</span
        ><button v-else class="reset-chip" @click="resetScreen">清空全部</button>
      </div>
      <div class="screener-layout">
        <aside class="screen-panel" :class="{ open: filterOpen }">
          <section>
            <h3>股票范围</h3>
            <div class="choice-grid">
              <button
                v-for="b in [
                  ['sh', '沪市'],
                  ['sz', '深市'],
                  ['chinext', '创业板'],
                ]"
                :key="b[0]"
                :class="{ active: screen.boards.includes(b[0]) }"
                @click="toggleMulti('boards', b[0])"
              >
                {{ b[1] }}
              </button>
            </div>
            <label class="check-line"
              ><input
                type="checkbox"
                v-model="screen.onlyWatchlist"
                @change="screenChanged"
              />仅筛选我的自选股</label
            ><label class="check-line risk-check"
              ><input
                type="checkbox"
                v-model="screen.includeExcluded"
                @change="screenChanged"
              />包含硬性风险股票</label
            >
          </section>
          <section>
            <h3>行业（可多选）</h3>
            <div class="industry-list">
              <button
                v-for="i in industries"
                :key="i"
                :class="{ active: screen.industries.includes(i) }"
                @click="toggleMulti('industries', i)"
              >
                {{ i }}
              </button>
            </div>
          </section>
          <section v-for="group in screenGroups" :key="group.name">
            <h3>{{ group.name }}</h3>
            <div class="range-list">
              <label v-for="field in group.fields" :key="field[0]"
                ><span>{{ field[1] }}</span
                ><input
                  type="number"
                  step="any"
                  :value="range(field[0])[0]"
                  @input="setScreenRange(field[0], 0, $event.target.value)"
                  placeholder="最小" /><i>—</i
                ><input
                  type="number"
                  step="any"
                  :value="range(field[0])[1]"
                  @input="setScreenRange(field[0], 1, $event.target.value)"
                  placeholder="最大"
              /></label>
            </div>
          </section>
        </aside>
        <main class="screen-results">
          <div class="result-options">
            <label
              >排序<select v-model="screen.sortField" @change="screenChanged">
                <option
                  v-for="c in columnOptions.filter((c) => !['industry', 'flags'].includes(c[0]))"
                  :key="c[0]"
                  :value="c[0]"
                >
                  {{ c[1] }}
                </option>
              </select></label
            ><button @click="toggleScreenSort">
              {{ screen.sortDirection === 'desc' ? '从高到低 ↓' : '从低到高 ↑' }}
            </button>
            <details>
              <summary>显示列</summary>
              <label v-for="c in columnOptions" :key="c[0]"
                ><input
                  type="checkbox"
                  :checked="screen.columns.includes(c[0])"
                  @change="
                    screen.columns = $event.target.checked
                      ? [...screen.columns, c[0]]
                      : screen.columns.filter((v) => v !== c[0])
                  "
                />{{ c[1] }}</label
              >
            </details>
          </div>
          <div v-if="screenError" class="screen-error">
            {{ screenError }} <button @click="runScreener">重试</button>
          </div>
          <div class="professional-table">
            <div class="pro-row pro-head" :style="{ '--cols': visibleScreenColumns.length }">
              <span>股票</span><span v-for="c in visibleScreenColumns" :key="c[0]">{{ c[1] }}</span
              ><span>操作</span>
            </div>
            <div
              class="pro-row"
              :style="{ '--cols': visibleScreenColumns.length }"
              v-for="s in screenItems"
              :key="s.code"
            >
              <span
                ><b>{{ s.name }}</b
                ><small>{{ s.code }}</small></span
              ><span
                v-for="c in visibleScreenColumns"
                :key="c[0]"
                :class="c[0] === 'flags' ? 'flags' : ''"
                ><b>{{ screenValue(s, c[0]) }}</b></span
              ><span
                ><button @click="toggleWatch(s)">{{ isWatched(s.code) ? '★' : '☆' }}</button
                ><button @click="select(s)">分析 →</button></span
              >
            </div>
            <div v-if="screenLoading" class="empty-q">正在执行组合筛选…</div>
            <div v-else-if="!screenItems.length" class="empty-q">当前组合条件没有命中股票</div>
          </div>
          <nav class="pagination">
            <button :disabled="screenPage === 1" @click="changePage(screenPage - 1)">上一页</button
            ><span>第 {{ screenPage }} / {{ screenPages }} 页 · 共 {{ screenTotal }} 只</span
            ><button :disabled="screenPage === screenPages" @click="changePage(screenPage + 1)">
              下一页
            </button>
          </nav>
          <p class="screen-disclaimer">
            筛选基于
            {{ screenTradeDate || data.updatedAt.slice(0, 10) }}
            盘后快照，不是盘中实时信号。结果仅用于缩小研究范围，不构成投资建议。
          </p>
        </main>
      </div>
    </template>

    <template v-else-if="tab === 'detail' && selectedStock">
      <section class="detail-hero">
        <div>
          <span>{{ selectedStock.code }} · {{ selectedStock.industry }}</span>
          <h2>{{ selectedStock.name }}</h2>
          <button class="hero-action" type="button" @click="planStock(selectedStock)">
            建交易计划
          </button>
          <p>{{ rating(selectedStock.score) }} · 置信度 {{ selectedStock.confidence }}%</p>
          <button class="hero-action" @click="toggleWatch(selectedStock)">
            {{ isWatched(selectedStock.code) ? '★ 已加入自选' : '☆ 加入自选' }}</button
          ><button
            class="hero-action"
            :disabled="briefLoading"
            @click="generateBrief(selectedStock)"
          >
            {{ briefLoading ? '生成中…' : 'AI 研究简报' }}
          </button>
        </div>
        <div class="hero-price">
          <b>¥{{ selectedStock.price.toFixed(2) }}</b
          ><em :class="selectedStock.change >= 0 ? 'up' : 'down'"
            >{{ selectedStock.change >= 0 ? '+' : '' }}{{ selectedStock.change }}%</em
          >
        </div>
        <div class="big-score" :class="tone(selectedStock.score)">
          <b>{{ selectedStock.score }}</b
          ><span>/ 100</span>
        </div>
      </section>
      <section v-if="brief || briefError" class="panel-q brief-card">
        <span>AI RESEARCH BRIEF</span>
        <h3>{{ selectedStock.name }} · 证据约束简报</h3>
        <p v-if="brief" class="brief-content">{{ brief }}</p>
        <p v-if="briefError" class="brief-error">{{ briefError }}</p>
        <footer v-if="quotaRemaining !== null">今日剩余 {{ quotaRemaining }} / 10 次</footer>
      </section>
      <section class="profile-strip">
        <div>
          <span>交易所</span><b>{{ exchange(selectedStock.code) }}</b>
        </div>
        <div>
          <span>所属行业</span><b>{{ selectedStock.industry || '暂缺' }}</b>
        </div>
        <div><span>上市日期</span><b>数据暂未接入</b></div>
        <div>
          <span>行情范围</span
          ><b
            >{{ stockDetail?.stats?.startDate || '等待本地服务' }} 至
            {{ stockDetail?.stats?.endDate || '—' }}</b
          >
        </div>
      </section>
      <section class="panel-q chart-panel">
        <div class="chart-head">
          <div>
            <span>PRICE & VOLUME</span>
            <h3>价格趋势与成交量</h3>
          </div>
          <div class="range-buttons">
            <button
              v-for="r in [
                { n: '3月', v: 60 },
                { n: '6月', v: 120 },
                { n: '1年', v: 250 },
                { n: '全部', v: 900 },
              ]"
              :key="r.v"
              :class="{ active: chartWindow === r.v }"
              @click="chartWindow = r.v"
            >
              {{ r.n }}
            </button>
          </div>
        </div>
        <div v-if="detailLoading" class="detail-state">正在读取本地行情…</div>
        <div v-else-if="detailError" class="detail-state warning">{{ detailError }}</div>
        <template v-else-if="chart">
          <div class="chart-summary">
            <span
              >图示区间涨跌
              <b :class="chart.periodReturn >= 0 ? 'up' : 'down'">{{
                percent(chart.periodReturn)
              }}</b></span
            ><span
              >近一年
              <b :class="stockDetail.stats.return1y >= 0 ? 'up' : 'down'">{{
                percent(stockDetail.stats.return1y)
              }}</b></span
            ><span
              >全数据最大回撤 <b class="down">{{ percent(stockDetail.stats.maxDrawdown) }}</b></span
            ><span
              >近一年波动 <b>{{ percent(stockDetail.stats.annualVolatility) }}</b></span
            >
          </div>
          <svg
            class="stock-chart"
            viewBox="0 0 900 370"
            preserveAspectRatio="none"
            role="img"
            :aria-label="`${selectedStock.name}价格走势`"
          >
            <line
              v-for="y in [30, 94, 158, 222, 285]"
              :key="y"
              x1="20"
              x2="880"
              :y1="y"
              :y2="y"
              class="grid-line"
            />
            <g v-for="c in chart.candles" :key="c.date">
              <line :x1="c.x" :x2="c.x" :y1="c.yh" :y2="c.yl" :class="c.up ? 'c-up' : 'c-down'" />
              <rect
                :x="c.x - c.w / 2"
                :y="Math.min(c.yo, c.yc)"
                :width="c.w"
                :height="Math.max(1, Math.abs(c.yc - c.yo))"
                :class="c.up ? 'c-up' : 'c-down'"
              />
              <rect
                :x="c.x - c.w / 2"
                :y="355 - c.volumeHeight"
                :width="c.w"
                :height="c.volumeHeight"
                :class="c.up ? 'v-up' : 'v-down'"
              />
            </g>
            <polyline v-if="chart.ma20" :points="chart.ma20" class="ma ma20" />
            <polyline v-if="chart.ma60" :points="chart.ma60" class="ma ma60" />
          </svg>
          <div class="chart-foot">
            <span>{{ chart.first }}</span
            ><span><i class="legend ma20-dot"></i>MA20 <i class="legend ma60-dot"></i>MA60</span
            ><span>{{ chart.last }}</span>
          </div>
          <small class="scope-note"
            >{{ stockDetail.dataScope }}。当前涨幅不是“上市以来涨幅”。</small
          >
        </template>
      </section>
      <section class="detail-grid financial-grid">
        <article class="panel-q">
          <span>FINANCIAL SNAPSHOT</span>
          <h3>最新财务指标</h3>
          <div v-if="latestFinancial" class="metric-grid">
            <p>
              <span>营业收入</span><b>{{ compactMoney(latestFinancial.revenue) }}</b
              ><small :class="latestFinancial.revenueGrowth >= 0 ? 'up' : 'down'"
                >同比 {{ metric(latestFinancial.revenueGrowth, '%') }}</small
              >
            </p>
            <p>
              <span>归母净利润</span><b>{{ compactMoney(latestFinancial.profit) }}</b
              ><small :class="latestFinancial.profitGrowth >= 0 ? 'up' : 'down'"
                >同比 {{ metric(latestFinancial.profitGrowth, '%') }}</small
              >
            </p>
            <p>
              <span>ROE</span><b>{{ metric(latestFinancial.roe, '%') }}</b
              ><small>净资产收益率</small>
            </p>
            <p>
              <span>毛利率</span><b>{{ metric(latestFinancial.grossMargin, '%') }}</b
              ><small>销售毛利率</small>
            </p>
            <p>
              <span>每股收益</span><b>{{ metric(latestFinancial.eps) }}</b
              ><small>EPS</small>
            </p>
            <p>
              <span>每股经营现金流</span><b>{{ metric(latestFinancial.cashflowPerShare) }}</b
              ><small>现金质量参考</small>
            </p>
          </div>
          <div v-else class="detail-state">
            {{ detailLoading ? '正在读取财务数据…' : '当前数据源暂无可用财务指标' }}
          </div>
          <footer v-if="latestFinancial">
            报告期 {{ latestFinancial.reportDate }} · 披露日 {{ latestFinancial.publishDate }}
          </footer>
        </article>
        <article class="panel-q">
          <span>RISK & TRADING</span>
          <h3>行情统计</h3>
          <div class="metric-grid stats">
            <p>
              <span>近一年收益</span><b>{{ percent(detailStats.return1y) }}</b>
            </p>
            <p>
              <span>最大回撤</span><b>{{ percent(detailStats.maxDrawdown) }}</b>
            </p>
            <p>
              <span>年化波动</span><b>{{ percent(detailStats.annualVolatility) }}</b>
            </p>
            <p>
              <span>近20日平均成交额</span><b>{{ compactMoney(detailStats.averageAmount20) }}</b>
            </p>
          </div>
          <p class="notice">详情接口不可用时使用同日盘后快照指标，避免页面空白。</p>
        </article>
      </section>
      <section class="detail-grid">
        <article class="panel-q evidence">
          <span>INVESTMENT CASE</span>
          <h3>结论与反证</h3>
          <div class="positive">
            <i>+</i>
            <p><b>核心理由</b>{{ selectedStock.reason }}</p>
          </div>
          <div class="negative">
            <i>!</i>
            <p><b>可能推翻结论</b>{{ selectedStock.counter }}</p>
          </div>
          <footer>财报截止 {{ selectedStock.reportDate }} · 请结合最新公告复核</footer>
        </article>
        <article class="panel-q dimensions">
          <span>FACTOR SCORE</span>
          <h3>六维得分</h3>
          <div
            v-for="d in [
              { n: '财务质量', v: selectedStock.quality, m: 25 },
              { n: '成长能力', v: selectedStock.growth, m: 20 },
              { n: '估值水平', v: selectedStock.valuation, m: 20 },
              { n: '中期趋势', v: selectedStock.trend, m: 15 },
              { n: '风险稳定', v: selectedStock.risk, m: 10 },
              { n: '流动性', v: selectedStock.liquidity, m: 10 },
            ]"
            :key="d.n"
          >
            <label
              >{{ d.n }}<b>{{ d.v }}/{{ d.m }}</b></label
            >
            <p><i :style="{ width: `${(d.v / d.m) * 100}%` }"></i></p>
          </div>
        </article>
      </section>
      <section class="detail-grid lower">
        <article class="panel-q budget">
          <span>POSITION CALCULATOR</span>
          <h3>预算换算</h3>
          <label
            >本次可用预算
            <span><b>¥</b><input type="number" min="0" step="1000" v-model.number="budget" /></span
          ></label>
          <div class="budget-results">
            <p>
              <span>建议仓位</span
              ><b>{{
                selectedStock.position[1]
                  ? `${selectedStock.position[0]}–${selectedStock.position[1]}%`
                  : '不建议'
              }}</b>
            </p>
            <p>
              <span>按区间中值估算</span><b>{{ quantity }} 股</b>
            </p>
            <p>
              <span>预计占用</span><b>{{ money(invested) }}</b>
            </p>
          </div>
          <small>仅按本次预算与 100 股整数单位换算，不代表完整资产配置建议。</small>
        </article>
        <article class="panel-q valuation">
          <span>VALUATION SNAPSHOT</span>
          <h3>估值快照</h3>
          <div>
            <p>
              <span>PE (TTM)</span><b>{{ selectedStock.pe ?? '—' }}</b
              ><small>市盈率</small>
            </p>
            <p>
              <span>PB</span><b>{{ selectedStock.pb ?? '—' }}</b
              ><small>市净率</small>
            </p>
            <p>
              <span>置信度</span><b>{{ selectedStock.confidence }}%</b><small>数据完整性</small>
            </p>
          </div>
          <p class="notice">估值低不等于风险低，需要与质量和成长同时判断。</p>
        </article>
      </section>
      <StockResearchWorkspace
        :user="user"
        :stock="selectedStock"
        :financials="stockDetail?.financials || []"
      />
    </template>

    <template v-else-if="tab === 'portfolio'">
      <section class="section-head">
        <div>
          <span>SMART PORTFOLIO</span>
          <h2>我的持仓</h2>
        </div>
        <p>
          {{
            user
              ? cloudResearchAvailable
                ? '本机实时备份 · 已连接 Supabase 云端同步'
                : '本机已保存 · 云端持仓表待部署'
              : '保存在当前浏览器；登录后可同步云端。'
          }}不连接券商。
        </p>
      </section>
      <form class="holding-form" @submit.prevent="addHolding">
        <label class="holding-lookup"
          ><input
            v-model="form.code"
            inputmode="numeric"
            maxlength="6"
            autocomplete="off"
            placeholder="输入股票代码，如 600"
            required
            @focus="updateHoldingLookup('code')"
            @input="updateHoldingLookup('code')"
            @blur="closeHoldingSuggestions"
            @keydown.down.prevent="moveHoldingSuggestion(1)"
            @keydown.up.prevent="moveHoldingSuggestion(-1)"
            @keydown.enter.prevent="acceptHoldingSuggestion"
            @keydown.esc="holdingLookupField = ''"
          />
          <span
            v-if="holdingLookupField === 'code' && holdingSuggestions.length"
            class="holding-suggestions"
            ><button
              v-for="(stock, index) in holdingSuggestions"
              :key="stock.code"
              type="button"
              :class="{ active: index === holdingSuggestionIndex }"
              @mousedown.prevent="chooseHoldingStock(stock)"
            >
              <b>{{ stock.code }}</b
              ><span>{{ stock.name }}</span
              ><small>{{ stock.industry || '行业未知' }}</small>
            </button></span
          >
        </label>
        <label class="holding-lookup"
          ><input
            v-model="form.name"
            autocomplete="off"
            placeholder="输入名称，如 徐工"
            required
            @focus="updateHoldingLookup('name')"
            @input="updateHoldingLookup('name')"
            @blur="closeHoldingSuggestions"
            @keydown.down.prevent="moveHoldingSuggestion(1)"
            @keydown.up.prevent="moveHoldingSuggestion(-1)"
            @keydown.enter.prevent="acceptHoldingSuggestion"
            @keydown.esc="holdingLookupField = ''"
          />
          <span
            v-if="holdingLookupField === 'name' && holdingSuggestions.length"
            class="holding-suggestions"
            ><button
              v-for="(stock, index) in holdingSuggestions"
              :key="stock.code"
              type="button"
              :class="{ active: index === holdingSuggestionIndex }"
              @mousedown.prevent="chooseHoldingStock(stock)"
            >
              <b>{{ stock.name }}</b
              ><span>{{ stock.code }}</span
              ><small>{{ stock.industry || '行业未知' }}</small>
            </button></span
          >
        </label>
        <input
          type="number"
          step=".01"
          min=".01"
          v-model="form.cost"
          placeholder="持仓成本"
          required
        /><input
          type="number"
          step="100"
          min="100"
          v-model="form.shares"
          placeholder="股数"
          required
        /><button>添加持仓</button>
      </form>
      <LegacyImport kind="holdings" :user="user" @imported="loadPersonal" />
      <button :disabled="personalLoading" @click="loadPersonal">
        {{ personalLoading ? '同步中…' : '刷新／重试持仓同步' }}
      </button>
      <section class="portfolio-summary">
        <div>
          <span>持仓估值</span><b>{{ money(totalValue) }}</b>
        </div>
        <div>
          <span>持仓数量</span><b>{{ holdings.length }}</b>
        </div>
        <div>
          <span>建议调整</span
          ><b>{{ portfolio.filter((h) => /加仓|减仓|集中度/.test(h.advice.action)).length }} 只</b>
        </div>
        <div>
          <span>同步状态</span
          ><b>{{ user && cloudResearchAvailable ? '云端已同步' : '本机持久化' }}</b>
        </div>
      </section>
      <section class="stock-table">
        <div class="s-row p-row s-head">
          <span>标的</span><span>成本 / 现价</span><span>数量 / 占比</span><span>市值</span
          ><span>浮动盈亏</span><span>量化建议</span><span></span>
        </div>
        <div class="s-row p-row" v-for="(h, i) in portfolio" :key="`${h.code}-${i}`">
          <span
            ><b>{{ h.name }}</b
            ><small>{{ h.code }} · 模型分 {{ h.score ?? '—' }}</small></span
          ><span
            ><b>¥{{ h.cost.toFixed(2) }} / ¥{{ h.price.toFixed(2) }}</b></span
          ><span
            ><b>{{ h.shares }} 股</b><small>组合占比 {{ h.weight.toFixed(1) }}%</small></span
          ><span
            ><b>{{ money(h.value) }}</b></span
          ><span
            ><b :class="h.pnl >= 0 ? 'up' : 'down'">{{ money(h.pnl) }}</b
            ><small :class="h.pnlRate >= 0 ? 'up' : 'down'">{{ percent(h.pnlRate) }}</small></span
          ><span class="holding-advice"
            ><b :class="h.advice.tone">{{ h.advice.action }}</b
            ><small>{{ h.advice.reason }}</small
            ><button class="advice-detail" @click="selectedHolding = h">
              查看完整判断 →
            </button></span
          ><span><button class="remove" @click="removeHolding(i)">移除</button></span>
        </div>
        <div v-if="!holdings.length" class="empty-q">
          还没有持仓，添加后会自动计算组合占比、浮动盈亏与量化建议。
        </div>
      </section>
      <PortfolioRisk :portfolio="portfolio" />
      <p class="portfolio-note">
        建议依据盘后量化快照生成，不读取券商账户，也不构成投资建议；“加仓”应结合你的总资产、现金计划和单股风险上限执行。
      </p>
      <div v-if="selectedHolding" class="advice-modal" @click.self="selectedHolding = null">
        <article>
          <button class="modal-close" @click="selectedHolding = null">×</button>
          <header>
            <span>POSITION DECISION</span>
            <h2>
              {{ selectedHolding.name }} <small>{{ selectedHolding.code }}</small>
            </h2>
            <div>
              <b :class="selectedHolding.advice.tone">{{ selectedHolding.advice.action }}</b
              ><em>目标仓位 {{ selectedHolding.advice.target }}</em>
            </div>
          </header>
          <section class="decision-summary">
            <span>判断结论</span>
            <p>{{ selectedHolding.advice.summary }}</p>
          </section>
          <div class="decision-metrics">
            <p>
              <span>综合评分</span><b>{{ selectedHolding.advice.score ?? '—' }}</b>
            </p>
            <p>
              <span>模型置信度</span><b>{{ selectedHolding.advice.confidence ?? '—' }}%</b>
            </p>
            <p>
              <span>组合占比</span><b>{{ selectedHolding.weight.toFixed(1) }}%</b>
            </p>
            <p>
              <span>持仓盈亏</span
              ><b :class="selectedHolding.pnlRate >= 0 ? 'up' : 'down'">{{
                percent(selectedHolding.pnlRate)
              }}</b>
            </p>
          </div>
          <div class="decision-columns">
            <section>
              <h3>支持当前判断的证据</h3>
              <ul>
                <li v-for="item in selectedHolding.advice.positives" :key="item">{{ item }}</li>
              </ul>
            </section>
            <section class="risk-column">
              <h3>风险与反证</h3>
              <ul>
                <li v-for="item in selectedHolding.advice.risks" :key="item">{{ item }}</li>
              </ul>
            </section>
          </div>
          <section class="execution-card">
            <span>执行方式</span>
            <p>{{ selectedHolding.advice.execution }}</p>
          </section>
          <section class="review-card">
            <span>需要重新评估的条件</span>
            <ul>
              <li v-for="item in selectedHolding.advice.conditions" :key="item">{{ item }}</li>
            </ul>
          </section>
          <footer>
            判断基于
            {{ data.updatedAt.slice(0, 10) }}
            盘后快照，不构成证券投资建议。执行前请复核公司公告、现金计划与总资产配置。
          </footer>
        </article>
      </div>
    </template>

    <template v-else-if="tab === 'journal'">
      <TradeJournal :user="user" :stocks="stocks" :snapshot-date="data.updatedAt.slice(0, 10)" />
    </template>

    <template v-else-if="tab === 'simulator'">
      <BacktestSimulator :disabled="demo" />
    </template>

    <template v-else>
      <section class="section-head">
        <div>
          <span>AUDITABLE MODEL</span>
          <h2>模型验证与数据</h2>
        </div>
        <p>回测结果不代表未来表现。</p>
      </section>
      <PaperPortfolio :account="demo ? null : data.paperPortfolio" :demo="demo" />
      <section class="section-head">
        <div>
          <span>ROLLING VALIDATION</span>
          <h2>滚动回测验证</h2>
        </div>
        <p>盘后流水线自动用已积累的真实评分快照前向重放，样本不足时明确说明</p>
        <button :disabled="pipelineLoading" @click="loadPipelineStatus">
          {{ pipelineLoading ? '刷新中…' : '刷新状态' }}
        </button>
      </section>
      <section
        v-if="
          data.validation &&
          (data.validation.status === 'complete' || data.validation.status === 'provisional')
        "
        class="validation-grid"
      >
        <article>
          <span>年化收益</span
          ><b :class="(data.validation.annualReturn || 0) >= 0 ? 'up' : 'down'">{{
            percent(data.validation.annualReturn)
          }}</b
          ><small>{{ data.validation.period }}</small>
        </article>
        <article>
          <span>最大回撤</span><b class="down">{{ percent(data.validation.maxDrawdown) }}</b
          ><small>同期策略净值高点回落</small>
        </article>
        <article>
          <span>相对等权基准超额</span
          ><b :class="(data.validation.excessReturn || 0) >= 0 ? 'up' : 'down'">{{
            percent(data.validation.excessReturn)
          }}</b
          ><small>基准收益 {{ percent(data.validation.benchmarkReturn) }}</small>
        </article>
        <article>
          <span>夏普比率</span><b>{{ data.validation.sharpe ?? '—' }}</b
          ><small>{{
            data.validation.status === 'provisional' ? '短样本，不可年化' : '完整样本'
          }}</small>
        </article>
      </section>
      <p v-else-if="data.validation" class="screen-disclaimer">
        {{ data.validation.message || data.validation.period || '滚动回测样本尚未积累完成。' }}
      </p>
      <section class="panel-q pipeline-panel">
        <span>PIPELINE STATUS</span>
        <h3>流水线与数据状态</h3>
        <p
          v-if="pipelineStatus?.latestAttempt?.status === 'failed'"
          class="detail-state warning"
          role="status"
        >
          最近一次同步在{{
            { collect: '采集', build: '评分', publish: '发布' }[
              pipelineStatus.latestAttempt.stage
            ] || '未知'
          }}阶段失败。
          {{ time(pipelineStatus.latestAttempt.updatedAt) }}
        </p>
        <div v-if="pipelineError" class="detail-state warning">
          {{ pipelineError }}（本地运行 npm run quant:server 后可查看）
        </div>
        <div v-else-if="pipelineLoading" class="detail-state">正在读取流水线状态…</div>
        <div v-else-if="pipelineStatus" class="pipeline-grid">
          <p>
            <span>最近同步</span><b>{{ pipelineStatus.lastSyncRun?.tradeDate || '暂无记录' }}</b
            ><small
              >状态 {{ pipelineStatus.lastSyncRun?.status || '—' }} · 覆盖
              {{
                pipelineStatus.lastSyncRun
                  ? (pipelineStatus.lastSyncRun.coverage * 100).toFixed(1) + '%'
                  : '—'
              }}</small
            >
          </p>
          <p>
            <span>快照模式</span><b>{{ pipelineStatus.snapshot?.mode || '—' }}</b
            ><small
              >{{ pipelineStatus.snapshot?.stockCount ?? '—' }} 只 · 参数指纹
              {{ pipelineStatus.snapshot?.paramFingerprint || '—' }}</small
            >
          </p>
          <p>
            <span>评分快照天数</span><b>{{ pipelineStatus.db?.scoreDays ?? '—' }}</b
            ><small
              >回测运行 {{ pipelineStatus.db?.backtestRuns ?? 0 }} 次 · 风险事件
              {{ pipelineStatus.db?.riskEvents ?? 0 }} 条</small
            >
          </p>
          <p>
            <span>采集失败</span><b>{{ pipelineStatus.collection?.failedCount ?? '—' }} 只</b
            ><small
              >{{ pipelineStatus.collection?.historySource || '—' }} ·
              {{ pipelineStatus.collection?.collectedAt?.slice(0, 16) || '—' }}</small
            >
          </p>
        </div>
        <div v-else class="detail-state">尚未读取流水线状态</div>
      </section>
      <section class="source-grid">
        <article v-for="s in data.sources" :key="s.name">
          <i :class="s.state"></i>
          <div>
            <b>{{ s.name }}</b
            ><span>{{ s.detail }}</span>
          </div>
          <em>{{ s.state === 'ready' ? '正常' : '需要连接' }}</em>
        </article>
      </section>
      <div class="disclaimer">
        <b>重要提示</b>
        <p>
          本页是研究与决策辅助工具，不构成证券投资建议。免费数据可能延迟、缺失或因上游变更而中断；实际决策前请复核上市公司公告与券商数据。
        </p>
      </div>
    </template>
  </div>
  <div v-else class="q-loading">
    <span></span>
    <p>正在读取量化分析…</p>
  </div>
</template>

<style scoped src="./assets/quant.css"></style>
