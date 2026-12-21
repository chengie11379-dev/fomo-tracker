#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用 Playwright 打开 HyperDash 页面，抓取实时持仓+转账 → position.json"""
import json, time, re
from playwright.sync_api import sync_playwright

URL = "https://hyperdash.com/address/0xCCB6e9d009D8BaCC78Eac93206d3d5556b09Cadf"

def to_num(s):
    s = s.replace("$", "").replace(",", "").replace("K", "000").replace("M", "000000").replace("×", "").strip()
    try:
        return float(s)
    except:
        return None

def parse(text):
    d = {"updated": int(time.time()*1000)}
    def g(label, key):
        m = re.search(re.escape(label) + r"\s*\n\s*([^\n]+)", text)
        if m:
            d[key] = to_num(m.group(1))
    def g_num(label, key):
        m = re.search(re.escape(label) + r"\s*\n\s*([0-9.]+)", text)
        if m:
            d[key] = to_num(m.group(1))
    g("ACCOUNT VALUE", "accountValue")
    g("UNREALIZED PNL", "unrealizedPnl")
    g_num("ACCOUNT LEVERAGE", "leverage")
    g_num("MARGIN USAGE", "marginUsedPct")
    g("ALL TIME PNL", "allTimePnl")
    g("VOLUME", "volume")
    m = re.search(r"liq\.\s*\$?([0-9,]+(?:\.[0-9]+)?)", text)
    if m:
        d["liquidationPrice"] = to_num(m.group(1))
    m = re.search(r"([0-9.]+)%\s*\nWin Rate", text)
    if m:
        d["winRate"] = to_num(m.group(1))

    # 通用持仓解析：POSITIONS 表格，逐行抓
    positions = []
    # 每个持仓行形如：币名\n杠杆\n模式\n\n数量 币名\n\n价值\n\n开仓价\n\n现价\n\n盈亏\n\n强平价\n\n保证金\n\n资金费
    pat = re.compile(
        r"([A-Z0-9]{2,12})\s*\n[^\n]*\n[^\n]*\n\n([-+]?[0-9.]+)\s*(?:\1)?\s*\n\s*\$?([0-9,]+(?:\.[0-9]+)?)\s*\n\s*\$?([0-9,]+(?:\.[0-9]+)?)\s*\n\s*\$?([0-9,]+(?:\.[0-9]+)?)\s*\n\s*([-+]?\$?[0-9,]+(?:\.[0-9]+)?[^\n]*)\s*\n\s*\$?([0-9,]+(?:\.[0-9]+)?)\s*\n\s*\$?([0-9,]+(?:\.[0-9]+)?)\s*\n\s*([-+]?\$?[0-9,]+(?:\.[0-9]+)?)"
    )
    # 只在持仓区域匹配（POSITIONS 到 BALANCES 之间）
    m0 = re.search(r"POSITIONS\s*\n(.*?)(?:BALANCES|ORDERS|FILLS)", text, re.S)
    seg = m0.group(1) if m0 else text
    for mm in pat.finditer(seg):
        positions.append({
            "asset": mm.group(1),
            "size": to_num(mm.group(2)),
            "value": to_num(mm.group(3)),
            "entry": to_num(mm.group(4)),
            "price": to_num(mm.group(5)),
            "pnl": mm.group(6),
            "liquidation": to_num(mm.group(7)),
            "margin": to_num(mm.group(8)),
            "funding": mm.group(9),
        })
    d["positions"] = positions
    # 兼容旧字段：单持仓
    d["position"] = positions[0] if positions else {}

    # 转账
    transfers = []
    for m in re.finditer(r"(USDC (?:Received|Sent))\n([A-Z]+ \d+ [\d:]+\w+)\nTX\n([0-9,.]+) USDC", text):
        transfers.append({"type": m.group(1), "time": m.group(2), "amount": m.group(3)})
    d["transfers"] = transfers[:20]

    # 最近活动（开平仓，所有币）
    activities = []
    for m in re.finditer(r"\$?([0-9,.]+[KM]?)\s+([A-Z]{2,8})\s+(Long|Short)\s+(Opened|Closed)\n([A-Z]+ \d+ [\d:]+\w+)\n([^\n]+)", text):
        activities.append({"value": m.group(1), "coin": m.group(2), "dir": m.group(3), "action": m.group(4), "time": m.group(5), "detail": m.group(6)})
    d["activities"] = activities[:30]

    return d

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36")
        page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        # 循环等待数据加载完成（最多 30 秒）
        text = ""
        for i in range(10):
            time.sleep(3)
            t = page.inner_text("body")
            if "ACCOUNT VALUE" in t or "XYZ100" in t or "账户价值" in t:
                text = t
                break
        if not text:
            text = page.inner_text("body")
        browser.close()
    data = parse(text)
    with open("position.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    print("持仓数:", len(data.get("positions", [])), "| 转账:", len(data.get("transfers", [])), "| 活动:", len(data.get("activities", [])))

if __name__ == "__main__":
    main()
