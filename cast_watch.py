# -*- coding: utf-8 -*-
"""
投屏联动守护程序
====================================================
功能：
  1) 会话锁存：只由 Android_Dex 进程存活 + 手机 adb 在线决定"投屏会话"
  2) 会话开始（Dex 启动边沿）-> 黑屏一次，并一直保持（不随投屏 app 开关变化）
  3) 会话结束（Dex 退出边沿）-> 恢复亮屏一次
  4) 系统托盘驻留、开机自启、实时状态与日志
  注：scrcpy 虚拟屏(virt)仅作界面参考，不参与联动，避免 app 开关导致反复黑/亮。

独立性设计（不受 Android_Dex 更新影响）：
  - 所有文件都在本程序目录（工作区），不写入 Android_Dex 安装目录
  - adb 使用本目录 tools/adb.exe 副本，不依赖软件自带路径
  - 用进程名 + dumpsys display 的 scrcpy 虚拟屏判定连接， Monster 更新不改这两样
  - 通过调用两个 bat 执行动作，bat 与软件解耦
"""
import os
import re
import sys
import time
import queue
import threading
import subprocess
import ctypes

import tkinter as tk
from tkinter import ttk, messagebox, font as tkfont

# ---------- 路径与常量 ----------
# 关键：PyInstaller onefile 打包后 __file__ 指向临时解压目录 _MEIxxxx，
# 那里没有 bat/adb。真正的外部文件在 exe 所在目录，必须用 sys.executable 定位。
if getattr(sys, "frozen", False):
    BASE = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE = os.path.dirname(os.path.abspath(__file__))
ADB = os.path.join(BASE, "tools", "adb.exe")
BAT_OFF = os.path.join(BASE, "投屏-手机黑屏继续播.bat")
BAT_ON = os.path.join(BASE, "投屏-恢复亮屏.bat")
ICO = os.path.join(BASE, "app.ico")
# app.ico 也随 --add-data 打进了 _MEI 目录，工作区缺失时用它兜底
if not os.path.exists(ICO) and getattr(sys, "_MEIPASS", None):
    ICO = os.path.join(sys._MEIPASS, "app.ico")

# 诊断日志：写到 exe 同目录，便于确认单实例/自动退出行为
DEBUG_LOG = os.path.join(BASE, "watch_debug.log")


