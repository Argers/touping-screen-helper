# -*- coding: utf-8 -*-
"""
Android_Dex 带动启动器（配合 IFEO 使用）
====================================================
被 IFEO 作为 Debugger 调用时：
  argv[1] = 真实 Android_Dex.exe 的完整路径
  argv[2:] = 原本要传给 Android_Dex 的参数

职责：
  1) 若守护程序未运行，则启动它（静默，驻留托盘）
  2) 防递归：IFEO 只 hook 文件名 Android_Dex.exe，
     这里把真实 exe 复制到临时目录改名后启动，避免再次触发 IFEO
  3) 透传原参数，正常拉起 Android_Dex

文件路径全部从自身位置推导，不写死盘符，抗软件更新。
"""
import os
import sys
import shutil
import tempfile
import subprocess

BASE = os.path.dirname(os.path.abspath(sys.executable))
WATCH = os.path.join(BASE, "投屏联动守护.exe")
WATCH_NAME = "投屏联动守护.exe"

CREATE_NO_WINDOW = 0x08000000


def watch_running():
    try:
        out = subprocess.run(["tasklist"], capture_output=True, text=True,
                             timeout=8, creationflags=CREATE_NO_WINDOW).stdout
        return WATCH_NAME in out
    except Exception:
        return False


def start_watch():
    if watch_running():
        return
    if os.path.exists(WATCH):
        try:
            # --autostart：隐藏窗口，静默驻留托盘
            subprocess.Popen([WATCH, "--autostart"], cwd=BASE,
                             creationflags=CREATE_NO_WINDOW)
        except Exception:
            pass


def launch_real(real_exe, params):
    if not os.path.exists(real_exe):
        return
    workdir = os.path.dirname(real_exe)
    # 防递归：必须在真实 exe 的【同目录】改名复制，因为 Android_Dex.exe
    # 只是启动壳，引擎在同目录 lib\Android_Dex_app.exe，换目录会找不到引擎。
    # IFEO 只 hook 固定文件名 Android_Dex.exe，改名后不再触发，且不破坏相对路径。
    alias = os.path.join(workdir, "Android_Dex_Run.exe")
    try:
        shutil.copy2(real_exe, alias)
    except Exception:
        alias = real_exe   # 兜底：直接启动
    try:
        subprocess.Popen([alias] + params, cwd=workdir)
    except Exception:
        subprocess.Popen([real_exe] + params, cwd=workdir)


def main():
    args = sys.argv[1:]
    if args:
        real_exe = args[0]
        params = args[1:]
    else:
        # 没有参数（手动双击启动器）：直接找安装目录的 Android_Dex.exe
        real_exe = r"D:\Program Files\Android_Dex_Windows\Android_Dex.exe"
        params = []

    start_watch()
    if os.path.exists(real_exe):
        launch_real(real_exe, params)


if __name__ == "__main__":
    main()
