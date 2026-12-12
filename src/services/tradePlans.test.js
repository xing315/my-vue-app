import { expect, it } from 'vitest'
import { reviewReasons } from './tradePlans.js'

it('keeps date reviews available offline and suppresses acknowledged snapshot conditions', () => {
  const plan = { reviewDate: '2026-12-12', entry: 12, risk: 8, minScore: 65 }
  const stock = { price: 10, score: 60, flags: ['风险'] }
  expect(reviewReasons(plan, null, undefined, '2026-12-12')).toEqual(['复查已到期'])
  expect(reviewReasons(plan, stock, '2026-12-11', '2026-12-12')).toEqual([
    '复查已到期',
    '快照价格到达关注价',
    '模型评分低于阈值',
    '当前快照有风险标签',
  ])
  expect(
    reviewReasons(
      { ...plan, reviewedSnapshot: '2026-12-11', reviewDate: '' },
      stock,
      '2026-12-11',
      '2026-12-12',
    ),
  ).toEqual([])
})