def dlog(msg):
    try:
        with open(DEBUG_LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S") + " " + str(msg) + "\n")
    except Exception:
        pass

PROC_NAMES = ("Android_Dex.exe", "Android_Dex_app.exe")
POLL_SEC = 1.5            # 检测周期
STABLE_HITS = 2           # 连续 N 次一致才确认边沿（防抖）

CREATE_NO_WINDOW = 0x08000000

# ---------- 单实例互斥锁 ----------
# 保证同时只有一个守护进程：多次启动 Android_Dex 触发多次拉起时，
# 第二个及以后的守护实例会检测到 Mutex 已存在而立即静默退出。
# Mutex 句柄必须保存在模块级变量里，随进程存活；进程退出后系统自动释放。
WATCH_MUTEX_NAME = r"Local\CastWatch_SingleInstance_Mutex"
_mutex_handle = None


def acquire_single_instance():
    """返回 True=拿到锁可继续运行；False=已有实例，本进程应退出。"""
    global _mutex_handle
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        h = kernel32.CreateMutexW(None, 1, WATCH_MUTEX_NAME)
        if not h:
            dlog("Mutex 创建失败，放行")
            return True                      # 拿不到锁就放行，避免守护完全起不来
        last = ctypes.get_last_error()
        _mutex_handle = h                    # 保持引用（关键：防止被 GC 释放）
        if last == 183:                      # ERROR_ALREADY_EXISTS
            dlog(f"检测到已有守护实例(LastError={last})，本实例退出")
            return False
        dlog(f"取得单实例锁(LastError={last})，PID={os.getpid()}")
        return True
    except Exception as e:
        dlog(f"Mutex 异常放行：{e}")
        return True                          # 任何异常都放行，保证功能优先


# 深色配色
BG = "#0f1117"
BG2 = "#171a23"
BG3 = "#1e2230"
CARD = "#1b1f2a"
TXT = "#e8ebf2"
TXT_SUB = "#8b93a7"
GREEN = "#38d39f"
RED = "#ff5c7c"
YELLOW = "#ffc857"
PURPLE = "#7c6cff"
CYAN = "#2dd4bf"
LINE = "#2a2f3e"


def now():
    return time.strftime("%H:%M:%S")


def run_cmd(args, timeout=8):
    try:
        p = subprocess.run(args, capture_output=True, text=True,
                           timeout=timeout, creationflags=CREATE_NO_WINDOW,
                           encoding="utf-8", errors="ignore")
        return p.stdout or ""
    except Exception:
        return ""


# ---------- 核心检测 ----------
def _enum_process_names():
    """用 Toolhelp32Snapshot 枚举进程名，不依赖 tasklist 文本输出。
    tasklist 在 CREATE_NO_WINDOW / 不同 session 下可能读不到完整列表，
    导致误判 Dex 未运行，进而误触发亮屏。"""
    names = []
    try:
        k = ctypes.windll.kernel32
        TH32CS_SNAPPROCESS = 0x00000002
        INVALID = ctypes.c_void_p(-1).value

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", ctypes.c_ulong),
                ("cntUsage", ctypes.c_ulong),
                ("th32ProcessID", ctypes.c_ulong),
                ("th32DefaultHeapID", ctypes.c_void_p),
                ("th32ModuleID", ctypes.c_ulong),
                ("cntThreads", ctypes.c_ulong),
                ("th32ParentProcessID", ctypes.c_ulong),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", ctypes.c_ulong),
                ("szExeFile", ctypes.c_wchar * 260),
            ]

        snap = k.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if snap == INVALID:
            return names
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = k.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            names.append(entry.szExeFile)
            ok = k.Process32NextW(snap, ctypes.byref(entry))
        k.CloseHandle(snap)
    except Exception:
        pass
    return names


def proc_running():
    names = _enum_process_names()
    low = [n.lower() for n in names]
    hit = any(n.lower() in low for n in PROC_NAMES)
    # 兜底：枚举失败(空列表)时退回 tasklist，避免完全失效
    if not names:
        out = run_cmd(["tasklist"], timeout=6)
        low_text = out.lower()
        hit = any(n.lower() in low_text for n in PROC_NAMES)
        return hit, out
    return hit, ", ".join(names)


def adb_devices():
    out = run_cmd([ADB, "devices"], timeout=6)
    devs = []
    for line in out.splitlines():
        m = re.match(r"^(\S+)\s+device\s*$", line.strip())
        if m:
            devs.append(m.group(1))
    return devs


def has_virtual_display(dev):
    out = run_cmd([ADB, "-s", dev, "shell", "dumpsys", "display"], timeout=8)
    return 'DisplayDeviceInfo{"scrcpy"' in out or ("scrcpy" in out and "uniqueId=\"virtual:" in out)


def screen_state(dev):
    out = run_cmd([ADB, "-s", dev, "shell", "dumpsys", "display"], timeout=8)
    # 逐行匹配内置物理屏那一行，避免跨行误读虚拟屏
    for line in out.splitlines():
        if "DisplayDeviceInfo" in line and "type INTERNAL" in line:
            m = re.search(r"state (ON|OFF)", line)
            if m:
                return m.group(1)
    return "?"


def pick_device(preferred=None):
    """优先用上次成功的设备；否则 USB 优先，再无线"""
    devs = adb_devices()
    if not devs:
        return None
    if preferred and preferred in devs:
        return preferred
    for d in devs:
        if ":" not in d:           # USB 序列号
            return d
    return devs[0]


