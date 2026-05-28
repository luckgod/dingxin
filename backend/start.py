"""启动入口"""
import sys
sys.stdout.reconfigure(encoding='utf-8')
import os
os.environ['NO_PROXY'] = '*'
os.environ['HTTP_PROXY'] = ''
os.environ['HTTPS_PROXY'] = ''

from app import app, init_db, start_scheduler

if __name__ == '__main__':
    init_db()
    start_scheduler()
    app.run(host='0.0.0.0', port=5000, debug=False)
