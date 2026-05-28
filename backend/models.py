"""
数据库模型 — SQLite
"""
import sqlite3
import os
from datetime import datetime
from config import DB_PATH


def get_db():
    """获取数据库连接"""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """初始化数据库表"""
    conn = get_db()
    c = conn.cursor()

    c.executescript("""
        -- 管理员表
        CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            nickname TEXT DEFAULT '',
            created_at DATETIME DEFAULT (datetime('now', 'localtime')),
            last_login_at DATETIME
        );

        -- 用户操作日志
        CREATE TABLE IF NOT EXISTS admin_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER,
            action TEXT NOT NULL,
            target TEXT DEFAULT '',
            detail TEXT DEFAULT '',
            created_at DATETIME DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (admin_id) REFERENCES admins(id)
        );

        -- 用户表
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            openid TEXT UNIQUE NOT NULL,
            nickname TEXT DEFAULT '',
            avatar_url TEXT DEFAULT '',
            created_at DATETIME DEFAULT (datetime('now', 'localtime')),
            push_time TEXT DEFAULT '08:30',
            push_enabled INTEGER DEFAULT 1,
            ipo_push_enabled INTEGER DEFAULT 1,
            alert_push_enabled INTEGER DEFAULT 1,
            last_push_at DATETIME
        );

        -- 自选股表
        CREATE TABLE IF NOT EXISTS watchlist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            stock_code TEXT NOT NULL,
            stock_name TEXT NOT NULL,
            target_price REAL,
            alert_threshold REAL DEFAULT 5.0,
            alert_enabled INTEGER DEFAULT 1,
            last_alert_price REAL,
            last_alert_at DATETIME,
            added_at DATETIME DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
            UNIQUE(user_id, stock_code)
        );

        -- 推送日志
        CREATE TABLE IF NOT EXISTS push_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            type TEXT NOT NULL,
            title TEXT DEFAULT '',
            content TEXT DEFAULT '',
            pushed_at DATETIME DEFAULT (datetime('now', 'localtime')),
            status TEXT DEFAULT 'sent',
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        -- 股票缓存表
        CREATE TABLE IF NOT EXISTS stocks_cache (
            code TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            price REAL,
            change_pct REAL,
            updated_at DATETIME DEFAULT (datetime('now', 'localtime'))
        );

        -- 新股缓存
        CREATE TABLE IF NOT EXISTS ipo_cache (
            code TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            apply_date TEXT,
            listing_date TEXT,
            issue_price REAL,
            market TEXT,
            type TEXT DEFAULT 'stock',
            cached_at DATETIME DEFAULT (datetime('now', 'localtime'))
        );
    """)

    conn.commit()

    # 安全添加列（如果不存在）
    for col in [
        ("banned", "INTEGER DEFAULT 0"),
        ("note", "TEXT DEFAULT ''"),
        ("phone", "TEXT DEFAULT ''"),
        ("vip_level", "TEXT DEFAULT 'free'"),
        ("vip_expiry", "DATETIME"),
        ("stock_limit", "INTEGER DEFAULT 10"),
    ]:
        try:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col[0]} {col[1]}")
        except sqlite3.OperationalError:
            pass

    # 付费记录表
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            openid TEXT NOT NULL,
            plan TEXT NOT NULL,
            amount REAL NOT NULL,
            months INTEGER NOT NULL,
            method TEXT DEFAULT 'wechat',
            status TEXT DEFAULT 'completed',
            remark TEXT DEFAULT '',
            paid_at DATETIME DEFAULT (datetime('now', 'localtime')),
            expire_at DATETIME,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
    """)

    # 创建默认管理员
    try:
        conn.execute(
            "INSERT OR IGNORE INTO admins (username, password_hash, nickname) VALUES (?, ?, ?)",
            ("admin", "admin123", "超级管理员")
        )
        conn.commit()
    except sqlite3.OperationalError:
        pass

    conn.close()
    print(f"[DB] 数据库初始化完成: {DB_PATH}")


# ============================================================
#  用户操作
# ============================================================

def get_or_create_user(openid: str) -> dict:
    """获取或创建用户"""
    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE openid = ?", (openid,)
    ).fetchone()
    if not user:
        conn.execute(
            "INSERT INTO users (openid) VALUES (?)", (openid,)
        )
        conn.commit()
        user = conn.execute(
            "SELECT * FROM users WHERE openid = ?", (openid,)
        ).fetchone()
    conn.close()
    return dict(user)


def update_user(openid: str, **kwargs):
    """更新用户设置"""
    fields = []
    values = []
    for k, v in kwargs.items():
        fields.append(f"{k} = ?")
        values.append(v)
    if not fields:
        return
    values.append(openid)
    conn = get_db()
    conn.execute(
        f"UPDATE users SET {', '.join(fields)} WHERE openid = ?",
        values
    )
    conn.commit()
    conn.close()


# ============================================================
#  自选股操作
# ============================================================

def add_watchlist(openid: str, stock_code: str, stock_name: str,
                  target_price: float = None, threshold: float = 5.0) -> dict:
    """添加自选股"""
    conn = get_db()
    try:
        conn.execute("""
            INSERT INTO watchlist (user_id, stock_code, stock_name,
                                   target_price, alert_threshold)
            VALUES ((SELECT id FROM users WHERE openid = ?), ?, ?, ?, ?)
        """, (openid, stock_code, stock_name, target_price, threshold))
        conn.commit()
        row = conn.execute("""
            SELECT * FROM watchlist
            WHERE user_id = (SELECT id FROM users WHERE openid = ?)
            AND stock_code = ?
        """, (openid, stock_code)).fetchone()
        conn.close()
        return dict(row) if row else {}
    except sqlite3.IntegrityError:
        conn.close()
        return {"error": "已存在该自选股"}


def get_watchlist(openid: str) -> list:
    """获取用户自选股列表"""
    conn = get_db()
    rows = conn.execute("""
        SELECT w.*, s.price, s.change_pct
        FROM watchlist w
        LEFT JOIN stocks_cache s ON s.code = w.stock_code
        WHERE w.user_id = (SELECT id FROM users WHERE openid = ?)
        ORDER BY w.added_at
    """, (openid,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_watchlist(watch_id: int, openid: str) -> bool:
    """删除自选股"""
    conn = get_db()
    c = conn.execute("""
        DELETE FROM watchlist
        WHERE id = ? AND user_id = (SELECT id FROM users WHERE openid = ?)
    """, (watch_id, openid))
    deleted = c.rowcount > 0
    conn.commit()
    conn.close()
    return deleted


def update_watchlist(watch_id: int, openid: str, **kwargs) -> bool:
    """更新自选股设置（目标价、阈值等）"""
    fields = []
    values = []
    for k, v in kwargs.items():
        if k in ("target_price", "alert_threshold", "alert_enabled"):
            fields.append(f"{k} = ?")
            values.append(v)
    if not fields:
        return False
    values.extend([watch_id, openid])
    conn = get_db()
    c = conn.execute(f"""
        UPDATE watchlist SET {', '.join(fields)}
        WHERE id = ? AND user_id = (SELECT id FROM users WHERE openid = ?)
    """, values)
    updated = c.rowcount > 0
    conn.commit()
    conn.close()
    return updated


# ============================================================
#  推送日志
# ============================================================

def log_push(user_id: int, push_type: str, title: str = "", content: str = ""):
    """记录推送"""
    conn = get_db()
    conn.execute("""
        INSERT INTO push_logs (user_id, type, title, content)
        VALUES (?, ?, ?, ?)
    """, (user_id, push_type, title, content))
    conn.commit()
    conn.close()


# ============================================================
#  股票缓存
# ============================================================

def update_stock_cache(code: str, name: str, price: float, change_pct: float):
    """更新股票缓存"""
    conn = get_db()
    conn.execute("""
        INSERT INTO stocks_cache (code, name, price, change_pct)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(code) DO UPDATE SET
            name = excluded.name,
            price = excluded.price,
            change_pct = excluded.change_pct,
            updated_at = datetime('now', 'localtime')
    """, (code, name, price, change_pct))
    conn.commit()
    conn.close()


# ============================================================
#  管理员操作
# ============================================================

def verify_admin(username: str, password: str) -> bool:
    """验证管理员（简单明文校验）"""
    conn = get_db()
    admin = conn.execute(
        "SELECT * FROM admins WHERE username = ? AND password_hash = ?",
        (username, password)
    ).fetchone()
    if admin:
        conn.execute(
            "UPDATE admins SET last_login_at = datetime('now','localtime') WHERE id = ?",
            (admin["id"],)
        )
        conn.commit()
        conn.close()
        return dict(admin)
    conn.close()
    return None


def get_admin_by_id(admin_id: int) -> dict:
    """获取管理员信息"""
    conn = get_db()
    admin = conn.execute("SELECT * FROM admins WHERE id = ?", (admin_id,)).fetchone()
    conn.close()
    return dict(admin) if admin else None


def log_admin_action(admin_id: int, action: str, target: str = "", detail: str = ""):
    """记录管理员操作"""
    conn = get_db()
    conn.execute(
        "INSERT INTO admin_logs (admin_id, action, target, detail) VALUES (?, ?, ?, ?)",
        (admin_id, action, target, detail)
    )
    conn.commit()
    conn.close()


def get_all_users(page=1, per_page=20, search="") -> dict:
    """获取用户列表（分页）"""
    conn = get_db()
    where = ""
    params = []
    if search:
        where = "WHERE openid LIKE ? OR nickname LIKE ?"
        params = [f"%{search}%", f"%{search}%"]
    
    total = conn.execute(f"SELECT COUNT(*) as cnt FROM users {where}", params).fetchone()["cnt"]
    
    offset = (page - 1) * per_page
    rows = conn.execute(
        f"SELECT * FROM users {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
        params + [per_page, offset]
    ).fetchall()
    conn.close()
    return {"total": total, "page": page, "per_page": per_page, "users": [dict(r) for r in rows]}


def get_user_detail(openid: str) -> dict:
    """获取用户详情"""
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE openid = ?", (openid,)).fetchone()
    if not user:
        conn.close()
        return None
    user = dict(user)
    
    watchlist = conn.execute(
        "SELECT w.*, s.price, s.change_pct FROM watchlist w "
        "LEFT JOIN stocks_cache s ON s.code = w.stock_code "
        "WHERE w.user_id = ? ORDER BY w.added_at",
        (user["id"],)
    ).fetchall()
    user["watchlist"] = [dict(r) for r in watchlist]
    
    push_logs = conn.execute(
        "SELECT * FROM push_logs WHERE user_id = ? ORDER BY pushed_at DESC LIMIT 50",
        (user["id"],)
    ).fetchall()
    user["push_logs"] = [dict(r) for r in push_logs]
    
    conn.close()
    return user


def ban_user(openid: str, banned: bool) -> bool:
    """封禁/解封用户"""
    conn = get_db()
    conn.execute("UPDATE users SET banned = ? WHERE openid = ?", (1 if banned else 0, openid))
    affected = conn.execute("SELECT changes() as c").fetchone()["c"]
    conn.commit()
    conn.close()
    return affected > 0


def update_user_note(openid: str, note: str) -> bool:
    """更新用户备注"""
    conn = get_db()
    conn.execute("UPDATE users SET note = ? WHERE openid = ?", (note, openid))
    conn.commit()
    conn.close()
    return True


def get_dashboard_stats() -> dict:
    """获取仪表盘统计数据"""
    conn = get_db()
    total_users = conn.execute("SELECT COUNT(*) as c FROM users").fetchone()["c"]
    active_today = conn.execute(
        "SELECT COUNT(*) as c FROM push_logs WHERE date(pushed_at) = date('now','localtime')"
    ).fetchone()["c"]
    total_watch = conn.execute("SELECT COUNT(*) as c FROM watchlist").fetchone()["c"]
    unique_stocks = conn.execute("SELECT COUNT(DISTINCT stock_code) as c FROM watchlist").fetchone()["c"]
    total_push = conn.execute("SELECT COUNT(*) as c FROM push_logs").fetchone()["c"]
    banned = conn.execute("SELECT COUNT(*) as c FROM users WHERE banned=1").fetchone()["c"]
    
    # 今日推送统计
    today_push = conn.execute(
        "SELECT type, COUNT(*) as c FROM push_logs WHERE date(pushed_at) = date('now','localtime') GROUP BY type"
    ).fetchall()
    
    # 热门股票 TOP10
    hot_stocks = conn.execute("""
        SELECT stock_code, stock_name, COUNT(*) as c 
        FROM watchlist GROUP BY stock_code 
        ORDER BY c DESC LIMIT 10
    """).fetchall()
    
    conn.close()
    return {
        "total_users": total_users,
        "active_today": active_today,
        "total_watch": total_watch,
        "unique_stocks": unique_stocks,
        "total_push": total_push,
        "banned_users": banned,
        "today_push": [dict(r) for r in today_push],
        "hot_stocks": [dict(r) for r in hot_stocks],
    }


def get_all_watchlist(page=1, per_page=30, search="") -> dict:
    """获取所有用户的自选股（带用户信息）"""
    conn = get_db()
    where = ""
    params = []
    if search:
        where = "WHERE w.stock_code LIKE ? OR w.stock_name LIKE ? OR u.openid LIKE ?"
        params = [f"%{search}%", f"%{search}%", f"%{search}%"]
    
    total = conn.execute(
        f"SELECT COUNT(*) as cnt FROM watchlist w JOIN users u ON u.id = w.user_id {where}", params
    ).fetchone()["cnt"]
    
    offset = (page - 1) * per_page
    rows = conn.execute(
        f"SELECT w.*, u.openid, s.price, s.change_pct FROM watchlist w "
        f"JOIN users u ON u.id = w.user_id "
        f"LEFT JOIN stocks_cache s ON s.code = w.stock_code "
        f"{where} ORDER BY w.added_at DESC LIMIT ? OFFSET ?",
        params + [per_page, offset]
    ).fetchall()
    conn.close()
    return {"total": total, "page": page, "per_page": per_page, "items": [dict(r) for r in rows]}


def get_push_logs(page=1, per_page=30) -> dict:
    """获取推送日志（分页）"""
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) as cnt FROM push_logs").fetchone()["cnt"]
    offset = (page - 1) * per_page
    rows = conn.execute(
        "SELECT l.*, u.openid FROM push_logs l "
        "LEFT JOIN users u ON u.id = l.user_id "
        "ORDER BY l.pushed_at DESC LIMIT ? OFFSET ?",
        [per_page, offset]
    ).fetchall()
    conn.close()
    return {"total": total, "page": page, "per_page": per_page, "logs": [dict(r) for r in rows]}


def export_table(table: str) -> list:
    """导出整表数据"""
    conn = get_db()
    try:
        rows = conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
        conn.close()
        return [dict(r) for r in rows]
    except:
        conn.close()
        return []


# ============================================================
#  付费/会员功能
# ============================================================

# 定价方案
PLANS = {
    "free": {
        "name": "免费版",
        "stock_limit": 10,
        "price_monthly": 0,
        "features": ["10只自选股", "每日推送简报", "打新日历查看"],
    },
    "pro": {
        "name": "专业版",
        "stock_limit": 50,
        "price_monthly": 9.9,
        "quarterly": 29.9,
        "yearly": 99,
        "features": ["50只自选股", "实时目标价推送", "新股申购提醒", "历史低点查询"],
    },
    "vip": {
        "name": "VIP版",
        "stock_limit": 999,
        "price_monthly": 29.9,
        "quarterly": 79,
        "yearly": 199,
        "features": ["不限自选股", "实时目标价推送", "IPO中签提醒", "AI趋势分析", "短信提醒", "专属客服"],
    },
}

def get_user_plan_info(openid: str) -> dict:
    """获取用户当前套餐信息"""
    user = get_or_create_user(openid)
    level = user.get("vip_level", "free")
    plan = PLANS.get(level, PLANS["free"])
    
    expiry = user.get("vip_expiry")
    is_expired = False
    if expiry and level != "free":
        from datetime import datetime
        try:
            exp = datetime.strptime(expiry, "%Y-%m-%d %H:%M:%S")
            if exp < datetime.now():
                is_expired = True
        except:
            pass
    
    # 如果过期了自动降级
    if is_expired:
        conn = get_db()
        conn.execute(
            "UPDATE users SET vip_level='free', stock_limit=10 WHERE openid=?",
            (openid,)
        )
        conn.commit()
        conn.close()
        level = "free"
        plan = PLANS["free"]
    
    return {
        "level": level,
        "plan_name": plan["name"],
        "stock_limit": plan["stock_limit"],
        "features": plan["features"],
        "expiry": expiry,
        "is_expired": is_expired,
    }


def log_payment(openid: str, plan: str, amount: float, months: int, 
                method: str = "wechat", status: str = "completed",
                remark: str = "") -> int:
    """记录支付"""
    conn = get_db()
    user = get_or_create_user(openid)
    
    # 计算过期时间
    from datetime import datetime, timedelta
    expire = datetime.now() + timedelta(days=30 * months)
    expire_str = expire.strftime("%Y-%m-%d %H:%M:%S")
    
    conn.execute("""
        INSERT INTO payments (user_id, openid, plan, amount, months, 
                              method, status, remark, expire_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (user["id"], openid, plan, amount, months, method, status, remark, expire_str))
    conn.commit()
    payment_id = conn.execute("SELECT last_insert_rowid() as id").fetchone()["id"]
    conn.close()
    return payment_id


