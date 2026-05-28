"""简单内存缓存"""
import time

_cache = {}

def get(key):
    entry = _cache.get(key)
    if entry and time.time() < entry["expires"]:
        return entry["data"]
    return None

def set(key, data, ttl_seconds=7200):
    _cache[key] = {"data": data, "expires": time.time() + ttl_seconds}

def clear():
    _cache.clear()

def clear_key(key):
    _cache.pop(key, None)
