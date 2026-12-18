@echo off
chcp 936 >nul
title 手机黑屏但继续投屏（兼容任意投屏软件）
set "ADB=E:\workbuddy\2026-12-15-11-56-21\tools\adb.exe"
set "JAR=E:\workbuddy\2026-12-15-11-56-21\assets\screenctl.jar"
set "DEV=%~1"
set "SILENT=%~2"

if "%SILENT%"=="silent" goto work
echo ============================================
echo   手机黑屏但继续投屏（兼容任意投屏软件）
echo   原理：只关物理面板电源，系统保持清醒
echo   兼容 Escrcpy / Android_Dex / 任意投屏软件
echo ============================================
echo.

:work
if "%DEV%"=="" set "DEV=AMRF026127005187"

if not "%SILENT%"=="silent" echo [1/4] 唤醒系统...
"%ADB%" -s %DEV% shell input keyevent 224 >nul 2>&1
ping -n 2 127.0.0.1 >nul 2>&1

if not "%SILENT%"=="silent" echo [2/4] 推送关屏模块...
"%ADB%" -s %DEV% push "%JAR%" /data/local/tmp/cast_screenctl.jar >nul 2>&1

if not "%SILENT%"=="silent" echo [3/4] 关闭物理屏幕（系统保持清醒、投屏继续）...
"%ADB%" -s %DEV% shell app_process -Djava.class.path=/data/local/tmp/cast_screenctl.jar /data/local/tmp com.cast.ScreenCtl off
ping -n 2 127.0.0.1 >nul 2>&1

if not "%SILENT%"=="silent" echo [4/4] 验证状态（应为 Awake）...
if not "%SILENT%"=="silent" "%ADB%" -s %DEV% shell dumpsys power 2>nul | findstr /C:"mWakefulness=" /C:"mHoldingDisplaySuspendBlocker"

if "%SILENT%"=="silent" exit /b 0
echo.
echo 完成：手机物理屏幕已黑，系统清醒、任意投屏软件继续显示。
echo 恢复亮屏：双击同目录「投屏-恢复亮屏.bat」
echo.
pause
