@echo off
chcp 65001 >nul
echo ========================================
echo   盯盘打新助手 - 后端启动
echo ========================================
echo.

:: 设置环境变量（禁止代理）
set NO_PROXY=*
set HTTP_PROXY=
set HTTPS_PROXY=

:: 切换到backend目录
cd /d "%~dp0"

:: 初始化数据库（首次运行）
python models.py

:: 启动服务
echo 启动 Flask 服务: http://127.0.0.1:5000
echo.
python start.py

pause
