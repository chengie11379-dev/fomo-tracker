#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地跟踪面板服务：伺服网页 + 数据，并定时刷新（API 成交 + 浏览器抓持仓）。"""
import os, time, threading, subprocess, sys
from flask import Flask, send_from_directory

BASE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", 7799))
app = Flask(__name__)

@app.route('/')
def home():
    return send_from_directory(BASE, 'index.html')

@app.route('/data.json')
def data_json():
    p = os.path.join(BASE, 'data.json')
    if os.path.exists(p):
        return send_from_directory(BASE, 'data.json')
    return '{}'

@app.route('/position.json')
def position_json():
    p = os.path.join(BASE, 'position.json')
    if os.path.exists(p):
        return send_from_directory(BASE, 'position.json')
    return '{}'

def run(cmd, timeout=60):
    try:
        subprocess.run([sys.executable, os.path.join(BASE, cmd)], cwd=BASE, timeout=timeout)
    except Exception as e:
        print(f'[{cmd}] 失败:', e)

def refresh_loop():
    while True:
        run('fetch.py', timeout=60)      # API 历史成交 + 币种分布
        run('scrape.py', timeout=90)     # 浏览器抓实时持仓 + 转账
        time.sleep(15)       # 每 15 秒一轮

if __name__ == '__main__':
    threading.Thread(target=refresh_loop, daemon=True).start()
    print('='*48)
    print('交易雷达已启动')
    print('浏览器打开：http://127.0.0.1:7799')
    print('每 15 秒刷新（成交 + 实时持仓）')
    print('='*48)
    app.run(host='0.0.0.0', port=PORT, threaded=True)
