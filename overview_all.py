#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全量历史总览：汇总 聊天分析/*/deep_data.json + Chatlog 全历史 stats
产出：聊天分析/_全量总览/全量总览_{start}_{end}.html + .png
作者：李准的星小辰
"""
import json
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT_ROOT = os.path.join(ROOT, "聊天分析")
BASE = "http://127.0.0.1:5030"

C = {"bg": "#F5F8FA", "card": "#FFFFFF", "ink": "#1F2D3D", "sub": "#5B6B7B",
     "primary": "#0E7490", "primary_dark": "#155E75", "accent": "#F2793B",
     "up": "#D9534F", "down": "#3B9B6F", "line": "#E3EAF0",
     "bar_g1": "#0E7490", "bar_g2": "#22A2B8", "warn": "#C0392B", "gold": "#9C6B1F"}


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
                    j = json.load(f)
                days[d] = j
            except Exception:
                pass
    return days


def main():
    t0 = time.time()
    days = load_days()
    if not days:
        print("无存档可汇总")
        return
    dates = sorted(days)
    start, end = dates[0], dates[-1]

    # ---- 汇总 ----
    total_msgs = total_opp = total_todo = total_leaders = total_sens = total_night = total_recall = 0
    active_days = 0
    daily_series = []  # (date, msgs)
    monthly = {}
    opp_cats = Counter()
    leader_senders = Counter()
    city_heat = Counter()
    for d in dates:
        s = days[d].get("summary") or {}
        m = s.get("total", 0)
        total_msgs += m
        total_opp += s.get("opp", 0)
        total_todo += s.get("todo", 0)
        total_leaders += s.get("leaders", 0)
        total_sens += s.get("sensitive", 0)
        total_night += s.get("night", 0)
        total_recall += s.get("recalls", 0)
        if m > 0:
            active_days += 1
        daily_series.append((d, m))
        month = d[:7]
        mm = monthly.setdefault(month, {"msgs": 0, "opp": 0, "leaders": 0, "todo": 0})
        mm["msgs"] += m
        mm["opp"] += s.get("opp", 0)
        mm["leaders"] += s.get("leaders", 0)
        mm["todo"] += s.get("todo", 0)
        deep = days[d].get("deep") or {}
        for o in deep.get("opp_strong") or []:
            opp_cats[o.get("cat", "?")] += 1
        for l in deep.get("leaders") or []:
            leader_senders[l.get("sender", "?")] += 1
        for c, st in deep.get("cities") or []:
            city_heat[c] += st.get("n", 0)

    # ---- 全期TOP群/发送者（Chatlog直查） ----
    all_file = os.path.join(ROOT, ".all_sessions.json")
    top_groups, top_senders = [], []
    if os.path.exists(all_file):
        with open(all_file, encoding="utf-8") as f:
            all_map = json.load(f)["sessions"]
        g_by_msgs, s_by_cnt = Counter(), Counter()
        for name, info in all_map.items():
            if info.get("kind") != "group":
                continue
            try:
                d = api("/api/v1/stats", {"chat": info.get("username") or name})
                tot = d.get("total", 0)
                if tot > 0:
                    g_by_msgs[name] = tot
                    for s in d.get("top_senders") or []:
                        s_by_cnt[s.get("sender", "?")] += s.get("count", 0)
            except Exception:
                pass
            time.sleep(0.01)
        top_groups = g_by_msgs.most_common(20)
        top_senders = s_by_cnt.most_common(20)

    # ---- 渲染 ----
    def kpi(label, val, extra=""):
        return f'''<div style="flex:1;min-width:170px;background:{C['card']};border:1px solid {C['line']};border-radius:12px;padding:16px 18px">
<div style="font-size:15px;color:{C['sub']};margin-bottom:6px">{label}</div>
<div style="font-size:32px;font-weight:800;color:{C['accent']}">{val}</div>
<div style="font-size:13px;color:{C['sub']};margin-top:5px">{extra}</div></div>'''

    def section(title, sub, body):
        return f'''<div style="background:{C['card']};border:1px solid {C['line']};border-radius:12px;padding:20px 24px;margin:16px 0">
<div style="font-size:21px;font-weight:800;color:{C['ink']};margin-bottom:4px">{title}</div>
<div style="font-size:14px;color:{C['sub']};margin-bottom:12px">{sub}</div>{body}</div>'''

    def bars(items, color, unit="条"):
        if not items:
            return f'<div style="color:{C["sub"]};padding:12px">无数据</div>'
        mx = max(v for _, v in items) or 1
        out = []
        for i, (n, v) in enumerate(items, 1):
            w = max(3.0, min(100.0, v / mx * 100))
            out.append(f'''<div style="display:flex;align-items:center;margin:5px 0">
<div style="width:26px;font-size:13px;color:{C['sub']}">{i}</div>
<div style="width:260px;font-size:14px;color:{C['ink']};white-space:nowrap;overflow:hidden">{cut(n, 15)}</div>
<div style="flex:1;background:{C['bg']};border-radius:4px;height:21px"><div style="width:{w:.1f}%;height:100%;border-radius:4px;background:{color}"></div></div>
<div style="width:110px;text-align:right;font-size:15px;font-weight:700;color:{C['ink']}">{v:,}{unit}</div></div>''')
        return "".join(out)

    # 趋势折线（按周采样，避免1037点过密）
    W, H, L, R = 1160, 250, 50, 20
    pts_week = []
    for i in range(0, len(daily_series), 7):
        chunk = daily_series[i:i + 7]
        pts_week.append((chunk[0][0], sum(x[1] for x in chunk) / 7))
    n = len(pts_week)
    xs = [L + i * ((W - L - R) / (n - 1)) for i in range(n)] if n > 1 else [W / 2]
    mx = max(v for _, v in pts_week) or 1
    ys = [40 + (mx - v) / mx * (H - 90) for _, v in pts_week]
    pline = " ".join(f"{x:.0f},{y:.0f}" for x, y in zip(xs, ys))
    xticks = "".join(f'<text x="{xs[i]:.0f}" y="{H - 8}" font-size="12" text-anchor="middle" fill="{C["sub"]}">{d[2:]}</text>'
                     for i, (d, _) in enumerate(pts_week) if i % max(1, n // 12) == 0)
    area = (f'{L},{H - 30} ' + pline + f' {xs[-1]:.0f},{H - 30}')
    trend_svg = (f'<svg viewBox="0 0 {W} {H}" style="width:100%;height:auto" xmlns="http://www.w3.org/2000/svg">'
                 f'<polygon points="{area}" fill="{C["primary"]}" opacity="0.08"/>'
                 f'<polyline points="{pline}" fill="none" stroke="{C["primary"]}" stroke-width="2.5"/>'
                 f'<line x1="{L - 6}" y1="{H - 30}" x2="{W - 10}" y2="{H - 30}" stroke="{C["line"]}"/>{xticks}</svg>')

    # 月度柱状（消息量）+商机叠加
    months = sorted(monthly)
    mm_msgs = [monthly[m]["msgs"] for m in months]
    mm_opp = [monthly[m]["opp"] for m in months]
    bm = max(mm_msgs) or 1
    CH2, W2 = 200, 1160
    bx = 70
    bw = min(56, (W2 - 100) / max(len(months), 1) - 8)
    barsx = []
    for i, m in enumerate(months):
        h1 = mm_msgs[i] / bm * (CH2 - 60)
        x = bx + i * (bw + 8)
        y = CH2 - 26 - h1
        opp_lab = f' 商机{mm_opp[i]}' if mm_opp[i] else ''
        barsx.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="{bw:.0f}" height="{h1:.0f}" rx="4" fill="{C["bar_g1"]}"/>'
                     f'<text x="{x + bw / 2:.0f}" y="{y - 5:.0f}" font-size="11" text-anchor="middle" fill="{C["ink"]}">{mm_msgs[i]:,}</text>'
                     f'<text x="{x + bw / 2:.0f}" y="{y - 18:.0f}" font-size="10" text-anchor="middle" fill="{C["warn"]}">{mm_opp[i] or ""}</text>'
                     f'<text x="{x + bw / 2:.0f}" y="{CH2 - 8}" font-size="12" text-anchor="middle" fill="{C["sub"]}">{m[2:]}</text>')
    monthly_svg = (f'<svg viewBox="0 0 {W2} {CH2}" style="width:100%;height:auto" xmlns="http://www.w3.org/2000/svg">'
                   + "".join(barsx) + '</svg>')

    span_days = (datetime.strptime(end, "%Y-%m-%d") - datetime.strptime(start, "%Y-%m-%d")).days + 1
    avg = total_msgs / span_days if span_days else 0

    html = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>微信全量总览 {start}~{end}</title></head>
<body style="margin:0;background:{C['bg']};font-family:-apple-system,'PingFang SC','Microsoft YaHei',sans-serif">
<div style="max-width:1280px;margin:0 auto;padding:26px 30px 10px">
<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">
<div><div style="font-size:30px;font-weight:800;color:{C['ink']}">微信全量总览 · {start} ~ {end}</div>
<div style="font-size:15px;color:{C['sub']};margin-top:5px">Chatlog 本地直读 · {len(days)} 天存档 · 全期全维度汇总</div></div>
<div style="text-align:right"><div style="font-size:17px;font-weight:700;color:{C['primary']}">李准的星小辰</div>
<div style="font-size:12px;color:{C['sub']};margin-top:3px">生成于 {datetime.now():%Y-%m-%d %H:%M}</div></div></div>

<div style="display:flex;gap:14px;flex-wrap:wrap">
{kpi("全期总消息", f"{total_msgs:,}", f"覆盖 {span_days} 天 · 日均 {avg:,.0f} 条")}
{kpi("活跃天数", f"{active_days}", f"占比 {active_days / span_days * 100 if span_days else 0:.0f}%")}
{kpi("商机线索累计", f"{total_opp:,}", "关键词命中·促销已滤")}
{kpi("承诺/待办累计", f"{total_todo:,}", "我承诺+对方请求")}
{kpi("领导指示累计", f"{total_leaders:,}", "关键领导发言")}
{kpi("深夜消息累计", f"{total_night:,}", "22:00-06:00")}
</div>

{section("全期消息量趋势", "按周日均平滑（横轴=周起点日期）", trend_svg)}
{section("月度消息量与商机", "柱=当月消息量，柱上红字=当月商机数", monthly_svg)}
{section("全期 TOP 20 群聊", "按全历史消息量（Chatlog 直查）", bars(top_groups, C["bar_g1"]))}
{section("全期 TOP 20 发送者", "按各群发送量累计", bars(top_senders, C["bar_g2"]))}
{section("商机分类分布", "全期商机命中分类（强弱关键词分级）", bars(opp_cats.most_common(10), C["warn"], "条"))}
{section("领导发言榜", "全期被识别为领导/负责人的发言条数", bars(leader_senders.most_common(12), C["gold"]))}
{section("地市全期热度", "18地市全期累计被提及次数", bars(city_heat.most_common(18), C["bar_g1"], "次"))}

<div style="padding:20px 6px 26px;color:{C['sub']};font-size:14px;line-height:1.9">
—— 数据来源：Chatlog 本地直读 API（127.0.0.1:5030），全期 {len(days)} 天逐日分析存档汇总，全程本地处理零上传 ——<br/>
作者：李准的星小辰</div></div></body></html>'''

    out_dir = os.path.join(OUT_ROOT, "_全量总览")
    os.makedirs(out_dir, exist_ok=True)
    stem = f"全量总览_{start}_{end}"
    html_path = os.path.join(out_dir, stem + ".html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    # 截图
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
            time.sleep(0.8)
            page.screenshot(path=os.path.join(out_dir, stem + ".png"), full_page=True)
            b.close()
    finally:
        srv.terminate()
    print(json.dumps({"ok": True, "overview": stem, "days": len(dates),
                      "total_msgs": total_msgs, "html": html_path,
                      "elapsed": round(time.time() - t0, 1)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
