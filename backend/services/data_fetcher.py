"""
数据采集层 (最终版)
  - 实时行情: 腾讯 qt.gtimg.cn
  - 历史K线: 新浪 money.finance.sina.com.cn
  - 股票搜索: 东方财富 searchadapter
  - 可转债: akshare.bond_zh_cov()
  - 新股: 东方财富数据页面
"""

import requests
import re
import json
import time
from datetime import datetime, timedelta, date
from typing import List, Dict, Optional

# 全局 Session（不走系统代理）
_SESSION = requests.Session()
_SESSION.trust_env = False
_SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
})

# 一次性打补丁：让 akshare 内部 requests 也不走代理
import requests as _req
_orig_init = _req.Session.__init__
def _patched_requests(self):
    _orig_init(self)
    self.trust_env = False
_req.Session.__init__ = _patched_requests


# ============================================================
#  实时行情 — 腾讯财经
# ============================================================

def get_realtime_prices(codes: List[str]) -> List[Dict]:
    """批量获取实时行情"""
    if not codes:
        return []

    tencent_codes = []
    for c in codes:
        c = c.strip()
        if c.startswith("6"):
            tencent_codes.append(f"sh{c}")
        elif c.startswith("0") or c.startswith("3"):
            tencent_codes.append(f"sz{c}")
        elif c.startswith("4") or c.startswith("8"):
            tencent_codes.append(f"bj{c}")
        else:
            tencent_codes.append(f"sh{c}")

    url = "https://qt.gtimg.cn/q=" + ",".join(tencent_codes)
    try:
        r = _SESSION.get(url, timeout=10)
        results = []
        for line in r.text.strip().split("\n"):
            line = line.strip()
            if not line or "=" not in line:
                continue
            parts = line.split("=", 1)
            values = parts[1].strip('"').split("~")
            if len(values) < 5:
                continue

            price = _to_float(values[3])
            pre_close = _to_float(values[4])
            item = {
                "code": values[2] if len(values) > 2 else "",
                "name": values[1] if len(values) > 1 else "",
                "price": price,
                "pre_close": pre_close,
                "open": _to_float(values[5]),
                "high": _to_float(values[33]) if len(values) > 33 else None,
                "low": _to_float(values[34]) if len(values) > 34 else None,
                "volume": _to_float(values[6]),
                "market": _detect_market(values[2]) if len(values) > 2 else "",
            }
            if price and pre_close and pre_close > 0:
                item["change"] = round(price - pre_close, 2)
                item["change_pct"] = round((price - pre_close) / pre_close * 100, 2)
            else:
                item["change"] = None
                item["change_pct"] = None
            results.append(item)
        return results
    except Exception as e:
        print(f"[行情] 获取失败: {e}")
        return []


def _to_float(val) -> Optional[float]:
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _detect_market(code: str) -> str:
    if not code:
        return "未知"
    if code.startswith("6"):
        return "主板"
    if code.startswith("0"):
        return "主板"
    if code.startswith("3"):
        return "创业板"
    if code.startswith("4") or code.startswith("8"):
        return "北交所"
    if code.startswith("9"):
        return "科创板"
    return "其他"


# ============================================================
#  股票搜索 — 东方财富
# ============================================================

def search_stocks(keyword: str) -> List[Dict]:
    """搜索股票（代码/名称/拼音）"""
    url = "https://searchadapter.eastmoney.com/api/suggest/get"
    params = {"input": keyword, "type": 14,
              "token": "D43BF722C8E33BDC906FB84D85E326E8", "count": 10}
    try:
        r = _SESSION.get(url, params=params, timeout=10)
        data = r.json()
        results = []
        seen = set()
        for item in data.get("QuotationCodeTable", {}).get("Data", []):
            code = str(item.get("Code", ""))
            # 只保留A股（6/0/3开头 + 港股通 09xxx）
            if not code.startswith(("6", "0", "3")):
                continue
            # 去重（同名股票只取第一只）
            name = item.get("Name", "")
            if name in seen:
                continue
            seen.add(name)
            results.append({
                "code": code,
                "name": name,
                "market": _detect_market(code),
            })
        return results
    except Exception as e:
        print(f"[搜索] 失败: {e}")
        return []


