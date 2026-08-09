#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

api_started=0
api_pid=""
api_port="${QUANT_API_PORT:-8000}"

cleanup() {
  if [ "$api_started" = "1" ] && [ -n "$api_pid" ]; then
    kill "$api_pid" 2>/dev/null || true
    wait "$api_pid" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

if curl -fsS --max-time 1 "http://127.0.0.1:${api_port}/health" >/dev/null 2>&1; then
  echo "量化 API 已在 127.0.0.1:${api_port} 运行"
else
  if ! ./quant-service/.venv/bin/python -c 'import socket,sys
s=socket.socket()
try: s.bind(("127.0.0.1",int(sys.argv[1])))
except OSError: sys.exit(1)
finally: s.close()' "$api_port"; then
    old_port="$api_port"
    api_port="$(./quant-service/.venv/bin/python -c 'import socket
s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1]);s.close()')"
    echo "端口 ${old_port} 已被其他程序占用，自动改用 ${api_port}"
  fi
  export QUANT_API_PORT="$api_port"
  echo "正在启动量化 API: http://127.0.0.1:${api_port}"
  ./quant-service/run_server.sh &
  api_pid=$!
  api_started=1

  attempt=0
  until curl -fsS --max-time 1 "http://127.0.0.1:${api_port}/health" >/dev/null 2>&1; do
    if ! kill -0 "$api_pid" 2>/dev/null; then
      echo "量化 API 启动失败，请检查上方 Python 错误。" >&2
      exit 1
    fi
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 60 ]; then
      echo "量化 API 在 30 秒内未就绪。" >&2
      exit 1
    fi
    sleep 0.5
  done
  echo "量化 API 已就绪"
fi

export QUANT_API_PORT="$api_port"
npm run dev:web
