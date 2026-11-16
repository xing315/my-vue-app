import { spawn } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { join } from 'node:path'
import { parseEnv } from 'node:util'

export const root = fileURLToPath(new URL('../', import.meta.url))
export const quantRoot = join(root, 'quant-service')
export const windows = process.platform === 'win32'
export const python = join(quantRoot, '.venv', windows ? 'Scripts/python.exe' : 'bin/python')

export function start(command, args, options = {}) {
  const child = spawn(command, args, { cwd: quantRoot, stdio: 'inherit', ...options })
  // Register immediately so a fast exit or missing executable is never lost.
  child.done = new Promise((resolve, reject) => {
    child.once('error', reject)
    child.once('exit', (code, signal) => resolve(code ?? (signal ? 1 : 0)))
  })
  child.done.catch(() => {})
  return child
}

export async function run(command, args, options) {
  const code = await start(command, args, options).done
  if (code !== 0) throw new Error(`${command} 退出，状态码 ${code}`)
}

export function quantEnv(extra = {}) {
  const path = join(quantRoot, '.env')
  return { ...(existsSync(path) ? parseEnv(readFileSync(path, 'utf8')) : {}), ...process.env,
    PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', ...extra }
}

export async function ensurePython() {
  console.log(`当前系统：${process.platform}，Python：${python}`)
  if (existsSync(python)) {
    await run(python, ['-c', 'import sys; assert sys.version_info >= (3, 11), "Python 3.11+ required"'])
    return
  }
  const candidates = windows ? [['py', ['-3']], ['python', []], ['python3', []]] : [['python3', []], ['python', []]]
  for (const [command, prefix] of candidates) {
    try {
      await run(command, [...prefix, '-c', 'import sys; assert sys.version_info >= (3, 11)'], { stdio: 'ignore' })
    } catch { continue }
    await run(command, [...prefix, '-m', 'venv', join(quantRoot, '.venv')])
    await run(python, ['-m', 'pip', 'install', '-r', 'requirements.txt'])
    return
  }
  throw new Error('请先安装 Python 3.11 或以上版本，并加入 PATH。')
}

export async function stop(child) {
  if (!child || child.exitCode !== null || child.signalCode !== null) return
  if (windows && child.pid) {
    // Windows virtualenv launchers can own another Python process.
    try {
      await run('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore' })
      return
    } catch { /* Fall back if the process exited while taskkill was starting. */ }
  }
  child.kill('SIGTERM')
  let timer
  await Promise.race([child.done.catch(() => {}), new Promise(resolve => {
    timer = setTimeout(() => { child.kill('SIGKILL'); resolve() }, 3000)
  })])
  clearTimeout(timer)
}
