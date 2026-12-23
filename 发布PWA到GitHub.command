#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

echo "=========================================="
echo "   至尊比萨 · 发布 PWA 到 GitHub Pages"
echo "=========================================="
echo ""

if [[ ! -f "pwa/index.html" || ! -f "pwa/data.json" ]]; then
  echo "未检测到 pwa/ 构建产物，正在自动生成最新月份的 PWA..."
  DEFAULT_MONTH="$(.venv/bin/python -c 'import datetime as dt; t=dt.date.today().replace(day=1)-dt.timedelta(days=1); print(t.strftime("%Y-%m"))')"
  .venv/bin/python run.py "$DEFAULT_MONTH" --format pwa
  echo ""
fi

REMOTE_URL="$(git remote get-url origin)"
LATEST_MONTH="$(.venv/bin/python -c 'import json; print(json.load(open("pwa/data.json", encoding="utf-8"))["latest_month"])')"
GEN_AT="$(.venv/bin/python -c 'import json; print(json.load(open("pwa/data.json", encoding="utf-8"))["generated_at"])')"

echo "目标仓库：${REMOTE_URL}"
echo "目标分支：gh-pages"
echo "数据版本：截至 ${LATEST_MONTH}（生成于 ${GEN_AT}）"
echo ""

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

cp -R pwa/. "$TMP_DIR/"

pushd "$TMP_DIR" >/dev/null
git init -q -b gh-pages
git add -A
git commit -q -m "deploy: 更新至尊比萨 PWA 经营报告（截至 ${LATEST_MONTH}）"
git push -f "$REMOTE_URL" gh-pages:gh-pages
popd >/dev/null

echo ""
echo "✅ 已推送到 GitHub 的 gh-pages 分支！"
echo ""
echo "在线访问地址（首次需在 GitHub 仓库 Settings -> Pages 启用 gh-pages 分支）："
echo "  https://ethantao2000.github.io/pizza-report-agent/"
echo ""
echo "手机安装方法："
echo "  • iPhone (Safari)：打开网址 → 点底部「分享」→「添加到主屏幕」"
echo "  • Android (Chrome)：打开网址 → 点「安装应用」或菜单「添加到主屏幕」"
echo ""

if [[ -t 0 ]]; then
  read -n 1 -s -r -p "按任意键关闭此窗口..."
  echo ""
fi
