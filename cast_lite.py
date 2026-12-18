# -*- coding: utf-8 -*-
"""
投屏助手（精简版）
一键控制手机「黑屏继续投屏」与「恢复亮屏」，纯标准库实现。
"""
import os
import re
import sys
import subprocess
import ctypes

# 强制控制台使用 UTF-8，避免 GBK 下符号/中文编码报错
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ADB = r"D:\Program Files\Android_Dex_Windows\Build_copy\adb-windows\adb.exe"
DEV_USB = "AMRF026127005187"
DEV_WLAN = "192.168.2.212:8023"
CREATE_NO_WINDOW = 0x08000000

# ---------- 控制台颜色 ----------
kernel32 = ctypes.windll.kernel32
H = kernel32.GetStdHandle(-11)
RESET = 0x07
WHITE = 0x0F
CYAN = 0x0B
GREEN = 0x0A
YELLOW = 0x0E
RED = 0x0C
PURPLE = 0x0D
GRAY = 0x08


def color(c):
    try:
        kernel32.SetConsoleTextAttribute(H, c)
    except Exception:
        pass


def set_title(t):
    try:
        kernel32.SetConsoleTitleW(t)
    except Exception:
        pass


def cprint(text, c=RESET):
    color(c)
    print(text)
    color(RESET)


def ask(msg=""):
    """读取一行输入；无输入时返回空串"""
    try:
        return input(msg).strip()
    except EOFError:
        return ""


def pause(msg="\n  按回车键返回菜单..."):
    """等待回车；管道/无输入环境下不会报错"""
    ask(msg)


def line(ch="─", n=52, c=GRAY):
    cprint(ch * n, c)


# ---------- ADB ----------
def run(args, serial=None, timeout=30):
    cmd = [ADB]
    if serial:
        cmd += ["-s", serial]
    cmd += args
    try:
        p = subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace",
            timeout=timeout, creationflags=CREATE_NO_WINDOW,
        )
        return p.stdout, p.stderr, p.returncode
    except FileNotFoundError:
        return "", "找不到 ADB: " + ADB, -1
    except subprocess.TimeoutExpired:
        return "", "命令超时", -2
    except Exception as e:
        return "", str(e), -3


def list_devices():
    out, _, _ = run(["devices"])
    devs = []
    for row in out.splitlines():
        if "\tdevice" in row:
            devs.append(row.split("\t")[0].strip())
    return devs


def query_status(serial):
    d = {}
    out, _, _ = run(["shell", "dumpsys", "power"], serial)
    m = re.search(r"mWakefulness=(\w+)", out)
    d["wake"] = m.group(1) if m else "?"
    m = re.search(r"mHoldingDisplaySuspendBlocker=(\w+)", out)
    d["render"] = m.group(1) if m else "?"
    out, _, _ = run(["shell", "dumpsys", "display"], serial)
    m = re.search(r"Display Devices:\s*size=(\d+)", out)
    d["displays"] = m.group(1) if m else "?"
    builtin, scrcpy = "?", "?"
    for row in out.splitlines():
        if "DisplayDeviceInfo" in row and ("local:" in row or "内置" in row or "Built-in" in row):
            mm = re.search(r"state (ON|OFF)", row)
            if mm:
                builtin = mm.group(1)
                break
    for row in out.splitlines():
        if "DisplayDeviceInfo" in row and "scrcpy" in row:
            mm = re.search(r"state (ON|OFF)", row)
            if mm:
                scrcpy = mm.group(1)
                break
    d["builtin"] = builtin
    d["scrcpy"] = scrcpy
    return d


def show_status(serial):
    d = query_status(serial)
    cprint("")
    cprint("  【当前状态】", CYAN)
    line()
    wake = d["wake"]
    wake_txt = "清醒 (Awake)" if wake == "Awake" else ("休眠 (" + wake + ")" if wake in ("Dozing", "Asleep") else wake)
    cprint("  系统唤醒   : " + wake_txt, GREEN if wake == "Awake" else RED)

    render = d["render"]
    cprint("  屏幕渲染锁 : " + ("已锁定 (true) - 持续渲染" if render == "true" else "已释放 (" + render + ") - 显示被挂起"),
           GREEN if render == "true" else RED)

    builtin = d["builtin"]
    cprint("  手机内置屏 : " + ("已黑屏 (OFF)" if builtin == "OFF" else ("亮屏中 (ON)" if builtin == "ON" else builtin)),
           GREEN if builtin == "OFF" else YELLOW)

    scrcpy = d["scrcpy"]
    cprint("  投屏虚拟屏 : " + ("在线 (ON) - 显示设备 " + d["displays"] if scrcpy == "ON" else ("关闭 (" + scrcpy + ")" if scrcpy == "OFF" else d["displays"] + " 个")),
           GREEN if scrcpy == "ON" else RED)
    line()
    return d


