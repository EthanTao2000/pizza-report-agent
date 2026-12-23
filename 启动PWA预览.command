#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [[ ! -f "pwa/index.html" ]]; then
  echo "尚未找到 pwa/index.html，正在为您生成最新月份的 PWA..."
  DEFAULT_MONTH="$(.venv/bin/python -c 'import datetime as dt; t=dt.date.today().replace(day=1)-dt.timedelta(days=1); print(t.strftime("%Y-%m"))')"
  .venv/bin/python run.py "$DEFAULT_MONTH" --format pwa
fi

PORT=8765
LOCAL_IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || echo "")"

echo "=========================================="
echo "      至尊比萨 · PWA 本地预览服务"
echo "=========================================="
echo ""
echo "本机访问与安装：http://localhost:${PORT}"
if [[ -n "$LOCAL_IP" ]]; then
  echo "同 Wi-Fi 手机访问：http://${LOCAL_IP}:${PORT}"
fi
echo ""
echo "提示：按 Ctrl + C 可停止预览服务。"
echo ""

(sleep 1 && open "http://localhost:${PORT}") &
exec .venv/bin/python -m http.server "$PORT" --directory pwa --bind 0.0.0.0
