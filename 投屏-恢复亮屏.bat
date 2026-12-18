@echo off
chcp 936 >nul
title 恢复手机亮屏
set "ADB=E:\workbuddy\2026-12-15-11-56-21\tools\adb.exe"
set "JAR=E:\workbuddy\2026-12-15-11-56-21\assets\screenctl.jar"
set "DEV=%~1"
set "SILENT=%~2"

if "%SILENT%"=="silent" goto work
echo ============================================
echo   恢复手机亮屏
echo ============================================
echo.

:work
if "%DEV%"=="" set "DEV=AMRF026127005187"

if not "%SILENT%"=="silent" echo [1/3] 推送模块...
"%ADB%" -s %DEV% push "%JAR%" /data/local/tmp/cast_screenctl.jar >nul 2>&1

if not "%SILENT%"=="silent" echo [2/3] 恢复物理屏幕电源...
"%ADB%" -s %DEV% shell app_process -Djava.class.path=/data/local/tmp/cast_screenctl.jar /data/local/tmp com.cast.ScreenCtl on
ping -n 2 127.0.0.1 >nul 2>&1

if not "%SILENT%"=="silent" echo [3/3] 点亮屏幕...
"%ADB%" -s %DEV% shell input keyevent 224 >nul 2>&1

if "%SILENT%"=="silent" exit /b 0
echo.
echo 完成：手机屏幕已恢复亮屏。
echo.
pause
