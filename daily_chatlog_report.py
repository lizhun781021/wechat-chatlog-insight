#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
每日微信聊天深度分析 v3（Chatlog 本地直读 · Tab版全维度）
============================================================
数据源：Chatlog HTTP API（127.0.0.1:5030，全程本机，零上传）
报告：6个Tab（总览/群聊/私聊/业务/信息流/朋友圈收藏），零JS纯CSS Tab
产出：微信解密新方式/聊天分析/YYYY-MM-DD/ 下的 HTML + PNG 长图（全Tab展开）+ deep_data.json
用法：python3 daily_chatlog_report.py [YYYY-MM-DD]   # 缺省=昨天
作者：李准的星小辰
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta

BASE = "http://127.0.0.1:5030"
SKIP_LLM = os.environ.get("WX_SKIP_LLM") == "1"
LLM_API = "http://127.0.0.1:8088/v1/chat/completions"
LLM_MODEL = "NewApi/chat-flash"
ROOT = os.path.dirname(os.path.abspath(__file__))
OUT_ROOT = os.path.join(ROOT, "聊天分析")

C = {
    "bg": "#F5F8FA", "card": "#FFFFFF", "ink": "#1F2D3D", "sub": "#5B6B7B",
    "primary": "#0E7490", "primary_dark": "#155E75",
    "accent": "#F2793B", "up": "#D9534F", "down": "#3B9B6F", "line": "#E3EAF0",
    "bar_g1": "#0E7490", "bar_g2": "#22A2B8", "bar_p1": "#8A6FBF",
    "warn": "#C0392B", "warn_bg": "#FDF0EE", "ok": "#3B9B6F", "ok_bg": "#EEF7F2",
    "gold": "#9C6B1F", "gold_bg": "#FBF6EC",
}

STOPWORDS = set("""我们 你们 他们 这个 那个 什么 没有 可以 就是 还是 现在 已经 自己 一下 一个 然后
如果 但是 所以 因为 或者 不是 有点 感觉 知道 觉得 应该 今天 明天 昨天 下午 上午 晚上 早上 时候 直接
可能 这样 那样 这里 那里 大家 问题 事情 一些 一直 其实 立马 马上 待会 等下 中午
一会 不用 没事 在吗 嗯嗯 好的 哈哈 好呢 对的 也是 还有 说是 于是 而且 开始 需要 进行 通过
""".split())

STRONG_OPP_KEYWORDS = {
    "产品咨询": ["宽带", "套餐", "号码", "FTTR", "5G", "专线", "电路", "物联网",
                 "光纤", "千兆", "流量", "融宽", "融合", "全光", "组网", "智屏",
                 "门禁", "智慧社区", "摄像头", "双摄", "家校村", "存费", "高套"],
    "采购招标": ["采购", "招标", "询价", "报价", "中标", "投标", "集采", "选型", "签报", "预算"],
    "竞品线索": ["携号转网", "转网", "异网", "竞品", "友商", "广电"],
    "流失预警": ["退订", "销户", "不用了", "到期", "续费", "续约", "挽留", "投诉", "不满意"],
    "合作意向": ["战略合作", "对接需求", "合作意向", "商机线索"],
    "需求意向": ["想办", "想装", "想用", "有意向", "准备上", "打算办"],
}
WEAK_OPP_KEYWORDS = ["需要", "想要", "计划", "考虑", "介绍", "推荐", "咨询", "了解", "客户", "合作"]
NOISE_CHAT_RE = re.compile(r'网购|生鲜|海鲜|水果|业主|车友|旅游|拼团|团购|优惠|奶茶|快递|外卖|超市|批发|生鲜直达|礼盒')
PROMO_MSG_RE = re.compile(r'下单|秒杀|优惠券|红包|返现|立减|到手价|包邮|限时抢|拼团价|免费领|加V|加v|代理|刷卡机|还卡|养卡')

COMMITMENT_FIRST_PERSON = ["我来", "我去", "我会", "我负责", "我安排", "我处理",
                           "我跟", "我马上", "我今晚", "那我", "我给你", "我这边", "我直接",
                           "我稍后", "我等下", "我回头", "我来弄", "我来改"]
COMMITMENT_TIME = ["今天", "明天", "后天", "本周", "下周", "稍后", "马上", "立刻",
                   "尽快", "一会", "等下", "下班前", "上午", "下午", "月底前", "今晚"]
COMMITMENT_ACTION = ["处理", "回复", "确认", "跟进", "安排", "提交", "发送", "完成",
                     "交付", "上线", "解决", "协调", "对接", "核实", "整理", "汇总",
                     "反馈", "通知", "联系", "催", "报", "给"]
REQUEST_PAT = re.compile(r'(帮[我助]|[麻麻]烦|请你?|需要你|你把|请安排|抓紧|尽快|发[我一]|回[我一]|确认[一下]?|走[一下个]?流程)')
GROUP_CLASSIFY_RULES = {
    "工作群": ["工作", "项目", "部门", "中心", "市场", "经营", "分析", "行动", "专班",
               "作战", "推进", "攻坚", "专项", "保障", "服务", "运营", "管理", "战略",
               "建设", "改革", "规划", "落实", "电信", "群"],
    "购物群": ["购", "券", "优惠", "折", "团", "买", "卖", "省钱", "薅", "好物", "种草"],
    "家庭群": ["家", "亲", "爸妈", "父母", "兄弟", "姐妹", "亲戚", "家族"],
    "社交群": ["朋友", "同学", "校友", "聚会", "聚餐", "运动", "健身", "游戏", "爱好"],
}
SENSITIVE_PATTERNS = {
    "手机号": re.compile(r'1[3-9]\d{9}'),
    "身份证号": re.compile(r'\d{17}[\dXx]'),
    "IP地址": re.compile(r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}'),
    "密码/口令": re.compile(r'(密码|口令|password|passwd|pwd)[：:\s]*[^\s，。]{4,}', re.I),
}
MEETING_PAT = re.compile(r'(腾讯会议|视频会|电话会|开个?会|会议|评审|调研|座谈|交流[会]|汇报[会会]|培训|对接[会会])')
MEETING_TIME_PAT = re.compile(r'(今天|明天|后天|周[一二三四五六日天]|\d{1,2}[月日号])[^，。！？\n]{0,14}(上午|下午|晚上)?\s*\d{1,2}[点时：:]\d{0,2}')
MENTION_PAT = re.compile(r'@([\u4e00-\u9fa5A-Za-z0-9_\-·]{1,16}?)(?=[\s\u2005，,。:：!！?？@]|$)')
# 领导/关键人识别名单（示例占位，按自己的通讯录替换）
LEADER_NAMES = ["张总", "王总", "李总", "赵总", "刘总", "陈主任", "杨主任"]
LEADER_SUFFIX_RE = re.compile(r'[^监汇]{1,4}(总|主任)$')
DIRECTIVE_RE = re.compile(r'要求|务必|落实|推进|抓紧|确保|必须|一律|原则上|定在|马上|立即|不得|完成率')

# 地市固定顺序（示例：某省 18 地市排序，按需替换）
CITY_ORDER = ["郑州", "周口", "驻马店", "洛阳", "商丘", "南阳", "平顶山", "信阳", "开封",
              "许昌", "焦作", "新乡", "安阳", "濮阳", "漯河", "三门峡", "鹤壁", "济源"]
POS_WORDS = ["表扬", "点赞", "领先", "第一", "突破", "超额", "恭喜", "厉害", "给力",
             "干得漂亮", "优秀", "标杆", "样板", "牛批", "点赞了", "争气", "争光", "标杆", "上榜"]
NEG_WORDS = ["落后", "垫底", "批评", "滞后", "下滑", "下降", "投诉", "罚款", "扣罚",
             "异常", "故障", "问题突出", "着急", "不力", "通报批评", "约谈", "预警", "督办", "整改", "警示"]
BIZ_NUM_PAT = re.compile(
    r'(完成率|到位率|增长率|增幅|增速|收入|发展量|新增|用户数|宽带|FTTR|智屏|千兆|ARPU|份额|拉新|交付|在线率)'
    r'[^。！？\n]{0,8}?([a-zA-Z]?\d+(?:\.\d+)?\s*(?:%|万亿|亿|万|户|个|条|家|元|块|pp)?)')
RECALL_PAT = re.compile(r'["“]?([^"”]{1,16})["”]?\s*撤回了一条消息')
Q_UNANSWERED_GAP = 600  # 提问无响应判定窗口（秒）
TOPIC_GAP = 900         # 话题分段间隔（秒）


# ================= 数据访问 =================
def api_get(path, params, timeout=30, retries=3):
    qs = urllib.parse.urlencode(params)
    url = f"{BASE}{path}?{qs}"
    last_err = None
    for i in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(1.5 + i * 2)
    raise RuntimeError(f"API 调用失败 {url}: {last_err}")


def sessions(limit=500):
    return api_get("/api/v1/sessions", {"limit": limit})["sessions"]


def stats(chat, ts0, ts1):
    return api_get("/api/v1/stats", {"chat": chat, "since": ts0, "until": ts1})


# ---- stats 磁盘缓存（回填模式：跨天去重 trend7/prev/温度/异常查询）----
STATS_CACHE_PATH = os.environ.get("WX_STATS_CACHE")
_STATS_CACHE = None
_STATS_CACHE_N = 0


def _load_stats_cache():
    global _STATS_CACHE
    if _STATS_CACHE is not None:
        return
    if not STATS_CACHE_PATH or not os.path.exists(STATS_CACHE_PATH):
        _STATS_CACHE = {}
        return
    try:
        with open(STATS_CACHE_PATH, encoding="utf-8") as f:
            _STATS_CACHE = json.load(f)
    except Exception:  # noqa: BLE001
        _STATS_CACHE = {}


def _save_stats_cache(force=False):
    global _STATS_CACHE_N
    if not STATS_CACHE_PATH or _STATS_CACHE is None:
        return
    _STATS_CACHE_N += 1
    if not force and _STATS_CACHE_N % 400 != 0:
        return
    try:
        tmp = STATS_CACHE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_STATS_CACHE, f)
        os.replace(tmp, STATS_CACHE_PATH)
    except Exception:  # noqa: BLE001
        pass


def stats_total(chat, t0, t1):
    """只取 total 的轻量查询（带磁盘缓存）"""
    if not STATS_CACHE_PATH:
        return api_get("/api/v1/stats", {"chat": chat, "since": t0, "until": t1}).get("total", 0)
    _load_stats_cache()
    key = f"{chat}|{t0}|{t1}"
    if key in _STATS_CACHE:
        return _STATS_CACHE[key]
    v = api_get("/api/v1/stats", {"chat": chat, "since": t0, "until": t1}).get("total", 0)
    _STATS_CACHE[key] = v
    _save_stats_cache()
    return v


import atexit as _atexit
if STATS_CACHE_PATH:
    _atexit.register(lambda: _save_stats_cache(force=True))


def history(chat, ts0, ts1, page_limit=500, max_pages=3):
    out, seen, offset = [], set(), 0
    for _ in range(max_pages):
        d = api_get("/api/v1/history",
                    {"chat": chat, "since": ts0, "until": ts1,
                     "limit": page_limit, "offset": offset}, timeout=60)
        msgs = d["messages"]
        new = 0
        for m in msgs:
            if ts0 <= m.get("timestamp", 0) <= ts1 and m["message_id"] not in seen:
                seen.add(m["message_id"])
                out.append(m)
                new += 1
        if len(msgs) < page_limit or new == 0:
            break
        offset += page_limit
        time.sleep(0.03)
    return out


def ts_of_day(day):
    t0 = int(time.mktime(day.timetuple()))
    return t0, t0 + 86399


def classify(sess):
    t = sess.get("chat_type", "")
    if sess.get("is_group") or t == "group":
        return "group"
    if t in ("official_account",):
        return "oa"
    if t in ("folded",):
        return "folded"
    return "private"


def collect(target_day):
    t0, t1 = ts_of_day(target_day)
    p0 = ts_of_day(target_day - timedelta(days=1))[0]
    backfill = os.environ.get("WX_BACKFILL") == "1"
    if backfill:
        # 回填模式：全量清单 + 活跃区间预筛 + 当日精查
        list_file = os.path.join(ROOT, ".all_sessions.json")
        with open(list_file, encoding="utf-8") as f:
            all_map = json.load(f)["sessions"]
        cand_sess = []  # 模拟 sessions 结构
        kind2ct = {"group": "group", "oa": "official_account", "folded": "folded", "private": "private"}
        for name, info in all_map.items():
            f_ts, l_ts = info.get("first", 0), info.get("last", 0)
            if l_ts < t0 or f_ts > t1:
                continue  # 活跃区间不覆盖当日
            kind = info.get("kind", "private")
            cand_sess.append({"chat": name, "username": info.get("username", name),
                              "is_group": kind == "group",
                              "chat_type": kind2ct.get(kind, kind)})
        print(f"[collect][backfill] 全量清单 {len(all_map)}，当日区间预筛候选 {len(cand_sess)}", flush=True)
    else:
        all_sess = sessions(500)
        cand_sess = [s for s in all_sess if s.get("timestamp", 0) >= p0]
        print(f"[collect] 会话共 {len(all_sess)}，近两日活跃候选 {len(cand_sess)}", flush=True)
    rows = []
    for s in cand_sess:
        name = s.get("chat") or s.get("username", "?")
        kind = classify(s) if s.get("chat_type") else classify(s)
        try:
            st = stats(name, t0, t1)
        except Exception:  # noqa: BLE001
            continue
        if st.get("total", 0) <= 0:
            continue
        prev_total = 0
        try:
            prev_total = stats_total(name, p0, p0 + 86399)
        except Exception:  # noqa: BLE001
            pass
        rows.append({"name": name, "kind": kind, "total": st.get("total", 0),
                     "sent": st.get("sent_count", 0), "recv": st.get("received_count", 0),
                     "senders": st.get("top_senders", []), "by_type": st.get("by_type", []),
                     "active_senders": st.get("active_senders", 0), "prev_total": prev_total,
                     "first_ts": st.get("first_message_time", 0),
                     "username": s.get("username", "")})
        time.sleep(0.02)
    print(f"[collect] 目标日活跃会话 {len(rows)}", flush=True)
    return rows


def fetch_msgs(rows_deep):
    msgs_by_chat = {}
    for i, r in enumerate(rows_deep, 1):
        try:
            msgs_by_chat[r["name"]] = history(r["name"], *ts_of_day(CUR_DAY))
        except Exception as e:  # noqa: BLE001
            print(f"[warn] history 失败 {r['name']}: {e}", flush=True)
        if i % 40 == 0:
            print(f"[fetch] {i}/{len(rows_deep)}", flush=True)
        time.sleep(0.02)
    print(f"[fetch] 明细 {sum(len(v) for v in msgs_by_chat.values())} 条", flush=True)
    return msgs_by_chat


# ================= 深度分析维度 =================
def is_work_chat(chat):
    for kws in (GROUP_CLASSIFY_RULES["工作群"],):
        if any(k in chat for k in kws):
            return True
    return False


# ---- 1. 7天趋势 ----
def ana_trend7(rows):
    top = sorted(rows, key=lambda r: -r["total"])[:12]
    daily = defaultdict(int)
    for off in range(6, -1, -1):
        d = CUR_DAY - timedelta(days=off)
        t0, t1 = ts_of_day(d)
        day_total = 0
        for r in top:
            try:
                day_total += stats_total(r["name"], t0, t1)
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.02)
        daily[d.strftime("%m-%d")] = day_total
    return dict(daily)


# ---- 2. @提及 ----
def ana_mentions(msgs_by_chat):
    be_mentioned = Counter()
    pairs = Counter()
    at_all = 0
    for chat, msgs in msgs_by_chat.items():
        r = ROWS_BY_KIND.get(chat)
        if not r or r["kind"] != "group":
            continue
        for m in msgs:
            if m.get("type") != "text":
                continue
            for name in MENTION_PAT.findall(str(m.get("content", ""))):
                if name in ("所有人", "all"):
                    at_all += 1
                    continue
                if len(name) < 2:
                    continue
                be_mentioned[name] += 1
                sender = "我" if m.get("is_self") else (m.get("sender") or "?")
                pairs[(sender, name)] += 1
    return be_mentioned.most_common(12), pairs.most_common(15), at_all


