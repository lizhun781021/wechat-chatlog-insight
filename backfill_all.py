#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
微信全维分析·历史回填器 v2
==========================
- 4路分片并行（--shard i --shards N，按连续日期块切分）
- 断点续跑：deep_data.json + PNG 双文件齐备才算完成
--finalize：收尾模式（重跑10-16/10-17打通链路 + 生成全量总览）
作者：李准的星小辰
"""
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

BASE = "http://127.0.0.1:5030"
ROOT = os.path.dirname(os.path.abspath(__file__))
LIST_FILE = os.path.join(ROOT, ".all_sessions.json")
DAILY = os.path.join(ROOT, "daily_chatlog_report.py")
OVERVIEW = os.path.join(ROOT, "overview_all.py")
ENV_PY = os.environ.get("WX_PYTHON") or sys.executable  # 可用 WX_PYTHON 指定带 playwright 的解释器


def api(path, params, timeout=45):
    qs = urllib.parse.urlencode(params)
    with urllib.request.urlopen(f"{BASE}{path}?{qs}", timeout=timeout) as r:
        return json.loads(r.read().decode())


def run_daily(ds, env, label=""):
    r = subprocess.run([ENV_PY, DAILY, ds], capture_output=True, text=True,
                       env=env, cwd=ROOT, timeout=900)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    ok = '"ok": true' in last or '"ok":true' in last
    return ok, last, (r.stderr or "")[-200:]


def day_done(ds):
    out_dir = os.path.join(ROOT, "聊天分析", ds)
    return (os.path.exists(os.path.join(out_dir, "deep_data.json"))
            and os.path.exists(os.path.join(out_dir, f"{ds}微信聊天分析.png")))


def main():
    args = sys.argv[1:]

    if "--finalize" in args:
        env = os.environ.copy()
        env["WX_BACKFILL"] = "1"  # 收尾日也用全量候选（10-15已有基线，链路贯通）
        for ds in ["2026-10-16", "2026-10-17"]:
            ok, last, err = run_daily(ds, env)
            print(f"[finalize] {ds} {'✓' if ok else '✗ ' + err}", flush=True)
        r = subprocess.run([ENV_PY, OVERVIEW], capture_output=True, text=True,
                           env=env, cwd=ROOT, timeout=600)
        print("[finalize] 全量总览:", (r.stdout.strip().splitlines() or [""])[-1], flush=True)
        return 0 if ('"ok": true' in r.stdout or '"ok":true' in r.stdout) else 1

    end_str = args[args.index("--end") + 1] if "--end" in args else "2026-10-15"
    start_str = args[args.index("--start") + 1] if "--start" in args else None
    stop_str = args[args.index("--stop") + 1] if "--stop" in args else None
    shard = int(args[args.index("--shard") + 1]) if "--shard" in args else 1
    shards = int(args[args.index("--shards") + 1]) if "--shards" in args else 1
    skip_llm = "--skip-llm" in args

    if not os.path.exists(LIST_FILE):
        print("缺 .all_sessions.json，先跑全量扫描", flush=True)
        return 1
    with open(LIST_FILE, encoding="utf-8") as f:
        data = json.load(f)
    earliest = data["earliest"]
    if not earliest:
        print("清单无数据")
        return 1

    if start_str:
        start_day = datetime.strptime(start_str, "%Y-%m-%d")
    else:
        start_day = datetime.fromtimestamp(earliest).replace(hour=0, minute=0, second=0, microsecond=0)
    end_day = datetime.strptime(end_str, "%Y-%m-%d")
    all_days = []
    d = start_day
    while d <= end_day:
        all_days.append(d)
        d += timedelta(days=1)

    # 连续日期块分片
    n = len(all_days)
    size = (n + shards - 1) // shards
    my_days = all_days[(shard - 1) * size: shard * size]
    print(f"[shard{shard}/{shards}] 负责 {my_days[0]:%Y-%m-%d} ~ {my_days[-1]:%Y-%m-%d}（{len(my_days)}天）", flush=True)

    env = os.environ.copy()
    env["WX_BACKFILL"] = "1"
    if skip_llm:
        env["WX_SKIP_LLM"] = "1"

    ok = fail = skip = 0
    consecutive_fail = 0
    t_start = time.time()
    for day in my_days:
        ds = day.strftime("%Y-%m-%d")
        if stop_str and ds > stop_str:
            print(f"[shard{shard}] 已到 --stop {stop_str} 上界，正常退出", flush=True)
            break
        if day_done(ds):
            skip += 1
            continue
        try:
            okd, last, err = run_daily(ds, env)
        except subprocess.TimeoutExpired:
            okd, last, err = False, "timeout(900s)", ""
        if okd:
            ok += 1
            consecutive_fail = 0
            print(f"[shard{shard} done {ok}] {ds} ✓ {last[:110]}", flush=True)
        else:
            fail += 1
            consecutive_fail += 1
            print(f"[shard{shard} FAIL {fail}] {ds} ✗ {last[:120]} {err}", flush=True)
            if consecutive_fail >= 20:
                print(f"[shard{shard}] 连续20天失败（大概率5030服务异常），退出待重启", flush=True)
                return 1
        time.sleep(0.5)

    el = time.time() - t_start
    print(f"[shard{shard}] 完成: ok={ok} fail={fail} skip={skip} 耗时{el / 60:.1f}分钟", flush=True)
    return 0 if fail == 0 else (0 if ok + skip >= len(my_days) - 5 else 1)


if __name__ == "__main__":
    sys.exit(main())
