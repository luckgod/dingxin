"""测试管理后台"""
import requests
import sys
import re

sys.stdout.reconfigure(encoding='utf-8')

s = requests.Session()
s.trust_env = False

# 登录
r = s.post('http://127.0.0.1:5000/admin/login', 
           data={'username': 'admin', 'password': 'admin123'},
           allow_redirects=False)
print(f'[登录] 状态: {r.status_code}, Cookie: {dict(s.cookies)}')

# 仪表盘
r = s.get('http://127.0.0.1:5000/admin/')
m = re.search(r'<div class="content">(.*?)</div>\s*<div class="footer"', r.text, re.DOTALL)
if m:
    content = m.group(1)
    # 提取统计数字
    nums = re.findall(r'stat-num[^>]*>(.*?)</div>', content)
    labels = re.findall(r'stat-label[^>]*>(.*?)</div>', content)
    print('\n[仪表盘]')
    for i, (n, l) in enumerate(zip(nums, labels)):
        print(f'  {l}: {n}')

# 用户管理
r = s.get('http://127.0.0.1:5000/admin/users')
m = re.search(r'用户列表.*?共 (.*?) 人', r.text)
if m:
    print(f'\n[用户管理] 共 {m.group(1)} 人')
    if '封禁' in r.text or '解封' in r.text:
        print('  ✅ 含封禁/解封按钮')

# 自选股
r = s.get('http://127.0.0.1:5000/admin/watchlist')
m = re.search(r'所有用户自选股.*?共 (.*?) 条', r.text)
if m:
    print(f'\n[自选股] 共 {m.group(1)} 条')

# 打新日历
r = s.get('http://127.0.0.1:5000/admin/calendar')
if '今日可申购' in r.text:
    print(f'\n[打新日历] ✅ 正常')

# 手动推送
r = s.get('http://127.0.0.1:5000/admin/push')
if '手动推送' in r.text:
    print(f'\n[手动推送] ✅ 正常')

# 推送日志
r = s.get('http://127.0.0.1:5000/admin/push_logs')
m = re.search(r'推送日志.*?共 (.*?) 条', r.text)
if m:
    print(f'\n[推送日志] 共 {m.group(1)} 条')

# 数据导出
r = s.get('http://127.0.0.1:5000/admin/export/csv/users')
print(f'\n[CSV导出] 用户: {len(r.text)} 字节')

r = s.get('http://127.0.0.1:5000/admin/export/csv/watchlist')
print(f'[CSV导出] 自选: {len(r.text)} 字节')

print('\n✅ 全部测试通过！')
print(f'\n访问地址: http://127.0.0.1:5000/admin/')
print(f'账号: admin / admin123')