# ---- 3. 影响力图谱 ----
def ana_influence(msgs_by_chat):
    record = defaultdict(lambda: [0, set(), 0])  # sender -> [发言数, 跟帖人集合, 引爆次数]
    for chat, msgs in msgs_by_chat.items():
        r = ROWS_BY_KIND.get(chat)
        if not r or r["kind"] != "group" or len(msgs) < 10:
            continue
        seq = sorted(msgs, key=lambda m: m.get("timestamp", 0))
        for i, m in enumerate(seq):
            s = "我" if m.get("is_self") else m.get("sender")
            if not s:
                continue
            record[s][0] += 1
            followers = set()
            for j in range(i + 1, min(i + 25, len(seq))):
                n = seq[j]
                if n["timestamp"] - m["timestamp"] > 300:
                    break
                ns = "我" if n.get("is_self") else n.get("sender")
                if ns and ns != s:
                    followers.add(ns)
            if followers:
                record[s][1] |= followers
                record[s][2] += 1
    out = []
    for s, (cnt, fset, trig) in record.items():
        if cnt >= 3 and fset:
            out.append({"sender": s, "msgs": cnt, "followers": len(fset), "triggers": trig,
                        "avg": len(fset) / max(trig, 1)})
    return sorted(out, key=lambda x: -x["followers"])[:12]


# ---- 4. 重复问题 ----
def ana_repeated_questions(msgs_by_chat):
    pool = defaultdict(list)
    for chat, msgs in msgs_by_chat.items():
        r = ROWS_BY_KIND.get(chat)
        if not r or r["kind"] != "group":
            continue
        if NOISE_CHAT_RE.search(chat):
            continue
        for m in msgs:
            if m.get("type") != "text":
                continue
            text = str(m.get("content", ""))
            if len(text) < 6 or len(text) > 150 or ("?" not in text and "？" not in text):
                continue
            words = set()
            for seg in re.findall(r"[\u4e00-\u9fa5]{2,6}", text):
                for w in (seg,):
                    if w not in STOPWORDS:
                        words.add(w)
            key = tuple(sorted(list(words))[:4])
            if len(key) >= 2:
                pool[(chat, key)].append({"text": text, "time": m.get("time", ""),
                                          "sender": m.get("sender") or "我"})
    out = []
    for (chat, kws), items in pool.items():
        if len(items) >= 2:
            out.append({"chat": chat, "kws": [k for k in kws if len(k) >= 2][:4],
                        "count": len(items), "sample": items[0]["text"],
                        "times": [i["time"] for i in items]})
    return sorted(out, key=lambda x: -x["count"])[:10]


# ---- 5. 最佳联系时段 ----
def ana_best_hours(msgs_by_chat):
    out = []
    for chat, msgs in msgs_by_chat.items():
        r = ROWS_BY_KIND.get(chat)
        if not r or r["kind"] != "private" or len(msgs) < 5:
            continue
        hours = Counter()
        for m in msgs:
            if not m.get("is_self"):
                hours[datetime.fromtimestamp(m["timestamp"]).hour] += 1
        if not hours:
            continue
        best, cnt = hours.most_common(1)[0]
        if cnt < 2:
            continue
        out.append({"chat": chat, "best": best, "cnt": cnt, "total": sum(hours.values()),
                    "top3": hours.most_common(3)})
    return sorted(out, key=lambda x: -x["cnt"])[:12]


# ---- 6. 链接分享 ----
def ana_links(msgs_by_chat):
    links = []
    for chat, msgs in msgs_by_chat.items():
        for m in msgs:
            if m.get("type") not in ("share", "link"):
                continue
            cs = m.get("contents", {}) or {}
            if m.get("sub_type") == 57:  # 引用回复不算链接
                continue
            title = (cs.get("title") or cs.get("des") or cs.get("desc")
                     or str(m.get("content", ""))).strip()
            title = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", title)[:60] or "(无标题)"
            links.append({"chat": chat, "sender": m.get("sender") or "我",
                          "title": title, "time": m.get("time", "")})
    return links[:30]


# ---- 7. 文件流转 ----
def ana_files(msgs_by_chat):
    files = []
    for chat, msgs in msgs_by_chat.items():
        for m in msgs:
            if m.get("type") != "file":
                continue
            cs = m.get("contents", {}) or {}
            name = cs.get("title") or cs.get("filename") or str(m.get("content", ""))[:40]
            size = ""
            try:
                b = int(cs.get("totallen") or cs.get("length") or 0)
                if b:
                    size = f"{b / 1048576:.1f}MB" if b > 1048576 else f"{b / 1024:.0f}KB"
            except Exception:  # noqa: BLE001
                pass
            files.append({"chat": chat, "sender": m.get("sender") or "我",
                          "name": name[:50], "size": size, "time": m.get("time", "")})
    return files[:25]


# ---- 8. 语音偏好 ----
def ana_voice_pref(msgs_by_chat):
    cnt = Counter()
    total_text = Counter()
    for chat, msgs in msgs_by_chat.items():
        r = ROWS_BY_KIND.get(chat)
        if not r or r["kind"] != "group":
            continue
        for m in msgs:
            s = "我" if m.get("is_self") else m.get("sender")
            if not s:
                continue
            if m.get("type") == "voice":
                cnt[s] += 1
            total_text[s] += 1
    out = []
    for s, v in cnt.most_common(10):
        out.append({"sender": s, "voice": v, "total": total_text.get(s, v),
                    "pct": v / max(total_text.get(s, v), 1) * 100})
    return out


# ---- 9. 联系人画像 ----
def ana_profiles(msgs_by_chat, rows_priv, resp_rows, dir_rows, temperature):
    resp_map = {r["chat"]: r for r in resp_rows}
    dir_map = {r["chat"]: r for r in dir_rows}
    temp_map = {t["chat"]: t for t in temperature}
    hours_map = {}
    for chat, msgs in msgs_by_chat.items():
        r = ROWS_BY_KIND.get(chat)
        if not r or r["kind"] != "private" or len(msgs) < 5:
            continue
        h = Counter()
        for m in msgs:
            h[datetime.fromtimestamp(m["timestamp"]).hour] += 1
        if h:
            hours_map[chat] = h.most_common(1)[0][0]
    out = []
    for r in sorted(rows_priv, key=lambda x: -x["total"])[:10]:
        chat = r["name"]
        d = dir_map.get(chat, {})
        rp = resp_map.get(chat, {})
        tp = temp_map.get(chat, {})
        tags = []
        if d.get("by_me"):
            tags.append("我主动")
        if rp.get("mine") is not None and rp["mine"] is not None and rp["mine"] < 2:
            tags.append("秒回")
        if (rp.get("mine") or 99) >= 120:
            tags.append("回复慢")
        if tp.get("tag") == "升温":
            tags.append("升温中")
        if tp.get("tag") == "降温":
            tags.append("降温")
        out.append({"chat": chat, "total": r["total"], "sent": r["sent"], "recv": r["recv"],
                    "best_hour": hours_map.get(chat), "tags": tags})
    return out


# ---- 10. 群级异常 ----
def ana_group_anomaly(rows_group):
    anomalies = []
    t1 = CUR_DAY_TS[1]
    this7_1, this7_0 = t1 - 6 * 86400 + 1, t1
    prev7_1, prev7_0 = t1 - 13 * 86400 + 1, t1 - 6 * 86400
    for r in sorted(rows_group, key=lambda x: -x["total"])[:15]:
        try:
            a = stats_total(r["name"], this7_0, this7_1)
            b = stats_total(r["name"], prev7_0, prev7_1)
        except Exception:  # noqa: BLE001
            continue
        time.sleep(0.02)
        if a + b < 15:
            continue
        if b == 0 and a >= 20:
            anomalies.append({"chat": r["name"], "now": a, "prev": b, "change": "新增活跃"})
        elif b and (a / b >= 2 or a / b <= 0.4):
            tag = "活跃暴增" if a / b >= 2 else "活跃下滑"
            anomalies.append({"chat": r["name"], "now": a, "prev": b, "change": f"{tag}({a / b:.1f}倍)"})
    return anomalies[:10]


# ---- 11. 人级异常（TOP3群 近7天 vs 前7天） ----
def ana_person_anomaly(msgs_by_chat):
    top_groups = [c for c, msgs in msgs_by_chat.items()
                  if ROWS_BY_KIND.get(c, {}).get("kind") == "group"]
    top_groups.sort(key=lambda c: -len(msgs_by_chat.get(c, [])))
    t1 = CUR_DAY_TS[1]
    w1_0, w1_1 = t1 - 6 * 86400 + 1, t1
    w0_0, w0_1 = t1 - 13 * 86400 + 1, t1 - 6 * 86400
    anomalies = []
    for chat in top_groups[:3]:
        try:
            recent = history(chat, w1_0, w1_1)
            prev = history(chat, w0_0, w0_1)
        except Exception:  # noqa: BLE001
            continue
        time.sleep(0.05)
        rc, pc = Counter(), Counter()
        for m in recent:
            s = "我" if m.get("is_self") else m.get("sender")
            if s:
                rc[s] += 1
        for m in prev:
            s = "我" if m.get("is_self") else m.get("sender")
            if s:
                pc[s] += 1
        for s in set(rc) | set(pc):
            a, b = rc.get(s, 0), pc.get(s, 0)
            if a + b < 8:
                continue
            if b == 0 and a >= 15:
                anomalies.append({"chat": chat, "sender": s, "now": a, "prev": b,
                                  "change": "近期突然活跃"})
            elif b and (a / b >= 3 or a / b <= 0.3):
                tag = "暴增" if a / b >= 3 else "骤减"
                anomalies.append({"chat": chat, "sender": s, "now": a, "prev": b,
                                  "change": f"{tag}({a / b:.1f}倍)"})
    return sorted(anomalies, key=lambda x: -abs(x["now"] - x["prev"]))[:10]