# ---------- 动作：调用两个 bat（静默） ----------
def call_bat(bat, dev, ui):
    if not os.path.exists(bat):
        ui.put(("log", f"找不到脚本：{bat}", RED))
        return
    if not dev:
        dev = pick_device()          # 动态探测，避免写死旧设备号
    if not dev:
        ui.put(("log", "未发现在线手机，无法执行动作", RED))
        return
    try:
        subprocess.Popen(["cmd.exe", "/c", bat, dev, "silent"],
                         creationflags=CREATE_NO_WINDOW)
        name = "黑屏继续播" if "黑屏" in os.path.basename(bat) else "恢复亮屏"
        ui.put(("log", f"已触发：{name}（设备 {dev}）", CYAN))
    except Exception as e:
        ui.put(("log", f"触发失败：{e}", RED))


# ---------- 守护线程 ----------
class Watcher(threading.Thread):
    def __init__(self, ui):
        super().__init__(daemon=True)
        self.ui = ui
        self.enabled = True
        # 会话锁存：None=未开始, True=已黑屏(会话进行中), False=已亮屏(会话结束)
        # 黑屏只在 Dex 启动边沿触发一次并一直保持，直到 Dex 退出边沿才亮屏解锁。
        # 【关键】不随 scrcpy 虚拟屏(app 开关)变化，避免黑屏/亮屏反复切换。
        self.session_on = None
        self.candidate = None
        self.hits = 0
        self.dev = None
        self.dex_seen = False       # 本次守护运行期间是否见过 Android_Dex
        self.dex_gone_hits = 0      # Dex 消失的连续计数（防抖）
        # 注意：不要用 _stop 这个名字——threading.Thread 内部把它当保留方法，
        # 覆盖后 join() 会报错。改用 _stop_evt。
        self._stop_evt = threading.Event()

    def stop(self):
        self._stop_evt.set()

    def set_enabled(self, v):
        self.enabled = v
        # 不动 session_on：它反映我们上次设置的屏幕状态，暂停期间屏幕未被改变，
        # 仍然准确；重新启用后按当前 Dex 状态继续判定边沿即可。
        self.candidate = None
        self.hits = 0

    def run(self):
        self.ui.put(("log", "守护已启动，开始监测 Android_Dex 连接状态…", GREEN))
        while not self._stop_evt.is_set():
            try:
                running, _ = proc_running()
                dev = pick_device(self.dev)
                virt = has_virtual_display(dev) if dev else False   # 仅界面展示，不参与联动判定
                scr = screen_state(dev) if dev else "?"

                # 记录本守护“见过 Dex 运行”，用于 Dex 退出后自动收尾
                if running:
                    if not self.dex_seen:
                        dlog(f"检测到 Android_Dex 进程出现，PID={os.getpid()}")
                    self.dex_seen = True
                    self.dex_gone_hits = 0
                elif self.dex_seen:
                    self.dex_gone_hits += 1

                self.ui.put(("status", {
                    "proc": running, "dev": dev, "virt": virt,
                    "screen": scr, "connected": self.session_on is True,
                    "enabled": self.enabled,
                }))

                if self.enabled:
                    # ===== 会话锁存逻辑（修正版）=====
                    # 黑屏触发必须等【投屏真正建立】：Dex 进程 + 手机在线 + scrcpy 虚拟屏。
                    #   - 只看进程/设备会在"手机还没连上"时误黑屏（keyevent 26 让系统
                    #     睡眠，导致随后建立的投屏画面也是黑的），这是上一版的 bug。
                    #   - 虚拟屏一旦建立即触发黑屏并【锁存】；此后 app 开关导致虚拟屏
                    #     消失/重现，都不再触发亮屏/黑屏，避免反复切换。
                    # 唯一亮屏条件：Android_Dex 进程退出。
                    connect_ok = bool(running and dev and virt)
                    if self.candidate == connect_ok:
                        self.hits += 1
                    else:
                        self.candidate = connect_ok
                        self.hits = 1

                    if self.hits >= STABLE_HITS:
                        if connect_ok and not self.session_on:
                            # 投屏刚建立：黑屏一次并锁存
                            self.dev = dev
                            self.session_on = True
                            self.ui.put(("log", "投屏已连接 → 黑屏（持续保持，直到 Dex 退出）", GREEN))
                            dlog("EDGE ON: Dex+dev+virtual -> BLACK (latched)")
                            call_bat(BAT_OFF, dev, self.ui)
                        elif not running and self.session_on:
                            # Dex 进程退出：唯一的亮屏条件，解锁
                            self.session_on = False
                            self.ui.put(("log", "Android_Dex 已退出 → 恢复亮屏", YELLOW))
                            dlog("EDGE OFF: Dex exited -> LIGHT (unlatched)")
                            call_bat(BAT_ON, self.dev, self.ui)
                        # app 开关(connect_ok 变化)但 Dex 仍在 → 锁存态不动，无动作
                        self.hits = 0

                # Android_Dex 退出后自动关闭守护（用户期望：关联程序跟着退出）。
                # proc_running 已改用 Toolhelp 精确枚举，不会再因 tasklist 在
                # CREATE_NO_WINDOW 下读不到进程而误判；阈值 6 次（约 9 秒）防抖。
                # 退出前上面的边沿逻辑已先执行“恢复亮屏”，不会留下黑屏。
                if self.dex_seen and not running and self.dex_gone_hits >= 6:
                    dlog(f"连续 {self.dex_gone_hits} 次未检测到 Dex，守护自动关闭")
                    self.ui.put(("log", "Android_Dex 已退出，守护自动关闭", YELLOW))
                    self.ui.put(("autoclose",))
                    break
            except Exception as e:
                self.ui.put(("log", f"检测异常：{e}", RED))
            self._stop_evt.wait(POLL_SEC)


