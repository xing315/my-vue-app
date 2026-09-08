import { supabase } from '../supabase.js'

export async function fetchSupabaseScreen(context) {
  const columnMap = {
    quality: 'quality',
    growth: 'growth',
    valuation: 'valuation',
    trend: 'trend',
    risk: 'risk',
    liquidity: 'liquidity',
    pe: 'pe',
    pb: 'pb',
    roe: 'roe',
    grossMargin: 'gross_margin',
    revenueGrowth: 'revenue_growth',
    profitGrowth: 'profit_growth',
    cashflowPerShare: 'cashflow_per_share',
    return1y: 'return_1y',
    ma20Ratio: 'ma20_ratio',
    ma60Ratio: 'ma60_ratio',
    maxDrawdown: 'max_drawdown',
    volatility: 'volatility',
    averageAmount20: 'average_amount_20',
    positionMax: 'position_max',
    price: 'price',
    change: 'change_percent',
    score: 'score',
    confidence: 'confidence',
  }
  let request = supabase.from('quant_latest_scores').select('*', { count: 'exact' })
  if (!context.screen.includeExcluded) request = request.eq('excluded', false)
  if (context.screen.industries.length) request = request.in('industry', context.screen.industries)
  if (context.screen.onlyWatchlist) {
    if (!context.watchlist.length) {
      context.screenItems = []
      context.screenTotal = 0
      return
    }
    request = request.in('symbol', context.watchlist)
  }
  if (context.screen.boards.length) {
    const patterns = []
    if (context.screen.boards.includes('sh')) patterns.push('symbol.like.6%')
    if (context.screen.boards.includes('sz')) patterns.push('symbol.like.0%')
    if (context.screen.boards.includes('chinext')) patterns.push('symbol.like.3%')
    request = request.or(patterns.join(','))
  }
  if (context.screen.query.trim())
    request = request.or(
      `symbol.ilike.%${context.screen.query.trim()}%,name.ilike.%${context.screen.query.trim()}%`,
    )
  for (const [key, bounds] of Object.entries(context.screen.ranges)) {
    const column = columnMap[key]
    if (!column) continue
    if (bounds?.[0] != null) request = request.gte(column, bounds[0])
    if (bounds?.[1] != null) request = request.lte(column, bounds[1])
  }
  const sortColumn = columnMap[context.screen.sortField] || 'score'
  const from = (context.screenPage - 1) * context.screenPageSize
  const {
    data: rows,
    error,
    count,
  } = await request
    .order(sortColumn, { ascending: context.screen.sortDirection === 'asc', nullsFirst: false })
    .order('symbol', { ascending: true })
    .range(from, from + context.screenPageSize - 1)
  if (error) throw error
  context.screenItems = (rows || []).map((row) => ({
    ...row.detail,
    code: row.symbol,
    name: row.name,
    industry: row.industry,
    score: row.score,
    confidence: row.confidence,
    price: Number(row.price),
    change: Number(row.change_percent),
    quality: row.quality,
    growth: row.growth,
    valuation: row.valuation,
    trend: row.trend,
    risk: row.risk,
    liquidity: row.liquidity,
    pe: row.pe == null ? null : Number(row.pe),
    pb: row.pb == null ? null : Number(row.pb),
    position: [row.position_min, row.position_max],
    flags: row.detail?.flags || [],
    metrics: {
      ...(row.detail?.metrics || {}),
      roe: row.roe == null ? null : Number(row.roe),
      grossMargin: row.gross_margin,
      revenueGrowth: row.revenue_growth,
      profitGrowth: row.profit_growth,
      cashflowPerShare: row.cashflow_per_share,
      return1y: row.return_1y,
      ma20Ratio: row.ma20_ratio,
      ma60Ratio: row.ma60_ratio,
      maxDrawdown: row.max_drawdown,
      volatility: row.volatility,
      averageAmount20: row.average_amount_20,
    },
  }))
  context.screenTotal = count || 0
  context.screenTradeDate = rows?.[0]?.trade_date || context.data?.updatedAt?.slice(0, 10)
  return {
    items: context.screenItems || [],
    total: context.screenTotal || 0,
    tradeDate: context.screenTradeDate,
  }
}