def execute_steps(serial, steps, action_name):
    cprint("")
    line("=", 52, PURPLE)
    cprint("  执行：" + action_name, PURPLE)
    line("=", 52, PURPLE)
    ok = True
    for label, args, delay in steps:
        cprint("  ▶ " + label, WHITE)
        out, err, code = run(args, serial)
        if code != 0:
            ok = False
            cprint("    ✗ " + (err.strip() or ("返回码 " + str(code))), RED)
        if delay:
            import time
            time.sleep(delay)
    cprint("")
    show_status(serial)
    line()
    if ok:
        cprint("  ✓ 指令发送完成", GREEN)
    else:
        cprint("  ! 部分命令未成功，请查看上方提示", YELLOW)
    pause("\n  按回车键返回菜单...")


def do_blackout(serial):
    steps = [
        ("唤醒屏幕", ["shell", "input", "keyevent", "224"], 0.8),
        ("关闭屏幕电源（系统保持清醒，投屏继续）", ["shell", "cmd", "display", "power-off", "0"], 1.0),
        ("验证状态", ["shell", "dumpsys", "power"], 0),
    ]
    execute_steps(serial, steps, "手机黑屏 · 继续投屏")


def do_wakeup(serial):
    steps = [
        ("恢复屏幕电源", ["shell", "cmd", "display", "power-reset", "0"], 0.8),
        ("点亮屏幕", ["shell", "input", "keyevent", "224"], 0.6),
        ("验证状态", ["shell", "dumpsys", "power"], 0),
    ]
    execute_steps(serial, steps, "恢复手机亮屏")


def choose_device(devs):
    cprint("")
    cprint("  选择设备：", CYAN)
    for i, d in enumerate(devs, 1):
        kind = "USB" if ":" not in d else "无线"
        cprint("    " + str(i) + ". " + d + "  (" + kind + ")", WHITE)
    cprint("    0. 返回", GRAY)
    choice = ask("  请输入编号: ")
    if choice == "0":
        return None
    if choice.isdigit() and 1 <= int(choice) <= len(devs):
        return devs[int(choice) - 1]
    cprint("  无效输入", RED)
    return None


def main():
    set_title("投屏助手（精简版）")
    os.system("chcp 65001 >nul 2>&1")
    os.system("")
    devs = list_devices()
    if not devs:
        cprint("")
        line("=")
        cprint("  投屏助手（精简版）", PURPLE)
        line("=")
        cprint("  未检测到已授权的手机设备。", RED)
        cprint("  请确认 USB 或无线 ADB 已连接，并在手机上允许调试。", YELLOW)
        pause("\n  按回车键退出...")
        return

    serial = next((d for d in devs if ":" not in d), devs[0])

    while True:
        cprint("")
        line("=")
        cprint("           投 屏 助 手  (精简版)", PURPLE)
        line("=")
        cprint("  当前设备: " + serial, CYAN)
        cprint("")
        cprint("    1. 手机黑屏 · 继续投屏", WHITE)
        cprint("    2. 恢复手机亮屏", WHITE)
        cprint("    3. 查看当前状态", WHITE)
        cprint("    4. 切换设备", WHITE)
        cprint("    0. 退出", GRAY)
        line()
        choice = ask("  请选择 [0-4]: ")
        if choice == "":
            break

        if choice == "1":
            do_blackout(serial)
        elif choice == "2":
            do_wakeup(serial)
        elif choice == "3":
            show_status(serial)
            pause("\n  按回车键返回菜单...")
        elif choice == "4":
            new = choose_device(devs)
            if new:
                serial = new
                cprint("  已切换到: " + serial, GREEN)
        elif choice == "0":
            cprint("  已退出。", GRAY)
            break
        else:
            cprint("  无效输入，请输入 0-4", RED)


if __name__ == "__main__":
    main()
