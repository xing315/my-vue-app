import { beforeEach, expect, it, vi } from 'vitest'
import { readPersonal, writePersonal } from './services/personalCache.js'

const control = vi.hoisted(() => ({ error: null, upserts: [], deletes: [] }))
vi.mock('./supabase.js', () => ({
  supabase: {
    from: () => {
      let payload,
        deleting = false
      const filters = {}
      const query = {
        upsert(row) {
          payload = row
          control.upserts.push(row)
          return query
        },
        delete() {
          deleting = true
          return query
        },
        eq(key, value) {
          filters[key] = value
          return query
        },
        select() {
          return query
        },
        single() {
          return query
        },
        then(resolve) {
          if (deleting) control.deletes.push(filters)
          resolve({ data: payload ? { ...payload, id: 'server' } : null, error: control.error })
        },
      }
      return query
    },
  },
}))
import { syncHoldings } from './research.js'

beforeEach(() => {
  const values = new Map()
  vi.stubGlobal('localStorage', {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
  })
  control.error = null
  control.upserts = []
  control.deletes = []
})

it('keeps edited holdings on failure and retries without repeat writes after success', async () => {
  const user = { id: 'A' }
  const cloud = [{ code: '600036', name: 'bank', shares: 100, cost: 10, id: 'server' }]
  writePersonal('holdings', user, [{ ...cloud[0], shares: 300, pending: true }])
  control.error = { message: 'offline' }
  const failed = await syncHoldings(user, cloud)
  expect(failed.holdings[0].shares).toBe(300)
  expect(failed.syncError).toContain('offline')
  expect(readPersonal('holdings', user)[0].pending).toBe(true)
  control.error = null
  const success = await syncHoldings(user, cloud)
  await syncHoldings(user, success.holdings)
  expect(control.upserts).toHaveLength(2)
  expect(readPersonal('holdings', user)[0].pending).toBe(false)
  expect(readPersonal('holdings', { id: 'B' })).toEqual([])
})

it('deletes an uncertain upload by user and symbol, not by a possibly absent server id', async () => {
  const user = { id: 'A' }
  writePersonal('holdings', user, [{ code: '600036', pending: true, deleted: true }])
  await syncHoldings(user, [])
  expect(control.deletes).toEqual([{ user_id: 'A', symbol: '600036' }])
  expect(readPersonal('holdings', user)).toEqual([])
})
