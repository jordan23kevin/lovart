@echo off
echo ===== Lovart Chrome 启动 =====
echo.
echo 1. 杀掉所有 Chrome 进程...
taskkill //F //IM chrome.exe >nul 2>&1
timeout /t 4 /nobreak >nul
echo.
echo 2. 启动独立 Chrome (C:\ChromeTempProfile) + CDP 9222...
start "" /min "C:\Program Files\Google\Chrome\Application\chrome.exe" ^
    --remote-debugging-port=9222 ^
    --remote-allow-origins=* ^
    --user-data-dir="C:\ChromeTempProfile" ^
    --no-first-run ^
    --no-default-browser-check ^
    about:blank
echo.
echo Chrome 已启动，等待 CDP 就绪...
:wait_cdp
timeout /t 2 /nobreak >nul
curl -s http://localhost:9222/json/version >nul 2>&1
if errorlevel 1 goto wait_cdp
echo [OK] CDP 端口 9222 已就绪
echo.
echo ===== 操作步骤 =====
echo 1. 在打开的 Chrome 中访问 https://www.lovart.ai/
echo 2. 用 Google 账号登录（首次需要手动登录）
echo 3. 登录后打开 Canvas 项目页面
echo    确保 URL 包含: canvas?projectId=
echo 4. 准备就绪后，运行: python run_fixed.py
echo.
echo 说明:
echo - 使用独立临时配置 C:\ChromeTempProfile
echo - 不会影响你日常使用的 Chrome 数据
echo - 首次启动需要手动登录一次
echo ====================
pause