# ============================================================
#  历史K线 — 新浪
# ============================================================

def get_history_lows(code: str, periods: List[str] = None) -> Dict[str, Optional[float]]:
    """获取不同周期的历史最低价"""
    if periods is None:
        periods = ["3d", "7d", "1m", "3m", "1y"]

    today = datetime.now()
    period_map = {
        "3d": today - timedelta(days=5),
        "7d": today - timedelta(days=10),
        "1m": today - timedelta(days=35),
        "3m": today - timedelta(days=100),
        "1y": today - timedelta(days=370),
    }

    symbol = f"sh{code}" if code.startswith("6") else f"sz{code}"
    url = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"

    try:
        r = _SESSION.get(url, params={"symbol": symbol, "scale": 240, "ma": "no", "datalen": 370},
                         timeout=10, headers={"Referer": "https://finance.sina.com.cn"})
        data = r.json()
        if not isinstance(data, list):
            return {p: None for p in periods}

        parsed = []
        for item in data:
            try:
                parsed.append({"date": item.get("day", ""), "low": float(item.get("low", 0))})
            except (ValueError, TypeError):
                continue

        results = {}
        for period in periods:
            if period not in period_map:
                continue
            cutoff = period_map[period]
            filtered = [p for p in parsed if p["date"] >= cutoff.strftime("%Y-%m-%d")]
            results[period] = min(p["low"] for p in filtered) if filtered else None
        return results

    except Exception as e:
        print(f"[K线] 获取失败: {e}")
        return {p: None for p in periods}


# ============================================================
#  可转债 — akshare
# ============================================================

def get_bond_calendar() -> Dict:
    """获取可转债申购日历"""
    result = {"today": [], "upcoming": []}

    import akshare as ak

    try:
        df = ak.bond_zh_cov()
        # 申购日期列
        apply_col = None
        for c in df.columns:
            if "申购" in str(c):
                apply_col = c
                break
        if not apply_col:
            return result

        today = date.today()
        for _, row in df.iterrows():
            d = row.get(apply_col)
            if d is None or not isinstance(d, date):
                continue
            entry = {
                "code": str(row.get("债券代码", "")),
                "name": str(row.get("债券简称", "")),
                "apply_date": str(d),
                "price": str(row.get("发行价", "100") or "100"),
                "rating": str(row.get("信用评级", "") or ""),
                "type": "bond",
            }
            if d == today:
                result["today"].append(entry)
            elif d > today:
                result["upcoming"].append(entry)

        # 排序
        for key in ["today", "upcoming"]:
            result[key].sort(key=lambda x: x.get("apply_date", ""))

        print(f"[可转债] 今日: {len(result['today'])} 即将: {len(result['upcoming'])}")
        return result

    except Exception as e:
        print(f"[可转债] 获取失败: {e}")
        return result


# ============================================================
#  新股 — 东方财富页面
# ============================================================

def get_ipo_calendar() -> Dict:
    """
    获取新股申购日历
    从 data.eastmoney.com/xg/ 页面提取结构化JSON
    """
    result = {"today": [], "upcoming": [], "listing": []}
    today_str = datetime.now().strftime("%Y-%m-%d")

    try:
        r = _SESSION.get("https://data.eastmoney.com/xg/", timeout=15,
                         headers={"Referer": "https://data.eastmoney.com/"})
        html = r.text

        # 找 result 数据块（包含新股表格数据）
        idx = html.find('"result":')
        if idx < 0:
            return result

        open_brace = html.rfind("{", 0, idx)
        if open_brace < 0:
            return result

        json_str = html[open_brace:]
        depth = in_str = 0
        end = 0
        for i, c in enumerate(json_str):
            if c == '"' and (i == 0 or json_str[i-1] != "\\"):
                in_str = not in_str
            if not in_str:
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        end = i + 1
                        break

        if end == 0:
            return result

        obj = json.loads(json_str[:end])
        items = obj.get("result", {}).get("data", [])

        for item in items:
            apply_date = str(item.get("APPLY_DATE", ""))[:10]
            listing_date = str(item.get("LISTING_DATE", ""))[:10]

            entry = {
                "code": item.get("SECURITY_CODE", ""),
                "name": item.get("SECURITY_NAME_ABBR", ""),
                "apply_date": apply_date,
                "price": str(item.get("ISSUE_PRICE", "")) if item.get("ISSUE_PRICE") else "",
                "listing_date": listing_date,
                "market": item.get("TRADE_MARKET", ""),
                "type": "stock",
            }

            if apply_date == today_str:
                result["today"].append(entry)
            elif apply_date > today_str:
                result["upcoming"].append(entry)

            if listing_date and listing_date >= today_str:
                result["listing"].append(entry)

        print(f"[新股] {len(items)}条, 今日{len(result['today'])} 即将{len(result['upcoming'])} 上市{len(result['listing'])}")
        return result

    except Exception as e:
        print(f"[新股] 获取失败: {e}")
        return result


