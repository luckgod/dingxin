"""
微信 Access Token 管理
"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
import requests
import time
import os
import sys

# 确保能找到 config
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from config import WECHAT_APPID, WECHAT_APPSECRET

_SESSION = requests.Session()
_SESSION.trust_env = False

_TOKEN = None
_TOKEN_EXPIRES = 0


def get_access_token() -> str:
    """获取 access_token（自动缓存刷新）"""
    global _TOKEN, _TOKEN_EXPIRES

    if _TOKEN and time.time() < _TOKEN_EXPIRES - 60:
        return _TOKEN

    if not WECHAT_APPID or not WECHAT_APPSECRET:
        print("[Token] 公众号未配置 AppID/AppSecret")
        return ""

    url = "https://api.weixin.qq.com/cgi-bin/token"
    params = {
        "grant_type": "client_credential",
        "appid": WECHAT_APPID,
        "secret": WECHAT_APPSECRET,
    }

    try:
        r = _SESSION.get(url, params=params, timeout=10)
        data = r.json()
        if "access_token" in data:
            _TOKEN = data["access_token"]
            _TOKEN_EXPIRES = time.time() + data.get("expires_in", 7200)
            print(f"[Token] 获取成功，有效期 {data.get('expires_in', 7200)}s")
            return _TOKEN
        else:
            print(f"[Token] 获取失败: {data}")
            return ""
    except Exception as e:
        print(f"[Token] 请求失败: {e}")
        return ""
