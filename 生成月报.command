#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

echo "=========================================="
echo "      至尊比萨 · 月度经营报表 Agent"
echo "=========================================="
echo ""

# 1. 检查是否需要解密最新账本
NEED_DECRYPT="n"
RAW_FILE="$(ls -t data/raw/*.xlsx 2>/dev/null | head -n 1 || true)"
DEC_FILE="data/decrypted/$(basename "${RAW_FILE:-至尊比萨记账-最新版.xlsx}")"

if [[ -n "$RAW_FILE" ]]; then
  if [[ ! -f "$DEC_FILE" || "$RAW_FILE" -nt "$DEC_FILE" ]]; then
    echo "检测到 data/raw/ 中有更新的记账文件：$(basename "$RAW_FILE")"
    NEED_DECRYPT="y"
  fi
fi

if [[ "$NEED_DECRYPT" == "y" ]]; then
  read -r -p "是否现在解密最新账本？[Y/n]：" ans
  ans="${ans:-Y}"
else
  read -r -p "是否需要重新解密 data/raw/ 中的账本？[y/N]：" ans
  ans="${ans:-N}"
fi

if [[ "$ans" =~ ^[Yy]$ ]]; then
  .venv/bin/python decrypt.py
  echo ""
fi

# 2. 输入目标月份或年份（默认上个月）
DEFAULT_MONTH="$(.venv/bin/python -c 'import datetime as dt; t=dt.date.today().replace(day=1)-dt.timedelta(days=1); print(t.strftime("%Y-%m"))')"
while true; do
  read -r -p "请输入月份（如 2026-11）或年份（如 2026，直接回车默认 ${DEFAULT_MONTH}）：" PERIOD
  PERIOD="${PERIOD:-$DEFAULT_MONTH}"
  if [[ "$PERIOD" =~ ^[0-9]{4}(-[0-9]{2})?$ ]]; then
    break
  fi
  echo "格式不正确，请输入月份（如 2026-11）或年份（如 2026）。"
done

# 3. 是否附带手工利润表核对
read -r -p "是否附带与手工利润表的核对（--check）？[y/N]：" CHECK_ANS
CHECK_FLAG=()
if [[ "${CHECK_ANS:-N}" =~ ^[Yy]$ ]]; then
  CHECK_FLAG=(--check)
fi

echo ""
echo "正在生成 ${PERIOD} 经营报表（Excel + PDF + 网页仪表盘 + PWA）..."
echo ""

if .venv/bin/python run.py "$PERIOD" "${CHECK_FLAG[@]}"; then
  echo ""
  echo "✅ 全部生成完成！正在打开输出目录与网页仪表盘..."
  if [[ "$PERIOD" =~ ^[0-9]{4}$ ]]; then
    DASH="output/至尊比萨_${PERIOD}年度经营仪表盘.html"
  else
    YEAR="${PERIOD%-*}"
    MON_NUM="$((10#${PERIOD#*-}))"
    DASH="output/至尊比萨_${YEAR}年${MON_NUM}月经营仪表盘.html"
  fi
  open "output"
  if [[ -f "$DASH" ]]; then
    open "$DASH"
  fi
else
  echo ""
  echo "❌ 生成过程中出现错误，请查看上方提示。"
fi

echo ""
read -n 1 -s -r -p "按任意键关闭此窗口..."
echo ""
