import net from 'node:net'
import { setTimeout as delay } from 'node:timers/promises'
import { join } from 'node:path'
import { ensurePython, python, quantEnv, root, start, stop } from './runtime.mjs'

async function healthy(port) {
  try {
    const response = await fetch(`http://127.0.0.1:${port}/health`, { signal: AbortSignal.timeout(1000) })
    return response.ok && (await response.json()).status === 'ok'
  } catch { return false }
}

function availablePort(port) {
  return new Promise((resolve, reject) => {
    const server = net.createServer()
    server.once('error', reject)
    server.listen(port, '127.0.0.1', () => {
      const selected = server.address().port
      server.close(() => resolve(selected))
    })
  })
}

let api, web, stopping = false
async function cleanup() { await Promise.all([stop(web), stop(api)]) }
for (const signal of ['SIGINT', 'SIGTERM']) {
  process.on(signal, () => {
    if (stopping) return
    stopping = true
    void cleanup().finally(() => process.exit(0))
  })
}

try {
  let port = Number(process.env.QUANT_API_PORT || 8000)
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('QUANT_API_PORT 必须为 1–65535')
  if (await healthy(port)) {
    console.log(`复用量化 API：http://127.0.0.1:${port}`)
  } else {
    await ensurePython()
    try { await availablePort(port) } catch (error) {
      if (error.code !== 'EADDRINUSE') throw error
      port = await availablePort(0)
      console.log(`原端口已占用，量化 API 改用 ${port}`)
    }
    console.log(`启动量化 API：http://127.0.0.1:${port}`)
    api = start(python, ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', String(port)], {
      env: quantEnv({ QUANT_API_PORT: String(port) }),
    })
    const ready = async () => {
      for (let i = 0; i < 60; i++) {
        if (stopping || api.exitCode !== null || api.signalCode !== null) throw new Error('量化 API 已停止')
        if (await healthy(port)) return
        await delay(500)
      }
      throw new Error('量化 API 未在等待时间内就绪，请检查上方错误。')
    }
    await Promise.race([ready(), api.done.then(code => { throw new Error(`量化 API 启动失败：${code}`) })])
  }
  if (!stopping) {
    web = start(process.execPath, [join(root, 'node_modules/vite/bin/vite.js')], {
      cwd: root, env: { ...process.env, QUANT_API_PORT: String(port) },
    })
    process.exitCode = await Promise.race([
      web.done,
      ...(api ? [api.done.then(code => { throw new Error(`量化 API 意外退出：${code}`) })] : []),
    ])
  }
} catch (error) {
  console.error(error.message)
  process.exitCode = 1
} finally {
  await cleanup()
}
