#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

echo "=========================================="
echo "      至尊比萨 · 设置 PWA 访问口令"
echo "=========================================="
echo ""
echo "说明："
echo "  • 口令仅保存在本机 .pwa_passcode（已加入 .gitignore，绝不上传 GitHub）。"
echo "  • 设置后，生成 PWA 时会自动用 AES-256-GCM 加密财务数据，只发布密文。"
echo "  • 手机首次打开输入一次口令即可记住，下次打开自动解锁。"
echo ""

while true; do
  read -r -s -p "请输入新的 PWA 访问口令（建议 6 位以上）：" PASS1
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
echo ""
echo "✅ 口令已安全保存到本机 .pwa_passcode！"

# 自动用最新月份重新加密生成 pwa/
DEFAULT_MONTH="$(.venv/bin/python -c 'import datetime as dt; t=dt.date.today().replace(day=1)-dt.timedelta(days=1); print(t.strftime("%Y-%m"))')"
echo ""
echo "正在用新口令重新加密生成 ${DEFAULT_MONTH} PWA..."
.venv/bin/python run.py "$DEFAULT_MONTH" --format pwa

echo ""
read -r -p "是否立即将加密后的 PWA 发布到 GitHub Pages？[Y/n]：" PUB_ANS
if [[ "${PUB_ANS:-Y}" =~ ^[Yy]$ ]]; then
  ./发布PWA到GitHub.command
else
  echo "稍后可随时双击「发布PWA到GitHub.command」完成发布。"
  if [[ -t 0 ]]; then
    read -n 1 -s -r -p "按任意键关闭此窗口..."
    echo ""
  fi
fi