# ============================================================
#  趋势分析 — 近1月与目标价的距离变化
# ============================================================

def get_trend_data(codes: List[str], targets: Dict[str, float]) -> Dict:
    """
    分析每只股票近1月与目标价的接近趋势
    codes: ["600519", "300750"]
    targets: {"600519": 2000.0, "300750": 220.0}

    返回: {"600519": {"trend": "approach|away|steady|hit", "distance": 15.7}}
    """
    result = {}
    symbol_map = {
        c: f"sh{c}" if c.startswith("6") else f"sz{c}"
        for c in codes
    }

    url = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"

    for code in codes:
        target = targets.get(code)
        if not target or target <= 0:
            result[code] = {"trend": "steady", "distance": 0}
            continue

        try:
            r = _SESSION.get(url, params={
                "symbol": symbol_map.get(code, f"sh{code}"),
                "scale": 240,
                "ma": "no",
                "datalen": 30,
            }, timeout=10, headers={"Referer": "https://finance.sina.com.cn"})

            data = r.json()
            if not isinstance(data, list) or len(data) < 2:
                result[code] = {"trend": "steady", "distance": 0}
                continue

            # 取一个月前的收盘价和今天的收盘价
            old_price = float(data[0].get("close", 0))
            cur_price = float(data[-1].get("close", 0))

            if old_price <= 0 or cur_price <= 0:
                result[code] = {"trend": "steady", "distance": 0}
                continue

            # 计算距离目标价的百分比
            old_dist = abs(old_price - target) / target * 100
            cur_dist = abs(cur_price - target) / target * 100

            # 判断趋势
            if abs(cur_price - target) < 0.01:
                trend = "hit"
            elif cur_dist < old_dist * 0.95:  # 差距缩小超过5%
                trend = "approach"
            elif cur_dist > old_dist * 1.05:  # 差距拉大超过5%
                trend = "away"
            else:
                trend = "steady"

            # 距离目标百分比（当前）
            distance = abs(cur_price - target) / target * 100

            result[code] = {
                "trend": trend,
                "distance": round(distance, 1),
                "old_distance": round(old_dist, 1),
            }

        except Exception as e:
            result[code] = {"trend": "steady", "distance": 0}

    return result


# ============================================================
#  打新合并
# ============================================================

def get_all_ipo_calendar() -> Dict:
    """合并新股+可转债"""
    ipo = get_ipo_calendar()
    bonds = get_bond_calendar()
    return {
        "today": ipo.get("today", []) + bonds.get("today", []),
        "upcoming": ipo.get("upcoming", []) + bonds.get("upcoming", []),
        "listing": ipo.get("listing", []),
    }


# ============================================================
#  测试
# ============================================================

if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")

    print("=" * 50)
    print("数据采集层 最终测试")
    print("=" * 50)

    print("\n[1] 腾讯实时行情...")
    for p in get_realtime_prices(["600519", "300750", "300059"]):
        print(f"  {p['name']}: {p['price']}  ({p['change_pct']:+.2f}%)")

    print("\n[2] 搜索...")
    for r in search_stocks("茅台"):
        print(f"  {r['name']} ({r['code']})")

    print("\n[3] 历史低点...")
    for k, v in get_history_lows("600519").items():
        print(f"  {k}: {v}")

    print("\n[4] 打新日历...")
    cal = get_all_ipo_calendar()
    print(f"  今日: {len(cal['today'])}")
    print(f"  即将: {len(cal['upcoming'])}")
    print(f"  上市: {len(cal['listing'])}")