def activate_plan(openid: str, plan: str, months: int = 1) -> bool:
    """激活/续费套餐"""
    if plan not in PLANS:
        return False
    
    plan_info = PLANS[plan]
    from datetime import datetime, timedelta
    
    user = get_or_create_user(openid)
    conn = get_db()
    
    # 计算新过期时间（如果是续费则叠加）
    now = datetime.now()
    current_expiry = user.get("vip_expiry")
    if current_expiry and user.get("vip_level") == plan:
        try:
            exp = datetime.strptime(current_expiry, "%Y-%m-%d %H:%M:%S")
            if exp > now:
                now = exp
        except:
            pass
    
    new_expiry = now + timedelta(days=30 * months)
    expire_str = new_expiry.strftime("%Y-%m-%d %H:%M:%S")
    
    conn.execute("""
        UPDATE users SET vip_level=?, vip_expiry=?, stock_limit=? WHERE openid=?
    """, (plan, expire_str, plan_info["stock_limit"], openid))
    conn.commit()
    conn.close()
    return True


def get_payment_history(page=1, per_page=20) -> dict:
    """获取付费记录"""
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) as cnt FROM payments").fetchone()["cnt"]
    offset = (page - 1) * per_page
    rows = conn.execute(
        "SELECT * FROM payments ORDER BY paid_at DESC LIMIT ? OFFSET ?",
        [per_page, offset]
    ).fetchall()
    conn.close()
    return {"total": total, "page": page, "per_page": per_page, "records": [dict(r) for r in rows]}


# ============================================================
#  测试
# ============================================================

if __name__ == "__main__":
    init_db()
    print("[OK] 数据库已就绪")
