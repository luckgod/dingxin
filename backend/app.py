"""
盯盘打新助手 — Flask 后端主入口
"""
import sys
import os
sys.stdout.reconfigure(encoding='utf-8')

# 确保 backend 目录在 path 中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, request, jsonify
from flask_cors import CORS
import hashlib
import xml.etree.ElementTree as ET
import time
import threading

from config import *
from models import init_db, get_or_create_user, update_user, \
    add_watchlist, get_watchlist, delete_watchlist, update_watchlist, \
    log_push, update_stock_cache
from services.data_fetcher import get_realtime_prices, search_stocks, \
    get_history_lows, get_ipo_calendar, get_bond_calendar, get_trend_data
from services.cache import get as cache_get, set as cache_set
from services.push_service import send_text, build_daily_briefing, push_daily_briefing
from models import get_user_plan_info, PLANS, activate_plan, log_payment, get_payment_history
from admin_bp import admin_bp

app = Flask(__name__)
app.secret_key = "dingpan-admin-secret-2026"
CORS(app, resources={r"/api/*": {"origins": "*"}})

# 注册管理后台
app.register_blueprint(admin_bp)


# ============================================================
#  首页
# ============================================================

@app.route("/")
def index():
    return jsonify({
        "name": "盯盘打新助手",
        "version": "1.0.0",
        "status": "running",
        "endpoints": {
            "wechat": "GET/POST /wechat",
            "search": "GET /api/stocks/search?q=茅台",
            "realtime": "POST /api/stocks/realtime",
            "watchlist": "GET/POST/DELETE /api/watchlist",
            "history_lows": "GET /api/stocks/lows?code=600519",
            "ipo": "GET /api/ipo/today",
            "bonds": "GET /api/bonds/today",
        }
    })


# ============================================================
#  微信公众号 — 验证 & 消息处理
# ============================================================

@app.route("/wechat", methods=["GET", "POST"])
def wechat_handler():
    """微信服务器验证 & 消息处理"""
    if request.method == "GET":
        return _wechat_verify()
    else:
        return _handle_message()


def _wechat_verify():
    """微信服务器验证"""
    signature = request.args.get("signature", "")
    timestamp = request.args.get("timestamp", "")
    nonce = request.args.get("nonce", "")
    echostr = request.args.get("echostr", "")

    # 排序后 SHA1
    tmp_list = sorted([WECHAT_TOKEN, timestamp, nonce])
    tmp_str = "".join(tmp_list)
    if hashlib.sha1(tmp_str.encode()).hexdigest() == signature:
        return echostr
    return "verification failed"


def _handle_message():
    """处理用户消息"""
    xml_data = request.data
    if not xml_data:
        return "success"

    root = ET.fromstring(xml_data)
    msg_type = root.find("MsgType").text if root.find("MsgType") is not None else ""
    from_user = root.find("FromUserName").text if root.find("FromUserName") is not None else ""
    content = root.find("Content").text if root.find("Content") is not None else ""

    if not from_user:
        return "success"

    # 确保用户存在
    user = get_or_create_user(from_user)

    # 处理不同类型的消息
    if msg_type == "text":
        reply = _handle_text_message(from_user, content.strip())
    elif msg_type == "event":
        event = root.find("Event").text if root.find("Event") is not None else ""
        reply = _handle_event(from_user, event)
    else:
        reply = build_text_reply(from_user, "暂不支持此类型消息")

    if reply:
        return reply
    return "success"


def _handle_text_message(openid: str, content: str) -> str:
    """处理文本消息"""
    content = content.strip()

    # 帮助
    if content in ("帮助", "help", "?", "？"):
        return build_text_reply(openid, HELP_TEXT)

    # 简报
    if content in ("简报", "日报", "今日简报"):
        briefing = build_daily_briefing(openid)
        return build_text_reply(openid, briefing)

    # 查低点: "股票代码 低点" 或 "股票名称 低点"
    if "低点" in content or "最低" in content:
        code = content.replace("低点", "").replace("最低", "").strip()
        if code:
            return _query_lows(openid, code)

    # 今日打新
    if content in ("打新", "新股", "今日打新"):
        return _query_ipo(openid)

    # 查自选
    if content in ("自选", "自选股", "我的自选"):
        return _query_watchlist(openid)

    # 默认：尝试搜索股票
    stocks = search_stocks(content)
    if stocks:
        lines = [f"🔍 找到以下股票："]
        for s in stocks[:5]:
            lines.append(f"  {s['name']} ({s['code']}) [{s['market']}]")
        lines.append("")
        lines.append('💡 添加自选请打开小程序')
        lines.append('💡 发送 "600519 低点" 查历史低点')
        return build_text_reply(openid, "\n".join(lines))

    return build_text_reply(openid, HELP_TEXT)


