#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""独立长图截图工具 —— 供 run_analysis.sh / 手工补图使用。
复刻 daily_chatlog_report.py 中 shoot() 的渲染口径（1280 宽、展开全部 Tab、隐藏 Tab 栏），
不改动任何报告脚本本体。需用带 playwright 的解释器运行：
    ./.venv-playwright/bin/python shoot_png.py <html> <png>
"""
import os
import socket
import subprocess
import sys
import time
import urllib.parse

from playwright.sync_api import sync_playwright


def shoot(html_path, png_path):
    html_path = os.path.abspath(html_path)
    png_path = os.path.abspath(png_path)
    for port in range(18760, 18800):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                break
    srv = subprocess.Popen(
        ["/usr/bin/python3", "-m", "http.server", str(port),
         "--bind", "127.0.0.1", "--directory", os.path.dirname(html_path)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            page = b.new_page(viewport={"width": 1280, "height": 900})
            page.goto("http://127.0.0.1:%d/%s" % (port, urllib.parse.quote(os.path.basename(html_path))),
                      timeout=90000)
            page.wait_for_load_state("networkidle", timeout=90000)
            page.add_style_tag(content="""
.tc{display:block !important}
.tab-banner{display:block !important}
.tabbar{display:none !important}
""")
            # 注入样式后页面高度会二次增长，等布局稳定再截，避免截成首屏 900px 空白页
            height = 0
            for _ in range(30):
                time.sleep(0.4)
                h = page.evaluate("document.body.scrollHeight")
                if h == height and h > 1200:
                    break
                height = h
            page.screenshot(path=png_path, full_page=True)
            b.close()
        print("PNG OK: %s (%dx%d)" % (png_path, 1280, height))
    finally:
        srv.terminate()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法: python shoot_png.py <html路径> <png路径>")
        sys.exit(2)
    shoot(sys.argv[1], sys.argv[2])
