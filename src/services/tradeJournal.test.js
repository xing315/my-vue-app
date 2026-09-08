import { beforeEach, expect, it, vi } from 'vitest'
import { journalStats, syncJournal } from './tradeJournal.js'
import { readPersonal, writePersonal, createRequestScope } from './personalCache.js'

beforeEach(() => {
  const values = new Map()
  vi.stubGlobal('localStorage', {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
  })
})
const user = { id: 'A' }
const row = {
  id: 'client-1',
  client_record_id: 'client-1',
  user_id: 'A',
  symbol: '600036',
  name: '银行',
  price: 10,
  shares: 100,
  side: 'buy',
  trade_date: '2026-09-01',
  reason: '记录',
  pending: true,
}

function clientMock() {
  const cloud = []
  const control = { fail: false, pauseRead: null, writes: 0 }
  return {
    cloud,
    control,
    from() {
      let payload,
        deleting = false
      const filters = []
      const request = {
        select() {
          return request
        },
        order() {
          return request
        },
        eq(key, value) {
          filters.push([key, value])
          return request
        },
        upsert(value) {
          payload = value
          return request
        },
        delete() {
          deleting = true
          return request
        },
        single() {
          return request
        },
        async then(resolve, reject) {
          try {
            if (!payload && !deleting && control.pauseRead) await control.pauseRead
            if (control.fail) return resolve({ error: { message: 'offline' } })
            if (payload) {
              control.writes++
              let existing = cloud.find(
                (item) =>
                  item.client_record_id === payload.client_record_id &&
                  item.user_id === payload.user_id,
              )
              if (!existing) {
                existing = { ...payload, id: 'server-' + cloud.length }
                cloud.push(existing)
              }
              return resolve({ data: { ...existing } })
            }
            if (deleting) {
              for (let i = cloud.length - 1; i >= 0; i--)
                if (filters.every(([key, value]) => cloud[i][key] === value)) cloud.splice(i, 1)
              return resolve({ error: null })
            }
            resolve({
              data: cloud
                .filter((item) => filters.every(([key, value]) => item[key] === value))
                .map((item) => ({ ...item })),
            })
          } catch (error) {
            reject(error)
          }
        },
      }
      return request
    },
  }
}

it('preserves pending records on failure, retries and does not duplicate successful uploads', async () => {
  const client = clientMock()
  writePersonal('journal', user, [row])
  client.control.fail = true
  expect((await syncJournal(client, user)).error).toContain('offline')
  expect(readPersonal('journal', user)[0].pending).toBe(true)
  client.control.fail = false
  await syncJournal(client, user)
  await syncJournal(client, user)
  expect(client.cloud).toHaveLength(1)
  expect(client.cloud[0].client_record_id).toBe('client-1')
  expect(readPersonal('journal', user)[0].pending).toBe(false)
})

it('recovers an uncertain successful upload using its client id', async () => {
  const client = clientMock()
  client.cloud.push({ ...row, id: 'server-1', pending: false })
  writePersonal('journal', user, [row])
  await syncJournal(client, user)
  expect(client.control.writes).toBe(0)
  expect(readPersonal('journal', user)).toHaveLength(1)
})

it('retains a failed delete tombstone until the cloud acknowledges deletion', async () => {
  const client = clientMock()
  client.cloud.push({ ...row, id: 'server-1', pending: false })
  writePersonal('journal', user, [{ ...row, deleted: true }])
  client.control.fail = true
  await syncJournal(client, user)
  expect(readPersonal('journal', user)[0].deleted).toBe(true)
  client.control.fail = false
  await syncJournal(client, user)
  expect(client.cloud).toEqual([])
  expect(readPersonal('journal', user)).toEqual([])
})

it('does not upload or overwrite caches after an account switches during a read', async () => {
  const client = clientMock(),
    scope = createRequestScope()
  let release
  client.control.pauseRead = new Promise((resolve) => {
    release = resolve
  })
  writePersonal('journal', user, [row])
  const pending = syncJournal(client, user, scope.start())
  scope.invalidate()
  release()
  expect(await pending).toBeNull()
  expect(client.control.writes).toBe(0)
  expect(readPersonal('journal', { id: 'B' })).toEqual([])
  expect(readPersonal('journal', user)[0].pending).toBe(true)
})

it('computes weighted cost and partial sales and ignores unmatched oversells', () => {
  const rows = [
    { ...row, shares: 100, price: 10 },
    { ...row, trade_date: '2026-09-02', shares: 100, price: 20 },
    { ...row, trade_date: '2026-09-03', side: 'sell', shares: 100, price: 18 },
    { ...row, trade_date: '2026-09-04', side: 'sell', shares: 200, price: 12 },
  ]
  expect(journalStats(rows)).toMatchObject({ realized: 0, closed: 2, winRate: 0.5, open: 0 })
})
