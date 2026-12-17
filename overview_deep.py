#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
微信全维分析·全量深度总览 v2（3年1039天全维度聚合）
====================================================
6 Tab：①全期概览 ②群聊兴衰史 ③人物志 ④业务账 ⑤我的自画像 ⑥情绪与话题
零JS纯CSS Tab，PNG全展开。数据源：聊天分析/*/deep_data.json + .all_sessions.json + Chatlog直查
作者：李准的星小辰
"""
import json
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT_ROOT = os.path.join(ROOT, "聊天分析")
BASE = "http://127.0.0.1:5030"

C = {"bg": "#F5F8FA", "card": "#FFFFFF", "ink": "#1F2D3D", "sub": "#5B6B7B",
     "primary": "#0E7490", "primary_dark": "#155E75", "accent": "#F2793B",
     "up": "#D9534F", "down": "#3B9B6F", "line": "#E3EAF0",
     "bar_g1": "#0E7490", "bar_g2": "#22A2B8", "warn": "#C0392B", "gold": "#9C6B1F", "warn_bg": "#FDF0EE", "ok_bg": "#EEF7F2",
     "bar_p1": "#8A6FBF"}


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def cut(s, n=16):
    s = str(s)
    return esc(s if len(s) <= n else s[:n] + "…")


def api(path, params, timeout=45):
    qs = urllib.parse.urlencode(params)
    with urllib.request.urlopen(f"{BASE}{path}?{qs}", timeout=timeout) as r:
        return json.loads(r.read().decode())


def load_days():
    days = {}
    for d in sorted(os.listdir(OUT_ROOT)):
        p = os.path.join(OUT_ROOT, d, "deep_data.json")
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) and os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as f:
                    days[d] = json.load(f)
            except Exception:
                pass
    return days


def section(title, sub, body, badge=""):
    b = f' <span style="font-size:13px;font-weight:400;color:{C["sub"]}">{badge}</span>' if badge else ""
    return f'''<div style="background:{C['card']};border:1px solid {C['line']};border-radius:12px;
padding:20px 24px;margin:16px 0">
<div style="font-size:21px;font-weight:800;color:{C['ink']};margin-bottom:4px">{title}{b}</div>
<div style="font-size:14px;color:{C['sub']};margin-bottom:12px">{sub}</div>{body}</div>'''


def kpi(label, val, extra=""):
    return f'''<div style="flex:1;min-width:160px;background:{C['card']};border:1px solid {C['line']};border-radius:12px;padding:14px 16px">
<div style="font-size:14px;color:{C['sub']};margin-bottom:6px">{label}</div>
<div style="font-size:28px;font-weight:800;color:{C['accent']}">{val}</div>
<div style="font-size:12px;color:{C['sub']};margin-top:4px">{extra}</div></div>'''


def table(headers, rows_html, aligns=None):
    aligns = aligns or ["left"] * len(headers)
    ths = "".join(f'<th style="padding:7px 10px;font-size:13px;color:{C["sub"]};text-align:{aligns[i]}">{h}</th>'
                  for i, h in enumerate(headers))
    return f'''<table style="width:100%;border-collapse:collapse">
<thead><tr style="border-bottom:2px solid {C['line']};background:#FAFCFD">{ths}</tr></thead>
<tbody>{"".join(rows_html)}</tbody></table>'''


def tr(cells, aligns, bold_idx=()):
    tds = []
    for i, c in enumerate(cells):
        style = f'padding:6px 10px;font-size:13px;text-align:{aligns[i]};'
        style += f'font-weight:700;color:{C["ink"]};' if i in bold_idx else f'color:{C["ink"]};'
        tds.append(f'<td style="{style}">{c}</td>')
    return f'<tr style="border-bottom:1px solid {C["line"]}">{"".join(tds)}</tr>'


def bars(items, color, unit="条", maxn=20):
    if not items:
        return f'<div style="color:{C["sub"]};padding:12px">无数据</div>'
    mx = max(v for _, v in items) or 1
    out = []
    for i, (n, v) in enumerate(items[:maxn], 1):
        w = max(3.0, min(100.0, v / mx * 100))
        out.append(f'''<div style="display:flex;align-items:center;margin:4px 0">
<div style="width:24px;font-size:12px;color:{C['sub']}">{i}</div>
<div style="width:240px;font-size:13px;color:{C['ink']};white-space:nowrap;overflow:hidden">{cut(n, 14)}</div>
<div style="flex:1;background:{C['bg']};border-radius:4px;height:18px"><div style="width:{w:.1f}%;height:100%;border-radius:4px;background:{color}"></div></div>
<div style="width:110px;text-align:right;font-size:14px;font-weight:700;color:{C['ink']}">{v:,}{unit}</div></div>''')
    return "".join(out)


def line_chart(points, w=1160, h=200, mticks=12):
    """points: [(label, value)]"""
    if len(points) < 2:
        return ""
    L, R = 46, 16
    xs = [L + i * ((w - L - R) / (len(points) - 1)) for i in range(len(points))]
    mx = max(v for _, v in points) or 1
    ys = [34 + (mx - v) / mx * (h - 70) for _, v in points]
    pline = " ".join(f"{x:.0f},{y:.0f}" for x, y in zip(xs, ys))
    step = max(1, len(points) // mticks)
    ticks = "".join(f'<text x="{xs[i]:.0f}" y="{h - 8}" font-size="11" text-anchor="middle" fill="{C["sub"]}">{l}</text>'
                    for i, (l, _) in enumerate(points) if i % step == 0)
    dots = "".join(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="2.5" fill="{C["primary"]}"/>'
                   for x, y in zip(xs, ys))
    area = f"{L},{h - 26} " + pline + f" {xs[-1]:.0f},{h - 26}"
    return (f'<svg viewBox="0 0 {w} {h}" style="width:100%;height:auto" xmlns="http://www.w3.org/2000/svg">'
            f'<polygon points="{area}" fill="{C["primary"]}" opacity="0.08"/>'
            f'<polyline points="{pline}" fill="none" stroke="{C["primary"]}" stroke-width="2"/>{dots}'
            f'<line x1="{L - 6}" y1="{h - 26}" x2="{w - 10}" y2="{h - 26}" stroke="{C["line"]}"/>{ticks}</svg>')


def heat_matrix(matrix, row_labels, col_labels, unit="", title2=""):
    """matrix: [[num]] 行=row_labels 列=col_labels"""
    if not matrix:
        return ""
    mx = max(max(r) for r in matrix) or 1
    head = "".join(f'<td style="padding:4px 6px;font-size:11px;color:{C["sub"]};text-align:center">{c}</td>' for c in col_labels)
    rows = []
    for lab, r in zip(row_labels, matrix):
        tds = "".join(
            (f'<td style="padding:4px 6px;text-align:center;font-size:13px;background:rgba(14,116,144,{v / mx * 0.75:.2f});'
             f'color:{"#fff" if v / mx > 0.45 else C["ink"]};border-radius:4px">{v if v else ""}</td>')
            for v in r)
        rows.append(f'<tr><td style="padding:4px 8px;font-size:12px;color:{C["ink"]};font-weight:600">{lab}</td>{tds}</tr>')
    return (f'<table style="border-collapse:separate;border-spacing:3px">'
            f'<tr><td></td>{head}</tr>{"".join(rows)}</table>'
            + (f'<div style="font-size:12px;color:{C["sub"]};margin-top:6px">{title2}</div>' if title2 else ""))


def main():
    t_start = time.time()
    days = load_days()
    dates = sorted(days)
    start, end = dates[0], dates[-1]
    print(f"[load] {len(dates)} 天存档", flush=True)

    # ===== 聚合 =====
    # 年月结构
    monthly = {}
    yearly = {}
    weekday_month = defaultdict(lambda: [0] * 12)  # weekday[wd][month]
    opp_cats_yearly = defaultdict(Counter)
    city_yearly = defaultdict(Counter)
    leader_all = Counter()
    sender_all = Counter()
    sender_yearly = defaultdict(Counter)
    my_hours_monthly = defaultdict(lambda: [0] * 24)
    late_mine_month = Counter()
    mood_pos_month, mood_neg_month = Counter(), Counter()
    recalls_month = Counter()
    topics_all = []
    influence_all = Counter()
    mentioned_all = Counter()
    group_peak = defaultdict(int)  # 群名 -> 当日消息峰值
    group_days = defaultdict(int)  # 群名 -> 活跃天数
    voice_all = Counter()
    biz_metric_all = Counter()
    sens_month = Counter()
    opp_month = Counter()
    mood_index_series = []

    TOPIC_SAMPLE_SKIP = set()

    for ds in dates:
        s = days[ds]["summary"] or {}
        deep = days[ds]["deep"] or {}
        ym = ds[:7]
        yr = ds[:4]
        month_i = int(ds[5:7]) - 1
        mm = monthly.setdefault(ym, {"msgs": 0, "opp": 0, "todo": 0, "leaders": 0, "night": 0,
                                     "sens": 0, "recalls": 0, "sessions": 0})
        mm["msgs"] += s.get("total", 0)
        mm["opp"] += s.get("opp", 0)
        mm["todo"] += s.get("todo", 0)
        mm["leaders"] += s.get("leaders", 0)
        mm["night"] += s.get("night", 0)
        mm["sens"] += s.get("sensitive", 0)
        mm["recalls"] += s.get("recalls", 0)
        mm["sessions"] += s.get("sessions", 0)
        yy = yearly.setdefault(yr, {"msgs": 0, "opp": 0, "todo": 0, "leaders": 0, "night": 0,
                                    "sens": 0, "days": 0, "active": 0, "sessions": 0})
        yy["msgs"] += s.get("total", 0)
        yy["opp"] += s.get("opp", 0)
        yy["todo"] += s.get("todo", 0)
        yy["leaders"] += s.get("leaders", 0)
        yy["night"] += s.get("night", 0)
        yy["sens"] += s.get("sensitive", 0)
        yy["days"] += 1
        yy["sessions"] += s.get("sessions", 0)
        if s.get("total", 0) > 0:
            yy["active"] += 1
        opp_month[ym] += s.get("opp", 0)
        sens_month[ym] += s.get("sensitive", 0)
        recalls_month[ym] += s.get("recalls", 0)

        # weekday×month 热力
        wd = datetime.strptime(ds, "%Y-%m-%d").weekday()
        weekday_month[wd][month_i] += s.get("total", 0)

        # 商机分类按年
        for o in deep.get("opp_strong") or []:
            opp_cats_yearly[yr][o.get("cat", "?")] += 1
        # 地市按年
        for c, st in deep.get("cities") or []:
            city_yearly[yr][c] += st.get("n", 0)
        # 领导
        for l in deep.get("leaders") or []:
            leader_all[l.get("sender", "?")] += 1
        # 发送者（群内TOP榜聚合）
        for sb in (deep.get("cross") or []):
            sender_all[sb[0]] += sb[1]
            sender_yearly[yr][sb[0]] += sb[1]
        # 群活跃天数/峰值（从 gmembers 有 msgs）
        for g in deep.get("gmembers") or []:
            group_days[g.get("name", "?")] += 1
            group_peak[g.get("name", "?")] = max(group_peak.get(g.get("name", "?"), 0), g.get("msgs", 0))
        # 我的作息
        my = deep.get("myrhythm") or {}
        for hstr, cnt in (my.get("hours") or {}).items():
            my_hours_monthly[ym][int(hstr)] += cnt
        late_mine_month[ym] += my.get("late", 0)
        # 情绪
        mood = deep.get("mood") or {}
        mood_pos_month[ym] += mood.get("pos", 0)
        mood_neg_month[ym] += mood.get("neg", 0)
        if (mood.get("pos", 0) + mood.get("neg", 0)) > 0:
            mood_index_series.append((ds[2:], mood["pos"] / (mood["pos"] + mood["neg"]) * 100))
        # 话题/影响力/被@/语音/业务指标
        for t in (deep.get("topics") or [])[:3]:
            key = t["head"][:12]
            if key not in TOPIC_SAMPLE_SKIP:
                TOPIC_SAMPLE_SKIP.add(key)
                topics_all.append(t)
        for inf in deep.get("influence") or []:
            influence_all[inf["sender"]] += inf.get("followers", 0)
        for n, cnt in ((deep.get("mentions") or [({}, [])])[0] or []):
            mentioned_all[n] += cnt
        for v in deep.get("voice") or []:
            voice_all[v["sender"]] += v["voice"]
        for b in deep.get("biznums") or []:
            biz_metric_all[b.get("metric", "?")] += 1

    print(f"[agg done] {time.time() - t_start:.0f}s", flush=True)

    # ===== 群聊兴衰史（Chatlog直查全量群）=====
    all_file = os.path.join(ROOT, ".all_sessions.json")
    group_life = []
    talker_lifetime = []
    if os.path.exists(all_file):
        with open(all_file, encoding="utf-8") as f:
            all_map = json.load(f)["sessions"]
        for name, info in all_map.items():
            if info.get("kind") != "group":
                continue
            try:
                d = api("/api/v1/stats", {"chat": info.get("username") or name})
                tot = d.get("total", 0)
                if tot > 300:
                    group_life.append((name, tot, info.get("first", 0), info.get("last", 0)))
            except Exception:
                pass
            time.sleep(0.01)
        group_life.sort(key=lambda x: -x[1])

    # ===== 私聊全景聚合 =====
    # 存档聚合：响应/方向/温度
    resp_agg = defaultdict(lambda: [0.0, 0.0, 0, 0, 0])  # chat -> [mine_sum, their_sum, mine_n, their_n, days]
    dir_agg = defaultdict(lambda: [0, 0])  # chat -> [我发起次数, 出现天数]
    temp_agg = defaultdict(lambda: [0, 0])  # chat -> [升天数, 总天数]
    pers_agg = defaultdict(int)  # chat -> 上画像榜次数
    for ds in dates:
        deep = days[ds]["deep"] or {}
        for r in deep.get("response") or []:
            a = resp_agg[r["chat"]]
            if r.get("mine") is not None:
                a[0] += r["mine"]; a[1] += 1
            if r.get("their") is not None:
                a[2] += r["their"]; a[3] += 1
            a[4] += 1
        for d0 in deep.get("direction_rows") or []:
            b = dir_agg[d0["chat"]]
            b[0] += 1 if d0.get("by_me") else 0
            b[1] += 1
        for t0 in deep.get("temperature") or []:
            c = temp_agg[t0["chat"]]
            c[0] += 1 if t0.get("tag") == "升温" else 0
            c[1] += 1
        for p0 in deep.get("profiles") or []:
            pers_agg[p0.get("chat", "?")] += 1

    # 直查全量私聊 stats
    priv_list = []
    if os.path.exists(all_file):
        for name, info in all_map.items():
            if info.get("kind") != "private":
                continue
            if "@chatroom" in (info.get("username") or "") or name.endswith("群"):
                continue  # contacts接口误标为private的群聊，彻底排除
            try:
                d = api("/api/v1/stats", {"chat": info.get("username") or name})
            except Exception:
                continue
            tot = d.get("total", 0)
            if tot >= 20:
                priv_list.append({"name": name, "total": tot,
                                  "sent": d.get("sent_count", 0), "recv": d.get("received_count", 0),
                                  "first": info.get("first", 0) or d.get("first_message_time", 0),
                                  "last": info.get("last", 0) or d.get("last_message_time", 0)})
            time.sleep(0.01)
    priv_list.sort(key=lambda x: -x["total"])
    print(f"[priv] 私聊对象(≥20条) {len(priv_list)}", flush=True)

    # TOP25 年度切片
    now_ts = time.time()
    for p0 in priv_list[:25]:
        p0["by_year"] = {}
        f_ts = p0["first"]
        y0 = datetime.fromtimestamp(f_ts).year if f_ts else 2024
        for y in range(max(2024, y0), 2027):
            t0y = int(datetime.strptime(f"{y}-01-01", "%Y-%m-%d").timestamp())
            t1y = t0y + 365 * 86400 if y < 2026 else int(datetime.strptime("2026-10-18", "%Y-%m-%d").timestamp())
            try:
                p0["by_year"][str(y)] = api("/api/v1/stats", {"chat": p0["name"], "since": t0y, "until": t1y}).get("total", 0)
            except Exception:
                p0["by_year"][str(y)] = 0
            time.sleep(0.01)

    # ===== 工作群月度聚合（从存档 gclass）=====
    work_group_month = defaultdict(lambda: defaultdict(int))  # 群名 -> {月: 消息}
    work_group_total = Counter()
    all_group_month = defaultdict(lambda: defaultdict(int))
    for ds in dates:
        deep = days[ds]["deep"] or {}
        ym = ds[:7]
        for cat, items in (deep.get("gclass") or {}).items():
            for gitem in items or []:
                nm = gitem.get("name", "?")
                all_group_month[nm][ym] += gitem.get("total", 0)
                if cat == "工作群":
                    work_group_month[nm][ym] += gitem.get("total", 0)
                    work_group_total[nm] += gitem.get("total", 0)

    # ===== 渲染 =====
    TAB_CSS = """
.tabs input{display:none}
.tabbar{display:flex;flex-wrap:wrap;gap:6px;margin:14px 0 0}
.tabbar label{display:inline-block;padding:9px 20px;border-radius:10px 10px 0 0;background:#DDE7EC;color:#5B6B7B;font-size:16px;font-weight:600;cursor:pointer}
#t1:checked~.tabbar label[for=t1],#t2:checked~.tabbar label[for=t2],#t3:checked~.tabbar label[for=t3],
#t4:checked~.tabbar label[for=t4],#t5:checked~.tabbar label[for=t5],#t6:checked~.tabbar label[for=t6],
#t7:checked~.tabbar label[for=t7],#t8:checked~.tabbar label[for=t8]{background:#fff;color:#0E7490;border-top:2px solid #0E7490}
.tcs{border:1px solid #E3EAF0;border-radius:0 12px 12px 12px;background:#FFFFFF;padding:6px 16px}
.tc{display:none}
#t1:checked~.tcs .tc1{display:block}#t2:checked~.tcs .tc2{display:block}#t3:checked~.tcs .tc3{display:block}
#t4:checked~.tcs .tc4{display:block}#t5:checked~.tcs .tc5{display:block}#t6:checked~.tcs .tc6{display:block}
#t7:checked~.tcs .tc7{display:block}#t8:checked~.tcs .tc8{display:block}
.tab-banner{display:none;background:#0E7490;color:#fff;font-size:19px;font-weight:800;padding:10px 18px;border-radius:10px;margin:14px 0 2px}
@media (max-width:720px){.tabbar label{font-size:14px;padding:7px 12px}}
"""

    # ---- Tab1 全期概览 ----
    total_msgs = sum(m["msgs"] for m in monthly.values())
    months_sorted = sorted(monthly)
    yr_rows = []
    for yr in sorted(yearly):
        y = yearly[yr]
        yr_rows.append(tr([f'<b style="font-size:15px">{yr}年</b>', f"{y['msgs']:,}",
                           f"{y['msgs'] / y['days']:.0f}", f"{y['opp']:,}", f"{y['todo']:,}",
                           f"{y['leaders']:,}", f"{y['sens']:,}", f"{y['night']:,}"],
                          ["left", "right", "right", "right", "right", "right", "right", "right"], bold_idx=(0, 1)))
    mm_rows = []
    for ym in months_sorted:
        m = monthly[ym]
        mm_rows.append(tr([ym, f"{m['msgs']:,}", m.get("sessions", 0), m["opp"], m["todo"],
                           m["leaders"], m["sens"], m["night"], m["recalls"]],
                          ["left", "right", "right", "right", "right", "right", "right", "right", "right"]))
    month_pts = [(m[2:], monthly[m]["msgs"]) for m in months_sorted]

    tc1 = ('<div class="tab-banner">全期概览</div>'
           + section("核心指标", "近三年全维度累计",
                     '<div style="display:flex;gap:12px;flex-wrap:wrap">'
                     + kpi("总消息", f"{total_msgs:,}", f"{len(dates)}天")
                     + kpi("商机线索", f"{sum(m['opp'] for m in monthly.values()):,}", "促销已滤")
                     + kpi("承诺/待办", f"{sum(m['todo'] for m in monthly.values()):,}", "")
                     + kpi("领导指示", f"{sum(m['leaders'] for m in monthly.values()):,}", "")
                     + kpi("深夜消息", f"{sum(m['night'] for m in monthly.values()):,}", "22-06点")
                     + kpi("撤回消息", f"{sum(m['recalls'] for m in monthly.values()):,}", "")
                     + '</div>')
           + section("年度对比", "各年总量与日均（2026为年内至今）",
                     table(["年份", "总消息", "日均", "商机", "待办", "领导指示", "敏感", "深夜消息"], yr_rows))
           + section("月度消息量走势", "近三年逐月", line_chart(month_pts))
           + section("月度全维明细", "消息/活跃会话/商机/待办/领导/敏感/深夜/撤回",
                     '<div style="max-height:520px;overflow:auto">' + table(
                         ["月份", "消息", "会话", "商机", "待办", "领导", "敏感", "深夜", "撤回"], mm_rows) + '</div>')
           + section("星期×月份活跃热力", "颜色越深消息越多（行=周几，列=月份）",
                     heat_matrix([weekday_month[i] for i in range(7)],
                                 ["周一", "周二", "周三", "周四", "周五", "周六", "周日"],
                                 [f"{m}月" for m in range(1, 13)],
                                 title2="全期累计；看上班节奏与周末投入变化"))
           )

    # ---- Tab2 群聊兴衰史 ----
    life_rows = []
    import time as _t
    for name, tot, ft, lt in group_life[:25]:
        f_str = datetime.fromtimestamp(ft).strftime("%y-%m") if ft else "—"
        l_str = datetime.fromtimestamp(lt).strftime("%y-%m") if lt else "—"
        span = (lt - ft) / 86400 / 30 if ft and lt else 0
        life_rows.append(tr([cut(name, 18), f"{tot:,}", f_str, l_str, f"{span:.0f}月",
                             group_days.get(name, 0), group_peak.get(name, 0)],
                            ["left", "right", "center", "center", "right", "right", "right"], bold_idx=(0, 1)))
    tc2 = ('<div class="tab-banner">群聊兴衰史</div>'
           + section("TOP 25 群聊生命周期", "总消息>300的群（Chatlog直查全历史）",
                     table(["群名", "总消息", "首活跃", "末活跃", "跨度", "入档活跃天", "单日峰值"], life_rows)
                     + '<div style="font-size:12px;color:#5B6B7B;margin-top:8px">入档活跃天=出现在近1039天TOP10群的次数；单日峰值=该群单日消息量最高纪录</div>')
           + section("群规模变迁（当前TOP10）", "成员数与当日活跃率",
                     bars(sorted(group_days.items(), key=lambda kv: -kv[1])[:15], C["bar_g1"], "次上榜")
                     + '<div style="font-size:12px;color:#5B6B7B;margin-top:6px">图为各群在日度TOP10活跃榜上的出现次数=长期活跃度</div>')
           )

    # ---- Tab3 人物志 ----
    sender_rows = []
    for i, (n, c) in enumerate(sender_all.most_common(20), 1):
        y24 = sender_yearly.get("2024", Counter()).get(n, 0)
        y25 = sender_yearly.get("2025", Counter()).get(n, 0)
        y26 = sender_yearly.get("2026", Counter()).get(n, 0)
        sender_rows.append(tr([i, cut(n, 16), f"{c:,}", y25, y26,
                               influence_all.get(n, 0), mentioned_all.get(n, 0)],
                              ["right", "left", "right", "right", "right", "right", "right"], bold_idx=(0, 2)))
    tc3 = ('<div class="tab-banner">人物志</div>'
           + section("全期发送量 TOP 20（跨群活跃榜聚合）", "含25/26年切片、影响力（带动跟帖人数）、被@次数",
                     table(["#", "发送者", "总消息", "2025", "2026", "累计影响力", "被@次数"], sender_rows))
           + section("影响力榜 TOP 15", "发言后带来不同人跟帖的累计（话题引爆力）", bars(influence_all.most_common(15), C["bar_g2"], "人次"))
           + section("被@榜 TOP 15", "被@≈被需要（漏看@＝漏事）", bars(mentioned_all.most_common(15), C["warn"], "次"))
           + section("语音偏好榜 TOP 10", "爱发语音的人（语音难检索）", bars(voice_all.most_common(10), C["bar_p1"], "条"))
           )

    # ---- Tab4 业务账 ----
    years_sorted = sorted(city_yearly)
    city_union = []
    for yr in years_sorted:
        for c in city_yearly[yr]:
            if c not in city_union:
                city_union.append(c)
    REGION_ORDER = ["郑州", "周口", "驻马店", "洛阳", "商丘", "南阳", "平顶山", "信阳", "开封",
                    "许昌", "焦作", "新乡", "安阳", "濮阳", "漯河", "三门峡", "鹤壁", "济源"]
    city_union.sort(key=lambda c: REGION_ORDER.index(c) if c in REGION_ORDER else 99)
    city_rows = []
    for c in city_union:
        cells = [f'<b>{c}</b>']
        for yr in years_sorted:
            v = city_yearly[yr].get(c, 0)
            mx = max(city_yearly[yr].values()) or 1
            if v:
                cells.append(f'<span style="background:rgba(192,57,43,{v / mx * 0.55:.2f});color:#fff;border-radius:4px;padding:2px 8px;font-weight:700">{v}</span>')
            else:
                cells.append('<span style="color:#B0B8C1">—</span>')
        city_rows.append(tr(cells, ["left"] * (len(years_sorted) + 1), bold_idx=(0,)))
    opp_all_cats = Counter()
    for yr in opp_cats_yearly:
        opp_all_cats.update(opp_cats_yearly[yr])
    opp_rows = []
    for cat, tot in opp_all_cats.most_common(10):
        cells = [f'<span style="color:{C["primary"]};font-weight:600">{cat}</span>', f"{tot:,}"]
        for yr in years_sorted:
            v = opp_cats_yearly[yr].get(cat, 0)
            cells.append(v)
        opp_rows.append(tr(cells, ["left"] + ["right"] * (len(years_sorted) + 1), bold_idx=(0, 1)))
    tc4 = ('<div class="tab-banner">业务账</div>'
           + section("地市热度×年份矩阵", "浅=提及少，深红=当年高热（按固定地市序）",
                     table(["地市"] + [f"{y}年" for y in years_sorted], city_rows))
           + section("商机分类×年份", "分类总量与年度演进",
                     table(["分类", "总计"] + [f"{y}年" for y in years_sorted], opp_rows))
           + section("领导发言榜 TOP 12", "全期被识别为领导/负责人发言累计", bars(leader_all.most_common(12), C["gold"]))
           + section("业务指标词频 TOP 15", "聊天中出现最多的业务指标（完成率/收入/宽带…）", bars(biz_metric_all.most_common(15), C["accent"], "次"))
           )

    # ---- Tab5 我的自画像 ----
    my_month_pts = []
    my_hour_total = [0] * 24
    for ym in sorted(late_mine_month):
        my_month_pts.append((ym[2:], late_mine_month[ym]))
    my_total_by_year = {}
    for ym, hlist in my_hours_monthly.items():
        my_total_by_year[ym[:4]] = my_total_by_year.get(ym[:4], 0) + sum(hlist)
        for h, v in enumerate(hlist):
            my_hour_total[h] += v
    mxh = max(my_hour_total) or 1
    hour_bars = []
    for h in range(24):
        w = my_hour_total[h] / mxh * 100
        col = C["warn"] if (h >= 22 or h < 6) else C["accent"]
        hour_bars.append(f'''<div style="display:flex;align-items:center;margin:3px 0">
<div style="width:40px;font-size:12px;color:{C['sub']}">{h:02d}点</div>
<div style="flex:1;background:{C['bg']};border-radius:4px;height:15px"><div style="width:{w:.1f}%;height:100%;border-radius:4px;background:{col}"></div></div>
<div style="width:80px;text-align:right;font-size:13px;font-weight:600;color:{C['ink']}">{my_hour_total[h]:,}</div></div>''')
    tc5 = ('<div class="tab-banner">我的自画像</div>'
           + section("我的一天（近三年发言时段画像）", "橙=白天发言，红=深夜（22-06点）", "".join(hour_bars)
                     + '<div style="font-size:12px;color:#5B6B7B;margin-top:6px">我的发言总量：'
                     + "、".join(f"{y}年 {v:,} 条" for y, v in sorted(my_total_by_year.items())) + '</div>')
           + section("我的深夜发言月度走势", "每月深夜（22-06点）我的消息条数——加班曲线",
                     line_chart(my_month_pts) if len(my_month_pts) > 1 else '<div style="color:#5B6B7B;padding:10px">数据不足</div>')
           )

    # ---- Tab6 情绪与话题 ----
    mood_pts, mood_cursor = [], 0
    for ds_idx in range(0, len(mood_index_series), max(1, len(mood_index_series) // 40)):
        chunk = mood_index_series[ds_idx: ds_idx + max(1, len(mood_index_series) // 40)]
        if chunk:
            mood_pts.append((chunk[0][0], sum(v for _, v in chunk) / len(chunk)))
    topic_cards = ""
    for t in topics_all[:15]:
        topic_cards += f'''<div style="background:{C['bg']};border-radius:8px;padding:8px 14px;margin:6px 0">
<div style="font-size:14px"><b style="color:{C['primary_dark']}">{cut(t['head'], 40)}</b></div>
<div style="font-size:12px;color:{C['sub']};margin-top:2px">{t.get('start','?')} · {t.get('people','?')}人参与 · {t['msgs']}条 · {cut(t['chat'], 12)}</div></div>'''
    sens_month_top = sens_month.most_common(3)
    tc6 = ('<div class="tab-banner">情绪与话题</div>'
           + section("情绪指数走势（40期抽样）", "正面/(正面+负面)×100，>70士气高涨，<50偏低压",
                     line_chart(mood_pts) if len(mood_pts) > 1 else '<div style="color:#5B6B7B;padding:10px">数据不足</div>')
           + section("全期高频话题 TOP 15", "大话题样本（跨三年去重）", topic_cards or '<div style="color:#5B6B7B;padding:10px">无</div>')
           + section("敏感信息峰值月", "单月检出最多的月份 TOP3："
                     + "、".join(f"{m}（{n}条）" for m, n in sens_month_top),
                     f'<div style="font-size:13px;color:{C["sub"]};padding:8px 0">全期累计检出 {sum(sens_month.values()):,} 条（手机号/身份证/IP/口令），注意聊天脱敏习惯</div>')
           )

    # ---- Tab7 私聊全景 ----
    now_ts2 = time.time()
    priv_rows = []
    for i, p0 in enumerate(priv_list[:25], 1):
        span = (p0["last"] - p0["first"]) / 86400 / 30 if p0["first"] else 0
        gap = (now_ts2 - p0["last"]) / 86400
        stat = f'<span style="color:{C["down"]}">活跃</span>' if gap < 14 else (
            f'<span style="color:{C["warn"]}">沉寂{gap:.0f}天</span>' if gap < 120 else
            f'<span style="color:{C["sub"]}">休眠{gap / 30:.0f}月</span>')
        me_share = p0["sent"] / p0["total"] * 100 if p0["total"] else 0
        priv_rows.append(tr([i, f'<b>{cut(p0["name"], 12)}</b>', f"{p0['total']:,}",
                             datetime.fromtimestamp(p0["first"]).strftime("%y-%m") if p0["first"] else "—",
                             datetime.fromtimestamp(p0["last"]).strftime("%y-%m") if p0["last"] else "—",
                             f"{span:.0f}月", f"{me_share:.0f}%", stat],
                            ["right", "left", "right", "center", "center", "right", "right", "left"], bold_idx=(0, 2)))

    rel_rows = []
    for p0 in priv_list[:15]:
        y24, y25, y26 = p0["by_year"].get("2024", 0), p0["by_year"].get("2025", 0), p0["by_year"].get("2026", 0)
        trend = '<span style="color:#5B6B7B">—</span>'
        if y25 and y26:
            chg = (y26 - y25) / y25 * 100
            trend = f'<span style="color:{C["up"]};font-weight:700">▲{chg:.0f}%</span>' if chg > 20 else (
                f'<span style="color:{C["down"]};font-weight:700">▼{abs(chg):.0f}%</span>' if chg < -20 else '<span style="color:#5B6B7B">平稳</span>')
        rel_rows.append(tr([cut(p0["name"], 12), y24, y25, y26, trend],
                           ["left", "right", "right", "right", "left"], bold_idx=(0,)))

    resp_rows = []
    resp_sorted = sorted(((c, a) for c, a in resp_agg.items() if a[4] >= 8),
                         key=lambda kv: -kv[1][4])[:12]
    for c, a in resp_sorted:
        mine = a[0] / a[1] if a[1] else None
        their = a[2] / a[3] if a[3] else None
        f1 = f"{mine:.0f}分" if mine and mine >= 1 else (f"{mine * 60:.0f}秒" if mine is not None else "—")
        f2 = f"{their:.0f}分" if their and their >= 1 else (f"{their * 60:.0f}秒" if their is not None else "—")
        db = dir_agg.get(c, [0, 0])
        myinit = f"{db[0] / db[1] * 100:.0f}%" if db[1] else "—"
        tag = "秒回党" if mine is not None and mine < 2 else ("要催" if mine is not None and mine > 120 else "")
        resp_rows.append(tr([cut(c, 12), f1, f2, myinit, a[4], tag],
                            ["left", "right", "right", "right", "right", "left"], bold_idx=(0,)))

    dormant_rows = []
    for p0 in priv_list:
        gap = (now_ts2 - p0["last"]) / 86400
        if gap > 120 and p0["total"] > 300:
            dormant_rows.append((p0, gap))
    dormant_rows.sort(key=lambda x: -x[0]["total"])
    dorm_cells = "".join(
        f'<span style="display:inline-block;background:{C["warn_bg"]};border-radius:12px;padding:5px 13px;margin:4px 5px;font-size:14px">'
        f'<b style="color:{C["warn"]}">{cut(p0["name"], 10)}</b>'
        f'<span style="color:{C["sub"]}"> {p0["total"]:,}条 · 止于{datetime.fromtimestamp(p0["last"]).strftime("%y-%m")}</span></span>'
        for p0, g in dormant_rows[:16])

    new2026 = [p0 for p0 in priv_list
               if p0["first"] and p0["first"] >= int(datetime.strptime("2026-01-01", "%Y-%m-%d").timestamp())]
    new2026.sort(key=lambda x: -x["total"])
    new_cells = "".join(
        f'<span style="display:inline-block;background:{C["ok_bg"]};border-radius:12px;padding:5px 13px;margin:4px 5px;font-size:14px">'
        f'<b style="color:{C["down"]}">{cut(p0["name"], 10)}</b>'
        f'<span style="color:{C["sub"]}"> {p0["total"]}条 · {datetime.fromtimestamp(p0["first"]).strftime("%y-%m")}相识</span></span>'
        for p0 in new2026[:16])

    tc7 = ('<div class="tab-banner">私聊全景</div>'
           + section("私聊对象 TOP 25", "按全期消息量（≥20条才计入）",
                     table(["#", "联系人", "总消息", "首聊", "最近", "跨度", "我发占比", "状态"], priv_rows))
           + section("关系变迁（TOP15 × 年度消息量）", "谁在升温、谁在淡出（2026为年内至今）",
                     table(["联系人", "2024", "2025", "2026", "26 vs 25"], rel_rows))
           + section("沟通画像 TOP 12", "累计多日聚合：我回复均时 / 对方回复均时 / 我发起占比 / 样本天",
                     table(["联系人", "我回复", "对方回复", "我主动占比", "样本天", "标签"], resp_rows)
                     + '<div style="font-size:12px;color:#5B6B7B;margin-top:6px">秒回党=我平均2分钟内回；要催=我平均超2小时才回</div>')
           + section("已经淡去的关系", "曾经深聊（>300条）但已沉寂120天以上",
                     dorm_cells or '<div style="color:#5B6B7B;padding:10px">无</div>')
           + section("2026年新朋友", "今年首次建立私聊（≥20条）",
                     new_cells or '<div style="color:#5B6B7B;padding:10px">无</div>')
           )

    # ---- Tab8 工作群观察 ----
    wg_sorted = work_group_total.most_common(20)
    months_sel = sorted({m for _, mm in work_group_month.items() for m in mm})
    step = max(1, len(months_sel) // 18)
    months_show = months_sel[::step]
    wg_matrix, wg_labels = [], []
    for nm, tot in wg_sorted:
        row = [work_group_month[nm].get(m, 0) for m in months_show]
        wg_matrix.append(row)
        wg_labels.append(f"{nm[:10]}")
    wg_rows = []
    all_total_group = sum(sum(mm.values()) for mm in all_group_month.values())
    work_total = sum(work_group_total.values())
    for i, (nm, tot) in enumerate(wg_sorted[:15], 1):
        span_months = len([m for m in work_group_month[nm] if work_group_month[nm][m] > 0])
        first_m = min(work_group_month[nm]) if work_group_month[nm] else "—"
        last_m = max(work_group_month[nm]) if work_group_month[nm] else "—"
        peak_m = max(work_group_month[nm], key=lambda m: work_group_month[nm][m]) if work_group_month[nm] else "—"
        wg_rows.append(tr([i, cut(nm, 16), f"{tot:,}", f"{span_months}月", first_m, last_m,
                           f'<span style="color:{C["accent"]};font-weight:600">{peak_m}</span>'],
                          ["right", "left", "right", "center", "center", "center", "center"], bold_idx=(0, 2)))

    tc8 = ('<div class="tab-banner">工作群观察</div>'
           + section("工作群总体", "按群名分类聚合（工作/购物/家庭/社交/其他）",
                     f'<div style="display:flex;gap:12px;flex-wrap:wrap">'
                     + kpi("工作群数", f"{len(work_group_total)}", "分类命中")
                     + kpi("工作群消息", f"{work_total:,}", f"占全部群聊 {work_total / all_total_group * 100 if all_total_group else 0:.0f}%")
                     + kpi("全部群聊消息", f"{all_total_group:,}", f"{len(all_group_month)}个群")
                     + '</div>')
           + section("TOP 20 工作群 × 月份 消息热力", "行=群（按总量排序），列=月份，色深=消息多",
                     heat_matrix(wg_matrix, wg_labels, [m[2:] for m in months_show],
                                 title2=f"共 {len(months_show)} 个月份抽样；可看各专班/条线群的启动、高峰与退潮"))
           + section("TOP 15 工作群生命周期", "活跃月份数 / 首末活跃月 / 峰值月",
                     table(["#", "群名", "累计消息", "活跃月数", "首月", "末月", "峰值月"], wg_rows))
           )

    # ---- 组装 ----
    labels = ["全期概览", "私聊全景", "工作群观察", "群聊兴衰史", "人物志", "业务账", "我的自画像", "情绪与话题"]
    inputs = "".join(f'<input type="radio" id="t{i + 1}" name="tab"{" checked" if i == 0 else ""}>'
                     for i in range(8))
    tabs = "".join(f'<label for="t{i + 1}">{n}</label>' for i, n in enumerate(labels))
    body_tabs = "".join(f'<div class="tc tc{i + 1}">{t}</div>'
                        for i, t in enumerate([tc1, tc7, tc8, tc2, tc3, tc4, tc5, tc6]))
    html = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>微信全量深度总览 {start}~{end}</title>
<style>{TAB_CSS}</style></head>
<body style="margin:0;background:{C['bg']};font-family:-apple-system,'PingFang SC','Microsoft YaHei',sans-serif">
<div style="max-width:1280px;margin:0 auto;padding:24px 28px 8px">
<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
<div><div style="font-size:30px;font-weight:800;color:{C['ink']}">微信全量深度总览 · {start} ~ {end}</div>
<div style="font-size:15px;color:{C['sub']};margin-top:5px">近三年 {len(dates)} 天全维度存档 · 8大模块深度聚合（含私聊全景/工作群观察）</div></div>
<div style="text-align:right"><div style="font-size:17px;font-weight:700;color:{C['primary']}">李准的星小辰</div>
<div style="font-size:12px;color:{C['sub']};margin-top:3px">生成于 {datetime.now():%Y-%m-%d %H:%M}</div></div></div>
<div class="tabs">{inputs}<div class="tabbar">{tabs}</div><div class="tcs">{body_tabs}</div></div>
<div style="padding:18px 4px 24px;color:{C['sub']};font-size:13px;line-height:1.9">
—— 数据来源：Chatlog 本地直读 API + 1039天逐日 deep_data 存档聚合，全程本地处理零上传 ——<br/>
作者：李准的星小辰</div></div></body></html>'''

    out_dir = os.path.join(OUT_ROOT, "_全量总览")
    os.makedirs(out_dir, exist_ok=True)
    stem = f"全量深度总览_{start}_{end}"
    html_path = os.path.join(out_dir, stem + ".html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    # PNG 全展开
    import socket
    from playwright.sync_api import sync_playwright
    for port in range(18760, 18800):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                break
    srv = subprocess.Popen(["/usr/bin/python3", "-m", "http.server", str(port),
                            "--bind", "127.0.0.1", "--directory", out_dir],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            page = b.new_page(viewport={"width": 1280, "height": 900})
            page.goto(f"http://127.0.0.1:{port}/" + urllib.parse.quote(stem + ".html"))
            page.wait_for_load_state("networkidle")
            page.add_style_tag(content=".tc{display:block !important}.tab-banner{display:block !important}.tabbar{display:none !important}")
            time.sleep(0.8)
            page.screenshot(path=os.path.join(out_dir, stem + ".png"), full_page=True)
            b.close()
    finally:
        srv.terminate()
    print(json.dumps({"ok": True, "days": len(dates), "total_msgs": total_msgs,
                      "html": html_path, "png": os.path.join(out_dir, stem + ".png"),
                      "elapsed": round(time.time() - t_start, 1)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
