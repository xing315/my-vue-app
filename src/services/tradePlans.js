export function reviewReasons(plan, stock, snapshotDate, today) {
  if (plan.closed) return []
  const reasons = []
  if (plan.reviewDate && plan.reviewDate <= today) reasons.push('复查已到期')
  if (!stock || !snapshotDate || snapshotDate <= (plan.reviewedSnapshot || '')) return reasons
  if (Number.isFinite(stock.price) && stock.price > 0) {
    if (plan.entry && stock.price <= plan.entry) reasons.push('快照价格到达关注价')
    if (plan.risk && stock.price <= plan.risk) reasons.push('快照价格触及风险线')
  }
  if (plan.minScore !== '' && Number.isFinite(stock.score) && stock.score < plan.minScore)
    reasons.push('模型评分低于阈值')
  if (stock.flags?.length) reasons.push('当前快照有风险标签')
  return reasons
}
export const shanghaiToday = () =>
  new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format()
