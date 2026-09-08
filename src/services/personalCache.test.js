import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  cacheKey,
  readPersonal,
  writePersonal,
  importCandidates,
  importPersonal,
  createRequestScope,
} from './personalCache.js'

beforeEach(() => {
  const data = new Map()
  vi.stubGlobal('localStorage', {
    getItem: (key) => data.get(key) ?? null,
    setItem: (key, value) => data.set(key, value),
  })
})
const a = { id: 'A' },
  b = { id: 'B' }

describe('personal cache isolation and migration', () => {
  it('separates guests, A and B, and never auto-imports guests on login', () => {
    writePersonal('journal', null, [{ id: 'guest' }])
    writePersonal('journal', a, [{ id: 'a' }])
    expect(readPersonal('journal', b)).toEqual([])
    expect(readPersonal('journal', null)[0].id).toBe('guest')
    expect(readPersonal('journal', a)[0].id).toBe('a')
    expect(cacheKey('holdings', a)).not.toBe(cacheKey('holdings', b))
  })
  it('migrates only owned legacy rows and retains the original backup', () => {
    const original = JSON.stringify([
      { id: 'one', user_id: 'A' },
      { id: 'two', user_id: 'B' },
      { id: 'unknown' },
    ])
    localStorage.setItem('quant-trade-journal-v1', original)
    expect(readPersonal('journal', a).map((row) => row.id)).toEqual(['one'])
    expect(readPersonal('journal', b).map((row) => row.id)).toEqual(['two'])
    expect(readPersonal('journal', null)).toEqual([])
    expect(importCandidates('journal', a).map((row) => row.id)).toEqual(['unknown'])
    expect(localStorage.getItem('quant-trade-journal-v1')).toBe(original)
    expect(readPersonal('journal', a)).toHaveLength(1)
  })
  it('requires explicit import, keeps identity stable and avoids repeat imports', () => {
    localStorage.setItem(
      'quant-holdings',
      JSON.stringify([{ code: '600036', shares: 100, cost: 10 }]),
    )
    expect(readPersonal('holdings', a)).toEqual([])
    const candidates = importCandidates('holdings', a)
    importPersonal('holdings', a, candidates)
    importPersonal('holdings', a, candidates)
    expect(readPersonal('holdings', a)).toHaveLength(1)
    expect(readPersonal('holdings', a)[0]).toMatchObject({ user_id: 'A', pending: true })
    expect(importCandidates('holdings', a)).toEqual([])
    expect(readPersonal('holdings', b)).toEqual([])
  })
  it('invalidates old requests on account change and unmount', () => {
    const scope = createRequestScope(),
      old = scope.start(),
      current = scope.start()
    expect(old()).toBe(false)
    expect(current()).toBe(true)
    scope.invalidate()
    expect(current()).toBe(false)
  })
  it('preserves malformed legacy data instead of overwriting it', () => {
    localStorage.setItem('quant-holdings', '{broken')
    expect(() => readPersonal('holdings', a)).toThrow()
    expect(localStorage.getItem('quant-holdings')).toBe('{broken')
  })

  it('does not duplicate id-less legacy journal records through guest import or double submission', () => {
    localStorage.setItem(
      'quant-trade-journal-v1',
      JSON.stringify([{ symbol: '600036', shares: 100, price: 10 }]),
    )
    const guest = importCandidates('journal', null)
    importPersonal('journal', null, guest)
    importPersonal('journal', null, guest)
    expect(readPersonal('journal', null)).toHaveLength(1)
    const candidates = importCandidates('journal', a)
    expect(candidates).toHaveLength(1)
    importPersonal('journal', a, candidates)
    importPersonal('journal', a, candidates)
    expect(readPersonal('journal', a)).toHaveLength(1)
  })
})
