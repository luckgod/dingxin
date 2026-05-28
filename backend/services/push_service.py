"""
公众号推送服务
发送客服消息（订阅号可用，需用户在48h内有过互动）
"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
import requests
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from config import WECHAT_APPID
from services.wechat_token import get_access_token
from services.data_fetcher import get_realtime_prices, get_all_ipo_calendar
from models import get_watchlist, log_push

_SESSION = requests.Session()
_SESSION.trust_env = False


def send_text(openid: str, content: str) -> bool:
    """发送文本客服消息"""
    token = get_access_token()
    if not token:
        print(f"[推送] 无 access_token")
        return False

    url = f"https://api.weixin.qq.com/cgi-bin/message/custom/send?access_token={token}"
    data = {
        "touser": openid,
        "msgtype": "text",
        "text": {"content": content},
    }

    try:
        r = _SESSION.post(url, json=data, timeout=10)
        result = r.json()
        if result.get("errcode") == 0:
            print(f"[推送] ✅ 发送成功 → {openid[:8]}...")
            return True
        elif result.get("errcode") == 40001:
            print(f"[推送] token过期，重试")
            # 强制刷新 token 后重试
            from services.wechat_token import _TOKEN, _TOKEN_EXPIRES
            _TOKEN = None
            _TOKEN_EXPIRES = 0
            return _retry_send(openid, content)
        else:
            print(f"[推送] ❌ 失败: {result}")
            return False
    except Exception as e:
        print(f"[推送] ❌ 异常: {e}")
        return False


def _retry_send(openid: str, content: str) -> bool:
    """token过期后重试"""
    token = get_access_token()
    if not token:
        return False
    url = f"https://api.weixin.qq.com/cgi-bin/message/custom/send?access_token={token}"
    data = {"touser": openid, "msgtype": "text", "text": {"content": content}}
    try:
        r = _SESSION.post(url, json=data, timeout=10)
        return r.json().get("errcode") == 0
    except:
        return False


def build_daily_briefing(openid: str) -> str:
    """组装每日简报内容"""
    import datetime

    items = get_watchlist(openid)
    if not items:
        return "📭 你的自选股列表为空\n\n💡 打开小程序搜索添加股票吧"

    codes = [w["stock_code"] for w in items]
    prices = get_realtime_prices(codes)
    price_map = {p["code"]: p for p in prices}
    ipo = get_all_ipo_calendar()

    now = datetime.datetime.now()
    lines = [
        f"🌤 {now.month}月{now.day}日 盯盘简报",
        "",
    ]

    # 自选股
    lines.append("📈 自选股:")
    for w in items:
        p = price_map.get(w["stock_code"])
        if p and p.get("price"):
            target = w.get("target_price")
            change = p.get("change_pct")
            change_str = f"{change:+.2f}%" if change is not None else "--"
            target_str = ""
            if target and target > 0:
                diff = (p["price"] - target) / target * 100
                icon = "🏁" if abs(diff) < 1 else ("▲" if diff > 0 else "▼")
                target_str = f" 目标:{target:.0f} ({icon}{diff:+.1f}%)"
            lines.append(f"  {p['name']}  {p['price']}  {change_str}{target_str}")
        else:
            lines.append(f"  {w['stock_name']}  暂无数据")

    # 打新
    today_ipo = ipo.get("today", [])
    if today_ipo:
        lines.append("")
        lines.append(f"🎯 今日打新 ({len(today_ipo)}):")
        for item in today_ipo:
            label = "新股" if item.get("type") == "stock" else "可转债"
            lines.append(f"  {item['name']} ({item['code']}) [{label}]")

    lines.append("")
    lines.append("💡 回复\"帮助\"查看用法")
    return "\n".join(lines)


def push_daily_briefing(openid: str):
    """推送每日简报给单个用户"""
    content = build_daily_briefing(openid)
    ok = send_text(openid, content)
    if ok:
        import sqlite3
        from models import get_db
        conn = get_db()
        user = conn.execute("SELECT id FROM users WHERE openid=?", (openid,)).fetchone()
        if user:
            log_push(user["id"], "daily", "每日简报", content[:100])
            conn.execute("UPDATE users SET last_push_at=datetime('now','localtime') WHERE openid=?", (openid,))
            conn.commit()
        conn.close()
    return ok