def _query_lows(openid: str, code_or_name: str) -> str:
    """查历史低点"""
    code = code_or_name.strip()
    # 如果是纯数字，直接当代码查
    if not code.isdigit():
        # 尝试搜索
        stocks = search_stocks(code)
        if stocks:
            code = stocks[0]["code"]
        else:
            return build_text_reply(openid, f"未找到股票: {code}")

    prices = get_realtime_prices([code])
    lows = get_history_lows(code)

    if prices and prices[0].get("price") is not None and lows:
        p = prices[0]
        lines = [
            f"📊 {p['name']} ({code})",
            f"当前价: {p['price']}",
        ]
        if p.get("change_pct") is not None:
            lines.append(f"涨跌幅: {p['change_pct']:+.2f}%")
        else:
            lines.append("涨跌幅: --")
        lines.append("")
        lines.append("📉 历史最低价:")
        labels = {"3d": "近3日", "7d": "近7日", "1m": "近1月",
                  "3m": "近1季", "1y": "近1年"}
        for k, label in labels.items():
            val = lows.get(k)
            if val and val > 0:
                diff = (p["price"] - val) / val * 100
                lines.append(f"  {label}: {val:.2f} (当前高出 {diff:+.1f}%)")
            else:
                lines.append(f"  {label}: 暂无数据")

        lines.append("")
        lines.append('💡 详细走势图请打开小程序')
        return build_text_reply(openid, "\n".join(lines))

    return build_text_reply(openid, f"获取 {code} 数据失败，请稍后重试")


def _query_ipo(openid: str) -> str:
    """查询今日打新"""
    ipo = get_ipo_calendar()
    bonds = get_bond_calendar()

    lines = ["🎯 今日打新日历", ""]

    # 新股
    if ipo.get("today"):
        lines.append("📈 新股申购:")
        for item in ipo["today"]:
            price = f"发行价: {item.get('price', '待定')}元"
            market = item.get("market", "")
            lines.append(f"  {item['name']} ({item['code']})")
            lines.append(f"    {price}  {market}")
    else:
        lines.append("📈 今日无新股申购")

    lines.append("")

    # 可转债
    if bonds.get("today"):
        lines.append("📄 可转债申购:")
        for item in bonds["today"]:
            price = f"发行价: {item.get('price', '100')}元"
            rating = f"评级: {item.get('rating', '')}"
            lines.append(f"  {item['name']} ({item['code']})")
            lines.append(f"    {price}  {rating}")
    else:
        lines.append("📄 今日无新债申购")

    lines.append("")
    lines.append('💡 查看日历详情请打开小程序')
    return build_text_reply(openid, "\n".join(lines))


def _query_watchlist(openid: str) -> str:
    """查询自选股"""
    items = get_watchlist(openid)
    if not items:
        return build_text_reply(openid,
            "📭 你的自选股列表为空\n\n💡 打开小程序搜索添加吧")

    codes = [w["stock_code"] for w in items]
    prices = get_realtime_prices(codes)
    price_map = {p["code"]: p for p in prices}

    lines = ["📊 我的自选股", ""]
    for w in items:
        p = price_map.get(w["stock_code"])
        if p and p.get("price") is not None:
            target = w.get("target_price")
            diff = ""
            if target and target > 0 and p["price"]:
                d = (p["price"] - target) / target * 100
                diff = f"目标: {target:.0f} ({d:+.1f}%)"
            lines.append(f"  {p['name']} ({p['code']})")
            change = p.get("change_pct")
            if change is not None:
                lines.append(f"  现价: {p['price']}  {change:+.2f}%")
            else:
                lines.append(f"  现价: {p['price']}")
            if diff:
                lines.append(f"  {diff}")
            lines.append("")
        else:
            lines.append(f"  {w['stock_name']} ({w['stock_code']}) — 暂无数据")

    lines.append('💡 详情请打开小程序')
    return build_text_reply(openid, "\n".join(lines))


def _handle_event(openid: str, event: str) -> str:
    """处理事件消息"""
    if event == "subscribe":
        return build_text_reply(openid,
            "🎉 欢迎关注盯盘打新助手！\n\n"
            "我能帮你：\n"
            "📊 管理自选股，盯住目标价\n"
            "📉 查询历史低点\n"
            "🎯 每日推送打新提醒\n\n"
            '💡 回复 "帮助" 查看用法')
    return ""


# 公众号原始ID，后续从配置读
_WECHAT_ORIGINAL_ID = WECHAT_ORIGINAL_ID

