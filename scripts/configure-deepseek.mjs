import { createInterface } from 'node:readline/promises'
import { Writable } from 'node:stream'
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { quantRoot } from './runtime.mjs'

let muted = false
const output = new Writable({ write(chunk, _encoding, done) {
  if (!muted) process.stdout.write(chunk)
  done()
} })
const input = createInterface({ input: process.stdin, output, terminal: true })
try {
  if (!process.stdin.isTTY) throw new Error('请在交互式终端运行密钥配置命令。')
  process.stdout.write('请输入 DeepSeek API Key（输入不会显示）: ')
  muted = true
  const key = (await input.question('')).trim()
  muted = false
  process.stdout.write('\n')
  if (!/^sk-[A-Za-z0-9_-]+$/.test(key)) throw new Error('密钥格式不正确，应以 sk- 开头。')
  const path = join(quantRoot, '.env')
  const existing = existsSync(path) ? readFileSync(path, 'utf8') : ''
  const retained = existing.split(/\r?\n/).filter(line => !/^\s*(?:export\s+)?DEEPSEEK_(API_KEY|MODEL)\s*=/.test(line)).join('\n').trimEnd()
  writeFileSync(path, `${retained}\nDEEPSEEK_API_KEY=${key}\nDEEPSEEK_MODEL=deepseek-v4-flash\n`, { mode: 0o600 })
  console.log('配置已保存到 quant-service/.env。')
} catch (error) {
  console.error(error.message)
  process.exitCode = 1
} finally { input.close() }
