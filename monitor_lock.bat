@echo off
chcp 65001 >nul
set ADB="D:\Program Files\Android_Dex_Windows\Build_copy\adb-windows\adb.exe"
set D=AMRF026127005187
set OUT=%~dp0lock_monitor_result.txt
> "%OUT%" echo ============================================
>> "%OUT%" echo 锁屏投屏监视器 - 每1秒采样一次，共60次
>> "%OUT%" echo 开始时间: %date% %time%
>> "%OUT%" echo ============================================
for /L %%i in (1,1,60) do (
  >> "%OUT%" echo.
  >> "%OUT%" echo [采样 %%i] %time%
  >> "%OUT%" echo [唤醒] %ADB% -s %D% shell dumpsys power ^| findstr /C:"mWakefulness=" /C:"mHoldingDisplaySuspendBlocker"
  %ADB% -s %D% shell dumpsys power 2>nul | findstr /C:"mWakefulness=" /C:"mHoldingDisplaySuspendBlocker" >> "%OUT%"
  >> "%OUT%" echo [锁屏] %ADB% -s %D% shell dumpsys window ^| findstr /C:"isKeyguardShowing"
  %ADB% -s %D% shell dumpsys window 2>nul | findstr /C:"isKeyguardShowing" >> "%OUT%"
  >> "%OUT%" echo [显示数] %ADB% -s %D% shell dumpsys display ^| findstr /C:"Display Devices:"
  %ADB% -s %D% shell dumpsys display 2>nul | findstr /C:"Display Devices:" >> "%OUT%"
  timeout /t 1 /nobreak >nul
)
>> "%OUT%" echo.
>> "%OUT%" echo ============================================
>> "%OUT%" echo 结束时间: %date% %time%
