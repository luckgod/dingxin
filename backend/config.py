"""
配置文件
"""
import os

# ============================================================
#  微信 — 公众号（用于消息推送、自动回复）
# ============================================================
WECHAT_TOKEN = os.getenv("WECHAT_TOKEN", "dingpan2026")
WECHAT_APPID = os.getenv("WECHAT_APPID", "wx6721d2782f9b2d5b")
WECHAT_APPSECRET = os.getenv("WECHAT_APPSECRET", "5a604280cf8955a7fd03b9becd746041")
WECHAT_ORIGINAL_ID = os.getenv("WECHAT_ORIGINAL_ID", "gh_cf32d5f33071")
WECHAT_ENCODING_AES_KEY = os.getenv("WECHAT_ENCODING_AES_KEY", "U9v22HunNbbupxfOIg9ebvoqIncb0qkniD8pWn2syct")

# ============================================================
#  微信 — 小程序（用于前端登录等）
# ============================================================
MINI_APPID = os.getenv("MINI_APPID", "wxe2a21af43479d591")
MINI_APPSECRET = os.getenv("MINI_APPSECRET", "f9bd306e949323deac3b1d7f32eefc31")

# ============================================================
#  服务器配置
# ============================================================
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", 5000))
DEBUG = os.getenv("DEBUG", "true").lower() == "true"

# ============================================================
#  数据库
# ============================================================
import os.path as _p
DB_PATH = os.getenv("DB_PATH", _p.join(_p.dirname(__file__), "data", "dingpan.db"))

# ============================================================
#  推送设置
# ============================================================
DEFAULT_PUSH_TIME = "08:30"

# ============================================================
#  默认股票列表（用于演示）
# ============================================================
DEFAULT_STOCKS = [
    {"code": "600519", "name": "贵州茅台"},
    {"code": "300750", "name": "宁德时代"},
    {"code": "300059", "name": "东方财富"},
    {"code": "000858", "name": "五粮液"},
    {"code": "002594", "name": "比亚迪"},
]
