import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, dataMetadata, fetchJson } from './quantApi.js'

afterEach(() => vi.restoreAllMocks())

describe('quant API client', () => {
  it('normalizes snapshot metadata', () => {
    expect(
      dataMetadata({ updatedAt: '2026-09-01T16:00:00+08:00', mode: 'live', modelVersion: 'v1' }),
    ).toEqual({ asOfDate: '2026-09-01', liveQuoteTime: null, dataMode: 'live', modelVersion: 'v1' })
  })
  it('returns the server error contract', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          new Response(
            JSON.stringify({ error: { code: 'HTTP_503', message: '暂不可用', retryable: true } }),
            { status: 503, headers: { 'Content-Type': 'application/json' } },
          ),
        ),
    )
    await expect(fetchJson('/api/test')).rejects.toMatchObject({
      name: 'ApiError',
      code: 'HTTP_503',
      status: 503,
      retryable: true,
    })
  })
  it('rejects invalid JSON', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('broken', { status: 200 })))
    await expect(fetchJson('/api/test')).rejects.toBeInstanceOf(ApiError)
  })
})
