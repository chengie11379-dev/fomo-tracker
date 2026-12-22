#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用 Playwright 打开 HyperDash 页面，抓取实时持仓+转账+活动 → position.json"""
import json, time, re, requests, warnings
warnings.filterwarnings("ignore")
from playwright.sync_api import sync_playwright

URL = "https://hyperdash.com/address/0xCCB6e9d009D8BaCC78Eac93206d3d5556b09Cadf"
ADDR = "0xccb6e9d009d8bacc78eac93206d3d5556b09cadf"

def get_full_pnl(addr):
    """从 Hyperliquid 主网 userFills 提取完整平仓盈亏历史"""
    try:
        r = requests.post("https://api.hyperliquid.xyz/info", json={"type":"userFills","user":addr}, timeout=25, verify=False)
        fills = r.json()
        if not isinstance(fills, list):
            return []
        closed = []
        for f in fills:
            cp = float(f.get("closedPnl") or 0)
            if cp != 0:
                closed.append({
                    "coin": f.get("coin"),
                    "ts": int(f.get("time") or 0),
                    "pnl": round(cp, 2),
                    "detail": (f.get("dir") or "") + " @ " + (f.get("px") or ""),
                })
        closed.sort(key=lambda x: x["ts"])
        return closed
    except Exception:
        return []

def to_num(s):
    s = s.replace("$", "").replace(",", "").replace("K", "000").replace("M", "000000").replace("×", "").strip()
    try:
        return float(s)
    except:
        return None

MONTHS = {"JAN":1,"FEB":2,"MAR":3,"APR":4,"MAY":5,"JUN":6,"JUL":7,"AUG":8,"SEP":9,"OCT":10,"NOV":11,"DEC":12}
import datetime as _dt

