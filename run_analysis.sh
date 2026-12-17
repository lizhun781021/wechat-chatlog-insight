#!/bin/bash
# 微信全维分析一键入口
# 用带 playwright 的专用解释器（.venv-playwright，Python 3.12）运行报告脚本，
# 避免末步截长图报 ModuleNotFoundError；并对截空的长图自动重截。
# 用法：
#   ./run_analysis.sh                 # 分析昨天，主版 + 群聊演示版
#   ./run_analysis.sh 2026-12-08      # 指定账期，主版 + 群聊演示版
#   ./run_analysis.sh 2026-12-08 main # 只跑主版
#   ./run_analysis.sh 2026-12-08 demo # 只跑群聊演示版（无私聊）
set -u

cd "$(dirname "$0")" || exit 1
PY="./.venv-playwright/bin/python"

if [ ! -x "$PY" ]; then
  echo "[错误] 缺少 $PY （默认系统 python3 没有 playwright，且 3.9 无法解析报告脚本）"
  echo "重建：python3.12 -m venv .venv-playwright && \\"
  echo "      ./.venv-playwright/bin/pip install playwright -i https://pypi.tuna.tsinghua.edu.cn/simple && \\"
  echo "      PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright ./.venv-playwright/bin/playwright install chromium"
  exit 1
fi

DAY="${1:-}"
WHICH="${2:-all}"
[ -n "$DAY" ] || DAY="$(date -v-1d +%Y-%m-%d)"

# 长图异常（缺失或高度 ≤1200，通常是截成首屏空白）时用 shoot_png.py 重截
fix_png() {
  local html="$1" png="$2"
  [ -f "$html" ] || { echo "[校验] HTML 未生成：$html"; return 1; }
  local h=""
  if [ -f "$png" ]; then
    h=$(/usr/bin/sips -g pixelHeight "$png" 2>/dev/null | awk '/pixelHeight/{print $2}')
  fi
  if [ -z "${h}" ] || [ "${h:-0}" -le 1200 ] 2>/dev/null; then
    echo "[校验] 长图异常（高度 ${h:-缺失}），重截中…"
    "$PY" shoot_png.py "$html" "$png"
  else
    echo "[校验] 长图正常：${png}（高 ${h}px）"
  fi
}

run_main() {
  echo "===== 主版（群聊+私聊） 账期 $DAY ====="
  "$PY" daily_chatlog_report.py "$DAY"
  fix_png "聊天分析/$DAY/${DAY}微信聊天分析.html" "聊天分析/$DAY/${DAY}微信聊天分析.png"
}

run_demo() {
  echo "===== 群聊演示版（无私聊） 账期 $DAY ====="
  "$PY" daily_chatlog_report_group_demo.py "$DAY"
  fix_png "聊天分析-群聊演示/$DAY/${DAY}微信聊天分析-群聊演示版.html" "聊天分析-群聊演示/$DAY/${DAY}微信聊天分析-群聊演示版.png"
}

case "$WHICH" in
  main) run_main ;;
  demo) run_demo ;;
  all)  run_main; run_demo ;;
  *)    echo "用法: ./run_analysis.sh [YYYY-MM-DD] [all|main|demo]"; exit 2 ;;
esac
