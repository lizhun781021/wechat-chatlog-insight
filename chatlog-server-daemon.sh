#!/bin/bash
# Chatlog 微信本地直读服务守护（launchd 调用）
# 职责：5030 未监听则拉起 chatlog ops server-start；已监听则静默等待复查
# 注意：微信须保持登录状态，本脚本不动任何老破解程序和流程
set -u

export PATH="$HOME/.cache/TeleAgent/python-userbase/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
# 微信 App 为中文目录名，Chatlog 默认找英文路径，需环境变量覆盖（仅作用于本次提取/启动）
export WECHAT_EXE="/Applications/微信.app/Contents/MacOS/WeChat"
export WECHAT_APP="/Applications/微信.app"

CHATLOG_BIN="${CHATLOG_BIN:-$(cd "$(dirname "$0")" && pwd)/extracted/chatlog-darwin-arm64}"

if lsof -nP -iTCP:5030 -sTCP:LISTEN >/dev/null 2>&1; then
    # 服务已在运行（可能被其他方式或上一次启动拉起），安静等待下一轮复查
    sleep 300
    exit 0
fi

# 若微信未运行，等待其上线（Chatlog 需要微信在线读库）
for i in $(seq 1 6); do
    pgrep -x WeChat >/dev/null 2>&1 && break
    sleep 50
done

exec "$CHATLOG_BIN" ops server-start
