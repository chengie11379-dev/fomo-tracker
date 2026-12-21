#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""拉取 Hyperliquid 公开数据 → data.json（前端展示用）"""
import json, time, collections, ssl, warnings
import requests
warnings.filterwarnings("ignore")

ADDR = "0xccb6e9d009d8bacc78eac93206d3d5556b09cadf"
API = "https://api.hyperliquid.xyz/info"
s = requests.Session()

def rpc(p):
    r = s.post(API, json=p, timeout=25, verify=False)
    r.raise_for_status()
    return r.json()

def safe_rpc(p, default=None):
    try:
        return rpc(p)
    except Exception as e:
        return default

def main():
    addr = ADDR

    # 1. 账户/持仓状态
    state = safe_rpc({"type":"clearinghouseState","user":addr}, {})
    margin = state.get("marginSummary", {})
    asset_positions = state.get("assetPositions", [])  # 现货

    # 2. 成交历史
    fills = safe_rpc({"type":"userFills","user":addr}, [])
    fills.sort(key=lambda x: x["time"], reverse=True)

    # 3. 未平仓订单（含止盈止损挂单）
    open_orders = safe_rpc({"type":"openOrders","user":addr}, [])
    fe_open = safe_rpc({"type":"frontendOpenOrders","user":addr}, [])

    # 4. 现货余额
    spot = safe_rpc({"type":"spotClearinghouseState","user":addr}, {})
    spot_balances = spot.get("balances", []) if spot else []

    # 5. 统计
    coins = collections.Counter(f["coin"] for f in fills)
    sides = collections.Counter(f["dir"] for f in fills)
    total_fee = sum(float(f.get("fee") or 0) for f in fills)
    total_volume = sum(float(f.get("px") or 0) * float(f.get("sz") or 0) for f in fills)

    # 最近成交（去重 by time+oid，取最新 100）
    seen = set(); recent = []
    for f in fills:
        k = f["time"]
        if k not in seen:
            seen.add(k); recent.append(f)
        if len(recent) >= 100:
            break

    out = {
        "address": addr,
        "updated": int(time.time()*1000),
        "account": {
            "accountValue": float(margin.get("accountValue") or 0),
            "totalNtlPos": float(margin.get("totalNtlPos") or 0),
            "totalMarginUsed": float(margin.get("totalMarginUsed") or 0),
            "withdrawable": float(state.get("withdrawable") or 0),
        },
        "assetPositions": asset_positions,
        "spotBalances": spot_balances[:30],
        "openOrders": open_orders,
        "frontendOpenOrders": fe_open,
        "total_fills": len(fills),
        "coin_distribution": dict(coins.most_common()),
        "direction_stats": dict(sides),
        "total_fee_usdc": round(total_fee, 2),
        "total_volume_usd": round(total_volume, 2),
        "recent_fills": recent,
    }
    with open("data.json","w",encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"✓ 成交 {len(fills)} 笔 | 币种 {len(coins)} | 账户价值 ${out['account']['accountValue']}")

if __name__ == "__main__":
    main()
