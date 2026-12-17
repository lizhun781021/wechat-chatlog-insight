# wechat-chatlog-insight

把本机微信聊天记录变成一份可读的**每日全维分析报告**：消息量、活跃会话、商机线索、领导指示、承诺待办、敏感信息、会议、地市分布、作息与情绪，输出 HTML 报告 + PNG 长图 + 结构化 JSON。

数据源是 [Chatlog](https://github.com/sjzar/chatlog) 在 `127.0.0.1:5030` 提供的本地 HTTP API，**全程本机处理，不上传任何聊天内容**。可选接入本地 OpenAI 兼容接口（默认 `127.0.0.1:8088`）生成全天纪要、会话摘要与商机评分；接口不可用时自动降级为纯规则模式。

## 特性

- **零上传**：只读本机 chatlog 服务，不经过任何外部服务器
- **多 Tab 报告**：总览 / 群聊 / 私聊 / 业务 / 信息流 / 朋友圈收藏，纯 CSS Tab，无 JS 依赖
- **商机识别**：强/弱两档关键词规则 + 可选 LLM 打分排序
- **承诺追踪**：区分「我的承诺」与「他人请求」，跨日核对是否兑现
- **领导指示提取**：按 `*总` / `*主任` 后缀与指令动词识别需跟进的表态
- **横向维度**：敏感信息（手机号/身份证/IP/口令，自动脱敏）、会议、地市分布、业务数字、撤回、无响应提问、深夜作息、情绪曲线
- **双版本产出**：完整版（群聊+私聊）与群聊演示版（无私聊内容，适合对外演示）
- **长图校验**：自动检测截图是否截空并重截

## 报告结构

```
Chatlog 5030 API
      │  session / message 接口（只读）
      ▼
daily_chatlog_report.py
      ├── 采集与清洗 ──── 活跃会话筛选 → 消息明细
      ├── 规则引擎 ────── 商机 / 待办 / 敏感 / 会议 / 领导 / 地市 / 情绪
      ├── LLM 增强 ────── 全天纪要、会话摘要、商机评分（可跳过）
      ├── 渲染 ────────── HTML（多 Tab）
      └── 截图 ────────── Playwright → PNG 长图
                            ▼
        聊天分析/YYYY-MM-DD/{HTML, PNG, deep_data.json}
```

## 前置条件

| 依赖 | 说明 |
|---|---|
| macOS | 报告截图依赖 Playwright Chromium |
| Python 3.10+ | 报告脚本使用了 3.9 不支持的语法 |
| Chatlog | 提供 `127.0.0.1:5030` 本地服务，微信需保持登录 |
| Playwright | `pip install playwright && playwright install chromium` |
| LLM 接口（可选） | OpenAI 兼容 `/v1/chat/completions`，默认 8088，不可用则自动降级 |

`chatlog-server-daemon.sh` 是 5030 服务的守护脚本：未监听则拉起 `chatlog ops server-start`，已监听则静默等待。它假设 chatlog 二进制放在 `extracted/chatlog-darwin-arm64`（该目录不入库，请自行放置）。

## 安装

```bash
git clone <this-repo> && cd wechat-chatlog-insight

python3.12 -m venv .venv-playwright
./.venv-playwright/bin/pip install playwright
PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright \
  ./.venv-playwright/bin/playwright install chromium
```

## 用法

```bash
# 分析昨天（默认）
python3 daily_chatlog_report.py

# 指定账期
python3 daily_chatlog_report.py 2026-12-16

# 一键入口：主版 + 群聊演示版，并自动校验长图
./run_analysis.sh              # 昨天
./run_analysis.sh 2026-12-16   # 指定日期
./run_analysis.sh 2026-12-16 main   # 只跑完整版
./run_analysis.sh 2026-12-16 demo   # 只跑群聊演示版

# 跳过 LLM（纯规则模式，更快且完全离线）
WX_SKIP_LLM=1 python3 daily_chatlog_report.py
```

产物：

```
聊天分析/YYYY-MM-DD/
├── YYYY-MM-DD微信聊天分析.html    # 多 Tab 报告
├── YYYY-MM-DD微信聊天分析.png     # 全 Tab 展开长图
├── deep_data.json                 # 全部明细维度，可审计
└── sns_media/                     # 朋友圈/收藏媒体（按需下载）
```

脚本结束会打印一行 JSON 摘要，判断成功与否看 `ok` 字段：

```json
{"ok": true, "date": "2026-12-16", "sessions": 115, "messages": 1221, "opp": 40, "todo": 11, "leaders": 10, "llm": 4}
```

## 配置

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `WX_SKIP_LLM` | 未设置 | 设为 `1` 跳过 LLM，纯规则模式 |
| `WX_PYTHON` | `sys.executable` | 回填脚本使用的解释器（需带 playwright） |
| `CHATLOG_BIN` | `./extracted/chatlog-darwin-arm64` | chatlog 二进制路径 |

脚本内 `LEADER_NAMES`（领导识别名单）与 `CITY_ORDER`（地市排序）为示例占位，请替换成自己通讯录与辖区。

## 其他脚本

| 文件 | 用途 |
|---|---|
| `daily_chatlog_report.py` | 主报告：群聊 + 私聊全维度 |
| `daily_chatlog_report_group_demo.py` | 群聊演示版，不含私聊内容 |
| `overview_all.py` / `overview_deep.py` | 多账期全量总览报告 |
| `backfill_all.py` | 历史账期回填，支持分片并行与断点续跑 |
| `chatlog-backfill-master.sh` | 回填总控（4 路分片 → 收尾 → 自我卸载） |
| `chatlog-server-daemon.sh` | 5030 服务守护 |
| `shoot_png.py` | HTML 转 PNG 长图 |

## 隐私与合规

- 本仓库**只包含代码**。仓库的 `.gitignore` 明确排除了所有聊天产物、会话清单、数据库密钥与媒体文件，请勿把 `聊天分析/`、`.all_sessions.json`、`all_keys.json` 等提交到任何远程仓库。
- 报告中出现的人名、群名、聊天原文属于他人个人信息，生成、转发、存档都应在合法合规范围内，仅限本人数据分析与内部工作使用。
- 本工具只读取你**本人账号、本机**的数据；请遵守微信用户协议及所在地法律法规，不得用于获取他人数据。
- 抓取数据库密钥类的逆向脚本不在本仓库范围内，也不建议公开托管。

## 版本

见 [VERSION](VERSION) 与 [CHANGELOG.md](CHANGELOG.md)，当前 `1.0.0`。

## 作者

李准的星小辰
