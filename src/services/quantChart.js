export function chartStats(bars) {
  const closes = bars.map((b) => b.close).filter(Number.isFinite)
  if (!closes.length) return {}
  let peak = closes[0],
    maxDrawdown = 0
  const returns = []
  for (let i = 0; i < closes.length; i++) {
    peak = Math.max(peak, closes[i])
    maxDrawdown = Math.min(maxDrawdown, closes[i] / peak - 1)
    if (i) returns.push(closes[i] / closes[i - 1] - 1)
  }
  const recent = returns.slice(-250),
    mean = recent.reduce((a, b) => a + b, 0) / Math.max(recent.length, 1)
  const variance = recent.reduce((a, b) => a + (b - mean) ** 2, 0) / Math.max(recent.length - 1, 1)
  const amounts = bars
    .slice(-20)
    .map((b) => b.amount)
    .filter(Number.isFinite)
  return {
    startDate: bars[0].date,
    endDate: bars.at(-1).date,
    tradingDays: bars.length,
    periodReturn: closes.at(-1) / closes[0] - 1,
    return1y: closes.at(-1) / closes[Math.max(0, closes.length - 240)] - 1,
    maxDrawdown,
    annualVolatility: Math.sqrt(variance) * Math.sqrt(250),
    high: Math.max(...bars.map((b) => b.high).filter(Number.isFinite)),
    low: Math.min(...bars.map((b) => b.low).filter(Number.isFinite)),
    averageAmount20: amounts.reduce((a, b) => a + b, 0) / Math.max(amounts.length, 1),
  }
}

export function addMovingAverages(bars) {
  for (const days of [5, 20, 60, 120, 250])
    for (let i = 0; i < bars.length; i++) {
      if (i + 1 < days) bars[i][`ma${days}`] = null
      else
        bars[i][`ma${days}`] =
          bars.slice(i - days + 1, i + 1).reduce((sum, row) => sum + row.close, 0) / days
    }
  return bars
}