# ---------- 托盘 ----------
try:
    import win32gui
    import win32con
    import win32api
    HAS_WIN32 = True
except Exception:
    HAS_WIN32 = False


class Tray:
    WM_TRAY = win32con.WM_USER + 20 if HAS_WIN32 else 0

    def __init__(self, on_show, on_toggle, on_quit):
        self.on_show = on_show
        self.on_toggle = on_toggle
        self.on_quit = on_quit
        self.hwnd = None
        self.hicon = None

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == self.WM_TRAY:
            if lparam == win32con.WM_LBUTTONDBLCLK:
                self.on_show()
            elif lparam == win32con.WM_RBUTTONUP:
                menu = win32gui.CreatePopupMenu()
                win32gui.AppendMenu(menu, win32con.MF_STRING, 1, "显示 / 隐藏窗口")
                win32gui.AppendMenu(menu, win32con.MF_STRING, 2, "暂停 / 启用联动")
                win32gui.AppendMenu(menu, win32con.MF_STRING, 3, "退出守护")
                pos = win32gui.GetCursorPos()
                win32gui.SetForegroundWindow(hwnd)
                cmd = win32gui.TrackPopupMenu(menu, win32con.TPM_LEFTALIGN | win32con.TPM_RETURNCMD,
                                              pos[0], pos[1], 0, hwnd, None)
                win32gui.DestroyMenu(menu)
                if cmd == 1:
                    self.on_show()
                elif cmd == 2:
                    self.on_toggle()
                elif cmd == 3:
                    self.on_quit()
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    # 托盘常量：pywin32 里这些定义在 win32gui（不是 win32con），用 getattr 兜底数值
    NIM_ADD = getattr(win32gui, "NIM_ADD", 0) if HAS_WIN32 else 0
    NIM_DELETE = getattr(win32gui, "NIM_DELETE", 2) if HAS_WIN32 else 2
    NIF_ICON = getattr(win32gui, "NIF_ICON", 2) if HAS_WIN32 else 2
    NIF_MESSAGE = getattr(win32gui, "NIF_MESSAGE", 1) if HAS_WIN32 else 1
    NIF_TIP = getattr(win32gui, "NIF_TIP", 4) if HAS_WIN32 else 4

    def start(self):
        # 托盘只是便利功能：任何失败都不允许拖垮守护主程序
        if not HAS_WIN32:
            return
        try:
            h_inst = win32api.GetModuleHandle(None)
            wc = win32gui.WNDCLASS()
            wc.hInstance = h_inst
            wc.lpszClassName = "CastWatchTrayCls"
            wc.lpfnWndProc = self._wndproc
            try:
                win32gui.RegisterClass(wc)
            except Exception:
                pass
            self.hwnd = win32gui.CreateWindow("CastWatchTrayCls", "CastWatchTray", 0, 0, 0, 0, 0,
                                              0, 0, h_inst, None)
            if os.path.exists(ICO):
                try:
                    self.hicon = win32gui.LoadImage(0, ICO, win32con.IMAGE_ICON, 0, 0,
                                                    win32con.LR_LOADFROMFILE)
                except Exception:
                    self.hicon = None
            if not self.hicon:
                self.hicon = win32gui.LoadIcon(0, win32con.IDI_APPLICATION)
            self._notify(self.NIM_ADD)
        except Exception as e:
            # 托盘不可用：主窗口 + 联动功能照常工作
            self.hwnd = None
            print("托盘初始化失败（不影响联动）:", e)

    def _notify(self, code):
        if not self.hwnd:
            return
        try:
            nid = (self.hwnd, 1, self.NIF_ICON | self.NIF_MESSAGE | self.NIF_TIP,
                   self.WM_TRAY, self.hicon, "投屏联动守护")
            win32gui.Shell_NotifyIcon(code, nid)
        except Exception:
            pass

    def pump(self):
        if HAS_WIN32 and self.hwnd:
            try:
                win32gui.PumpWaitingMessages()
            except Exception:
                pass

    def stop(self):
        if HAS_WIN32 and self.hwnd:
            self._notify(self.NIM_DELETE)


