"""
管理后台蓝图
"""
import csv
import io
from flask import Blueprint, request, session, jsonify, redirect, render_template_string

from models import (
    verify_admin, get_admin_by_id, log_admin_action,
    get_all_users, get_user_detail, ban_user, update_user_note,
    get_dashboard_stats, get_all_watchlist, get_push_logs,
    export_table, get_db, PLANS, activate_plan, log_payment,
    get_payment_history, get_user_plan_info
)
from services.push_service import send_text, build_daily_briefing, push_daily_briefing
from services.data_fetcher import get_ipo_calendar, get_bond_calendar, get_realtime_prices, search_stocks

admin_bp = Blueprint("admin", __name__, url_prefix="/admin", template_folder="admin/templates")


# ============================================================
#  登录装饰器
# ============================================================

def require_admin(f):
    """检查管理员登录"""
    def wrapper(*args, **kwargs):
        if "admin_id" not in session:
            if request.is_json:
                return jsonify({"error": "未登录"}), 401
            return redirect("/admin/login")
        return f(*args, **kwargs)
    wrapper.__name__ = f.__name__
    return wrapper


# ============================================================
#  页面模板
# ============================================================

BASE_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{{title}} - 盯盘打新后台</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#f0f2f5;color:#333}
.header{background:#1a73e8;color:#fff;padding:0 24px;height:56px;display:flex;align-items:center;justify-content:space-between}
.header h1{font-size:18px;font-weight:600}
.header a{color:#fff;text-decoration:none;font-size:14px;opacity:.85}
.header a:hover{opacity:1}
.nav{background:#fff;border-bottom:1px solid #e0e0e0;padding:0 24px;display:flex;gap:0}
.nav a{padding:14px 20px;text-decoration:none;color:#555;font-size:14px;border-bottom:2px solid transparent;transition:.2s}
.nav a:hover{color:#1a73e8;background:#f5f7fa}
.nav a.active{color:#1a73e8;border-bottom-color:#1a73e8}
.content{max-width:1200px;margin:24px auto;padding:0 24px}
.card{background:#fff;border-radius:8px;padding:20px;margin-bottom:16px;box-shadow:0 1px 3px rgba(0,0,0,.08)}
.card-title{font-size:16px;font-weight:600;margin-bottom:16px;color:#333}
.stat-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:12px}
.stat-item{padding:16px;background:#f8f9fa;border-radius:8px;text-align:center}
.stat-num{font-size:28px;font-weight:700;color:#1a73e8}
.stat-label{font-size:13px;color:#666;margin-top:4px}
table{width:100%;border-collapse:collapse;font-size:14px}
th{background:#f5f7fa;padding:10px 12px;text-align:left;font-weight:600;color:#555;border-bottom:2px solid #e0e0e0}
td{padding:10px 12px;border-bottom:1px solid #f0f0f0}
tr:hover{background:#f8f9fa}
.badge{display:inline-block;padding:2px 8px;border-radius:4px;font-size:12px}
.badge-green{background:#e6f7e6;color:#1b8a3d}
.badge-red{background:#fde8e8;color:#da3633}
.badge-blue{background:#e3f0ff;color:#1a73e8}
.pagination{display:flex;gap:8px;align-items:center;justify-content:center;margin-top:20px}
.pagination a,.pagination span{padding:6px 12px;border:1px solid #ddd;border-radius:4px;text-decoration:none;color:#555;font-size:13px}
.pagination a:hover{background:#f0f0f0}
.pagination .current{background:#1a73e8;color:#fff;border-color:#1a73e8}
.search-bar{display:flex;gap:8px;margin-bottom:16px}
.search-bar input{padding:8px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px;flex:1;max-width:300px}
.search-bar button{padding:8px 16px;background:#1a73e8;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:14px}
.btn{display:inline-block;padding:6px 14px;border-radius:6px;text-decoration:none;font-size:13px;cursor:pointer;border:none}
.btn-primary{background:#1a73e8;color:#fff}
.btn-danger{background:#da3633;color:#fff}
.btn-sm{padding:4px 10px;font-size:12px}
.ml-2{margin-left:8px}
.up{color:#da3633}.down{color:#1b8a3d}.steady{color:#999}
.footer{text-align:center;padding:24px;color:#999;font-size:13px}
@media(max-width:768px){.content{padding:0 12px}.stat-grid{grid-template-columns:repeat(2,1fr)}}
</style>
</head>
<body>
<div class="header">
  <h1>📊 盯盘打新 · 管理后台</h1>
  {% if session.admin_id %}
  <a href="/admin/logout">退出登录</a>
  {% endif %}
</div>
{% if session.admin_id %}
<div class="nav">
  <a href="/admin/" class="{{ 'active' if active == 'dashboard' else '' }}">仪表盘</a>
  <a href="/admin/users" class="{{ 'active' if active == 'users' else '' }}">用户管理</a>
  <a href="/admin/watchlist" class="{{ 'active' if active == 'watchlist' else '' }}">自选股</a>
  <a href="/admin/calendar" class="{{ 'active' if active == 'calendar' else '' }}">打新日历</a>
  <a href="/admin/push" class="{{ 'active' if active == 'push' else '' }}">手动推送</a>
  <a href="/admin/payments" class="{{ 'active' if active == 'payments' else '' }}">付费管理</a>
  <a href="/admin/push_logs" class="{{ 'active' if active == 'push_logs' else '' }}">推送日志</a>
  <a href="/admin/export" class="{{ 'active' if active == 'export' else '' }}">数据导出</a>
</div>
{% endif %}
<div class="content">{{content|safe}}</div>
<div class="footer">盯盘打新助手 v1.0 · 管理后台</div>
</body>
</html>"""


def render_page(title, content, active="dashboard"):
    html = BASE_HTML
    html = html.replace("{{title}}", title)
    html = html.replace("{{content|safe}}", content)
    html = html.replace("{{active}}", active)
    admin_id = str(session.get("admin_id", ""))
    html = html.replace("{{session.admin_id}}", admin_id)
    return render_template_string(html)


# ============================================================
#  登录
# ============================================================

@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        login_html = """
<div style="max-width:400px;margin:80px auto">
  <div class="card" style="text-align:center">
    <h2 style="margin-bottom:24px">管理员登录</h2>
    <form method="post" style="text-align:left">
      <div style="margin-bottom:16px">
        <label style="display:block;margin-bottom:6px;font-size:14px;color:#555">用户名</label>
        <input type="text" name="username" required style="width:100%;padding:10px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px">
      </div>
      <div style="margin-bottom:20px">
        <label style="display:block;margin-bottom:6px;font-size:14px;color:#555">密码</label>
        <input type="password" name="password" required style="width:100%;padding:10px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px">
      </div>
      <button type="submit" style="width:100%;padding:12px;background:#1a73e8;color:#fff;border:none;border-radius:6px;font-size:15px;cursor:pointer">登录</button>
    </form>
  </div>
  <div style="text-align:center;margin-top:12px;color:#999;font-size:13px">默认账号: admin / admin123</div>
</div>"""
        return render_page("登录", login_html, "")

    admin = verify_admin(request.form["username"], request.form["password"])
    if admin:
        session["admin_id"] = admin["id"]
        session["admin_name"] = admin["nickname"]
        return redirect("/admin/")
    login_html = login_html.replace("</form>", '<div style="color:#da3633;font-size:13px;margin-top:8px">❌ 用户名或密码错误</div></form>')
    return render_page("登录", login_html, "")


@admin_bp.route("/logout")
def logout():
    session.clear()
    return redirect("/admin/login")


# ============================================================
#  仪表盘
# ============================================================

ADMIN_LOGIN_HTML = """<div style="max-width:400px;margin:80px auto">
  <div class="card" style="text-align:center">
    <h2 style="margin-bottom:24px">管理员登录</h2>
    <form method="post" style="text-align:left">
      <div style="margin-bottom:16px">
        <label style="display:block;margin-bottom:6px;font-size:14px;color:#555">用户名</label>
        <input type="text" name="username" required style="width:100%;padding:10px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px">
      </div>
      <div style="margin-bottom:20px">
        <label style="display:block;margin-bottom:6px;font-size:14px;color:#555">密码</label>
        <input type="password" name="password" required style="width:100%;padding:10px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px">
      </div>
      <button type="submit" style="width:100%;padding:12px;background:#1a73e8;color:#fff;border:none;border-radius:6px;font-size:15px;cursor:pointer">登录</button>
    </form>
  </div>
  <div style="text-align:center;margin-top:12px;color:#999;font-size:13px">默认账号: admin / admin123</div>
</div>"""


@admin_bp.route("/")
@require_admin
def dashboard():
    stats = get_dashboard_stats()
    
    hot_rows = ""
    for s in stats["hot_stocks"]:
        hot_rows += f"<tr><td>{s['stock_name']}</td><td>{s['stock_code']}</td><td>{s['c']}人</td></tr>"
    
    content = f"""
<div class="stat-grid">
  <div class="stat-item"><div class="stat-num">{stats['total_users']}</div><div class="stat-label">总用户</div></div>
  <div class="stat-item"><div class="stat-num">{stats['total_watch']}</div><div class="stat-label">总自选数</div></div>
  <div class="stat-item"><div class="stat-num">{stats['unique_stocks']}</div><div class="stat-label">覆盖股票</div></div>
  <div class="stat-item"><div class="stat-num">{stats['total_push']}</div><div class="stat-label">总推送</div></div>
  <div class="stat-item"><div class="stat-num" style="color:{'#da3633' if stats['banned_users'] > 0 else '#1a73e8'}">{stats['banned_users']}</div><div class="stat-label">已封禁</div></div>
  <div class="stat-item"><div class="stat-num">{stats['active_today']}</div><div class="stat-label">今日推送</div></div>
</div>

<div class="card" style="margin-top:20px">
  <div class="card-title">🔥 热门自选股 TOP 10</div>
  <table><thead><tr><th>股票</th><th>代码</th><th>关注人数</th></tr></thead><tbody>{hot_rows}</tbody></table>
</div>"""
    return render_page("仪表盘", content, "dashboard")


# ============================================================
#  用户管理
# ============================================================

@admin_bp.route("/users")
@require_admin
def users():
    page = int(request.args.get("page", 1))
    search = request.args.get("search", "")
    data = get_all_users(page=page, search=search)
    
    rows = ""
    for u in data["users"]:
        badge_style = "badge-red" if u.get("banned") else "badge-green"
        badge_text = "已封禁" if u.get("banned") else "正常"
        rows += f"""<tr>
          <td style="font-size:12px;max-width:120px;overflow:hidden;text-overflow:ellipsis">{u['openid'][:20]}...</td>
          <td>{u.get('nickname', '--')}</td>
          <td>{u.get('created_at', '--')[:10]}</td>
          <td><span class="badge {badge_style}">{badge_text}</span></td>
          <td>
            <a href="/admin/users/{u['openid']}" class="btn btn-primary btn-sm">详情</a>
            <form method="post" action="/admin/users/toggle_ban" style="display:inline">
              <input type="hidden" name="openid" value="{u['openid']}">
              <input type="hidden" name="banned" value="{'0' if u.get('banned') else '1'}">
              <button class="btn {'btn-danger' if not u.get('banned') else 'btn-primary'} btn-sm ml-2">{'封禁' if not u.get('banned') else '解封'}</button>
            </form>
          </td>
        </tr>"""
    
    total_pages = max(1, (data["total"] + data["per_page"] - 1) // data["per_page"])
    pagination = _pagination_html(page, total_pages, f"/admin/users?search={search}&page=")
    
    content = f"""
<div class="card">
  <div class="card-title">👥 用户列表 <span style="font-weight:400;color:#999;font-size:13px">共 {data['total']} 人</span></div>
  <div class="search-bar">
    <form method="get" style="display:flex;gap:8px;width:100%">
      <input type="text" name="search" placeholder="搜索 openid / 昵称..." value="{search}">
      <button type="submit">搜索</button>
    </form>
  </div>
  <table><thead><tr><th>OpenID</th><th>昵称</th><th>注册时间</th><th>状态</th><th>操作</th></tr></thead><tbody>{rows}</tbody></table>
  {pagination}
</div>"""
    return render_page("用户管理", content, "users")


@admin_bp.route("/users/toggle_ban", methods=["POST"])
def toggle_ban():
    openid = request.form.get("openid", "")
    banned = request.form.get("banned", "1") == "1"
    ban_user(openid, banned)
    log_admin_action(session["admin_id"], "toggle_ban", openid, f"{'封禁' if banned else '解封'}")
    return redirect(request.referrer or "/admin/users")


@admin_bp.route("/users/<openid>")
@require_admin
def user_detail(openid):
    user = get_user_detail(openid)
    if not user:
        return render_page("用户不存在", '<div class="card"><p style="color:#999">用户不存在</p></div>', "users")
    
    watch_rows = ""
    for w in user["watchlist"]:
        pc = w.get("change_pct")
        cls = "up" if pc and pc > 0 else ("down" if pc and pc < 0 else "steady")
        target = f"<br><small>目标: {w['target_price']}</small>" if w.get("target_price") else ""
        watch_rows += f"<tr><td>{w['stock_name']}</td><td>{w['stock_code']}</td><td class='{cls}'>{w.get('price', '--') or '--'}</td><td class='{cls}'>{f'{pc:+.2f}%' if pc else '--'}</td><td>{target}</td></tr>"
    
    push_rows = ""
    for p in user.get("push_logs", []):
        push_rows += f"<tr><td>{p['pushed_at']}</td><td><span class='badge badge-blue'>{p['type']}</span></td><td style='font-size:12px;max-width:300px;overflow:hidden'>{p.get('title', '')}</td></tr>"
    
    badge = '<span class="badge badge-red">已封禁</span>' if user.get("banned") else '<span class="badge badge-green">正常</span>'
    
    content = f"""
<div class="card">
  <div class="card-title">用户详情 <span style="font-weight:400;color:#999;font-size:13px">{user['openid'][:20]}...</span></div>
  <table>
    <tr><td style="width:100px;font-weight:600">状态</td><td>{badge}</td></tr>
    <tr><td style="font-weight:600">OpenID</td><td style="font-size:12px">{user['openid']}</td></tr>
    <tr><td style="font-weight:600">昵称</td><td>{user.get('nickname', '--')}</td></tr>
    <tr><td style="font-weight:600">手机号</td><td>{user.get('phone', '未绑定')}</td></tr>
    <tr><td style="font-weight:600">注册时间</td><td>{user.get('created_at', '--')}</td></tr>
    <tr><td style="font-weight:600">推送设置</td><td>{'<span class="badge badge-green">已开启</span>' if user.get('push_enabled') else '<span class="badge badge-red">已关闭</span>'} 定时: {user.get('push_time', '08:30')}</td></tr>
    <tr><td style="font-weight:600">备注</td><td>{user.get('note', '')}<br>
      <form method="post" action="/admin/users/note" style="margin-top:4px">
        <input type="hidden" name="openid" value="{user['openid']}">
        <input type="text" name="note" placeholder="添加备注..." style="padding:4px 8px;border:1px solid #ddd;border-radius:4px;font-size:13px">
        <button class="btn btn-primary btn-sm">保存</button>
      </form>
    </td></tr>
  </table>
</div>

<div class="card">
  <div class="card-title">📈 自选股 ({len(user['watchlist'])})</div>
  <table><thead><tr><th>名称</th><th>代码</th><th>现价</th><th>涨幅</th><th>目标</th></tr></thead><tbody>{watch_rows}</tbody></table>
</div>

<div class="card">
  <div class="card-title">📨 推送记录 ({len(user.get('push_logs', []))})</div>
  <table><thead><tr><th>时间</th><th>类型</th><th>内容</th></tr></thead><tbody>{push_rows}</tbody></table>
</div>"""
    return render_page("用户详情", content, "users")


@admin_bp.route("/users/note", methods=["POST"])
def set_user_note():
    openid = request.form.get("openid", "")
    note = request.form.get("note", "")
    update_user_note(openid, note)
    return redirect(f"/admin/users/{openid}")


# ============================================================
#  自选股列表
# ============================================================

@admin_bp.route("/watchlist")
@require_admin
def watchlist():
    page = int(request.args.get("page", 1))
    search = request.args.get("search", "")
    data = get_all_watchlist(page=page, search=search)
    
    rows = ""
    for w in data["items"]:
        pc = w.get("change_pct")
        cls = "up" if pc and pc > 0 else ("down" if pc and pc < 0 else "steady")
        target = f"目标: {w['target_price']}" if w.get("target_price") else "--"
        rows += f"<tr><td>{w['stock_name']}</td><td>{w['stock_code']}</td><td class='{cls}'>{w.get('price', '--') or '--'}</td><td class='{cls}'>{f'{pc:+.2f}%' if pc else '--'}</td><td>{target}</td><td style='font-size:12px;max-width:80px;overflow:hidden'>{w.get('openid','')[:12]}...</td></tr>"
    
    total_pages = max(1, (data["total"] + data["per_page"] - 1) // data["per_page"])
    pagination = _pagination_html(page, total_pages, f"/admin/watchlist?search={search}&page=")
    
    content = f"""
<div class="card">
  <div class="card-title">📋 所有用户自选股 <span style="font-weight:400;color:#999;font-size:13px">共 {data['total']} 条</span></div>
  <div class="search-bar">
    <form method="get" style="display:flex;gap:8px;width:100%">
      <input type="text" name="search" placeholder="搜索股票/代码/用户..." value="{search}">
      <button type="submit">搜索</button>
    </form>
  </div>
  <table><thead><tr><th>名称</th><th>代码</th><th>现价</th><th>涨幅</th><th>目标价</th><th>用户</th></tr></thead><tbody>{rows}</tbody></table>
  {pagination}
</div>"""
    return render_page("自选股管理", content, "watchlist")


# ============================================================
#  推送日志
# ============================================================

@admin_bp.route("/push_logs")
@require_admin
def push_logs():
    page = int(request.args.get("page", 1))
    data = get_push_logs(page=page)
    
    rows = ""
    for l in data["logs"]:
        rows += f"<tr><td style='font-size:12px'>{l['pushed_at']}</td><td><span class='badge badge-blue'>{l['type']}</span></td><td style='font-size:12px;max-width:80px;overflow:hidden'>{l.get('openid','')[:12]}...</td><td>{l.get('title','')}</td></tr>"
    
    total_pages = max(1, (data["total"] + data["per_page"] - 1) // data["per_page"])
    pagination = _pagination_html(page, total_pages, "/admin/push_logs?page=")
    
    content = f"""
<div class="card">
  <div class="card-title">📨 推送日志 <span style="font-weight:400;color:#999;font-size:13px">共 {data['total']} 条</span></div>
  <table><thead><tr><th>时间</th><th>类型</th><th>用户</th><th>标题</th></tr></thead><tbody>{rows}</tbody></table>
  {pagination}
</div>"""
    return render_page("推送日志", content, "push_logs")


# ============================================================
#  数据导出
# ============================================================

@admin_bp.route("/export")
@require_admin
def export_page():
    content = """
<div class="card">
  <div class="card-title">📤 数据导出</div>
  <p style="color:#666;margin-bottom:16px">点击下载 CSV 格式数据，可用 Excel/WPS 打开</p>
  <div style="display:flex;gap:12px;flex-wrap:wrap">
    <a href="/admin/export/csv/users" class="btn btn-primary" style="padding:10px 24px">👥 导出用户数据</a>
    <a href="/admin/export/csv/watchlist" class="btn btn-primary" style="padding:10px 24px">📋 导出自选股数据</a>
    <a href="/admin/export/csv/push_logs" class="btn btn-primary" style="padding:10px 24px">📨 导出推送日志</a>
  </div>
</div>"""
    return render_page("数据导出", content, "export")


@admin_bp.route("/export/csv/<table>")
@require_admin
def export_csv(table):
    allowed = {"users", "watchlist", "push_logs", "stocks_cache", "ipo_cache", "admin_logs"}
    if table not in allowed:
        return "无效的表名", 400
    
    data = export_table(table)
    if not data:
        return "暂无数据", 404
    
    si = io.StringIO()
    writer = csv.writer(si)
    writer.writerow(data[0].keys())
    for row in data:
        writer.writerow(row.values())
    
    output = si.getvalue()
    from flask import Response
    return Response(
        output,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment;filename={table}_{__import__('datetime').datetime.now().strftime('%Y%m%d')}.csv"}
    )


# ============================================================
#  打新日历管理
# ============================================================

@admin_bp.route("/calendar")
@require_admin
def calendar():
    ipo = get_ipo_calendar()
    bonds = get_bond_calendar()

    def render_items(items, label):
        if not items:
            return f"<tr><td colspan='4' style='color:#999;text-align:center'>暂无{label}</td></tr>"
        rows = ""
        for item in items:
            t = "新股" if item.get("type") == "stock" else ("可转债" if item.get("type") == "bond" else item.get("type",""))
            price = item.get("price", "") or ""
            market = item.get("market", "") or ""
            listing = item.get("listing_date", "") or ""
            rows += f"<tr><td>{item['name']}</td><td>{item['code']}</td><td><span class='badge badge-blue'>{t}</span></td><td>{price}</td><td>{market}</td><td>{listing}</td><td>{item.get('apply_date','')}</td></tr>"
        return rows

    today_rows = render_items(ipo.get("today", []) + bonds.get("today", []), "今日")
    upcoming_rows = render_items(ipo.get("upcoming", []) + bonds.get("upcoming", []), "即将")
    listing_rows = render_items(ipo.get("listing", []), "上市")

    content = f"""
<div class="card">
  <div class="card-title">🎯 今日可申购</div>
  <table><thead><tr><th>名称</th><th>代码</th><th>类型</th><th>价格</th><th>市场</th><th>上市日</th><th>申购日</th></tr></thead><tbody>{today_rows}</tbody></table>
</div>
<div class="card">
  <div class="card-title">📅 即将申购</div>
  <table><thead><tr><th>名称</th><th>代码</th><th>类型</th><th>价格</th><th>市场</th><th>上市日</th><th>申购日</th></tr></thead><tbody>{upcoming_rows}</tbody></table>
</div>
<div class="card">
  <div class="card-title">📈 即将上市</div>
  <table><thead><tr><th>名称</th><th>代码</th><th>类型</th><th>价格</th><th>市场</th><th>上市日</th><th>申购日</th></tr></thead><tbody>{listing_rows}</tbody></table>
  <form method="post" action="/admin/calendar/refresh" style="margin-top:12px">
    <button class="btn btn-primary">🔄 刷新数据</button>
  </form>
</div>"""
    return render_page("打新日历", content, "calendar")


@admin_bp.route("/calendar/refresh", methods=["POST"])
@require_admin
def refresh_calendar():
    from services.cache import clear_key as cache_clear
    cache_clear("ipo_today")
    cache_clear("bonds_today")
    log_admin_action(session["admin_id"], "refresh_calendar", "", "刷新打新缓存")
    return redirect("/admin/calendar")


# ============================================================
#  手动推送
# ============================================================

@admin_bp.route("/push", methods=["GET", "POST"])
@require_admin
def push():
    if request.method == "POST":
        msg = request.form.get("message", "")
        scope = request.form.get("scope", "single")
        target_openid = request.form.get("openid", "")
        
        if not msg:
            return redirect("/admin/push")
        
        if scope == "single" and target_openid:
            ok = send_text(target_openid, msg)
            log_admin_action(session["admin_id"], "push_single", target_openid[:12], msg[:50])
            alert = f"<div style='padding:12px;background:{'#e6f7e6;color:#1b8a3d' if ok else '#fde8e8;color:#da3633'};border-radius:6px;margin-bottom:12px'>{'✅ 推送成功' if ok else '❌ 推送失败'}</div>"
        elif scope == "all":
            conn = get_db()
            users = conn.execute("SELECT openid FROM users WHERE push_enabled=1").fetchall()
            conn.close()
            success = 0
            failed = 0
            for u in users:
                try:
                    if send_text(u["openid"], msg):
                        success += 1
                    else:
                        failed += 1
                except:
                    failed += 1
            log_admin_action(session["admin_id"], "push_all", f"群发{len(users)}人", msg[:50])
            alert = f"<div style='padding:12px;background:#e3f0ff;color:#1a73e8;border-radius:6px;margin-bottom:12px'>📨 已推送 {len(users)} 人（成功 {success}，失败 {failed}）</div>"
        else:
            alert = ""
        
        content = f"""
<div class="card">{alert}
  <div class="card-title">📨 手动推送消息</div>
  <form method="post" style="max-width:600px">
    <div style="margin-bottom:12px">
      <label style="display:block;margin-bottom:6px;font-size:14px;color:#555">推送范围</label>
      <select name="scope" style="padding:8px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px" onchange="document.getElementById('openid-field').style.display=this.value=='single'?'block':'none'">
        <option value="single" {'selected' if scope=='single' else ''}>推送给指定用户</option>
        <option value="all" {'selected' if scope=='all' else ''}>推送给所有用户</option>
      </select>
    </div>
    <div id="openid-field" style="margin-bottom:12px">
      <label style="display:block;margin-bottom:6px;font-size:14px;color:#555">用户 OpenID</label>
      <input type="text" name="openid" style="width:100%;padding:8px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px" placeholder="输入用户 OpenID..." value="{target_openid}">
    </div>
    <div style="margin-bottom:16px">
      <label style="display:block;margin-bottom:6px;font-size:14px;color:#555">推送内容</label>
      <textarea name="message" rows="5" style="width:100%;padding:8px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px;resize:vertical">{msg}</textarea>
    </div>
    <button class="btn btn-primary" style="padding:10px 24px">发送推送</button>
    <a href="/admin/push" style="margin-left:8px;color:#999;font-size:13px">清空</a>
  </form>
</div>"""
        return render_page("手动推送", content, "push")

    content = """
<div class="card">
  <div class="card-title">📨 手动推送消息</div>
  <p style="color:#666;margin-bottom:16px;font-size:14px">输入消息内容，推送给指定用户或全部用户</p>
  <form method="post" style="max-width:600px">
    <div style="margin-bottom:12px">
      <label style="display:block;margin-bottom:6px;font-size:14px;color:#555">推送范围</label>
      <select name="scope" id="scope-select" style="padding:8px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px" onchange="document.getElementById('openid-field').style.display=this.value=='single'?'block':'none'">
        <option value="single">推送给指定用户</option>
        <option value="all">推送给所有用户</option>
      </select>
    </div>
    <div id="openid-field" style="margin-bottom:12px">
      <label style="display:block;margin-bottom:6px;font-size:14px;color:#555">用户 OpenID</label>
      <input type="text" name="openid" style="width:100%;padding:8px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px" placeholder="输入用户 OpenID...">
    </div>
    <div style="margin-bottom:16px">
      <label style="display:block;margin-bottom:6px;font-size:14px;color:#555">推送内容</label>
      <textarea name="message" rows="5" style="width:100%;padding:8px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px;resize:vertical" placeholder="输入要推送的消息内容..."></textarea>
    </div>
    <button class="btn btn-primary" style="padding:10px 24px">发送推送</button>
  </form>
</div>

<div class="card">
  <div class="card-title">⚡ 快捷推送</div>
  <form method="post" style="max-width:600px">
    <input type="hidden" name="scope" value="single">
    <div style="margin-bottom:12px">
      <label style="display:block;margin-bottom:6px;font-size:14px;color:#555">用户 OpenID</label>
      <input type="text" name="openid" style="width:100%;padding:8px 12px;border:1px solid #ddd;border-radius:6px;font-size:14px" placeholder="输入用户 OpenID...">
    </div>
    <div style="margin-bottom:12px">
      <button type="submit" name="message" value="💡 回复"帮助"查看更多功能" class="btn btn-primary btn-sm">发送"帮助"提示</button>
      <button type="submit" name="message" value="🌤 今日盯盘简报已生成，请在公众号中查看。💡 回复"简报"获取详情" class="btn btn-primary btn-sm ml-2">发送今日简报</button>
    </div>
  </form>
</div>"""
    return render_page("手动推送", content, "push")


# ============================================================
#  热门股票详情
# ============================================================

@admin_bp.route("/stock/<code>")
@require_admin
def stock_detail(code):
    conn = get_db()
    total = conn.execute(
        "SELECT COUNT(*) as c FROM watchlist WHERE stock_code=?", (code,)
    ).fetchone()["c"]
    
    users = conn.execute(
        "SELECT w.*, u.openid, u.nickname, s.price, s.change_pct FROM watchlist w "
        "JOIN users u ON u.id = w.user_id "
        "LEFT JOIN stocks_cache s ON s.code = w.stock_code "
        "WHERE w.stock_code=? ORDER BY w.added_at", (code,)
    ).fetchall()
    conn.close()
    
    # 获取该股票名称
    name = users[0]["stock_name"] if users else code
    
    rows = ""
    for u in users:
        pc = u.get("change_pct")
        cls = "up" if pc and pc > 0 else ("down" if pc and pc < 0 else "steady")
        target = f"目标: {u['target_price']}" if u.get("target_price") else "--"
        rows += f"<tr><td style='font-size:12px'>{u['openid'][:16]}...</td><td>{u.get('nickname','--')}</td><td class='{cls}'>{u.get('price','--') or '--'}</td><td class='{cls}'>{f'{pc:+.2f}%' if pc else '--'}</td><td>{target}</td></tr>"
    
    # 获取实时行情
    prices = get_realtime_prices([code])
    price_str = ""
    if prices:
        p = prices[0]
        pc = p.get("change_pct")
        cls = "up" if pc and pc > 0 else ("down" if pc and pc < 0 else "steady")
        price_str = f"现价: <span class='{cls}'>{p['price']} ({pc:+.2f}%)</span>"
    
    content = f"""
<div class="card">
  <div class="card-title">📈 {name} ({code}) {price_str}</div>
  <p style="color:#666;margin-bottom:12px">被 {total} 个用户关注</p>
  <table><thead><tr><th>用户</th><th>昵称</th><th>现价</th><th>涨幅</th><th>目标价</th></tr></thead><tbody>{rows}</tbody></table>
  <form method="post" action="/admin/watchlist/batch_delete" style="margin-top:12px" onsubmit="return confirm('确定删除所有用户对该股票的关注？')">
    <input type="hidden" name="stock_code" value="{code}">
    <button class="btn btn-danger btn-sm">🗑 清理此股票的所有自选记录</button>
  </form>
</div>"""
    return render_page("股票详情", content)


# ============================================================
#  批量操作
# ============================================================

@admin_bp.route("/watchlist/batch_delete", methods=["POST"])
@require_admin
def batch_delete_watchlist():
    stock_code = request.form.get("stock_code", "")
    if stock_code:
        conn = get_db()
        conn.execute("DELETE FROM watchlist WHERE stock_code=?", (stock_code,))
        conn.commit()
        affected = conn.execute("SELECT changes() as c").fetchone()["c"]
        conn.close()
        log_admin_action(session["admin_id"], "batch_del_stock", stock_code, f"删除{affected}条")
    return redirect("/admin/watchlist")


# ============================================================
#  付费管理
# ============================================================

@admin_bp.route("/payments", methods=["GET", "POST"])
@require_admin
def payments():
    if request.method == "POST":
        openid = request.form.get("openid", "")
        plan = request.form.get("plan", "pro")
        months = int(request.form.get("months", 1))
        
        if request.form.get("action") == "activate":
            ok = activate_plan(openid, plan, months)
            amount = PLANS[plan].get("price_monthly", 0) * months
            if ok:
                log_payment(openid, plan, amount, months, 
                          method="admin", remark=f"管理员手动开通")
                log_admin_action(session["admin_id"], "upgrade", openid[:12], 
                                f"{PLANS[plan]['name']} {months}月")
                return redirect("/admin/payments?msg=开通成功")
        
        if request.form.get("action") == "downgrade":
            conn = get_db()
            conn.execute("UPDATE users SET vip_level='free', stock_limit=10 WHERE openid=?", (openid,))
            conn.commit()
            conn.close()
            log_admin_action(session["admin_id"], "downgrade", openid[:12], "降级为免费版")
            return redirect("/admin/payments?msg=已降级")
    
    msg = request.args.get("msg", "")
    alert = f'<div style="padding:12px;background:#e6f7e6;color:#1b8a3d;border-radius:6px;margin-bottom:12px">{msg}</div>' if msg else ""
    
    # 获取所有用户的套餐信息
    page = int(request.args.get("page", 1))
    users_data = get_all_users(page=page, per_page=50)
    
    rows = ""
    for u in users_data["users"]:
        level = u.get("vip_level", "free")
        badge = {"free": '<span class="badge" style="background:#f0f0f0;color:#999">免费</span>',
                 "pro": '<span class="badge badge-blue">专业版</span>',
                 "vip": '<span class="badge" style="background:#ffd700;color:#333">VIP</span>'}.get(level, "")
        expiry = u.get("vip_expiry", "")
        if expiry:
            expiry = expiry[:10]
        
        rows += f"""<tr>
          <td style='font-size:12px;max-width:100px;overflow:hidden'>{u['openid'][:16]}...</td>
          <td>{badge}</td>
          <td style='font-size:12px'>{expiry}</td>
          <td>
            <form method="post" style="display:inline-flex;gap:4px;flex-wrap:wrap">
              <input type="hidden" name="openid" value="{u['openid']}">
              <input type="hidden" name="action" value="activate">
              <select name="plan" style="padding:2px 4px;font-size:12px;border:1px solid #ddd">
                <option value="pro">专业版</option>
                <option value="vip">VIP</option>
              </select>
              <select name="months" style="padding:2px 4px;font-size:12px;border:1px solid #ddd">
                <option value="1">1月</option>
                <option value="3">3月</option>
                <option value="12">12月</option>
              </select>
              <button class="btn btn-primary btn-sm">开通</button>
            </form>
            <form method="post" style="display:inline">
              <input type="hidden" name="openid" value="{u['openid']}">
              <input type="hidden" name="action" value="downgrade">
              <button class="btn btn-danger btn-sm" onclick="return confirm('降级为免费版？')">降级</button>
            </form>
          </td>
        </tr>"""
    
    # 定价方案
    plan_cards = ""
    for key, p in PLANS.items():
        if key == "free": continue
        plan_cards += f"""
<div class="card" style="flex:1;min-width:200px">
  <div style="font-size:16px;font-weight:600;color:#1a73e8">{p['name']}</div>
  <div style="font-size:24px;font-weight:700;margin:8px 0">¥{p['price_monthly']}<span style="font-size:14px;font-weight:400;color:#999">/月</span></div>
  <div style="color:#666;font-size:13px">季付 ¥{p.get('quarterly','')} / 年付 ¥{p.get('yearly','')}</div>
  <div style="margin-top:8px;font-size:13px;color:#666">
    {"· " + f"<br>· ".join(p['features'])}
  </div>
</div>"""
    
    # 付费记录
    pay_data = get_payment_history(page=1, per_page=20)
    pay_rows = ""
    for r in pay_data["records"]:
        badge = {"pro": '<span class="badge badge-blue">专业版</span>',
                 "vip": '<span class="badge" style="background:#ffd700;color:#333">VIP</span>'}.get(r.get("plan"), "")
        pay_rows += f"<tr><td style='font-size:12px'>{r['paid_at'][:16]}</td><td>{r['openid'][:16]}...</td><td>{badge}</td><td>¥{r['amount']}</td><td>{r['months']}月</td></tr>"
    
    content = f"""
{alert}

<div class="card">
  <div class="card-title">💰 定价方案</div>
  <div class="stat-grid" style="grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:16px">
  {plan_cards}
  </div>
</div>

<div class="card">
  <div class="card-title">👥 用户套餐管理</div>
  <p style="font-size:13px;color:#666;margin-bottom:12px">点击"开通"手动为指定用户激活套餐，输入金额后自动计算到期时间</p>
  <table><thead><tr><th>用户</th><th>当前套餐</th><th>到期时间</th><th>操作</th></tr></thead><tbody>{rows}</tbody></table>
</div>

<div class="card">
  <div class="card-title">🧾 付费记录</div>
  <table><thead><tr><th>时间</th><th>用户</th><th>套餐</th><th>金额</th><th>时长</th></tr></thead><tbody>{pay_rows or '<tr><td colspan="5" style="text-align:center;color:#999">暂无付费记录</td></tr>'}</tbody></table>
</div>"""
    return render_page("付费管理", content, "payments")


# ============================================================
#  分页工具
# ============================================================

def _pagination_html(current: int, total: int, base_url: str) -> str:
    if total <= 1:
        return ""
    parts = []
    if current > 1:
        parts.append(f'<a href="{base_url}{current-1}">‹ 上一页</a>')
    
    start = max(1, current - 2)
    end = min(total, current + 2)
    if start > 1:
        parts.append(f'<a href="{base_url}1">1</a>')
        if start > 2:
            parts.append('<span>...</span>')
    
    for p in range(start, end + 1):
        if p == current:
            parts.append(f'<span class="current">{p}</span>')
        else:
            parts.append(f'<a href="{base_url}{p}">{p}</a>')
    
    if end < total:
        if end < total - 1:
            parts.append('<span>...</span>')
        parts.append(f'<a href="{base_url}{total}">{total}</a>')
    
    if current < total:
        parts.append(f'<a href="{base_url}{current+1}">下一页 ›</a>')
    
    return f'<div class="pagination">{"".join(parts)}</div>'