def parse_ts(s):
    """'DEC 22 8:08AM'（UTC）→ epoch ms"""
    m = re.match(r"([A-Z]{3}) (\d+) (\d+):(\d+)(AM|PM)", (s or "").strip())
    if not m:
        return None
    mon, day, hh, mm, ap = m.groups()
    hh = int(hh)
    if ap == "PM" and hh != 12: hh += 12
    if ap == "AM" and hh == 12: hh = 0
    year = _dt.datetime.utcnow().year
    try:
        dt = _dt.datetime(year, MONTHS[mon], int(day), hh, int(mm), tzinfo=_dt.timezone.utc)
        return int(dt.timestamp() * 1000)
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

    # 账户权益（永续/现货/质押）
    def g_sec(label):
        m = re.search(re.escape(label) + r"\s*\n\s*\$?([0-9,]+(?:\.[0-9]+)?)", text)
        return to_num(m.group(1)) if m else None
    d["equityPerps"] = g_sec("PERPS")
    d["equitySpot"] = g_sec("SPOT")
    d["equityStaked"] = g_sec("STAKED")

    # 执行概况 + 表现
    def g_text(label, key):
        m = re.search(re.escape(label) + r"\s*\n\s*([^\n]+)", text)
        if m:
            d[key] = m.group(1).strip()
    def g_signed(label, key):
        m = re.search(re.escape(label) + r"\s*\n\s*([-+]?[0-9.]+)", text)
        if m:
            d[key] = to_num(m.group(1))
    g_text("LONGEST WIN STREAK", "winStreak")
    g_text("TRADING STYLE", "tradingStyle")
    g_text("AVG TRADE DURATION", "avgDuration")
    g_text("MEDIAN TRADE DURATION", "medDuration")
    g_text("PNL COHORT", "pnlCohort")
    g_text("SIZE COHORT", "sizeCohort")
    g_signed("DRAWDOWN", "drawdown")
    g_signed("SHARPE", "sharpe")
    g_signed("SORTINO", "sortino")

    # ===== 持仓明细：数据在 ASSET...FUNDING 表头之后 =====
    positions = []
    mh = re.search(r"ASSET\s*\nSIZE\s*\nVALUE\s*\nENTRY\s*\nPRICE\s*\nPNL\s*\nLIQUIDATION\s*\nMARGIN\s*\nFUNDING\s*\n(.*?)(?:Recent Activity|Connected|$)", text, re.S)
    if mh:
        block = mh.group(1)
        # 每个持仓：币名\n杠杆\n模式\n\n数量 币名\n\n价值\n\n开仓价\n\n现价\n\n盈亏\n\n强平价\n\n保证金\n\n资金费
        for pm in re.finditer(
            r"([A-Z0-9]{2,12})\n[^\n]*\n[^\n]*\n\n([-+]?[0-9.]+)\s*[A-Z0-9]*\n\n\$?([0-9,]+(?:\.[0-9]+)?)\n\n\$?([0-9,]+(?:\.[0-9]+)?)\n\n\$?([0-9,]+(?:\.[0-9]+)?)\n\n([-+]?\$?[0-9,]+(?:\.[0-9]+)?[^\n]*)\n\n\$?([0-9,]+(?:\.[0-9]+)?)\n\n\$?([0-9,]+(?:\.[0-9]+)?)\n\n([-+]?\$?[0-9,]+(?:\.[0-9]+)?)",
            block):
            positions.append({
                "asset": pm.group(1),
                "size": to_num(pm.group(2)),
                "value": to_num(pm.group(3)),
                "entry": to_num(pm.group(4)),
                "price": to_num(pm.group(5)),
                "pnl": pm.group(6),
                "liquidation": to_num(pm.group(7)),
                "margin": to_num(pm.group(8)),
                "funding": pm.group(9),
            })
    d["positions"] = positions
    d["position"] = positions[0] if positions else {}
    # 顶层字段（顶部卡片用）
    if positions:
        d["marginUsed"] = positions[0].get("margin")
        d["funding"] = positions[0].get("funding")

    # ===== 转账（USDC Received/Sent）=====
    transfers = []
    for m in re.finditer(r"(USDC (?:Received|Sent))\n([A-Z]+ \d+ [\d:]+\w+)\nTX\n([0-9,.]+) USDC", text):
        transfers.append({"type": m.group(1), "time": m.group(2), "ts": parse_ts(m.group(2)), "amount": m.group(3)})
    d["transfers"] = transfers[:20]

    # ===== 最近活动（开平仓，币种允许数字如 XYZ100）=====
    activities = []
    for m in re.finditer(r"\$?([0-9,.]+[KM]?)\s+([A-Z0-9]{2,8})\s+(Long|Short)\s+(Opened|Closed)\n([A-Z]+ \d+ [\d:]+\w+)\n([^\n]+)", text):
        activities.append({"value": m.group(1), "coin": m.group(2), "dir": m.group(3), "action": m.group(4), "time": m.group(5), "ts": parse_ts(m.group(5)), "detail": m.group(6)})
    d["activities"] = activities[:30]

    # 盈亏历史（平仓记录，从 detail 里解析 •+$xx / •-$xx）
    pnl_history = []
    for a in activities:
        if a["action"] == "Closed":
            m = re.search(r"[•·]\s*([-+]?\$?[0-9,.]+)", a["detail"])
            if m:
                pnl_history.append({"coin": a["coin"], "time": a["time"], "ts": a.get("ts"), "pnl": to_num(m.group(1)), "detail": a["detail"]})
    pnl_history.sort(key=lambda x: x["ts"] or 0)
    d["pnl_history"] = pnl_history
    wins = [x for x in pnl_history if (x["pnl"] or 0) > 0]
    d["pnl_summary"] = {
        "total": round(sum(x["pnl"] or 0 for x in pnl_history), 2),
        "wins": len(wins),
        "losses": len(pnl_history) - len(wins),
        "win_rate": round(len(wins) / len(pnl_history) * 100, 1) if pnl_history else 0,
    }

    return d

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36")
        page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        for i in range(10):
            time.sleep(3)
            t = page.inner_text("body")
            if "ACCOUNT VALUE" in t:
                break
        # 滚动到底部，触发懒加载的活动/持仓区
        try:
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(5)
            page.evaluate("window.scrollTo(0, 0)")
            time.sleep(2)
        except Exception:
            pass
        text = page.inner_text("body")
        browser.close()
    data = parse(text)
    # 完整盈亏历史：优先用链上 API（覆盖最近30条活动的不完整数据）
    full = get_full_pnl(ADDR)
    if full:
        data["pnl_history"] = full
        wins = [x for x in full if (x["pnl"] or 0) > 0]
        data["pnl_summary"] = {
            "total": round(sum(x["pnl"] or 0 for x in full), 2),
            "wins": len(wins),
            "losses": len(full) - len(wins),
            "win_rate": round(len(wins) / len(full) * 100, 1) if full else 0,
        }
    with open("position.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    print("持仓:", len(data.get("positions", [])), "转账:", len(data.get("transfers", [])), "活动:", len(data.get("activities", [])), "完整盈亏笔数:", len(data.get("pnl_history", [])))

if __name__ == "__main__":
    main()