# ---------- 开机自启 ----------
def startup_path():
    appdata = os.environ.get("APPDATA", "")
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup",
                        "投屏联动守护.vbs")


def is_autostart():
    return os.path.exists(startup_path())


def set_autostart(on):
    p = startup_path()
    try:
        if on:
            vbs = ('Set ws = CreateObject("Wscript.Shell")\n'
                   f'ws.Run """{sys.executable}"" --autostart, 0, False\n')
            with open(p, "w", encoding="utf-8") as f:
                f.write(vbs)
        else:
            if os.path.exists(p):
                os.remove(p)
        return True
    except Exception:
        return False


# ---------- GUI ----------
class App:
    def __init__(self, root, autostart=False):
        self.root = root
        self.ui = queue.Queue()
        self.root.title("投屏联动守护")
        self.root.geometry("520x640")
        self.root.resizable(False, False)
        self.root.configure(bg=BG)
        if os.path.exists(ICO):
            try:
                self.root.iconbitmap(ICO)
            except Exception:
                pass

        self.watcher = Watcher(self.ui)
        self.tray = Tray(self.toggle_window, self.toggle_enabled, self.quit_app)

        self._build_ui()
        self.watcher.start()
        self.tray.start()
        if autostart:
            self.root.withdraw()   # 开机静默启动，隐藏到托盘
            self._log("已开机自启，驻留托盘", GREEN)
        self.root.protocol("WM_DELETE_WINDOW", self.hide_window)
        self.root.after(120, self._pump)

    def _build_ui(self):
        r = self.root
        # 标题栏
        bar = tk.Frame(r, bg=BG2, height=64)
        bar.pack(fill="x")
        tk.Label(bar, text="投屏联动守护", bg=BG2, fg=TXT,
                 font=("Microsoft YaHei UI", 17, "bold")).pack(side="left", padx=20, pady=14)
        tk.Label(bar, text="连接即黑屏 · 退出才亮屏", bg=BG2, fg=TXT_SUB,
                 font=("Microsoft YaHei UI", 9)).pack(side="left", pady=14)
        self.minb = tk.Label(bar, text="—", bg=BG2, fg=TXT_SUB, font=("Segoe UI", 14), cursor="hand2")
        self.minb.pack(side="right", padx=(0, 16))
        self.minb.bind("<Button-1>", lambda e: self.hide_window())
        self.closeb = tk.Label(bar, text="✕", bg=BG2, fg=TXT_SUB, font=("Segoe UI", 12), cursor="hand2")
        self.closeb.pack(side="right")
        self.closeb.bind("<Button-1>", lambda e: self.hide_window())

        # 联动总开关
        self.sw_frame = tk.Frame(r, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        self.sw_frame.pack(fill="x", padx=18, pady=(16, 8), ipady=12)
        self.sw_dot = tk.Label(self.sw_frame, text="●", bg=CARD, fg=GREEN, font=("Segoe UI", 16))
        self.sw_dot.pack(side="left", padx=(16, 8))
        self.sw_title = tk.Label(self.sw_frame, text="联动监控：运行中", bg=CARD, fg=TXT,
                                 font=("Microsoft YaHei UI", 12, "bold"))
        self.sw_title.pack(side="left")
        self.sw_btn = tk.Button(self.sw_frame, text="暂停", width=8, bg=BG3, fg=TXT,
                                font=("Microsoft YaHei UI", 9), relief="flat", cursor="hand2",
                                command=self.toggle_enabled)
        self.sw_btn.pack(side="right", padx=16)

        # 状态卡片
        grid = tk.Frame(r, bg=BG)
        grid.pack(fill="x", padx=18, pady=6)
        self.cards = {}
        items = [
            ("proc", "Android_Dex 进程", "检测中"),
            ("dev", "手机连接", "检测中"),
            ("screen", "手机屏幕", "检测中"),
            ("virt", "投屏通道", "检测中"),
        ]
        for i, (k, label, val) in enumerate(items):
            c = tk.Frame(grid, bg=BG3, highlightbackground=LINE, highlightthickness=1)
            c.grid(row=i // 2, column=i % 2, sticky="ew", padx=4, pady=4)
            grid.columnconfigure(i % 2, weight=1)
            tk.Label(c, text=label, bg=BG3, fg=TXT_SUB,
                     font=("Microsoft YaHei UI", 9)).pack(anchor="w", padx=12, pady=(9, 0))
            v = tk.Label(c, text=val, bg=BG3, fg=YELLOW,
                         font=("Microsoft YaHei UI", 12, "bold"))
            v.pack(anchor="w", padx=12, pady=(2, 10))
            self.cards[k] = v

        # 手动按钮
        bf = tk.Frame(r, bg=BG)
        bf.pack(fill="x", padx=18, pady=10)
        b1 = tk.Button(bf, text="立即黑屏继续播", bg=PURPLE, fg="white",
                       font=("Microsoft YaHei UI", 10, "bold"), relief="flat", cursor="hand2",
                       activebackground="#6a5cf0", command=self.manual_off)
        b1.pack(side="left", expand=True, fill="x", padx=(0, 6), ipady=10)
        b2 = tk.Button(bf, text="立即恢复亮屏", bg=CYAN, fg="#04201c",
                       font=("Microsoft YaHei UI", 10, "bold"), relief="flat", cursor="hand2",
                       activebackground="#25b8a6", command=self.manual_on)
        b2.pack(side="left", expand=True, fill="x", padx=(6, 0), ipady=10)

        # 日志
        tk.Label(r, text="运行日志", bg=BG, fg=TXT_SUB,
                 font=("Microsoft YaHei UI", 9)).pack(anchor="w", padx=20, pady=(8, 2))
        lf = tk.Frame(r, bg=BG2, highlightbackground=LINE, highlightthickness=1)
        lf.pack(fill="both", expand=True, padx=18, pady=(0, 8))
        self.logbox = tk.Text(lf, bg=BG2, fg=TXT_SUB, font=("Consolas", 9),
                              relief="flat", wrap="word", height=8)
        self.logbox.pack(fill="both", expand=True, padx=6, pady=6)
        self.logbox.config(state="disabled")

        # 底部
        bot = tk.Frame(r, bg=BG)
        bot.pack(fill="x", padx=18, pady=(0, 14))
        self.auto_var = tk.IntVar(value=1 if is_autostart() else 0)
        tk.Checkbutton(bot, text="开机自动启动", variable=self.auto_var, bg=BG, fg=TXT_SUB,
                       selectcolor=BG3, activebackground=BG, font=("Microsoft YaHei UI", 9),
                       command=self.on_autostart).pack(side="left")
        tk.Button(bot, text="退出", command=self.quit_app, bg=BG3, fg=TXT_SUB,
                  font=("Microsoft YaHei UI", 9), relief="flat", cursor="hand2").pack(side="right")

        self._log("守护就绪，等待 Android_Dex 连接…", GREEN)

    # ---- 事件 ----
    def _log(self, msg, color=TXT_SUB):
        self.logbox.config(state="normal")
        self.logbox.insert("end", f"[{now()}] {msg}\n", color)
        self.logbox.tag_configure(color, foreground=color)
        self.logbox.see("end")
        self.logbox.config(state="disabled")

    def _set_card(self, key, text, color):
        self.cards[key].config(text=text, fg=color)

    def _pump(self):
        # 托盘消息
        self.tray.pump()
        # UI 队列
        try:
            while True:
                item = self.ui.get_nowait()
                if item[0] == "log":
                    self._log(item[1], item[2] if len(item) > 2 else TXT_SUB)
                elif item[0] == "autoclose":
                    # 由守护线程触发：Android_Dex 退出后自动关闭本程序
                    self.root.after(300, self.quit_app)
                elif item[0] == "status":
                    s = item[1]
                    self._set_card("proc", "运行中" if s["proc"] else "未运行",
                                   GREEN if s["proc"] else RED)
                    self._set_card("dev", s["dev"] or "未连接",
                                   GREEN if s["dev"] else RED)
                    self._set_card("screen", "已黑屏" if s["screen"] == "OFF" else
                                   ("亮屏中" if s["screen"] == "ON" else "未知"),
                                   RED if s["screen"] == "OFF" else GREEN)
                    self._set_card("virt", "正常" if s["virt"] else "未建立",
                                   GREEN if s["virt"] else YELLOW)
        except queue.Empty:
            pass
        self.root.after(120, self._pump)

    def toggle_enabled(self):
        v = not self.watcher.enabled
        self.watcher.set_enabled(v)
        self.sw_dot.config(fg=GREEN if v else RED)
        self.sw_title.config(text="联动监控：运行中" if v else "联动监控：已暂停")
        self.sw_btn.config(text="暂停" if v else "启用")
        self._log("联动已启用" if v else "联动已暂停", GREEN if v else YELLOW)

    def manual_off(self):
        dev = pick_device(self.watcher.dev)
        call_bat(BAT_OFF, dev, self.ui)

    def manual_on(self):
        dev = pick_device(self.watcher.dev)
        call_bat(BAT_ON, dev, self.ui)

    def on_autostart(self):
        ok = set_autostart(bool(self.auto_var.get()))
        self._log("开机自启已开启" if self.auto_var.get() else "开机自启已关闭",
                  GREEN if ok else RED)

    def hide_window(self):
        self.root.withdraw()

    def toggle_window(self):
        if self.root.state() == "withdrawn":
            self.root.deiconify()
            self.root.lift()
        else:
            self.root.withdraw()

    def quit_app(self):
        self.watcher.stop()
        self.tray.stop()
        self.root.destroy()


def main():
    # 单实例：已有守护在跑则本实例静默退出，避免多次启动 Android_Dex
    # 产生多个托盘图标；Mutex 在 App 对象存活期间一直持有。
    if not acquire_single_instance():
        return
    autostart = "--autostart" in sys.argv
    root = tk.Tk()
    App(root, autostart=autostart)
    root.mainloop()


if __name__ == "__main__":
    main()
