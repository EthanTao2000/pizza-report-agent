#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

echo "=========================================="
echo "   至尊比萨 · 发布加密 PWA 到 GitHub Pages"
echo "=========================================="
echo ""

# 1. 安全检查：必须先设置访问口令，禁止将明文财务数据推送到公开 GitHub Pages
if [[ ! -s ".pwa_passcode" && -z "${PIZZA_PWA_PASSCODE:-}" ]]; then
  echo "🔒 检测到尚未设置 PWA 访问口令。"
  echo "   为保护门店真实财务隐私，发布到 GitHub Pages 前需先设置一个本地加密口令。"
  echo ""
  while true; do
    read -r -s -p "请设置 PWA 访问口令（至少 4 位，输入时不可见）：" PASS1
    echo ""
    if [[ ${#PASS1} -lt 4 ]]; then
      echo "口令太短（至少 4 位），请重新输入。"
      echo ""
      continue
    fi
    read -r -s -p "请再次输入确认口令：" PASS2
    echo ""
    if [[ "$PASS1" != "$PASS2" ]]; then
      echo "两次输入不一致，请重新输入。"
      echo ""
      continue
    fi
    break
  done
  printf '%s\n' "$PASS1" > .pwa_passcode
  chmod 600 .pwa_passcode
  echo "✅ 口令已安全保存到本机 .pwa_passcode（不会上传 GitHub）。"
  echo ""
fi

# 2. 若还没有加密数据包（或存在明文 data.json），自动重新加密生成
if [[ ! -f "pwa/index.html" || ! -f "pwa/data.enc.json" || -f "pwa/data.json" ]]; then
  DEFAULT_MONTH="$(.venv/bin/python -c 'import datetime as dt; t=dt.date.today().replace(day=1)-dt.timedelta(days=1); print(t.strftime("%Y-%m"))')"
  echo "正在使用 AES-256-GCM 加密生成最新 PWA（${DEFAULT_MONTH}）..."
  .venv/bin/python run.py "$DEFAULT_MONTH" --format pwa
  echo ""
fi

# 3. 再次双重校验：严禁明文 data.json 存在
if [[ -f "pwa/data.json" ]]; then
  echo "❌ 安全中止：检测到明文 pwa/data.json，已阻止发布！"
  exit 1
fi

REMOTE_URL="$(git remote get-url origin)"
LATEST_MONTH="$(.venv/bin/python -c 'import json; print(json.load(open("pwa/data.enc.json", encoding="utf-8"))["latest_month"])')"
GEN_AT="$(.venv/bin/python -c 'import json; print(json.load(open("pwa/data.enc.json", encoding="utf-8"))["generated_at"])')"

echo "目标仓库：${REMOTE_URL}"
echo "目标分支：gh-pages（已启用 AES-256-GCM 端到端加密，无明文财务数据）"
echo "数据版本：截至 ${LATEST_MONTH}（生成于 ${GEN_AT}）"
echo ""

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

cp -R pwa/. "$TMP_DIR/"

pushd "$TMP_DIR" >/dev/null
git init -q -b gh-pages
git add -A
git commit -q -m "deploy: 更新加密版至尊比萨 PWA 经营报告（截至 ${LATEST_MONTH}）"
git push -f "$REMOTE_URL" gh-pages:gh-pages
popd >/dev/null

echo ""
echo "✅ 加密版 PWA 已推送到 GitHub 的 gh-pages 分支！"
echo "   （旧分支记录已被覆盖，gh-pages 中仅包含 AES-256 密文）"
echo ""
echo "在线访问地址（首次需在 GitHub Settings -> Pages 开启 gh-pages 分支）："
echo "  https://ethantao2000.github.io/pizza-report-agent/"
echo ""
echo "手机安装方法："
echo "  • iPhone (Safari)：打开网址 → 输入口令解锁 → 点底部「分享」→「添加到主屏幕」"
echo "  • Android (Chrome)：打开网址 → 输入口令解锁 → 点「安装应用」或「添加到主屏幕」"
echo ""

if [[ -t 0 ]]; then
  read -n 1 -s -r -p "按任意键关闭此窗口..."
  echo ""
fi
