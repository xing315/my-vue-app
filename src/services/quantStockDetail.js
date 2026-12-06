import { supabase } from '../supabase.js'
import { addMovingAverages, chartStats } from './quantChart.js'

const chartShardCache = new Map()

export async function loadRemoteDetail(symbol) {
  const shard = String(Number(symbol) % 64).padStart(2, '0')
  let payload = chartShardCache.get(shard)
  if (!payload) {
    const { data } = supabase.storage
      .from('quant-stock-charts')
      .getPublicUrl(`v1/shard-${shard}.json.gz`)
    const response = await fetch(data.publicUrl, { signal: AbortSignal.timeout(5000) })
    if (!response.ok) throw new Error(`线上图表 HTTP ${response.status}`)
    const compressed = await response.arrayBuffer()
    if (typeof DecompressionStream === 'undefined')
      throw new Error('当前浏览器不支持 gzip 图表解压')
    const stream = new Blob([compressed]).stream().pipeThrough(new DecompressionStream('gzip'))
    payload = JSON.parse(await new Response(stream).text())
    chartShardCache.set(shard, payload)
  }
  const item = payload.stocks?.[symbol]
  if (!item) throw new Error('线上图表分片中没有该股票')
  const bars = addMovingAverages(
    item.b.map((row) => ({
      date: row[0],
      open: row[1],
      high: row[2],
      low: row[3],
      close: row[4],
      volume: row[5],
      amount: row[6],
    })),
  )
  return {
    symbol,
    bars,
    financials: item.f ? [item.f] : [],
    stats: chartStats(bars),
    dataScope: item.scope,
  }
}
