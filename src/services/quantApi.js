export class ApiError extends Error {
  constructor(message, { code = 'REQUEST_FAILED', status = 0, retryable = true } = {}) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.retryable = retryable
  }
}

export async function fetchJson(url, { timeout = 5000, ...options } = {}) {
  let response
  try {
    response = await fetch(url, {
      ...options,
      signal: options.signal || AbortSignal.timeout(timeout),
    })
  } catch (error) {
    throw new ApiError(error.name === 'TimeoutError' ? '请求超时' : '网络连接失败', {
      code: error.name === 'TimeoutError' ? 'TIMEOUT' : 'NETWORK_ERROR',
    })
  }
  let payload = null
  try {
    payload = await response.json()
  } catch {
    /* invalid JSON is handled below */
  }
  if (!response.ok) {
    const info = payload?.error || {}
    throw new ApiError(info.message || payload?.detail || `HTTP ${response.status}`, {
      code: info.code || `HTTP_${response.status}`,
      status: response.status,
      retryable: info.retryable ?? response.status >= 500,
    })
  }
  if (payload == null)
    throw new ApiError('服务返回了无效数据', {
      code: 'INVALID_JSON',
      status: response.status,
      retryable: true,
    })
  return payload
}

export function dataMetadata(payload = {}) {
  return {
    asOfDate: payload.asOfDate || String(payload.updatedAt || '').slice(0, 10) || null,
    liveQuoteTime: payload.liveQuoteTime || payload.liveQuoteAt || null,
    dataMode: payload.dataMode || payload.mode || 'unknown',
    modelVersion: payload.modelVersion || null,
  }
}
