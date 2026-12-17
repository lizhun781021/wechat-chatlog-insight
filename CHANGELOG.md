# CHANGELOG

本项目遵循语义化版本（MAJOR.MINOR.PATCH）。

## [1.0.0] - 2026-12-17

首次整理开源。

### 新增
- 主报告脚本 `daily_chatlog_report.py`：群聊 + 私聊全维度分析，输出 HTML 报告、PNG 长图与 `deep_data.json`
- 群聊演示版 `daily_chatlog_report_group_demo.py`：剔除私聊内容，适合对外演示
- 多账期总览 `overview_all.py` / `overview_deep.py`
- 历史回填 `backfill_all.py`：4 路分片并行、断点续跑、收尾模式
- 服务守护 `chatlog-server-daemon.sh`、回填总控 `chatlog-backfill-master.sh`、长图截图 `shoot_png.py`
- 一键入口 `run_analysis.sh`：主版 + 演示版，自动校验长图是否截空并重截
- 报告维度：商机（强/弱）、承诺待办（我的承诺 / 他人请求 / 跨日兑现核对）、领导指示、敏感信息脱敏、会议、地市分布、业务数字、撤回、无响应提问、深夜作息、情绪曲线、朋友圈与收藏
- LLM 增强：全天纪要、会话摘要、商机评分；接口不可用时自动降级为纯规则模式

### 变更（发布前脱敏）
- `LEADER_NAMES` 领导识别名单改为示例占位，`CITY_ORDER` 注释改为通用说明
- 移除全部本机绝对路径：解释器改为 `WX_PYTHON` 环境变量，chatlog 二进制改为相对路径 `CHATLOG_BIN`
- launchd 标签与 `gui/501` 改为可配置 / `id -u`

### 说明
- 仓库仅含代码；聊天产物、会话清单、数据库密钥、第三方二进制与媒体文件全部由 `.gitignore` 排除