def build_text_reply(to_user: str, content: str) -> str:
    """构建文本回复 XML"""
    timestamp = str(int(time.time()))
    xml = f"""<xml>
<ToUserName><![CDATA[{to_user}]]></ToUserName>
<FromUserName><![CDATA[{_WECHAT_ORIGINAL_ID}]]></FromUserName>
<CreateTime>{timestamp}</CreateTime>
<MsgType><![CDATA[text]]></MsgType>
<Content><![CDATA[{content}]]></Content>
</xml>"""
    return xml


HELP_TEXT = """🤖 盯盘打新助手 使用说明

📌 基本命令:
  "股票名称/代码"  — 搜索股票
  "600519 低点"    — 查历史最低价
  "自选"           — 查看我的自选股
  "简报"           — 今日盯盘简报
  "打新"           — 今日打新日历
  "帮助"           — 查看此帮助

📱 更多功能请打开小程序:
  • 添加/管理自选股
  • 设定目标价 + 闹钟提醒
  • 查看K线走势
  • 打新日历

⚠️ 数据仅供参考，不构成投资建议"""


# ============================================================
#  API 接口
# ============================================================

# ----- 微信小程序登录 -----

@app.route("/api/auth/login", methods=["POST"])
def api_auth_login():
    """小程序登录：用 wx.login() 的 code 换 openid"""
    data = request.get_json() or {}
    code = data.get("code", "")
    if not code:
        return jsonify({"error": "缺少登录凭证"}), 400

    try:
        import requests as _req
        _req_session = _req.Session()
        _req_session.trust_env = False
        r = _req_session.get(
            "https://api.weixin.qq.com/sns/jscode2session",
            params={
                "appid": MINI_APPID,
                "secret": MINI_APPSECRET,
                "js_code": code,
                "grant_type": "authorization_code",
            },
            timeout=10,
        )
        result = r.json()
        if "openid" in result:
            openid = result["openid"]
            get_or_create_user(openid)
            return jsonify({
                "openid": openid,
                "is_new": False,
            })
        return jsonify({"error": result.get("errmsg", "登录失败")}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ----- 股票搜索 -----

@app.route("/api/stocks/search")
def api_search_stocks():
    """搜索股票"""
    q = request.args.get("q", "")
    if not q:
        return jsonify({"error": "请输入搜索关键词"}), 400
    results = search_stocks(q)
    return jsonify({"results": results})


# ----- 实时行情 -----

@app.route("/api/stocks/realtime", methods=["POST"])
def api_realtime():
    """获取实时行情"""
    data = request.get_json() or {}
    codes = data.get("codes", [])
    if not codes:
        return jsonify({"error": "请提供股票代码"}), 400
    prices = get_realtime_prices(codes)
    # 更新缓存
    for p in prices:
        update_stock_cache(p["code"], p["name"],
                          p.get("price"), p.get("change_pct"))
    return jsonify({"data": prices})


# ----- 套餐/付费 -----

@app.route("/api/plans")
def api_plans():
    """获取定价方案"""
    return jsonify(PLANS)


@app.route("/api/user/plan")
def api_user_plan():
    """获取用户当前套餐"""
    openid = request.headers.get("X-Openid", "")
    if not openid:
        return jsonify({"error": "未登录"}), 401
    return jsonify(get_user_plan_info(openid))


@app.route("/api/user/upgrade", methods=["POST"])
def api_upgrade():
    """手动升级（通过联系开发者，后台手动开通）"""
    openid = request.headers.get("X-Openid", "")
    if not openid:
        return jsonify({"error": "未登录"}), 401
    return jsonify({
        "message": "请联系开发者开通",
        "wechat": "17788593224",
        "tip": "添加微信后发送：升级专业版/升级VIP",
    })


# ----- 历史低点 -----

@app.route("/api/stocks/lows")
def api_history_lows():
    """获取历史低点"""
    code = request.args.get("code", "")
    periods = request.args.get("periods", "3d,7d,1m,3m,1y").split(",")
    if not code:
        return jsonify({"error": "请提供股票代码"}), 400
    lows = get_history_lows(code, periods)
    return jsonify({"code": code, "lows": lows})


# ----- 自选股 -----

@app.route("/api/watchlist", methods=["GET", "POST", "DELETE"])
def api_watchlist():
    """自选股管理"""
    openid = request.headers.get("X-Openid", "")

    if request.method == "GET":
        items = get_watchlist(openid)
        return jsonify({"data": items})

    elif request.method == "POST":
        data = request.get_json() or {}
        stock_code = data.get("code", "")
        stock_name = data.get("name", "")

        # 自选股数量限制（根据套餐）
        plan_info = get_user_plan_info(openid)
        stock_limit = plan_info["stock_limit"]
        items = get_watchlist(openid)
        if len(items) >= stock_limit:
            return jsonify({
                "error": "limit",
                "message": f"{plan_info['plan_name']}最多{stock_limit}只自选股",
                "plan": plan_info,
            }), 403

        result = add_watchlist(
            openid=openid,
            stock_code=stock_code,
            stock_name=stock_name,
            target_price=data.get("target_price"),
            threshold=data.get("threshold", 5.0),
        )
        if "error" in result:
            return jsonify(result), 400
        return jsonify({"data": result, "message": "添加成功"})

    elif request.method == "DELETE":
        data = request.get_json() or {}
        watch_id = data.get("id")
        if not watch_id:
            return jsonify({"error": "请提供自选股ID"}), 400
        ok = delete_watchlist(watch_id, openid)
        if not ok:
            return jsonify({"error": "自选股不存在或无权操作"}), 404
        return jsonify({"message": "删除成功"})


@app.route("/api/watchlist/<int:watch_id>", methods=["PUT"])
def api_update_watchlist(watch_id):
    """更新自选股设置"""
    openid = request.headers.get("X-Openid", "")
    data = request.get_json() or {}
    ok = update_watchlist(watch_id, openid, **data)
    if ok:
        return jsonify({"message": "更新成功"})
    return jsonify({"error": "更新失败"}), 400


# ----- 用户设置 -----

@app.route("/api/user/settings", methods=["GET", "PUT"])
def api_user_settings():
    """用户推送设置"""
    openid = request.headers.get("X-Openid", "")
    user = get_or_create_user(openid)

    if request.method == "GET":
        return jsonify({
            "push_time": user.get("push_time", "08:30"),
            "push_enabled": bool(user.get("push_enabled", 1)),
            "ipo_push_enabled": bool(user.get("ipo_push_enabled", 1)),
            "alert_push_enabled": bool(user.get("alert_push_enabled", 1)),
        })

    elif request.method == "PUT":
        data = request.get_json() or {}
        update_user(openid, **data)
        return jsonify({"message": "设置已更新"})


# ----- 打新 -----

@app.route("/api/ipo/today")
def api_ipo_today():
    """今日新股（2小时缓存）"""
    cached = cache_get("ipo_today")
    if cached:
        return jsonify(cached)
    data = get_ipo_calendar()
    cache_set("ipo_today", data)
    return jsonify(data)


@app.route("/api/bonds/today")
def api_bonds_today():
    """今日可转债（2小时缓存）"""
    cached = cache_get("bonds_today")
    if cached:
        return jsonify(cached)
    data = get_bond_calendar()
    cache_set("bonds_today", data)
    return jsonify(data)


# ----- 趋势分析 -----

@app.route("/api/stocks/trend", methods=["POST"])
def api_stock_trend():
    """获取股票月度趋势（5分钟缓存）"""
    data = request.get_json() or {}
    codes = data.get("codes", [])
    targets = data.get("targets", {})
    if not codes:
        return jsonify({"error": "请提供股票代码"}), 400
    cache_key = "trend_" + "_".join(sorted(codes))
    cached = cache_get(cache_key)
    if cached:
        return jsonify(cached)
    trend = get_trend_data(codes, targets)
    cache_set(cache_key, trend, ttl_seconds=300)
    return jsonify(trend)


# ============================================================
#  定时推送
# ============================================================

def start_scheduler():
    """启动定时推送"""
    import datetime
    import time as time_module
    from models import get_db

    def daily_push():
        while True:
            now = datetime.datetime.now()
            target = now.replace(hour=8, minute=30, second=0, microsecond=0)
            if now >= target:
                target += datetime.timedelta(days=1)
            sleep_sec = (target - now).total_seconds()
            print(f"[调度] 下次推送: {target.strftime('%Y-%m-%d %H:%M')}")
            time_module.sleep(sleep_sec)

            print("[调度] === 开始执行每日推送 ===")
            try:
                conn = get_db()
                users = conn.execute(
                    "SELECT openid FROM users WHERE push_enabled=1"
                ).fetchall()
                conn.close()

                for user in users:
                    try:
                        push_daily_briefing(user["openid"])
                    except Exception as e:
                        print(f"[调度] 推送失败 {user['openid']}: {e}")
                    time_module.sleep(1)  # 避免频率限制

                print(f"[调度] === 推送完成 ({len(users)}人) ===")
            except Exception as e:
                print(f"[调度] 推送异常: {e}")

    t = threading.Thread(target=daily_push, daemon=True)
    t.start()
    print("[调度器] 已启动")


# ============================================================
#  启动
# ============================================================

if __name__ == "__main__":
    print("=" * 50)
    print("  盯盘打新助手 后端启动")
    print(f"  Python: {sys.version}")
    print("=" * 50)

    # 初始化数据库
    init_db()

    # 启动定时调度
    start_scheduler()

    # 启动 Flask
    app.run(host=HOST, port=PORT, debug=DEBUG)
