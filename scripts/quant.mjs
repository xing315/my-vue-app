import { ensurePython, python, quantEnv, run } from './runtime.mjs'

const [task, ...args] = process.argv.slice(2)
const commands = {
  server: ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', process.env.QUANT_API_PORT || '8000'],
  sync: ['-m', 'app.pipeline', 'all'],
  'db-init': ['-m', 'app.pipeline', 'db-init'],
  test: ['-m', 'pytest', '-q'],
}
try {
  if (!commands[task]) throw new Error(`未知任务：${task}`)
  await ensurePython()
  await run(python, [...commands[task], ...args], {
    env: quantEnv(task === 'sync' ? { QUANT_REQUIRE_SUPABASE_PUBLISH: '1' } : {}),
  })
} catch (error) {
  console.error(error.message)
  process.exitCode = 1
}
