import { readPersonal, writePersonal } from './personalCache.js'

export function journalStats(rows) {
  const books = new Map()
  let realized = 0,
    closed = 0,
    wins = 0
  for (const row of [...rows].sort((a, b) =>
    `${a.trade_date}${a.created_at || ''}`.localeCompare(`${b.trade_date}${b.created_at || ''}`),
  )) {
    const book = books.get(row.symbol) || { shares: 0, cost: 0 }
    const shares = Number(row.shares),
      price = Number(row.price)
    if (!Number.isFinite(shares) || !Number.isFinite(price) || shares <= 0 || price <= 0) continue
    if (row.side === 'buy') {
      book.cost += shares * price
      book.shares += shares
    } else {
      const matched = Math.min(shares, book.shares)
      const average = book.shares ? book.cost / book.shares : 0
      if (matched > 0) {
        const pnl = matched * (price - average)
        realized += pnl
        closed++
        if (pnl > 0) wins++
      }
      book.shares -= matched
      book.cost = Math.max(0, book.cost - matched * average)
    }
    books.set(row.symbol, book)
  }
  return {
    count: rows.length,
    realized,
    closed,
    winRate: closed ? wins / closed : 0,
    open: [...books.values()].filter((book) => book.shares > 0).length,
  }
}

const normalize = (row) => ({
  ...row,
  price: Number(row.price),
  shares: Number(row.shares),
  pending: false,
})
const recordKey = (row) => row.client_record_id || row.id
const payloadFor = (row, user) =>
  Object.fromEntries([
    ['user_id', user.id],
    ['client_record_id', recordKey(row)],
    ...[
      'symbol',
      'name',
      'side',
      'trade_date',
      'price',
      'shares',
      'reason',
      'review',
      'score_at_trade',
      'snapshot_date',
    ].map((key) => [key, row[key] ?? null]),
  ])

export async function syncJournal(client, user, active = () => true) {
  const local = readPersonal('journal', user)
  if (!user || !active()) return { rows: local, cloudAvailable: false, error: '' }
  const { data, error } = await client
    .from('quant_trade_journal')
    .select('*')
    .eq('user_id', user.id)
    .order('trade_date', { ascending: false })
    .order('created_at', { ascending: false })
  if (!active()) return null
  if (error)
    return {
      rows: local,
      cloudAvailable: false,
      error: `云端读取失败，本机记录已保留：${error.message}`,
    }
  const cloud = (data || []).map(normalize)
  const pending = local.filter((row) => row.pending)
  let failure = ''
  const remaining = []
  for (const row of pending) {
    if (!active()) return null
    const existing = cloud.find((item) => recordKey(item) === recordKey(row) || item.id === row.id)
    if (existing && !row.deleted) continue
    try {
      if (row.deleted) {
        const result = await client
          .from('quant_trade_journal')
          .delete()
          .eq('user_id', user.id)
          .eq(
            existing?.client_record_id ? 'client_record_id' : 'id',
            existing ? existing.client_record_id || existing.id : recordKey(row),
          )
        if (result.error) throw result.error
        const index = cloud.findIndex(
          (item) => recordKey(item) === recordKey(row) || item.id === row.id,
        )
        if (index >= 0) cloud.splice(index, 1)
      } else {
        const result = await client
          .from('quant_trade_journal')
          .upsert(payloadFor(row, user), {
            onConflict: 'user_id,client_record_id',
            ignoreDuplicates: false,
          })
          .select()
          .single()
        if (result.error) throw result.error
        cloud.push(normalize(result.data))
      }
    } catch (error) {
      remaining.push(row)
      failure = `同步失败，待同步记录已保留：${error.message}`
    }
    if (!active()) return null
  }
  const keys = new Set(remaining.map(recordKey))
  const rows = [...cloud.filter((row) => !keys.has(recordKey(row))), ...remaining].sort((a, b) =>
    String(b.trade_date).localeCompare(String(a.trade_date)),
  )
  writePersonal('journal', user, rows)
  return { rows, cloudAvailable: true, error: failure }
}