# ---- 12. 承诺兑现追踪 ----
def ana_commitment_check(prev_dir, msgs_by_chat):
    prev_json = os.path.join(prev_dir, "deep_data.json")
    if not os.path.exists(prev_json):
        return None, None
    try:
        with open(prev_json, "r", encoding="utf-8") as f:
            prev = json.load(f)
    except Exception:  # noqa: BLE001
        return None, None
    prev_commits = (prev.get("deep", {}).get("commit_mine") or [])[:12]
    if not prev_commits:
        return [], None
    today_texts = []
    for chat, msgs in msgs_by_chat.items():
        for m in msgs:
            if m.get("type") == "text":
                today_texts.append((chat, m.get("sender") or "我", m.get("time", ""),
                                    str(m.get("content", ""))))
    results = []
    for c in prev_commits:
        text = c["text"]
        kws = set()
        for seg in re.findall(r"[\u4e00-\u9fa5]{2,6}", text):
            if seg not in STOPWORDS:
                kws.add(seg)
        kws = set(sorted(kws, key=len, reverse=True)[:6])
        best = None
        for chat, sender, tm, t in today_texts:
            hits = sum(1 for k in kws if k in t)
            if hits >= min(3, max(2, len(kws) // 2)):
                if "我" not in t[:2] or True:
                    best = {"chat": chat, "sender": sender, "time": tm, "text": t}
                    break
        results.append({"commit": text[:80], "chat": c.get("chat", ""),
                        "done": bool(best), "evidence": best})
    return results, prev.get("date")


# ---- 13. 朋友圈 ----
def _dl_media(url, dst, max_mb=50):
    """下载媒体文件，超限/失败返回 False"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            buf = b""
            while True:
                chunk = r.read(262144)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > max_mb * 1024 * 1024:
                    return False
        if len(buf) < 1000:
            return False
        with open(dst, "wb") as f:
            f.write(buf)
        return True
    except Exception:  # noqa: BLE001
        return False


def ana_sns():
    """朋友圈动态：分页拉取直到目标日零点；图片/视频下载到 sns_media/ 本地存档"""
    t0, t1 = CUR_DAY_TS
    items = []
    offset = 0
    for _page in range(12):  # 上限6000条，防失控
        try:
            d = api_get("/api/v1/sns_feed", {"limit": 500, "offset": offset}, timeout=30)
        except Exception:  # noqa: BLE001
            break
        batch = d.get("items", [])
        if not batch:
            break
        for it in batch:
            ts = it.get("timestamp", 0)
            if t0 <= ts <= t1:
                items.append({"who": it.get("display", "?"),
                              "content": (it.get("content") or "")[:90],
                              "type": it.get("content_type", ""),
                              "media": len(it.get("media_list", []) or []),
                              "likes": len(it.get("likes", []) or []),
                              "comments": len(it.get("comments", []) or []),
                              "time": it.get("time", ""), "_raw_media": it.get("media_list", []) or []})
        # feed 按时间倒序：本页最旧一条已早于目标日零点 → 覆盖完成
        if batch[-1].get("timestamp", 0) < t0:
            break
        offset += len(batch)
    items = items[:20]

    # ==== 下载媒体（图片缩略图 + 视频mp4含封面抽帧）到 sns_media/ ====
    media_dir = os.path.join(OUT_ROOT, CUR_DAY.strftime("%Y-%m-%d"), "sns_media")
    os.makedirs(media_dir, exist_ok=True)
    n_dl = 0
    for idx, it in enumerate(items):
        files = []
        for mi, m in enumerate(it["_raw_media"][:9]):  # 最多九宫格
            sid = f"sns{idx:02d}_{mi + 1}"
            kind = "video" if (m.get("type") == "video" or "video" in str(m.get("url", ""))) else "image"
            if kind == "image":
                dst = os.path.join(media_dir, f"{sid}.jpg")
                if os.path.exists(dst) and os.path.getsize(dst) > 1000:
                    files.append({"kind": "image", "path": f"sns_media/{sid}.jpg"})
                    continue
                ok = (_dl_media(m.get("proxy_thumb_url"), dst)
                      or _dl_media(m.get("thumb"), dst)
                      or _dl_media(m.get("resolved_thumb_url"), dst))
                if ok:
                    n_dl += 1
                    files.append({"kind": "image", "path": f"sns_media/{sid}.jpg"})
            else:
                dst = os.path.join(media_dir, f"{sid}.mp4")
                poster = os.path.join(media_dir, f"{sid}_poster.jpg")
                exists = os.path.exists(dst) and os.path.getsize(dst) > 10000
                if not exists:
                    okv = _dl_media(m.get("url"), dst) or _dl_media(m.get("proxy_url"), dst, max_mb=80)
                    if not okv:
                        continue
                    n_dl += 1
                # 封面：CDN thumb 常500，改由 ffmpeg 从 mp4 首帧抽
                if not os.path.exists(poster):
                    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "0",
                                    "-i", dst, "-vframes", "1", "-q:v", "4", poster],
                                   timeout=30)
                files.append({"kind": "video", "path": f"sns_media/{sid}.mp4",
                              "poster": f"sns_media/{sid}_poster.jpg" if os.path.exists(poster) else "",
                              "dur": m.get("duration", "")})
        it["media_files"] = files
        del it["_raw_media"]
    if n_dl:
        print(f"[sns] 下载媒体 {n_dl} 个 → sns_media/", flush=True)
    return items


# ---- 14. 收藏 ----
def mask_tokens(text):
    """敏感 token 自动脱敏（sk- 开头的 API key 等）"""
    return re.sub(r"sk-[A-Za-z0-9_\-]{8,}", "sk-***已脱敏***", text)


def ana_favorites():
    try:
        d = api_get("/api/v1/favorites", {"limit": 30}, timeout=25)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for it in d.get("items", [])[:20]:
        prev = it.get("preview", "") or ""
        m2 = re.search(r"<desc>([^<]{0,80})", prev)
        desc = m2.group(1) if m2 else prev[:60]
        desc = mask_tokens(re.sub(r"&#x0A;", " ", desc))  # 换行实体转空格，保持单行
        ts = it.get("timestamp")
        tstr = datetime.fromtimestamp(ts).strftime("%m-%d %H:%M") if ts else ""
        out.append({"desc": desc, "from": it.get("from", ""), "time": tstr})
    return out


# ---- 15. 群成员规模 ----
MEMBER_CACHE = {}  # username -> set(成员username) 群成员缓存（供规模与圈子共用）


def fetch_members(username):
    """拉取群成员集合（带缓存）"""
    if username in MEMBER_CACHE:
        return MEMBER_CACHE[username]
    try:
        d = api_get("/api/v1/members", {"chat": username}, timeout=20)
        mset = {m.get("username") for m in d.get("members", []) if m.get("username")}
    except Exception:  # noqa: BLE001
        mset = set()
    time.sleep(0.05)
    MEMBER_CACHE[username] = mset
    return mset


def ana_group_members(rows_group):
    out = []
    for r in sorted(rows_group, key=lambda x: -x["total"])[:10]:
        if not r.get("username"):
            continue
        mset = fetch_members(r["username"])
        n = len(mset)
        members = n if n < 500 else 500
        rate = r["active_senders"] / members * 100 if members else 0
        out.append({"name": r["name"], "members": members, "full": n >= 500,
                    "msgs": r["total"], "active": r["active_senders"], "rate": rate})
    return out


# ---- 15b. 圈子发现：群与群的成员重合度 ----
def ana_circles(rows_group):
    """TOP20群两两成员重合：重合度高=实际上是同一撮人（同一圈子）"""
    top = [r for r in sorted(rows_group, key=lambda x: -x["total"])[:20] if r.get("username")]
    pairs = []
    for i in range(len(top)):
        mi = fetch_members(top[i]["username"])
        if not mi:
            continue
        for j in range(i + 1, len(top)):
            mj = fetch_members(top[j]["username"])
            if not mj:
                continue
            common = len(mi & mj)
            if common < 8:  # 重合至少8人才算同圈
                continue
            union = len(mi | mj) or 1
            pairs.append({
                "a": top[i]["name"], "an": len(mi),
                "b": top[j]["name"], "bn": len(mj),
                "common": common, "jacc": common / union * 100,
            })
    pairs.sort(key=lambda x: (-x["jacc"], -x["common"]))
    return pairs[:10]


# ---- 16. 深夜/工作强度 ----
def ana_late_night(msgs_by_chat, rows):
    late_hours = set(range(22, 24)) | set(range(0, 6))
    late_msgs = []
    for chat, msgs in msgs_by_chat.items():
        for m in msgs:
            h = datetime.fromtimestamp(m["timestamp"]).hour
            if h in late_hours and m.get("type") in ("text", "image", "file", "link", "share", "voice"):
                late_msgs.append({"chat": chat, "sender": m.get("sender") or "我",
                                  "time": m.get("time", ""), "h": h})
    work_late = [m for m in late_msgs if is_work_chat(m["chat"])]
    by_chat = Counter(m["chat"] for m in late_msgs)
    by_sender = Counter(m["sender"] for m in late_msgs)
    latest = max(msgs_by_chat.values(), key=lambda x: max(m["timestamp"] for m in x), default=None)
    latest_time = ""
    if latest:
        lm = max(latest, key=lambda m: m["timestamp"])
        latest_time = f"{lm.get('time', '')}（{lm.get('sender') or '我'}在{lm.get('time', '')[11:13]}点仍在发言）"
    weekend = CUR_DAY.weekday() >= 5
    return {"count": len(late_msgs), "work_count": len(work_late),
            "by_chat": by_chat.most_common(6), "by_sender": by_sender.most_common(6),
            "latest": latest_time, "weekend": weekend, "total_msgs": sum(r["total"] for r in rows)}


# ---- 17. 领导指示 ----
def ana_leaders(msgs_by_chat):
    out = []
    self_sends = Counter()
    for chat, msgs in msgs_by_chat.items():
        r = ROWS_BY_KIND.get(chat)
        if not r or r["kind"] != "group" or NOISE_CHAT_RE.search(chat):
            continue
        for m in msgs:
            s = "我" if m.get("is_self") else m.get("sender")
            if not s or s == "我":
                continue
            self_sends[s] += 1
            matched = None
            for name in LEADER_NAMES:
                if name in s:
                    matched = name
                    break
            if not matched:
                mm = LEADER_SUFFIX_RE.search(s)
                if mm and self_sends[s] >= 3:
                    matched = s[-3:]
            if not matched:
                continue
            if m.get("type") != "text":
                continue
            text = str(m.get("content", ""))
            if len(text) < 8 or len(text) > 220:
                continue
            if re.fullmatch(r"(\[[^\]]{1,8}\]|[\s\d\.，。！？])+", text):
                continue
            out.append({"sender": s, "chat": chat, "text": text,
                        "time": m.get("time", ""),
                        "directive": bool(DIRECTIVE_RE.search(text))})
    out.sort(key=lambda x: x["time"], reverse=True)
    return out[:30]


# ---- 18. 地市提及热度 ----
def ana_cities(msgs_by_chat):
    """18地市在聊天中的提及次数 + 表扬/批评语境"""
    city_stat = {c: {"n": 0, "pos": 0, "neg": 0, "sample": ""} for c in CITY_ORDER}
    for chat, msgs in msgs_by_chat.items():
        kind = ROWS_BY_KIND.get(chat, {}).get("kind")
        if kind in ("oa", "folded") or NOISE_CHAT_RE.search(chat):
            continue
        for m in msgs:
            if m.get("type") != "text":
                continue
            text = str(m.get("content", ""))
            for c in CITY_ORDER:
                if c not in text:
                    continue
                city_stat[c]["n"] += 1
                if not city_stat[c]["sample"]:
                    city_stat[c]["sample"] = text
                if any(w in text for w in POS_WORDS):
                    city_stat[c]["pos"] += 1
                if any(w in text for w in NEG_WORDS):
                    city_stat[c]["neg"] += 1
    ranked = sorted(city_stat.items(), key=lambda kv: -kv[1]["n"])
    return [(c, s) for c, s in ranked if s["n"] > 0]


# ---- 19. 聊天中业务数字抽取 ----
def ana_biz_numbers(msgs_by_chat):
    """抽取聊天中的业务指标数字（完成率/收入/发展量…）"""
    out, seen = [], set()
    for chat, msgs in msgs_by_chat.items():
        kind = ROWS_BY_KIND.get(chat, {}).get("kind")
        if kind in ("oa", "folded") or NOISE_CHAT_RE.search(chat):
            continue
        for m in msgs:
            if m.get("type") != "text":
                continue
            text = str(m.get("content", ""))
            for mt in BIZ_NUM_PAT.finditer(text):
                metric, val = mt.group(1), mt.group(2).strip()
                if not val or not any(ch.isdigit() for ch in val):
                    continue
                ctx = text[max(0, mt.start() - 14):min(len(text), mt.end() + 14)].strip()
                key = (metric, val)
                if key in seen:
                    continue
                seen.add(key)
                out.append({"metric": metric, "val": val, "ctx": ctx,
                            "chat": chat, "sender": m.get("sender") or "我",
                            "time": m.get("time", "")})
    out.sort(key=lambda x: x["time"], reverse=True)
    return out[:24]


# ---- 20. 群内提问无响应 ----
def ana_unanswered_q(msgs_by_chat):
    """群里带问号的提问，10分钟内无人接话 = 被淹没的求助"""
    out = []
    for chat, msgs in msgs_by_chat.items():
        r = ROWS_BY_KIND.get(chat)
        if not r or r["kind"] != "group" or len(msgs) < 10:
            continue
        seq = sorted(msgs, key=lambda m: m.get("timestamp", 0))
        for i, m in enumerate(seq):
            if m.get("type") != "text" or m.get("is_self"):
                continue
            text = str(m.get("content", ""))
            if ("?" not in text and "？" not in text) or len(text) < 6:
                continue
            asker = m.get("sender") or "?"
            answered = False
            for j in range(i + 1, len(seq)):
                n = seq[j]
                if n["timestamp"] - m["timestamp"] > Q_UNANSWERED_GAP:
                    break
                ns = "我" if n.get("is_self") else n.get("sender")
                if ns and ns != asker and n.get("type") == "text":
                    answered = True
                    break
            if not answered:
                out.append({"chat": chat, "sender": asker, "text": text,
                            "time": m.get("time", "")})
    return out[:12]


# ---- 21. 撤回消息监测 ----
def ana_recalls(msgs_by_chat):
    """谁在撤回消息、撤了多少（系统消息含撤回记录）"""
    by_sender = Counter()
    by_hour = Counter()
    details = []
    for chat, msgs in msgs_by_chat.items():
        kind = ROWS_BY_KIND.get(chat, {}).get("kind")
        if kind in ("oa", "folded"):
            continue
        for m in msgs:
            if m.get("type") != "system":
                continue
            mt = RECALL_PAT.search(str(m.get("content", "")))
            if not mt:
                continue
            who = mt.group(1).strip() or "?"
            by_sender[who] += 1
            h = datetime.fromtimestamp(m.get("timestamp", 0)).hour
            by_hour[h] += 1
            if len(details) < 10 and not m.get("is_self"):
                details.append({"who": who, "chat": chat, "time": m.get("time", "")})
    return {"by_sender": by_sender.most_common(10), "by_hour": dict(by_hour),
            "total": sum(by_sender.values()), "details": details}


# ---- 22. 话题生命周期 ----
def ana_topics(msgs_by_chat):
    """群内话题段：间隔15分钟分段，≥5条≥2人的段=话题"""
    topics = []
    for chat, msgs in msgs_by_chat.items():
        r = ROWS_BY_KIND.get(chat)
        if not r or r["kind"] != "group" or len(msgs) < 12:
            continue
        seq = sorted(msgs, key=lambda m: m.get("timestamp", 0))
        # 分段
        segs, cur = [], [seq[0]]
        for m in seq[1:]:
            if m["timestamp"] - cur[-1]["timestamp"] > TOPIC_GAP:
                segs.append(cur)
                cur = [m]
            else:
                cur.append(m)
        segs.append(cur)
        for seg in segs:
            if len(seg) < 5:
                continue
            people = set()
            for m in seg:
                s = "我" if m.get("is_self") else m.get("sender")
                if s:
                    people.add(s)
            if len(people) < 2:
                continue
            # 话题起点：段内首条文本
            first_text = next((str(m.get("content", "")) for m in seg
                               if m.get("type") == "text"), "")
            if not first_text:
                continue
            topics.append({
                "chat": chat, "starter": (seg[0].get("sender") or "我"),
                "start": seg[0].get("time", ""), "msgs": len(seg),
                "people": len(people), "who": sorted(people)[:5],
                "dur_min": (seg[-1]["timestamp"] - seg[0]["timestamp"]) / 60,
                "head": first_text,
            })
    topics.sort(key=lambda t: (-t["msgs"], -t["people"]))
    return topics[:12]


# ---- 23. 新关系建立 ----
def ana_new_chats(rows):
    """当日首次出现的会话（first_message_time 落在当日）"""
    t0, t1 = CUR_DAY_TS
    out = []
    for r in rows:
        ft = r.get("first_ts") or 0
        if t0 <= ft <= t1 and r["kind"] in ("private", "group"):
            out.append({"chat": r["name"], "kind": r["kind"],
                        "total": r["total"], "recv": r["recv"], "sent": r["sent"]})
    out.sort(key=lambda x: -x["total"])
    return out[:12]


# ---- 24. 我的作息自检 ----
def ana_my_rhythm(msgs_by_chat):
    hours_mine = Counter()
    my_total = 0
    late_mine = []
    for chat, msgs in msgs_by_chat.items():
        for m in msgs:
            if not m.get("is_self"):
                continue
            my_total += 1
            h = datetime.fromtimestamp(m["timestamp"]).hour
            hours_mine[h] += 1
            if h >= 22 or h < 6:
                late_mine.append({"chat": chat, "time": m.get("time", "")})
    peak = hours_mine.most_common(1)[0] if hours_mine else None
    total_all = sum(len(v) for v in msgs_by_chat.values()) or 1
    return {"total": my_total, "share": my_total / total_all * 100,
            "peak": peak, "peak_n": hours_mine.get(peak[0], 0) if peak else 0,
            "late": len(late_mine), "late_list": late_mine[:5],
            "hours": dict(hours_mine)}


# ---- 25. 情绪温度（关键词粗筛 → LLM 精判，LLM 不可用回退纯关键词）----
def llm_judge_mood(cands, batch=40, max_n=120):
    """LLM 批量精判情绪候选。返回 {全局序号: {"s": pos/neg/mid, "r": 理由}}；失败返回 {}"""
    if not cands or SKIP_LLM:
        return {}
    try:
        with urllib.request.urlopen("http://127.0.0.1:8088/v1/models", timeout=4) as r:
            json.loads(r.read().decode())
    except Exception:  # noqa: BLE001
        return {}
    judge = {}
    failed_batches = 0
    for b0 in range(0, min(len(cands), max_n), batch):
        chunk = cands[b0:b0 + batch]
        lines = [f"{b0 + k}. [{c['chat'][:14]}] {c['text'][:90]}" for k, c in enumerate(chunk, 1)]
        prompt = ("以下是从微信群聊用关键词粗筛出的疑似正/负面表达（编号[群名]文本）。"
                  "请逐条判定情绪倾向 s：pos=明确正面（表扬/点赞/庆功/恭喜/突破/领先等积极表达）；"
                  "neg=明确负面（批评/投诉/不满/严重落后/故障/风险警示等消极或警示表达）；"
                  "mid=中性（数据汇报、会议通知、工作安排、产品名含\"预警\"等字样但语义非负面、"
                  "常规经营数据中的\"环比下降\"\"异常\"描述均算mid）。"
                  "只输出JSON数组：[{\"i\":1,\"s\":\"pos\",\"r\":\"8字内理由\"}]，i=输入编号。\n\n"
                  + "\n".join(lines))
        body = json.dumps({"model": LLM_MODEL, "messages": [{"role": "user", "content": prompt}],
                           "max_tokens": 900, "temperature": 0.1}).encode()
        req = urllib.request.Request(LLM_API, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                resp = json.loads(r.read().decode())
            text = resp["choices"][0]["message"]["content"].strip()
            arr = _extract_json_objs(text)
            for x in arr:
                i = int(x.get("i", 0))
                s = str(x.get("s", "")).lower()[:3]
                if s in ("pos", "neg", "mid"):
                    judge[i] = {"s": s, "r": str(x.get("r", ""))[:14]}
        except Exception as e:  # noqa: BLE001
            failed_batches += 1
            print(f"[llm] 情绪精判失败(批{b0 // batch + 1}): {e}", flush=True)
    if failed_batches:
        # 串号防护：有批次超时挂起时，等待代理会话消化挂起任务，避免污染后续LLM阶段
        time.sleep(15)
    return judge


def ana_mood(msgs_by_chat):
    # 第一步：关键词粗筛候选（命中正/负面词表的群聊文本）
    cands = []
    for chat, msgs in msgs_by_chat.items():
        r = ROWS_BY_KIND.get(chat)
        if not r or r["kind"] != "group" or NOISE_CHAT_RE.search(chat):
            continue
        for m in msgs:
            if m.get("type") != "text":
                continue
            text = str(m.get("content", ""))
            if len(text) < 5:
                continue
            phits = [w for w in POS_WORDS if w in text]
            nhits = [w for w in NEG_WORDS if w in text]
            if not (phits or nhits):
                continue
            cands.append({"chat": chat, "sender": m.get("sender") or "我",
                          "text": text, "time": m.get("time", ""),
                          "pos_hits": phits, "neg_hits": nhits})

    def kw_verdict(c):
        # 旧版纯关键词规则：仅正面词→pos；仅负面词→neg；双方命中→不计（mid）
        if c["pos_hits"] and c["neg_hits"]:
            return "mid"
        return "pos" if c["pos_hits"] else "neg"

    # 第二步：LLM 精判（判不了的回退关键词结论）
    judge = llm_judge_mood(cands)
    mode = "llm" if judge else "kw"
    pos_n = neg_n = mid_n = 0
    neg_samples = []
    mid_samples = []
    for i, c in enumerate(cands):
        s = judge.get(i, {}).get("s") or kw_verdict(c)
        if s == "pos":
            pos_n += 1
        elif s == "neg":
            neg_n += 1
            if len(neg_samples) < 8:
                neg_samples.append({"chat": c["chat"], "sender": c["sender"],
                                    "text": c["text"], "time": c["time"],
                                    "reason": judge.get(i, {}).get("r", "")})
        else:
            mid_n += 1
            if len(mid_samples) < 8:
                mid_samples.append({"chat": c["chat"], "sender": c["sender"],
                                    "text": c["text"], "time": c["time"],
                                    "reason": judge.get(i, {}).get("r", "")})
    total = pos_n + neg_n
    return {"pos": pos_n, "neg": neg_n, "mid": mid_n, "mode": mode,
            "index": pos_n / total * 100 if total else None,
            "neg_samples": neg_samples, "mid_samples": mid_samples}


# ---- 26. 跨天全项对比 ----
def ana_day_compare(today_summary, prev_dir):
    pj = os.path.join(prev_dir, "deep_data.json")
    prev = None
    if os.path.exists(pj):
        try:
            with open(pj, "r", encoding="utf-8") as f:
                prev = json.load(f).get("summary")
        except Exception:  # noqa: BLE001
            prev = None
    return prev


def build_summary(rows, D):
    groups = [r for r in rows if r["kind"] == "group"]
    return {
        "total": sum(r["total"] for r in rows),
        "sessions": len(rows), "groups": len(groups),
        "privs": len([r for r in rows if r["kind"] == "private"]),
        "opp": len(D["opp_strong"]), "opp_weak": len(D["opp_weak"]),
        "todo": len(D["commit_mine"]) + len(D["commit_req"]),
        "sensitive": len(D["sensitive"]), "meetings": len(D["meetings"]),
        "leaders": len(D["leaders"]), "night": sum(v for h, v in D.get("hours_all", {}).items() if int(h) >= 22 or int(h) < 6),
        "recalls": D["recalls"]["total"], "llm": len(D["llm"]),
    }


# ---- 27. LLM全天微信纪要 ----
def llm_daily_digest(msgs_by_chat):
    if SKIP_LLM:
        return ""
    try:
        with urllib.request.urlopen("http://127.0.0.1:8088/v1/models", timeout=4) as r:
            json.loads(r.read().decode())
    except Exception:  # noqa: BLE001
        return ""
    cands = []
    for chat, msgs in msgs_by_chat.items():
        r0 = ROWS_BY_KIND.get(chat)
        if (r0 and r0["kind"] in ("group", "private") and len(msgs) >= 10
                and not NOISE_CHAT_RE.search(chat)):
            cands.append((chat, r0["kind"], msgs))
    cands.sort(key=lambda x: -len(x[2]))
    cands = cands[:8]
    feed = []
    for chat, kind, msgs in cands:
        lines = []
        for m in sorted(msgs, key=lambda x: x.get("timestamp", 0))[-45:]:
            if m.get("type") != "text":
                continue
            who = "我" if m.get("is_self") else (m.get("sender") or "对方")
            t = str(m.get("content", ""))[:100]
            if t.strip():
                lines.append(f"{who}: {t.strip()}")
        if lines:
            feed.append(f"【{chat}】({kind == 'group' and '群' or '私聊'})\n" + "\n".join(lines[:40]))
    if not feed:
        return ""
    prompt = ("以下是我今天微信上主要会话的聊天记录（多个会话）。请用中文写一段《今日微信纪要》："
              "1)一段80字以内的总述（今天微信上的主线是什么）；2)再列3-5条要点（重要事项/决定/待办提醒），"
              "每条不超过35字。直接输出内容，不要客套开场。\n\n" + "\n\n".join(feed)[:6000])
    body = json.dumps({"model": LLM_MODEL, "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": 500, "temperature": 0.3}).encode()
    req = urllib.request.Request(LLM_API, data=body, headers={"Content-Type": "application/json"})
    def _digest_polluted(txt):
        """串号污染检测：纪要响应被同进程会话里前序超时挂起的精判任务顶替时，内容形如JSON数组"""
        t = (txt or "").strip()
        return t.startswith("[{") or ('"i":' in t and '"s":' in t and '"r":' in t)
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                resp = json.loads(r.read().decode())
            txt = resp["choices"][0]["message"]["content"].strip()
            if _digest_polluted(txt):
                print(f"[llm] 全天纪要疑似串号污染(尝试{attempt})，等待20秒后重试", flush=True)
                time.sleep(20)
                continue
            return txt
        except Exception as e:  # noqa: BLE001
            print(f"[llm] 全天纪要失败: {e}", flush=True)
            return ""
    print("[llm] 全天纪要两次均被串号污染，本次留空（下次运行恢复）", flush=True)
    return ""


# ---- 28. 商机LLM评分 ----
def _extract_json_objs(text):
    """从模型输出稳健提取 JSON 对象列表（兼容 markdown 围栏、数组后附说明、JSONL 等不规则输出）"""
    t = (text or "").strip()
    # 去 markdown 代码围栏
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    try:
        v = json.loads(t)
        if isinstance(v, list):
            return [x for x in v if isinstance(x, dict)]
    except Exception:  # noqa: BLE001
        pass
    # 数组解析失败 → 逐对象抓取（格式内无嵌套，兼容多数组/数组后带尾巴）
    objs = []
    for m in re.finditer(r"\{[^{}]*\}", t, re.S):
        try:
            o = json.loads(m.group(0))
            if isinstance(o, dict):
                objs.append(o)
        except Exception:  # noqa: BLE001
            continue
    return objs


def llm_score_opps(opps, limit=15):
    if not opps or SKIP_LLM:
        return {}
    try:
        with urllib.request.urlopen("http://127.0.0.1:8088/v1/models", timeout=4) as r:
            json.loads(r.read().decode())
    except Exception:  # noqa: BLE001
        return {}
    sample = opps[:limit]
    lines = [f"{i}. [{o['cat']}] {o['text'][:70]}（{o['chat'][:14]}）" for i, o in enumerate(sample, 1)]
    prompt = ("以下是今天从微信聊天筛出的商机线索。请对每条判断意向强度并只输出JSON数组，"
              "格式：[{\"i\":1,\"s\":\"高\",\"r\":\"8字内理由\"}...]，s取值：高/中/低。"
              "判断依据：有明确需求对象+时间/量为高；泛泛咨询为中；疑似闲聊或误报为低。只输出JSON。\n\n"
              + "\n".join(lines))
    body = json.dumps({"model": LLM_MODEL, "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": 800, "temperature": 0.2}).encode()
    req = urllib.request.Request(LLM_API, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            resp = json.loads(r.read().decode())
        text = resp["choices"][0]["message"]["content"].strip()
        arr = _extract_json_objs(text)
        return {int(x.get("i", 0)): {"s": str(x.get("s", "中"))[:2], "r": str(x.get("r", ""))[:14]}
                for x in arr}
    except Exception as e:  # noqa: BLE001
        print(f"[llm] 商机评分失败: {e}", flush=True)
        return {}


# ---- 已有维度 ----
def ana_opportunities(msgs_by_chat):
    strong, weak = [], []
    for chat, msgs in msgs_by_chat.items():
        kind = ROWS_BY_KIND.get(chat, {}).get("kind")
        if kind in ("oa", "folded") or NOISE_CHAT_RE.search(chat):
            continue
        for m in msgs:
            if m.get("type") != "text":
                continue
            text = str(m.get("content", ""))
            if PROMO_MSG_RE.search(text):
                continue
            hit_cats = [cat for cat, kws in STRONG_OPP_KEYWORDS.items() if any(k in text for k in kws)]
            for cat in hit_cats:
                strong.append({"cat": cat, "chat": chat, "sender": m.get("sender") or "我",
                               "text": text, "time": m.get("time", "")})
            if not hit_cats:
                if sum(1 for w in WEAK_OPP_KEYWORDS if w in text) >= 2:
                    weak.append({"cat": "潜在信号", "chat": chat, "sender": m.get("sender") or "我",
                                 "text": text, "time": m.get("time", "")})
    return strong[:40], weak[:20]


def ana_commitments(msgs_by_chat):
    mine, requests = [], []
    for chat, msgs in msgs_by_chat.items():
        kind = ROWS_BY_KIND.get(chat, {}).get("kind")
        if kind in ("oa", "folded"):
            continue
        for m in msgs:
            if m.get("type") != "text":
                continue
            text = str(m.get("content", ""))
            if len(text) < 4:
                continue
            if m.get("is_self"):
                # 句首级判断：承诺必须是"我"作小句主语（我来处理/那我给你填…），
                # 避免"给我发一下"（我向别人要）被误判为我的承诺
                for clause in re.split(r"[，。！？\n；]", text):
                    clause = clause.strip()
                    if not clause:
                        continue
                    head = clause[:4]
                    if not any(k in head or head.startswith(k) for k in COMMITMENT_FIRST_PERSON):
                        continue
                    has_t = any(k in text for k in COMMITMENT_TIME)
                    has_ac = any(k in clause for k in COMMITMENT_ACTION)
                    if has_t or has_ac:
                        mine.append({"chat": chat, "text": text, "time": m.get("time", "")})
                        break
            elif kind == "private" and REQUEST_PAT.search(text):
                requests.append({"chat": chat, "text": text, "time": m.get("time", "")})
    return mine[:30], requests[:20]


def ana_sensitive(msgs_by_chat):
    findings = []
    for chat, msgs in msgs_by_chat.items():
        kind = ROWS_BY_KIND.get(chat, {}).get("kind")
        if kind in ("oa", "folded"):
            continue
        for m in msgs:
            if m.get("type") != "text":
                continue
            text = str(m.get("content", ""))
            if len(text) < 5:
                continue
            for itype, pat in SENSITIVE_PATTERNS.items():
                mt = pat.search(text)
                if mt:
                    findings.append({"type": itype,
                                     "match": "[已隐藏]" if itype == "密码/口令" else mt.group()[:18],
                                     "chat": chat, "sender": m.get("sender") or "我",
                                     "time": m.get("time", "")})
    return findings[:30]


def ana_meetings(msgs_by_chat):
    out, seen = [], set()
    for chat, msgs in msgs_by_chat.items():
        kind = ROWS_BY_KIND.get(chat, {}).get("kind")
        if kind in ("oa", "folded"):
            continue
        for m in msgs:
            if m.get("type") != "text":
                continue
            text = str(m.get("content", ""))
            for sent in re.split(r'[。！？\n]', text):
                sent = sent.strip()
                if len(sent) < 6 or len(sent) > 90:
                    continue
                if MEETING_TIME_PAT.search(sent) or (MEETING_PAT.search(sent) and MEETING_TIME_PAT.search(sent)):
                    dedup = sent[:24]
                    if dedup in seen:
                        continue
                    seen.add(dedup)
                    out.append({"chat": chat, "sender": m.get("sender") or "我",
                                "text": sent, "time": m.get("time", "")})
    return out[:14]


def ana_unreplied(msgs_by_chat):
    out = []
    for chat, msgs in msgs_by_chat.items():
        r = ROWS_BY_KIND.get(chat)
        if r and r["kind"] == "private" and msgs:
            last = max(msgs, key=lambda m: m.get("timestamp", 0))
            if not last.get("is_self") and last.get("type") in ("text", "image", "voice", "link", "file", "video"):
                out.append({"chat": chat, "text": str(last.get("content", "")),
                            "time": last.get("time", ""), "type": last.get("type", "")})
    return sorted(out, key=lambda x: x["time"], reverse=True)[:12]


def ana_dormant(all_sess, now_ts):
    out = []
    for s in all_sess:
        if classify(s) != "private":
            continue
        last = s.get("timestamp", 0)
        gap_days = (now_ts - last) / 86400
        if 7 <= gap_days <= 120:
            out.append({"chat": s.get("chat", "?"),
                        "last_active": datetime.fromtimestamp(last).strftime("%m-%d"),
                        "gap": int(gap_days)})
    return sorted(out, key=lambda x: -x["gap"])[:12]


def ana_response(msgs_by_chat):
    out = []
    for chat, msgs in msgs_by_chat.items():
        r = ROWS_BY_KIND.get(chat)
        if not r or r["kind"] != "private":
            continue
        seq = sorted(msgs, key=lambda m: m.get("timestamp", 0))
        mine_rt, their_rt = [], []
        for a, b in zip(seq, seq[1:]):
            gap = b["timestamp"] - a["timestamp"]
            if 0 < gap < 43200 and a.get("is_self") != b.get("is_self"):
                (mine_rt if not a.get("is_self") else their_rt).append(gap)
        if len(mine_rt) + len(their_rt) >= 2:
            avg = lambda lst: sum(lst) / len(lst) / 60 if lst else None  # noqa: E731
            out.append({"chat": chat, "mine": avg(mine_rt), "their": avg(their_rt),
                        "n": len(seq), "pairs": len(mine_rt) + len(their_rt)})
    return sorted(out, key=lambda x: -x["pairs"])[:12]


def ana_temperature(rows_priv):
    out = []
    top = sorted(rows_priv, key=lambda r: -r["total"])[:20]
    t1 = CUR_DAY_TS[1]
    w0 = t1 - 6 * 86400 + 1
    for r in top:
        try:
            w7 = stats_total(r["name"], w0, CUR_DAY_TS[0] - 1)
        except Exception:  # noqa: BLE001
            continue
        avg6 = w7 / 6
        d = (r["total"] - avg6) / avg6 * 100 if avg6 > 0 else None
        tag = "升温" if d is not None and d > 30 else ("降温" if d is not None and d < -30 else "平稳")
        out.append({"chat": r["name"], "total": r["total"], "w7": w7, "delta": d, "tag": tag})
        time.sleep(0.02)
    return out


def ana_direction(msgs_by_chat):
    rows = []
    me_start = 0
    for chat, msgs in msgs_by_chat.items():
        r = ROWS_BY_KIND.get(chat)
        if not r or r["kind"] != "private" or not msgs:
            continue
        first = min(msgs, key=lambda m: m.get("timestamp", 0))
        rows.append({"chat": chat, "by_me": bool(first.get("is_self")), "total": len(msgs)})
        if first.get("is_self"):
            me_start += 1
    rows.sort(key=lambda x: -x["total"])
    return rows[:12], (me_start, len(rows))


def ana_cross_group(msgs_by_chat):
    stats_map = defaultdict(lambda: [0, set()])
    for chat, msgs in msgs_by_chat.items():
        r = ROWS_BY_KIND.get(chat)
        if not r or r["kind"] != "group":
            continue
        for m in msgs:
            sender = "我" if m.get("is_self") else m.get("sender")
            if not sender:
                continue
            stats_map[sender][0] += 1
            stats_map[sender][1].add(chat)
    return sorted(((s, c, len(g)) for s, (c, g) in stats_map.items() if c >= 3),
                  key=lambda x: (-x[2], -x[1]))[:15]


def ana_group_class(rows_group):
    classified = defaultdict(list)
    for r in rows_group:
        placed = None
        for cat, kws in GROUP_CLASSIFY_RULES.items():
            if any(k in r["name"] for k in kws):
                placed = cat
                break
        classified[placed or "其他群"].append(r)
    return {k: sorted(v, key=lambda r: -r["total"]) for k, v in classified.items()}


SKIP_LLM = os.environ.get("WX_SKIP_LLM") == "1"


def llm_summaries(msgs_by_chat, top_n=4):
    if SKIP_LLM:
        return []
    try:
        with urllib.request.urlopen("http://127.0.0.1:8088/v1/models", timeout=4) as r:
            json.loads(r.read().decode())
    except Exception:  # noqa: BLE001
        return []
    cands = []
    for chat, msgs in msgs_by_chat.items():
        r = ROWS_BY_KIND.get(chat)
        if (r and r["kind"] in ("group", "private") and len(msgs) >= 8
                and not NOISE_CHAT_RE.search(chat)):
            cands.append((chat, msgs))
    cands.sort(key=lambda x: -len(x[1]))
    cands = [c for c in cands if ROWS_BY_KIND[c[0]]["kind"] == "group"][:2] + \
            [c for c in cands if ROWS_BY_KIND[c[0]]["kind"] == "private"][:2]
    results = []
    for chat, msgs in cands:
        lines = []
        for m in sorted(msgs, key=lambda x: x.get("timestamp", 0)):
            who = "我" if m.get("is_self") else (m.get("sender") or "对方")
            if m.get("type") == "text":
                t = re.sub(r"\[图片\]|\[链接\]", "", str(m.get("content", "")))[:120]
                if t.strip():
                    lines.append(f"{who}: {t.strip()}")
            elif m.get("type") in ("image", "video"):
                lines.append(f"{who}: [图片/视频]")
        transcript = "\n".join(lines)[-1600:]
        if len(lines) < 6:
            continue
        prompt = (f"以下是我微信当天「{chat}」的聊天记录。请用中文输出3-4条要点：讨论主线、关键结论/决定、"
                  f"涉及承诺与待办（如有）。每条不超过40字，直接给要点不要前缀。\n\n{transcript}")
        body = json.dumps({"model": LLM_MODEL, "messages": [{"role": "user", "content": prompt}],
                           "max_tokens": 400, "temperature": 0.3}).encode()
        req = urllib.request.Request(LLM_API, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=50) as r:
                resp = json.loads(r.read().decode())
            results.append({"chat": chat, "n": len(msgs), "text": resp["choices"][0]["message"]["content"].strip()})
        except Exception as e:  # noqa: BLE001
            print(f"[llm] {chat} 摘要失败: {e}", flush=True)
        time.sleep(0.4)
    return results


def wordfreq(texts, top=24, min_count=3):
    cnt = Counter()
    for raw in texts:
        txt = re.sub(r"\[[^\]]{1,8}\]", " ", str(raw))
        for seg in re.findall(r"[\u4e00-\u9fa5]{2,}", txt):
            for n in (2, 3):
                if len(seg) >= n:
                    for i in range(len(seg) - n + 1):
                        w = seg[i:i + n]
                        if w not in STOPWORDS and w[0] not in "的了是在和就这你他有我不":
                            cnt[w] += 1
    return [(w, c) for w, c in cnt.most_common(top) if c >= min_count]


# ================= HTML 渲染 =================
def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def cut(s, n=18):
    s = str(s)
    return esc(s if len(s) <= n else s[:n] + "…")


def delta_html(p):
    if p is None:
        return f'<span style="color:{C["sub"]};font-size:15px">（前日无基数）</span>'
    if p > 0:
        return f'<span style="color:{C["up"]};font-size:15px">▲ 较前日 +{p:.1f}%</span>'
    if p < 0:
        return f'<span style="color:{C["down"]};font-size:15px">▼ 较前日 {p:.1f}%</span>'
    return f'<span style="color:{C["sub"]};font-size:15px">■ 持平</span>'


def kpi_card(label, value, extra=""):
    return f'''<div style="flex:1;min-width:185px;background:{C['card']};border:1px solid {C['line']};
border-radius:12px;padding:16px 18px">
<div style="font-size:15px;color:{C['sub']};margin-bottom:7px">{label}</div>
<div style="font-size:34px;font-weight:800;color:{C['accent']};line-height:1.1">{value}</div>
<div style="margin-top:7px">{extra}</div></div>'''


def section(title, sub, body, badge=""):
    b = f' <span style="font-size:13px;font-weight:400;color:{C["sub"]}">{badge}</span>' if badge else ""
    return f'''<div style="background:{C['card']};border:1px solid {C['line']};border-radius:12px;
padding:20px 24px;margin:16px 0">
<div style="font-size:21px;font-weight:800;color:{C['ink']};margin-bottom:4px">{title}{b}</div>
<div style="font-size:14px;color:{C['sub']};margin-bottom:12px">{sub}</div>{body}</div>'''


def bar_rows(items, color, unit="条"):
    if not items:
        return f'<div style="color:{C["sub"]};padding:14px">无数据</div>'
    mx = max(v for _, v in items) or 1
    out = []
    for i, (name, val) in enumerate(items, 1):
        w = max(3.0, min(100.0, val / mx * 100))
        out.append(f'''<div style="display:flex;align-items:center;margin:6px 0">
<div style="width:28px;font-size:14px;color:{C['sub']};font-weight:600">{i}</div>
<div style="width:250px;font-size:15px;color:{C['ink']};white-space:nowrap;overflow:hidden">{cut(name, 15)}</div>
<div style="flex:1;background:{C['bg']};border-radius:4px;height:24px">
<div style="width:{w:.1f}%;height:100%;border-radius:4px;background:{color}"></div></div>
<div style="width:86px;text-align:right;font-size:16px;font-weight:700;color:{C['ink']}">{val}{unit}</div></div>''')
    return "".join(out)


def table(headers, rows_html, aligns=None):
    aligns = aligns or ["left"] * len(headers)
    ths = "".join(f'<th style="padding:8px 11px;font-size:14px;color:{C["sub"]};text-align:{aligns[i]}">{h}</th>'
                  for i, h in enumerate(headers))
    return f'''<table style="width:100%;border-collapse:collapse">
<thead><tr style="border-bottom:2px solid {C['line']};background:#FAFCFD">{ths}</tr></thead>
<tbody>{"".join(rows_html)}</tbody></table>'''


def tr(cells, aligns, bold_idx=()):
    tds = []
    for i, c in enumerate(cells):
        style = f'padding:8px 11px;font-size:14px;text-align:{aligns[i]};'
        style += f'font-weight:700;color:{C["ink"]};' if i in bold_idx else f'color:{C["ink"]};'
        tds.append(f'<td style="{style}">{c}</td>')
    return f'<tr style="border-bottom:1px solid {C["line"]}">{"".join(tds)}</tr>'


def hour_chart(hours, night_set=frozenset({22, 23, 0, 1, 2, 3, 4, 5})):
    mx = max(hours.values()) if hours else 1
    CH, W, L = 160, 1160, 20
    bw = (W - 2 * L - 24 * 6) / 24
    bars = []
    for h in range(24):
        v = hours.get(h, 0)
        bh = (v / mx * (CH - 30)) if mx else 0
        x = L + h * (bw + 6)
        y = CH - 24 - bh
        if v == mx and mx > 0:
            color = C["accent"]
        elif h in night_set and v > 0:
            color = C["warn"]
        else:
            color = C["bar_g1"]
        lab = f'<text x="{x + bw / 2:.0f}" y="{y - 6:.0f}" font-size="12" text-anchor="middle" fill="{C["ink"]}" font-weight="600">{v}</text>' if v else ""
        bars.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3" fill="{color}"/>{lab}')
    ticks = "".join(f'<text x="{L + h * (bw + 6) + bw / 2:.0f}" y="{CH - 6}" font-size="12" text-anchor="middle" fill="{C["sub"]}">{h:02d}</text>'
                    for h in range(24))
    return (f'<svg viewBox="0 0 {W} {CH}" style="width:100%;height:auto" xmlns="http://www.w3.org/2000/svg">'
            f'<line x1="{L - 6}" y1="{CH - 24}" x2="{W - 14}" y2="{CH - 24}" stroke="{C["line"]}"/>'
            f'{"".join(bars)}{ticks}</svg>')


def trend7_chart(daily):
    days = sorted(daily.keys())
    vals = [daily[d] for d in days]
    if not vals:
        return ""
    W, H, L, R = 1160, 220, 46, 20
    mx, mn = max(vals), min(vals)
    rng = (mx - mn) or 1
    n = len(vals)
    xs = [L + i * ((W - L - R) / (n - 1)) for i in range(n)] if n > 1 else [W / 2]
    ys = [40 + (mx - v) / rng * (H - 90) for v in vals]
    pts = " ".join(f"{x:.0f},{y:.0f}" for x, y in zip(xs, ys))
    dots = "".join(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="4" fill="{C["accent"] if i == n - 1 else C["primary"]}"/>' +
                   f'<text x="{x:.0f}" y="{y - 10:.0f}" font-size="13" text-anchor="middle" fill="{C["ink"]}" font-weight="600">{vals[i]}</text>'
                   for i, (x, y) in enumerate(zip(xs, ys)))
    labels = "".join(f'<text x="{x:.0f}" y="{H - 8}" font-size="13" text-anchor="middle" fill="{C["sub"]}">{d}</text>'
                     for x, d in zip(xs, days))
    last = vals[-1]
    prev = vals[-2] if len(vals) > 1 else None
    note = ""
    if prev:
        p = (last - prev) / prev * 100 if prev else 0
        if p > 0:
            note = f'<span style="color:{C["up"]}">▲{p:.0f}%</span>'
        elif p < 0:
            note = f'<span style="color:{C["down"]}">▼{p:.0f}%</span>'
        else:
            note = "持平"
        note = f' <span style="font-size:15px">（较前日 {note}）</span>'
    return (f'<div style="font-size:15px;color:{C["sub"]};margin-bottom:6px">近7日主力会话（TOP12）每日消息量 · 今日 {last}{note}</div>'
            f'<svg viewBox="0 0 {W} {H}" style="width:100%;height:auto" xmlns="http://www.w3.org/2000/svg">'
            f'<line x1="{L}" y1="{H - 30}" x2="{W - 10}" y2="{H - 30}" stroke="{C["line"]}"/>'
            f'<polyline points="{pts}" fill="none" stroke="{C["primary"]}" stroke-width="3"/>{dots}{labels}</svg>')


def type_bars(type_cnt):
    total = sum(type_cnt.values()) or 1
    zh = {"text": "文本", "image": "图片", "link": "链接卡片", "share": "链接/引用", "video": "视频",
          "voice": "语音", "file": "文件", "emoji": "表情", "system": "系统", "other": "其他"}
    items = sorted(type_cnt.items(), key=lambda kv: -kv[1])
    out = []
    for t, v in items[:8]:
        w = v / total * 100
        out.append(f'''<div style="display:flex;align-items:center;margin:6px 0">
<div style="width:100px;font-size:15px;color:{C['ink']}">{zh.get(t, esc(t))}</div>
<div style="flex:1;background:{C['bg']};border-radius:4px;height:22px"><div style="width:{w:.1f}%;height:100%;border-radius:4px;background:{C['bar_g2']}"></div></div>
<div style="width:150px;text-align:right;font-size:15px;color:{C['ink']}">{v} 条 · {w:.1f}%</div></div>''')
    return "".join(out)


def word_cloud(words):
    if not words:
        return f'<div style="color:{C["sub"]};padding:14px">无高频词</div>'
    mx, mn = words[0][1], words[-1][1]
    out = []
    for i, (w, c) in enumerate(words):
        fs = 30 if mx == mn else (16 + (c - mn) / (mx - mn) * 14) if i < 5 else (14 + (c - mn) / (mx - mn + 1) * 10)
        col = C["primary_dark"] if i < 3 else C["primary"]
        out.append(f'<span style="font-size:{fs:.0f}px;color:{col};font-weight:{700 if i < 3 else 500};margin:6px 14px;display:inline-block">{esc(w)} <b style="font-size:13px;color:{C["sub"]}">{c}</b></span>')
    return "".join(out)


def sender_table(sender_cnt):
    total = sum(c for _, c in sender_cnt) or 1
    rows = [tr([i, cut(name, 20), c, f"{c / total * 100:.1f}%"], ["left", "left", "right", "right"], bold_idx=(2,))
            for i, (name, c) in enumerate(sender_cnt[:18], 1)]
    return table(["排名", "发送者", "消息数", "占比"], rows)


def opptable(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">无</div>'
    rows, seen = [], set()
    for o in items:
        key = (o["chat"], o["cat"])
        if key in seen:
            continue
        seen.add(key)
        rows.append(tr([esc(o["time"]), cut(o["chat"], 14),
                        f'<span style="color:{C["primary"]};font-weight:600">{o["cat"]}</span>',
                        cut(o["text"], 48)], ["left", "left", "left", "left"]))
        if len(rows) >= 14:
            break
    return table(["时间", "会话", "分类", "内容片段"], rows)


def commit_table(mine, reqs):
    def mk(items, tag, color):
        return [tr([esc(it["time"]), cut(it["chat"], 12),
                    f'<span style="color:{color};font-weight:600">{tag}</span>',
                    cut(it["text"], 44)], ["left", "left", "left", "left"]) for it in items[:12]]
    all_rows = mk(mine, "我的承诺", C["primary"]) + mk(reqs, "对方请求", C["accent"])
    if not all_rows:
        return f'<div style="color:{C["sub"]};padding:12px">未识别到承诺/待办</div>'
    return table(["时间", "会话", "类型", "内容"], all_rows)


def commit_check_table(results, prev_date):
    if results is None:
        return f'<div style="padding:12px;color:{C["sub"]}">昨日（{prev_date or "?"}）无承诺存档或存档缺失，明天起开始闭环追踪</div>'
    if not results:
        return f'<div style="padding:12px;color:{C["sub"]}">昨日无可追踪承诺</div>'
    done = [r for r in results if r["done"]]
    undone = [r for r in results if not r["done"]]
    head = (f'<div style="margin-bottom:10px;font-size:15px">追踪昨日承诺 <b style="color:{C["ink"]}">{len(results)}</b> 条：'
            f'<span style="color:{C["down"]};font-weight:700">发现兑现痕迹 {len(done)}</span> · '
            f'<span style="color:{C["warn"]}">未见回应 {len(undone)}</span>'
            f'<span style="color:{C["sub"]};font-size:13px">（匹配口径：关键词重合，仅供提醒）</span></div>')
    rows = []
    for r in results:
        rows.append(tr([cut(r["commit"], 40), cut(r["chat"], 10),
                        f'<span style="color:{C["down"]};font-weight:700">已提及</span>' if r["done"]
                        else f'<span style="color:{C["warn"]};font-weight:600">待跟进</span>',
                        cut((r["evidence"] or {}).get("text", "—"), 34)],
                       ["left", "left", "left", "left"]))
    return head + table(["昨日承诺", "会话", "今日状态", "今日痕迹"], rows)


def leaders_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">当日未识别到领导/负责人层面发言</div>'
    groups = defaultdict(list)
    for it in items:
        groups[it["sender"]].append(it)
    cards = []
    for sender, lst in groups.items():
        directive_n = sum(1 for x in lst if x["directive"])
        msgs_html = "".join(
            f'''<div style="background:{C['gold_bg'] if x['directive'] else C['bg']};border-left:3px solid {C['gold'] if x['directive'] else C['line']};
border-radius:6px;padding:8px 12px;margin:6px 0;font-size:15px;color:{C['ink']};line-height:1.6">
<span style="color:{C['sub']};font-size:13px">{x['time']} · {cut(x['chat'], 14)}</span>
{"<b style='color:" + C['gold'] + "'>［指示］</b>" if x['directive'] else ""}{cut(x['text'], 110)}</div>'''
            for x in lst[:6])
        cards.append(f'''<div style="margin:12px 0">
<div style="font-size:17px;font-weight:700;color:{C['ink']}">{esc(sender)}
<span style="font-size:13px;color:{C['sub']};font-weight:400;font-size:13px">　当天识别 {len(lst)} 条 · 其中指令性 {directive_n} 条</span></div>
{msgs_html}</div>''')
    return "".join(cards)


def mention_html(be, pairs, at_all):
    if not be and not pairs:
        return f'<div style="color:{C["sub"]};padding:12px">当日群聊无@提及</div>'
    h1 = ""
    if be:
        chips = "".join(f'<div style="display:inline-block;background:{C["warn_bg"]};border-radius:12px;padding:5px 13px;margin:4px 5px;font-size:15px">'
                        f'<b style="color:{C["warn"]}">{cut(n, 10)}</b><span style="color:{C["sub"]}"> ×{c}</span></div>'
                        for n, c in be[:12])
        h1 = f'<div style="margin-bottom:6px;font-size:15px;font-weight:700;color:{C["ink"]}">被@最多的伙伴（漏看@＝漏事）{"<span style='font-weight:400;color:" + C["sub"] + ";font-size:13px'>　全员@共" + str(at_all) + "次</span>" if at_all else ""}</div><div>{chips}</div>'
    h2 = ""
    if pairs:
        rows = [tr([esc(a), f'<span style="color:{C["accent"]}">@</span>', cut(b, 12), c],
                   ["left", "center", "left", "right"], bold_idx=(3,)) for (a, b), c in pairs[:15]]
        h2 = f'<div style="margin-top:14px;margin-bottom:4px;font-size:15px;font-weight:700;color:{C["ink"]}">谁@谁 TOP 15</div>' + table(["谁", "", "@了谁", "次数"], rows)
    return h1 + h2


def influence_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">样本不足</div>'
    rows = [tr([cut(i["sender"], 16), i["msgs"], i["triggers"],
                f'<b style="color:{C["primary"]};font-size:16px">{i["followers"]}</b>', f"{i['avg']:.1f}"],
               ["left", "right", "right", "right", "right"], bold_idx=(0, 3)) for i in items]
    return (table(["成员", "发言数", "被接话次数", "引来不同人数", "人均带动"], rows) +
            f'<div style="font-size:13px;color:{C["sub"]};margin-top:8px">口径：发言后5分钟内不同成员跟帖（话题引爆力）</div>')


def repeated_q_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">当日群内无重复提问（≥2次相同问题）</div>'
    cards = ""
    for q in items:
        cards += f'''<div style="background:{C['warn_bg']};border-left:3px solid {C['warn']};border-radius:6px;padding:9px 13px;margin:7px 0">
<div style="font-size:15px"><b style="color:{C['warn']}">×{q['count']}次</b>
<span style="color:{C['sub']};font-size:13px">　{cut(q['chat'], 14)}</span>
<span style="color:{C['sub']};font-size:13px">　{esc("、".join(q['kws'][:4]))}</span></div>
<div style="font-size:14px;color:{C['ink']};margin-top:3px">{cut(q['sample'], 72)}</div></div>'''
    return cards


def best_hours_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">样本不足</div>'
    rows = [tr([cut(i["chat"], 14),
                f'<b style="color:{C["accent"]}">{i["best"]:02d}:00-{i["best"] + 1:02d}:00({i["cnt"]}条)</b>',
                esc("、".join(f"{h:02d}点" for h, _ in i["top3"][1:3])),
                i["total"]], ["left", "left", "left", "right"], bold_idx=(0, 1)) for i in items]
    return table(["联系人", "对方最活跃时段", "次活跃", "当日消息"], rows)


def links_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">当日无链接分享</div>'
    rows = [tr([esc(l["time"][:11]), cut(l["sender"], 10), cut(l["chat"], 13), cut(l["title"], 40)],
               ["left", "left", "left", "left"]) for l in items[:16]]
    return table(["日期", "分享人", "会话", "标题"], rows)


def files_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">当日无文件传输</div>'
    rows = [tr([esc(f["time"][5:]), cut(f["sender"], 10), cut(f["chat"], 12), cut(f["name"], 30), esc(f["size"] or "—")],
               ["left", "left", "left", "left", "right"]) for f in items[:15]]
    return table(["时间", "发送人", "会话", "文件", "大小"], rows)


def voice_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">当日群聊无语音消息</div>'
    mx = items[0]["voice"]
    chips = "".join(f'''<div style="display:flex;align-items:center;margin:6px 0">
<div style="width:170px;font-size:15px;color:{C['ink']}">{cut(v['sender'], 12)}</div>
<div style="flex:1;background:{C['bg']};border-radius:4px;height:22px"><div style="width:{v['voice'] / mx * 100:.1f}%;height:100%;border-radius:4px;background:{C['bar_g2']}"></div></div>
<div style="width:180px;text-align:right;font-size:15px;color:{C['ink']}">{v['voice']}条语音 / 共{v['total']}条 · {v['pct']:.0f}%</div></div>'''
                    for v in items)
    return chips


def profiles_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">无活跃私聊</div>'
    tag_colors = {"我主动": C["primary"], "秒回": C["down"], "回复慢": C["warn"],
                  "升温中": C["up"], "降温": C["sub"]}
    rows = []
    for p in items:
        tags = "".join(f'<span style="background:{C["bg"]};color:{tag_colors.get(t, C["sub"])};border-radius:10px;padding:2px 9px;margin:0 3px;font-size:12px;display:inline-block">{t}</span>' for t in p["tags"]) or "—"
        rows.append(tr([cut(p["chat"], 12), p["total"], f'{p["sent"]}/{p["recv"]}',
                        f"{p['best_hour']:02d}:00" if p["best_hour"] is not None else "—", tags],
                       ["left", "right", "right", "right", "left"], bold_idx=(0, 1)))
    return table(["联系人", "消息数", "发/收", "活跃时段", "画像标签"], rows)


def anomaly_html(group_an, person_an):
    gh = ""
    if group_an:
        rows = [tr([cut(a["chat"], 20), a["prev"], a["now"],
                    f'<span style="color:{C["up"] if "增" in a["change"] or "活跃" in a["change"] else C["down"]};font-weight:700">{a["change"]}</span>'],
                   ["left", "right", "right", "left"]) for a in group_an]
        gh = f'<div style="font-size:15px;font-weight:700;color:{C["ink"]};margin:4px 0">群级（近7天 vs 前7天）</div>' + table(["群", "前7天", "近7天", "变化"], rows)
    else:
        gh = f'<div style="color:{C["sub"]};padding:8px 0 12px">群级无异常</div>'
    ph = ""
    if person_an:
        rows = [tr([cut(a["sender"], 14), cut(a["chat"], 14), a["prev"], a["now"],
                    f'<span style="color:{C["up"] if "增" in a["change"] or "活跃" in a["change"] else C["down"]};font-weight:700">{a["change"]}</span>'],
                   ["left", "left", "right", "right", "left"]) for a in person_an]
        ph = f'<div style="font-size:15px;font-weight:700;color:{C["ink"]};margin:12px 0 4px">成员级（TOP3活跃群 · 近7天 vs 前7天）</div>' + table(["成员", "群", "前7天", "近7天", "变化"], rows)
    else:
        ph = f'<div style="color:{C["sub"]};padding:8px 0">成员级无异常</div>'
    return gh + ph


def group_members_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">无</div>'
    rows = []
    for g in items:
        rate_color = C["up"] if g["rate"] >= 20 else (C["accent"] if g["rate"] >= 8 else C["sub"])
        rows.append(tr([cut(g["name"], 18),
                        f'{g["members"]}{"+" if g["full"] else ""}', g["msgs"], g["active"],
                        f'<b style="color:{rate_color}">{g["rate"]:.1f}%</b>'],
                       ["left", "right", "right", "right", "right"], bold_idx=(0, 4)))
    return (table(["群", "成员数", "当日消息", "当日发言人数", "活跃率"], rows) +
            f'<div style="font-size:13px;color:{C["sub"]};margin-top:8px">成员数500为接口上限，+表示已满员；活跃率=当日发言人数/成员数</div>')


def late_night_html(ln, hours, rows):
    night = sum(hours.get(h, 0) for h in (22, 23, 0, 1, 2, 3, 4, 5))
    weekend_tip = ""
    if ln["weekend"]:
        weekend_tip = f'<div style="background:{C["warn_bg"]};border-radius:8px;padding:10px 14px;margin-top:10px;font-size:15px;color:{C["warn"]}"><b>今日为周末</b>，全天消息 {ln["total_msgs"]:,} 条，其中工作群相关另见群聊Tab</div>'
    if night == 0:
        body = f'<div style="color:{C["down"]};padding:10px;font-size:15px">昨夜22点-今晨6点无消息，休息良好</div>'
    else:
        chats = "".join(f'<span style="display:inline-block;background:{C["warn_bg"]};border-radius:12px;padding:4px 12px;margin:3px 4px;font-size:14px;color:{C["ink"]}">{cut(c, 12)} <b style="color:{C["warn"]}">×{n}</b></span>' for c, n in ln["by_chat"])
        senders = "、".join(f"{cut(s, 8)}({n})" for s, n in ln["by_sender"][:6])
        warn_size = f'font-size:22px;color:{C["warn"]}'
        body = f'''<div style="font-size:16px;margin-bottom:8px">深夜（22:00-06:00）消息 <b style="{warn_size}">{night}</b> 条</div>
<div style="margin:6px 0"><span style="font-size:14px;color:{C["sub"]}">深夜活跃会话：</span>{chats}</div>
<div style="margin:6px 0;font-size:14px;color:{C["sub"]}">深夜活跃人：{senders}</div>'''
    return body + weekend_tip


def cities_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">当日聊天未提及具体地市</div>'
    mx = items[0][1]["n"]
    rows = []
    for i, (c, s) in enumerate(items[:12], 1):
        if s["pos"] > s["neg"]:
            mood = f'<span style="color:{C["down"]};font-weight:700">正面{s["pos"]}</span>'
        elif s["neg"] > s["pos"]:
            mood = f'<span style="color:{C["warn"]};font-weight:700">负面{s["neg"]}</span>'
        else:
            mood = f'<span style="color:{C["sub"]}">中性</span>'
        rows.append(tr([i, f'<b style="color:{C["ink"]}">{c}</b>', s["n"], mood, cut(s["sample"], 30)],
                       ["right", "left", "right", "center", "left"], bold_idx=(1, 2)))
    return table(["#", "地市", "被提及", "语境", "典型场景"], rows)


def biznum_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">当日聊天未抽取到业务指标数字</div>'
    rows = []
    for it in items[:18]:
        val_color = C["accent"] if "%" in it["val"] or "亿" in it["val"] or "万" in it["val"] else C["ink"]
        rows.append(tr([f'<b style="color:{C["primary"]}">{esc(it["metric"])}</b>',
                        f'<b style="color:{val_color}">{esc(it["val"])}</b>',
                        cut(it["ctx"], 34), cut(it["chat"], 11), esc(it["time"][5:11])],
                       ["left", "right", "left", "left", "left"], bold_idx=(1,)))
    return table(["指标", "数值", "上下文", "会话", "日期"], rows)


def unanswerq_html(items):
    if not items:
        return f'<div style="color:{C["down"]};padding:12px">✓ 当日群内提问均有响应</div>'
    cards = ""
    for q in items[:8]:
        cards += f'''<div style="background:{C["warn_bg"]};border-left:3px solid {C["warn"]};border-radius:6px;padding:8px 12px;margin:6px 0">
<div style="font-size:14px"><b style="color:{C["warn"]}">{cut(q["sender"], 10)}</b>
<span style="color:{C["sub"]};font-size:12px">　{q["time"]} · {cut(q["chat"], 16)}</span></div>
<div style="font-size:14px;color:{C["ink"]};margin-top:2px">{cut(q["text"], 56)}</div></div>'''
    return cards


def recalls_html(rec):
    total = rec["total"]
    if not total:
        return f'<div style="color:{C["down"]};padding:12px">✓ 当日无消息撤回</div>'
    chips = "".join(f'<div style="display:inline-block;background:{C["warn_bg"]};border-radius:12px;padding:4px 12px;margin:3px 4px;font-size:14px">'
                    f'<b style="color:{C["warn"]}">{cut(w, 10)}</b><span style="color:{C["sub"]}"> ×{n}</span></div>'
                    for w, n in rec["by_sender"][:8])
    hours_str = "、".join(f"{int(h):02d}点×{n}" for h, n in sorted(rec["by_hour"].items(), key=lambda kv: -kv[1])[:4])
    return (f'<div style="font-size:16px;margin-bottom:8px">当日撤回 <b style="color:{C["warn"]}">{total}</b> 条'
            + (f'<span style="font-size:14px;color:{C["sub"]}">　时段分布：{hours_str}</span>' if hours_str else "")
            + '</div><div>' + chips + '</div>'
            + '<div style="font-size:13px;color:#5B6B7B;margin-top:6px">提示：高频撤回=信息变更频繁，涉及的决策事项建议当面确认最终版</div>')


def topics_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">样本不足</div>'
    cards = ""
    for t in items[:10]:
        cards += f'''<div style="background:{C["bg"]};border-radius:8px;padding:10px 14px;margin:8px 0">
<div style="font-size:15px"><b style="color:{C["primary_dark"]}">{cut(t["head"], 40)}</b></div>
<div style="font-size:13px;color:{C["sub"]};margin-top:3px">
{t["start"]} 由 <b style="color:{C["ink"]}">{cut(t["starter"], 10)}</b> 发起 · {t["people"]}人参与 · {t["msgs"]}条 · 持续{t["dur_min"]:.0f}分钟 · {cut(t["chat"], 14)}</div></div>'''
    return cards


def newchats_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">当日无新建立的会话</div>'
    rows = []
    for x in items[:10]:
        kind_txt = "新私聊 🔥" if x["kind"] == "private" else "新群聊"
        rows.append(tr([f'<b style="color:{C["accent"] if x["kind"] == "private" else C["primary"]}">{kind_txt}</b>',
                        cut(x["chat"], 16), x["total"],
                        f'<span style="color:{C["sub"]}">收{x["recv"]}</span>'],
                       ["left", "left", "right", "right"], bold_idx=(1, 2)))
    return (table(["类型", "会话", "消息数", "方向"], rows) +
            f'<div style="font-size:13px;color:{C["sub"]};margin-top:8px">口径：当日全天首条消息落在本日的会话（历史无往来的新关系）</div>')


def myrhythm_html(my, hours_chart_all):
    peak = my["peak"]
    if peak:
        peak_txt = f"我的发言高峰 {peak[0]:02d}:00-{peak[0] + 1:02d}:00（{peak[1]}条）"
    else:
        peak_txt = "当日无发言"
    late = my["late"]
    late_html = (f'<span style="color:{C["warn"]};font-weight:700">深夜时段我发消息 {late} 条</span>'
                 if late else f'<span style="color:{C["down"]}">深夜时段无我的消息，作息健康</span>')
    kpis = f'''<div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:10px">
<div style="flex:1;min-width:150px;background:{C["bg"]};border-radius:8px;padding:10px 14px"><div style="font-size:13px;color:{C["sub"]}">我当日发言</div><div style="font-size:26px;font-weight:800;color:{C["accent"]}">{my["total"]}</div></div>
<div style="flex:1;min-width:150px;background:{C["bg"]};border-radius:8px;padding:10px 14px"><div style="font-size:13px;color:{C["sub"]}">占全部消息</div><div style="font-size:26px;font-weight:800;color:{C["ink"]}">{my["share"]:.1f}%</div></div>
<div style="flex:1;min-width:150px;background:{C["bg"]};border-radius:8px;padding:10px 14px"><div style="font-size:13px;color:{C["sub"]}">深夜(22-06点)</div><div style="font-size:26px;font-weight:800;color:{C["warn"] if late else C["down"]}">{late}</div></div></div>'''
    late_list = ""
    if my["late_list"]:
        late_list = '<div style="font-size:13px;color:#5B6B7B;margin-top:4px">' + "、".join(
            f"{x['time'][11:16]} {cut(x['chat'], 10)}" for x in my["late_list"]) + "</div>"
    mine_chart = ""
    hh = my["hours"]
    if hh:
        labels = sorted(int(k) for k in hh)
        vals = [hh.get(h, 0) for h in range(24)]
        cnt = {h: hh.get(h, 0) for h in range(24)}
        W, CHh, L = 1160, 120, 20
        bw = (W - 2 * L - 24 * 5) / 24
        bars = []
        mx = max(vals) or 1
        for h in range(24):
            v = cnt.get(h, 0)
            bh = v / mx * (CHh - 40) if mx else 0
            x = L + h * (bw + 5)
            y = CHh - 22 - bh
            col = C["warn"] if (h >= 22 or h < 6) and v else C["accent"]
            lab = f'<text x="{x + bw / 2:.0f}" y="{y - 4:.0f}" font-size="11" text-anchor="middle" fill="{C["ink"]}">{v}</text>' if v else ""
            bars.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="2" fill="{col}"/>{lab}')
        ticks = "".join(f'<text x="{L + h * (bw + 5) + bw / 2:.0f}" y="{CHh - 6}" font-size="11" text-anchor="middle" fill="{C["sub"]}">{h:02d}</text>' for h in range(24))
        mine_chart = (f'<div style="font-size:14px;color:{C["sub"]};margin:8px 0 4px">{peak_txt}（橙=我发言，红=深夜）</div>'
                      f'<svg viewBox="0 0 {W} {CHh}" style="width:100%;height:auto" xmlns="http://www.w3.org/2000/svg">{"".join(bars)}{ticks}</svg>')
    return kpis + f'<div style="font-size:14px;margin:6px 0">{late_html}</div>' + late_list + mine_chart


def mood_html(mood):
    total = mood["pos"] + mood["neg"]
    if not total:
        return f'<div style="color:{C["sub"]};padding:12px">当日群聊未检出明显情绪表达</div>'
    idx = mood["index"]
    mode_lbl = 'AI逐条精判' if mood.get("mode") == "llm" else '仅关键词匹配'
    if idx >= 70:
        level, col = "士气高涨", C["down"]
    elif idx >= 50:
        level, col = "总体平稳", C["primary"]
    elif idx >= 30:
        level, col = "偏低压", C["warn"]
    else:
        level, col = "负压明显", C["warn"]
    bar = f'''<div style="display:flex;height:30px;border-radius:8px;overflow:hidden;margin:8px 0">
<div style="width:{mood['pos'] / total * 100:.1f}%;background:{C['down']};color:#fff;font-size:14px;display:flex;align-items:center;justify-content:center">正面 {mood['pos']}</div>
<div style="width:{mood['neg'] / total * 100:.1f}%;background:{C['warn']};color:#fff;font-size:14px;display:flex;align-items:center;justify-content:center">负面 {mood['neg']}</div></div>'''
    head = (f'<div style="font-size:16px">群聊情绪指数 <b style="font-size:28px;color:{col}">{idx:.0f}</b>'
            f'<b style="font-size:18px;color:{col}">　{level}</b>'
            f'<span style="font-size:13px;color:{C["sub"]}>（正面/(正面+负面)×100' 
            + f' · {mode_lbl}'
            + '）</span></div>')
    mid_tip = ""
    if mood.get("mode") == "llm" and mood.get("mid"):
        mid_tip = (f'<div style="font-size:12px;color:{C["sub"]};margin-top:2px">'
                   f'已剔除 {mood["mid"]} 条中性表达（如产品名\"火情预警\"、常规数据汇报中的\"环比下降\"等字面撞车项）</div>')
    neg_html = ""
    if mood["neg_samples"]:
        neg_html = f'<div style="font-size:14px;font-weight:700;color:{C["ink"]};margin-top:10px">负面表达节选：</div>' + "".join(
            f'<div style="font-size:13px;color:{C["sub"]};margin:3px 0">· {cut(x["text"], 44)}'
            + (f'<span style="font-size:12px;color:{C["warn"]}">【{x["reason"]}】</span>' if x.get("reason") else "")
            + f'<span style="font-size:12px">（{cut(x["chat"], 10)} · {x["time"][11:16]}）</span></div>'
            for x in mood["neg_samples"][:5])
    elif mode_lbl == "AI逐条精判":
        neg_html = (f'<div style="font-size:13px;color:{C["down"]};font-weight:700;margin-top:10px">'
                    f'当日群聊未检出明确负面表达</div>')
    return head + mid_tip + bar + neg_html


def daycompare_html(today, prev, prev_date):
    if not prev:
        return (f'<div style="color:{C["sub"]};padding:12px">昨日({prev_date})暂无全项存档，'
                f'自下次运行起自动生成跨天对比</div>')
    def row(label, key, unit=""):
        a, b = today.get(key), prev.get(key)
        if a is None or b is None:
            return tr([label, "—", "—", "—"], ["left", "right", "right", "left"])
        d = None if b == 0 else (a - b) / b * 100
        if d is None:
            delta = '<span style="color:#5B6B7B">新增</span>' if a else '<span style="color:#5B6B7B">持平</span>'
        elif d > 0:
            delta = f'<span style="color:{C["up"]};font-weight:700">▲{d:.0f}%</span>'
        elif d < 0:
            delta = f'<span style="color:{C["down"]};font-weight:700">▼{abs(d):.0f}%</span>'
        else:
            delta = '<span style="color:#5B6B7B">持平</span>'
        return tr([label, f"{b:,}", f"<b>{a:,}</b>{unit}", delta], ["left", "right", "right", "left"], bold_idx=(2,))

    rows = [row("消息总量", "total"), row("活跃会话", "sessions"), row("活跃群", "groups"),
            row("活跃私聊", "privs"), row("商机线索", "opp"), row("潜在信号", "opp_weak"),
            row("承诺/待办", "todo"), row("会议日程", "meetings"), row("领导发言", "leaders"),
            row("敏感信息", "sensitive"), row("深夜消息", "night"), row("撤回消息", "recalls")]
    return table(["指标", f"昨日({prev_date})", "今日", "环比"], rows)


def digest_html(text):
    if not text:
        return f'<div style="padding:12px;color:{C["sub"]}">大模型服务不可用，全天纪要从下次运行起恢复</div>'
    parts = text.splitlines()
    first_para = "".join(parts[:2]).strip()
    bullets = [l for l in parts[2:] if l.strip()][:6]
    head = f'<div style="background:{C["primary"]};color:#fff;border-radius:10px;padding:12px 16px;font-size:16px;line-height:1.7">{esc(first_para)}</div>'
    bl = "".join(f'<div style="font-size:15px;color:{C["ink"]};padding:6px 0 6px 12px;border-left:3px solid {C["primary"]};margin:5px 0;line-height:1.6">{esc(b.lstrip("0123456789.-*· ）"))}</div>' for b in bullets)
    return head + bl


def opptable_scored(items, scores):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">无</div>'
    rows, seen = [], set()
    s_colors = {"高": "#C0392B", "中": "#F2793B", "低": "#5B6B7B"}
    for i, o in enumerate(items, 1):
        key = (o["chat"], o["cat"])
        if key in seen:
            continue
        seen.add(key)
        sc = scores.get(len(rows) + 1) or {}
        score_html = (f'<b style="color:{s_colors.get(sc.get("s"), "#5B6B7B")};font-size:16px">{sc.get("s", "")}</b>'
                      + (f'<div style="font-size:11px;color:#5B6B7B">{esc(sc.get("r", ""))}</div>' if sc.get("r") else "")
                      ) if sc else '<span style="color:#B0B8C1">—</span>'
        rows.append(tr([esc(o["time"][5:]), cut(o["chat"], 12),
                        f'<span style="color:{C["primary"]};font-weight:600">{o["cat"]}</span>',
                        cut(o["text"], 40), score_html],
                       ["left", "left", "left", "left", "center"]))
        if len(rows) >= 14:
            break
    return table(["时间", "会话", "分类", "内容片段", "LLM意向"], rows)


def sns_media_html(files):
    """九宫格媒体：图片缩略图 / 视频播放器（含封面）"""
    if not files:
        return ""
    cells = []
    for f in files[:9]:
        if f["kind"] == "image":
            cells.append(f'<img src="{f["path"]}" style="width:118px;height:118px;object-fit:cover;border-radius:6px;background:#E8EEF2"/>')
        else:
            poster_attr = f' poster="{f["poster"]}"' if f.get("poster") else ""
            dur = str(f.get("dur", "")).replace(".00秒", "").replace("秒", "s")
            cells.append('<div style="position:relative;width:160px">'
                         f'<video src="{f["path"]}"{poster_attr} controls preload="none" '
                         'style="width:160px;height:118px;object-fit:cover;border-radius:6px;background:#1F2D3D">'
                         '</video>'
                         f'<span style="position:absolute;right:6px;top:6px;background:rgba(0,0,0,.55);'
                         f'color:#fff;font-size:11px;padding:1px 6px;border-radius:8px">▶ {dur}</span></div>')
    return f'<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px">{"".join(cells)}</div>'


def sns_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">当日朋友圈无新动态</div>'
    cards = ""
    for it in items[:12]:
        mfiles = it.get("media_files", [])
        n_img = sum(1 for f in mfiles if f["kind"] == "image")
        n_vid = sum(1 for f in mfiles if f["kind"] == "video")
        parts = []
        if n_img:
            parts.append(f"{n_img}图")
        if n_vid:
            parts.append(f"{n_vid}视频")
        media_tag = " ".join(parts)
        inter = f'<span style="color:{C["sub"]};font-size:13px">赞{it["likes"]} · 评{it["comments"]}</span>'
        cards += f'''<div style="background:{C['bg']};border-radius:8px;padding:10px 14px;margin:8px 0">
<div style="font-size:15px"><b style="color:{C['primary_dark']}">{cut(it["who"], 12)}</b>
<span style="color:{C["sub"]};font-size:13px">　{it["time"]}　{media_tag}</span>
<span style="float:right">{inter}</span></div>
<div style="font-size:14px;color:{C['ink']};margin-top:4px;line-height:1.6">{cut(it["content"], 76)}</div>
{sns_media_html(mfiles)}</div>'''
    poster = Counter(i["who"] for i in items).most_common(5)
    top_post = "、".join(f"{cut(w, 8)}({n})" for w, n in poster)
    return (f'<div style="font-size:15px;color:{C["sub"]};margin-bottom:8px">当日 {len(items)} 条动态 · 发布前列：{top_post} · 图片/视频已本地存档（sns_media/）</div>' + cards)


def fav_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">收藏库为空或读取失败</div>'
    rows = [tr([i + 1, cut(f.get("time", "") or "—", 60), cut(f["desc"], 60), cut(f["from"], 20)],
               ["right", "left", "left", "left"], bold_idx=(0,))
            for i, f in enumerate(items)]
    return (table(["#", "收藏时间", "收藏内容", "来源"], rows) +
            f'<div style="font-size:13px;color:{C["sub"]};margin-top:8px">注：展示最近20条收藏（含收藏时间，本地直读Favorites表；接口无法按日过滤，跨期内容不参与当日指标）</div>')


def direction_html(rows, agg):
    if not rows:
        return f'<div style="color:{C["sub"]};padding:12px">无</div>'
    me, total = agg
    pctme = me / total * 100 if total else 0
    head = (f'<div style="margin-bottom:10px"><span style="font-size:26px;font-weight:800;color:{C["accent"]}">{pctme:.0f}%</span>'
            f'<span style="font-size:15px;color:{C["sub"]};margin-left:8px">的活跃私聊由我发起（{me}/{total}）</span></div>')
    rows_html = [tr([cut(r["chat"], 14),
                     f'<span style="color:{C["primary"]};font-weight:600">我发起</span>' if r["by_me"]
                     else f'<span style="color:{C["accent"]};font-weight:600">对方发起</span>', r["total"]],
                    ["left", "left", "right"]) for r in rows[:10]]
    return head + table(["联系人", "当日首条发起方", "消息数"], rows_html)


def response_table(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">样本不足</div>'

    def fmt(v):
        if v is None:
            return '<span style="color:#B0B8C1">—</span>'
        return f"{v:.0f}分" if v >= 1 else f"{v * 60:.0f}秒"

    rows = [tr([cut(r["chat"], 14), fmt(r["mine"]), fmt(r["their"]), r["n"]],
               ["left", "right", "right", "right"], bold_idx=(0,)) for r in items]
    return (table(["联系人", "我回复均耗时", "对方回复均耗时", "消息数"], rows) +
            f'<div style="font-size:13px;color:{C["sub"]};margin-top:8px">仅统计12小时内连续对话；秒回≤2分，需催≥120分</div>')


def temperature_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">无</div>'
    chips = []
    for t in items:
        d = t["delta"]
        if t["tag"] == "升温":
            col, bg, arrow = C["up"], "#FCEEEC", "▲"
        elif t["tag"] == "降温":
            col, bg, arrow = C["down"], "#EEF6F1", "▼"
        else:
            col, bg, arrow = C["sub"], C["bg"], "■"
        dtxt = f"{d:+.0f}%" if d is not None else "—"
        chips.append(f'''<div style="display:inline-block;background:{bg};border-radius:10px;padding:7px 13px;margin:4px 5px">
<span style="font-size:15px;font-weight:700;color:{C['ink']}">{cut(t['chat'], 10)}</span>
<span style="font-size:14px;color:{col};font-weight:700;margin-left:7px">{arrow}{dtxt}</span>
<span style="font-size:12px;color:{C['sub']};margin-left:5px">今日{t['total']}/近7日{t['w7']}</span></div>''')
    return "".join(chips)


def unreplied_html(items):
    if not items:
        return f'<div style="color:{C["down"]};padding:12px">无未回复私聊</div>'
    zh = {"text": "文本", "image": "图片", "voice": "语音", "link": "链接", "file": "文件", "video": "视频"}
    rows = [tr([esc(u["time"][5:]), cut(u["chat"], 14), zh.get(u["type"], u["type"]), cut(u["text"], 38)],
               ["left", "left", "left", "left"]) for u in items[:8]]
    return table(["时间", "会话", "末条类型", "内容"], rows)


def dormant_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">近7日往来正常</div>'
    return "".join(f'<div style="display:inline-block;background:{C["warn_bg"]};border-radius:14px;padding:5px 13px;margin:4px 5px;font-size:14px">'
                   f'<span style="color:{C["warn"]};font-weight:700">{cut(d["chat"], 10)}</span>'
                   f'<span style="color:{C["sub"]}"> 沉寂{d["gap"]}天</span></div>' for d in items)


def sensitive_table(items):
    if not items:
        return f'<div style="padding:12px;color:{C["down"]}">当日未检出敏感信息</div>'
    rows = [tr([f'<span style="color:{C["warn"]};font-weight:700">{esc(s["type"])}</span>',
                esc(s["match"]), cut(s["chat"], 13), cut(s["sender"], 11), esc(s["time"][5:])],
               ["left", "left", "left", "left", "left"]) for s in items[:14]]
    return table(["类型", "命中", "会话", "发送者", "时间"], rows)


def meeting_html(items):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">未识别到会议/日程</div>'
    return "".join(f'''<div style="background:{C['gold_bg']};border-left:3px solid {C['gold']};
border-radius:6px;padding:9px 13px;margin:6px 0;font-size:15px;color:{C['ink']}">
<b style="color:{C['gold']}">{esc(m["time"][5:])} · {cut(m["chat"], 12)}</b>　{cut(m["text"], 56)}</div>''' for m in items)


def circles_html(items):
    """圈子发现：成员重合高的群对"""
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">TOP20活跃群之间无显著成员重合（重合<8人），各群圈子相互独立</div>'
    rows = []
    for p in items:
        jacc_color = C["warn"] if p["jacc"] >= 50 else (C["accent"] if p["jacc"] >= 25 else C["primary"])
        rows.append(tr([
            f'{cut(p["a"], 15)}<span style="color:{C["sub"]};font-size:12px">({p["an"]}人)</span>',
            f'<span style="color:{C["accent"]};font-weight:700">⇌</span>',
            f'{cut(p["b"], 15)}<span style="color:{C["sub"]};font-size:12px">({p["bn"]}人)</span>',
            f'<b style="color:{jacc_color}">{p["common"]}</b>',
            f'<b style="color:{jacc_color}">{p["jacc"]:.0f}%</b>',
        ], ["left", "center", "left", "right", "right"], bold_idx=(3, 4)))
    hint = "<div style=\"font-size:13px;color:#5B6B7B;margin-top:8px\">重合度=共同成员/(两群并集)，≥50%高度同圈≈同一拨人；提示：同圈群里的消息可合并看，跨圈群的消息要单独盯</div>"
    return table(["群A", "", "群B", "共同成员", "重合度"], rows) + hint


def group_class_html(classified):
    order = ["工作群", "社交群", "家庭群", "购物群", "其他群"]
    chips = []
    for cat in order:
        items = classified.get(cat, [])
        if not items:
            continue
        n, msgs = len(items), sum(r["total"] for r in items)
        top = "、".join(cut(r["name"], 10) for r in items[:3])
        chips.append(f'''<div style="background:{C['bg']};border-radius:10px;padding:11px 15px;margin:6px 0">
<span style="font-size:16px;font-weight:700;color:{C['primary_dark']}">{cat} {n}个</span>
<span style="font-size:15px;color:{C['ink']};margin-left:9px">{msgs}条</span>
<div style="font-size:14px;color:{C['sub']};margin-top:3px">活跃TOP：{top}</div></div>''')
    return "".join(chips) or f'<div style="color:{C["sub"]};padding:12px">无</div>'


def llm_summary_html(items):
    if not items:
        return f'<div style="padding:12px;color:{C["sub"]}">大模型服务不可用或当日活跃会话不足，已跳过</div>'
    cards = []
    for s in items:
        bullets = "".join(
            f'<div style="margin:4px 0;font-size:15px;color:{C["ink"]};padding-left:12px;border-left:3px solid {C["primary"]};line-height:1.6">{esc(line.lstrip("0123456789.-*· ）"))}</div>'
            for line in s["text"].splitlines() if line.strip())
        if not bullets:
            bullets = f'<div style="font-size:15px;color:{C["ink"]};line-height:1.6">{esc(s["text"][:300])}</div>'
        cards.append(f'''<div style="background:{C['bg']};border-radius:10px;padding:12px 16px;margin:8px 0">
<div style="font-size:16px;font-weight:700;color:{C['primary_dark']};margin-bottom:6px">{esc(s["chat"])} <span style="font-size:12px;font-weight:400;color:{C["sub"]}">（{s["n"]}条 · AI摘要）</span></div>
{bullets}</div>''')
    return "".join(cards)


TAB_CSS = """
.tabs input{display:none}
.tabbar{display:flex;flex-wrap:wrap;gap:6px;margin:14px 0 0}
.tabbar label{display:inline-block;padding:10px 22px;border-radius:10px 10px 0 0;background:#DDE7EC;color:#5B6B7B;font-size:17px;font-weight:600;cursor:pointer}
#t1:checked~.tabbar label[for=t1],#t2:checked~.tabbar label[for=t2],#t3:checked~.tabbar label[for=t3],
#t4:checked~.tabbar label[for=t4],#t5:checked~.tabbar label[for=t5],#t6:checked~.tabbar label[for=t6]{background:#FFFFFF;color:#0E7490;border-top:2px solid #0E7490}
.tcs{border:1px solid #E3EAF0;border-radius:0 12px 12px 12px;background:#FFFFFF;padding:6px 16px}
.tc{display:none}
#t1:checked~.tcs .tc1{display:block}#t2:checked~.tcs .tc2{display:block}#t3:checked~.tcs .tc3{display:block}
#t4:checked~.tcs .tc4{display:block}#t5:checked~.tcs .tc5{display:block}#t6:checked~.tcs .tc6{display:block}
.tab-banner{display:none;background:#0E7490;color:#fff;font-size:20px;font-weight:800;padding:10px 18px;border-radius:10px;margin:14px 0 2px}
@media (max-width:720px){.tabbar label{font-size:15px;padding:8px 14px}}
"""


def tab_block(idx, name, checked, inner):
    return f'''<input type="radio" id="t{idx}" name="tab"{' checked' if checked else ''}>
''', ""  # placeholder（input需与label同级，稍后拼装）


def render(day_str, rows, hours, words, sender_cnt, type_cnt, prev_total, D):
    total = sum(r["total"] for r in rows)
    sent = sum(r["sent"] for r in rows)
    recv = sum(r["recv"] for r in rows)
    groups = [r for r in rows if r["kind"] == "group"]
    privs = [r for r in rows if r["kind"] == "private"]
    oas = [r for r in rows if r["kind"] in ("oa", "folded")]
    g_total = sum(r["total"] for r in groups)
    top_group = max(groups, key=lambda r: r["total"]) if groups else None
    dp = ((total - prev_total) / prev_total * 100) if prev_total else None

    kpis = "".join([
        kpi_card("当日总消息", f"{total:,}", delta_html(dp)),
        kpi_card("活跃会话", f"{len(rows)}",
                 f'<span style="font-size:14px;color:{C["sub"]}">群{len(groups)}·私聊{len(privs)}·公众号{len(oas)}</span>'),
        kpi_card("群聊占比", f"{(g_total / total * 100 if total else 0):.0f}%",
                 f'<span style="font-size:14px;color:{C["sub"]}">共{g_total:,}条</span>'),
        kpi_card("本人发出", f"{sent:,}", f'<span style="font-size:14px;color:{C["sub"]}">接收{recv:,}</span>'),
        kpi_card("商机线索", f"{len(D['opp_strong'])}",
                 f'<span style="font-size:14px;color:{C["sub"]}">待办{len(D["commit_mine"]) + len(D["commit_req"])}·敏感{len(D["sensitive"])}</span>'),
        kpi_card("AI摘要", f"{len(D['llm'])}",
                 f'<span style="font-size:14px;color:{C["sub"]}">深度解读会话</span>'),
    ])

    peak = max(hours, key=hours.get) if hours else None
    peak_txt = f"高峰 {peak:02d}:00-{peak + 1:02d}:00（{hours[peak]}条）" if peak is not None else "无消息"
    active_hours = sum(1 for h in range(24) if hours.get(h))
    top_g = [(r["name"], r["total"]) for r in sorted(groups, key=lambda r: -r["total"])[:15]]
    top_p = [(r["name"], r["total"]) for r in sorted(privs, key=lambda r: -r["total"])[:10]]

    tc1 = (f'<div class="tab-banner">总览</div>'
           + section("今日微信纪要", "大模型通读全天主要会话后的一页速览（本地8088生成）", digest_html(D["digest"]), "AI总编")
           + section("核心指标", "", f'<div style="display:flex;gap:14px;flex-wrap:wrap">{kpis}</div>')
           + section("跨天全项对比", "今日 vs 昨日所有关键指标（涨红降绿）", daycompare_html(D["summary"], D["prev_summary"], D.get("prev_date") or ""), "环比")
           + section("7 天趋势", "主力会话（当日TOP12）每日消息量走势", trend7_chart(D["trend7"]))
           + section("AI 对话摘要", "TOP 活跃会话当日讨论主线（本地大模型）", llm_summary_html(D["llm"]))
           + section("我的作息自检", "我的发言节奏与深夜状况（自我管理）", myrhythm_html(D["myrhythm"], None), "维度26")
           + section("群聊情绪温度", "工作群正负面表达监测（士气晴雨表）", mood_html(D["mood"]), "维度25")
           + section("工作强度监测", "深夜消息与作息（红色=22点-6点）", late_night_html(D["late"], hours, rows))
           + section("24 小时时段分布", f"全天 {active_hours} 个时段有消息 · {peak_txt}", hour_chart(hours))
           + section("消息类型分布", "全账号含公众号", type_bars(type_cnt))
           + section("聊天热词", "高频词云（≥3次）", word_cloud(words)))

    tc2 = (f'<div class="tab-banner">群聊</div>'
           + section("TOP 15 活跃群聊", "按当日消息量排序", bar_rows(top_g, C["bar_g1"]), "维度3")
           + section("群规模与活跃率", "TOP10群成员数 / 当日发言人数 / 活跃率", group_members_html(D["gmembers"]))
           + section("圈子发现", "TOP20群成员重合度：哪些群实际是同一拨人（⇌双向=高重合）", circles_html(D["circles"]), "维度25")
           + section("群分类分析", "按群名关键词分类（工作/社交/家庭/购物）", group_class_html(D["gclass"]), "维度11")
           + section("跨群活跃成员 TOP 15", "同一人当天在多个群发言",
                     bar_rows([(f"{s}（{g}群）", c) for s, c, g in sorted(D["cross"], key=lambda x: -x[1])], C["bar_g2"]), "维度22")
           + section("@提及分析", "被@≈待办，别漏看", mention_html(*D["mentions"]))
           + section("影响力图谱", "谁发言后最多人接话（话题引爆力）", influence_html(D["influence"]), "维度21")
           + section("话题生命周期", "群内话题段：谁发起、几人参战、持续多久", topics_html(D["topics"]), "维度27")
           + section("群内提问无响应", "带问号的提问10分钟内无人接话 = 被淹没的求助", unanswerq_html(D["unanswered"]), "防漏事")
           + section("撤回消息监测", "谁在撤回、什么时候撤（信息变更信号）", recalls_html(D["recalls"]), "维度24")
           + section("重复问题挖掘", "群内被问≥2次的问题＝共性痛点", repeated_q_html(D["repq"]))
           + section("群/成员动态异常", "活跃度周环比（暴增/下滑预警）", anomaly_html(D["ganomaly"], D["panomaly"])))

    tc3 = (f'<div class="tab-banner">私聊</div>'
           + section("TOP 10 私聊会话", "按当日消息量排序", bar_rows(top_p, C["bar_p1"]), "维度4")
           + section("联系人画像", "TOP10 私聊对象综合标签", profiles_html(D["profiles"]))
           + section("关系温度计", "今日消息量 vs 前7天日均（涨红降绿）", temperature_html(D["temperature"]), "维度14")
           + section("对话方向分析", "当日私聊首条消息由谁发起", direction_html(D["direction_rows"], D["direction_agg"]), "维度16")
           + section("响应时长分析", "谁秒回谁要催", response_table(D["response"]), "维度13")
           + section("最佳联系时段", "对方最活跃的时间（找人的黄金时间）", best_hours_html(D["best_hours"]))
           + section("未回复私聊", "截至当日24点对方最后一条未获回复", unreplied_html(D["unreplied"]), "维度6")
           + section("沉寂联系人", "私聊最近一次往来已超7天", dormant_html(D["dormant"]), "维度5")
           + section("新关系建立", "当日首次出现往来的会话（人脉动态）", newchats_html(D["newchats"]), "维度23"))

    tc4 = (f'<div class="tab-banner">业务洞察</div>'
           + section("地市提及热度", "18地市谁被聊得最多（负面语境红色预警）", cities_html(D["cities"]), "定制·豫军视角")
           + section("聊天中业务数字", "从聊天中抽取的指标数字（完成率/收入/发展量…）", biznum_html(D["biznums"]), "定制·数据溯源")
           + section("领导指示专项", "关键领导/负责人当日发言（含指令性标记）", leaders_html(D["leaders"]), "定制")
           + section("商机挖掘（LLM评分）", f"明确商机 {len(D['opp_strong'])} 条 · 大模型意向评级（高/中/低）", opptable_scored(D["opp_strong"], D["opp_scores"]), "维度9+AI评分")
           + section("潜在商机信号", "≥2个不同弱词共现才记录", opptable(D["opp_weak"]))
           + section("承诺与待办", f"我的承诺 {len(D['commit_mine'])} 条 / 对方请求 {len(D['commit_req'])} 条",
                     commit_table(D["commit_mine"], D["commit_req"]), "维度8")
           + section("承诺兑现追踪", "对照昨日报告承诺，检查今日是否有回应痕迹", commit_check_table(D["commit_check"], D["prev_date"]), "跨天闭环")
           + section("会议与日程提取", "含明确时间点的会议/对接/调研安排", meeting_html(D["meetings"]), "维度20")
           + section("敏感信息预警", f"检出 {len(D['sensitive'])} 条（明文手机号/身份证/IP/口令）", sensitive_table(D["sensitive"]), "维度23"))

    tc5 = (f'<div class="tab-banner">信息流</div>'
           + section("链接分享追踪", "当日流转的文章/链接卡片", links_html(D["links"]), "维度18")
           + section("文件流转图谱", "谁在哪个会话发了什么文件", files_html(D["files"]), "维度19")
           + section("语音偏好", "群里爱发语音的人（语音难检索，重要事建议让对方文字）", voice_html(D["voice"]), "维度24")
           + section("发送者 TOP 18", "按发送消息量聚合", sender_table(sender_cnt)))

    tc6 = (f'<div class="tab-banner">朋友圈与收藏</div>'
           + section("朋友圈动态", "当日好友圈发布与互动（Chatlog直读独有）", sns_html(D["sns"]))
           + section("收藏内容", "最近收藏清单", fav_html(D["favorites"])))

    labels = ["总览", "群聊", "私聊", "业务洞察", "信息流", "朋友圈收藏"]
    inputs = "".join(f'<input type="radio" id="t{i + 1}" name="tab"{" checked" if i == 0 else ""}>'
                     for i in range(6))
    tabs = "".join(f'<label for="t{i + 1}">{n}</label>' for i, n in enumerate(labels))
    body_tabs = "".join(f'<div class="tc tc{i + 1}">{t}</div>'
                        for i, t in enumerate([tc1, tc2, tc3, tc4, tc5, tc6]))

    return f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{day_str} 微信聊天深度分析</title>
<style>{TAB_CSS}</style></head>
<body style="margin:0;background:{C['bg']};font-family:-apple-system,'PingFang SC','Microsoft YaHei',sans-serif">
<div style="max-width:1280px;margin:0 auto;padding:24px 28px 8px">

<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
<div><div style="font-size:30px;font-weight:800;color:{C['ink']}">微信聊天深度分析 · {day_str}</div>
<div style="font-size:15px;color:{C['sub']};margin-top:5px">Chatlog 本地直读 · 6大模块24个维度 · 统计口径：{day_str} 00:00-24:00</div></div>
<div style="text-align:right"><div style="font-size:17px;font-weight:700;color:{C['primary']}">李准的星小辰</div>
<div style="font-size:12px;color:{C['sub']};margin-top:3px">生成于 {datetime.now().strftime('%Y-%m-%d %H:%M')}</div></div></div>

<div class="tabs">{inputs}<div class="tabbar">{tabs}</div><div class="tcs">{body_tabs}</div></div>

<div style="padding:18px 4px 24px;color:{C['sub']};font-size:13px;line-height:1.9">
—— 数据来源：Chatlog 本地直读 API（127.0.0.1:5030），直读微信加密数据库、内存解密不落盘，全程本机处理、零上传 ——<br/>
口径说明：商机/待办/敏感/会议仅扫描群聊与私聊（公众号及促销群已过滤）；承诺兑现按关键词重合匹配仅供参考；成员数500为接口上限。
作者：李准的星小辰</div>
</div></body></html>'''


def shoot(html_path, png_path):
    import socket
    from playwright.sync_api import sync_playwright
    for port in range(18760, 18800):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                break
    serve_dir = os.path.dirname(html_path)
    srv = subprocess.Popen(["/usr/bin/python3", "-m", "http.server", str(port),
                            "--bind", "127.0.0.1", "--directory", serve_dir],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            page = b.new_page(viewport={"width": 1280, "height": 900})
            page.goto(f"http://127.0.0.1:{port}/" + urllib.parse.quote(os.path.basename(html_path)), timeout=90000)
            page.wait_for_load_state("networkidle", timeout=90000)
            # 长图模式：展开全部Tab、显示模块横幅、隐藏Tab栏
            page.add_style_tag(content="""
.tc{display:block !important}
.tab-banner{display:block !important}
.tabbar{display:none !important}
""")
            time.sleep(0.8)
            page.screenshot(path=png_path, full_page=True)
            b.close()
    finally:
        srv.terminate()


# ================= 主流程 =================
CUR_DAY = None
CUR_DAY_TS = None
ROWS_BY_KIND = {}


def main():
    global CUR_DAY, CUR_DAY_TS
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    day = datetime.strptime(arg, "%Y-%m-%d") if arg else datetime.now() - timedelta(days=1)
    day = day.replace(hour=0, minute=0, second=0, microsecond=0)
    CUR_DAY = day
    CUR_DAY_TS = ts_of_day(day)
    out_dir = os.path.join(OUT_ROOT, day.strftime("%Y-%m-%d"))
    os.makedirs(out_dir, exist_ok=True)
    stem = f"{day.strftime('%Y-%m-%d')}微信聊天分析"
    t_start = time.time()

    # 昨日目录（承诺追踪基线）
    prev_dir = os.path.join(OUT_ROOT, (day - timedelta(days=1)).strftime("%Y-%m-%d"))

    rows = collect(day)
    prev_total = sum(r["prev_total"] for r in rows)
    for r in rows:
        ROWS_BY_KIND[r["name"]] = r

    rows_deep = [r for r in rows if r["kind"] in ("group", "private")]
    msgs_by_chat = fetch_msgs(rows_deep)

    # 基础统计
    hours, texts = Counter(), []
    for msgs in msgs_by_chat.values():
        for m in msgs:
            hours[datetime.fromtimestamp(m["timestamp"]).hour] += 1
            if m.get("type") == "text":
                texts.append(m.get("content", ""))
    words = wordfreq(texts)
    sender_cnt = Counter()
    for chat, msgs in msgs_by_chat.items():
        if ROWS_BY_KIND[chat]["kind"] == "group":
            for m in msgs:
                who = "我" if m.get("is_self") else m.get("sender")
                if who:
                    sender_cnt[who] += 1
        else:
            sender_cnt[chat] += len(msgs)
    type_cnt = Counter()
    for r in rows:
        for t in r["by_type"]:
            type_cnt[t["type"]] += t["count"]

    # ==== 深度维度 ====
    print("[deep] 商机/待办/敏感/会议/领导 ...", flush=True)
    opp_s, opp_w = ana_opportunities(msgs_by_chat)
    cm, cq = ana_commitments(msgs_by_chat)
    sens = ana_sensitive(msgs_by_chat)
    meets = ana_meetings(msgs_by_chat)
    leaders = ana_leaders(msgs_by_chat)
    print(f"[deep] 商机{len(opp_s)}/{len(opp_w)} 待办{len(cm)}/{len(cq)} 敏感{len(sens)} 会议{len(meets)} 领导{len(leaders)}", flush=True)

    print("[deep] 提及/影响力/重复问题/链接/文件 ...", flush=True)
    mentions = ana_mentions(msgs_by_chat)
    influence = ana_influence(msgs_by_chat)
    repq = ana_repeated_questions(msgs_by_chat)
    links = ana_links(msgs_by_chat)
    files = ana_files(msgs_by_chat)
    voice = ana_voice_pref(msgs_by_chat)

    print("[deep] 私聊维度组 ...", flush=True)
    unrep = ana_unreplied(msgs_by_chat)
    dormant = ana_dormant(sessions(500), time.time())
    resp = ana_response(msgs_by_chat)
    rows_priv = [r for r in rows if r["kind"] == "private"]
    rows_group = [r for r in rows if r["kind"] == "group"]
    temperature = ana_temperature(rows_priv)
    dir_rows, dir_agg = ana_direction(msgs_by_chat)
    best_hours = ana_best_hours(msgs_by_chat)
    profiles = ana_profiles(msgs_by_chat, rows_priv, resp, dir_rows, temperature)

    print("[deep] 趋势/异常/规模 ...", flush=True)
    trend7 = ana_trend7(rows)
    ganomaly = ana_group_anomaly(rows_group)
    panomaly = ana_person_anomaly(msgs_by_chat)
    cross = ana_cross_group(msgs_by_chat)
    gclass = ana_group_class(rows_group)
    gmembers = ana_group_members(rows_group)
    circles = ana_circles(rows_group)
    late = ana_late_night(msgs_by_chat, rows)

    print("[deep] 朋友圈/收藏/承诺兑现 ...", flush=True)
    sns_items = ana_sns()
    favorites = ana_favorites()
    commit_check, prev_date = ana_commitment_check(prev_dir, msgs_by_chat)

    print("[deep] 12新维度（地市/数字/提问/撤回/话题/新会话/作息/情绪） ...", flush=True)
    cities = ana_cities(msgs_by_chat)
    biznums = ana_biz_numbers(msgs_by_chat)
    unanswered = ana_unanswered_q(msgs_by_chat)
    recalls = ana_recalls(msgs_by_chat)
    topics = ana_topics(msgs_by_chat)
    newchats = ana_new_chats(rows)
    myrhythm = ana_my_rhythm(msgs_by_chat)
    mood = ana_mood(msgs_by_chat)
    print(f"[deep] 地市{len(cities)} 业务数字{len(biznums)} 无响应提问{len(unanswered)} 撤回{recalls['total']} 话题{len(topics)} 新会话{len(newchats)}", flush=True)

    print(f"[llm] AI 全天纪要/摘要/商机评分 ...", flush=True)
    digest = llm_daily_digest(msgs_by_chat)
    llm = llm_summaries(msgs_by_chat)
    opp_scores = llm_score_opps(opp_s)

    D = {
        "trend7": trend7, "llm": llm, "late": late, "mentions": mentions,
        "influence": influence, "repq": repq, "links": links, "files": files,
        "voice": voice, "gmembers": gmembers, "gclass": gclass, "cross": cross,
        "ganomaly": ganomaly, "panomaly": panomaly, "profiles": profiles,
        "circles": circles,
        "temperature": temperature, "direction_rows": dir_rows, "direction_agg": dir_agg,
        "response": resp, "best_hours": best_hours, "unreplied": unrep, "dormant": dormant,
        "leaders": leaders, "opp_strong": opp_s, "opp_weak": opp_w,
        "commit_mine": cm, "commit_req": cq, "commit_check": commit_check,
        "prev_date": prev_date, "meetings": meets, "sensitive": sens,
        "sns": sns_items, "favorites": favorites,
        "cities": cities, "biznums": biznums, "unanswered": unanswered,
        "recalls": recalls, "topics": topics, "newchats": newchats,
        "myrhythm": myrhythm, "mood": mood, "digest": digest,
        "opp_scores": opp_scores, "hours_all": {str(k): v for k, v in hours.items()},
    }

    # 全项存档（供次日跨天对比与承诺追踪）
    summary = build_summary(rows, D)
    D["summary"] = summary
    D["prev_summary"] = ana_day_compare(summary, prev_dir)

    # 存档（供明日承诺追踪与跨天对比）
    with open(os.path.join(out_dir, "deep_data.json"), "w", encoding="utf-8") as f:
        json.dump({"date": day.strftime("%Y-%m-%d"), "summary": summary, "deep": D},
                  f, ensure_ascii=False, indent=1, default=str)

    html = render(day.strftime("%Y-%m-%d"), rows, hours, words, sender_cnt.most_common(18),
                  type_cnt, prev_total, D)
    html_path = os.path.join(out_dir, stem + ".html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    png_path = os.path.join(out_dir, stem + ".png")
    shoot(html_path, png_path)

    print(json.dumps({
        "ok": True, "date": day.strftime("%Y-%m-%d"),
        "sessions": len(rows), "messages": sum(r["total"] for r in rows),
        "opp": len(opp_s), "todo": len(cm) + len(cq), "leaders": len(leaders),
        "sensitive": len(sens), "meetings": len(meets), "llm": len(llm),
        "commit_check": "tracked" if commit_check else "no-baseline",
        "cities": len(cities), "biznums": len(biznums), "digest": bool(digest),
        "opp_scored": len(opp_scores),
        "html": html_path, "png": png_path,
        "elapsed_sec": round(time.time() - t_start, 1),
    }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
