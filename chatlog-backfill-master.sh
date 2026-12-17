#!/bin/bash
# 微信全维分析·回填总控（launchd 调用）
# 4路分片并行 → 全部成功后收尾（重跑10-16/17 + 全量总览）→ 自我卸载
# 任一worker失败退出非0 → launchd KeepAlive 自动重启续跑
set -u
cd "$(dirname "$0")"
PY="${WX_PYTHON:-python3}"
mkdir -p .temp/statscache /tmp/chatlog-backfill-logs

echo "=== 回填总控启动 $(date '+%F %T') ==="
PIDS=()
for i in 1 2 3 4; do
    WX_STATS_CACHE="$PWD/.temp/statscache/w$i.json" \
        nice -n 10 "$PY" backfill_all.py --start 2025-02-03 --end 2026-10-15 --shard $i --shards 4 \
        > "/tmp/chatlog-backfill-logs/w$i.log" 2>&1 &
    PIDS+=($!)
    echo "worker$i pid=$! 已启动"
done

STATUS=0
for p in "${PIDS[@]}"; do
    wait "$p" || STATUS=1
done

if [ "$STATUS" -ne 0 ]; then
    echo "=== 存在失败worker（非零退出），launchd将自动重启续跑 ==="
    exit 1
fi

echo "=== 4路worker全部完成，开始收尾 $(date '+%F %T') ==="
WX_STATS_CACHE="$PWD/.temp/statscache/finalize.json" "$PY" backfill_all.py --finalize
FS=$?
if [ "$FS" -ne 0 ]; then
    echo "=== 收尾未完全成功，launchd将重启（收尾幂等可重入）==="
    exit 1
fi

echo "=== 全部完成，自我卸载 $(date '+%F %T') ==="
# 异步自我卸载：延迟3秒避免bootout杀死自己
nohup sh -c 'sleep 3; launchctl bootout gui/$(id -u)/${WX_BACKFILL_LABEL:-com.example.chatlog-backfill} 2>/dev/null; mkdir -p ~/Library/LaunchAgents/_retired_20261018; mv ~/Library/LaunchAgents/${WX_BACKFILL_LABEL:-com.example.chatlog-backfill}.plist ~/Library/LaunchAgents/_retired_20261018/ 2>/dev/null' >/dev/null 2>&1 &
exit 0
