# -*- coding: utf-8 -*-
"""
投屏助手（GUI 版）
一键控制手机「黑屏继续投屏」与「恢复亮屏」，深色现代化界面。
新增：
  1) 右上角 X 弹选择：最小化到托盘 / 直接退出 / 取消
  2) 自定义全局快捷键（设置面板录制，配置持久化）
  3) 置顶悬浮球（可拖动、单击弹出快捷菜单）
  4) 主窗口 / 悬浮球贴边隐藏（拖到屏幕左/右边缘自动吸附隐藏，鼠标靠近边缘滑出）
基于 tkinter；托盘与全局热键用 pywin32（缺失时自动降级，不影响主功能）。
"""
import os
import re
import sys
import json
import time
import queue
import threading
import subprocess
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

# ---------------- ADB 路径（多候选自动回退） ----------------
def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def pick_adb():
    cands = [
        r"D:\Program Files\Android_Dex_Windows\Build_copy\adb-windows\adb.exe",
        os.path.join(app_dir(), "tools", "adb.exe"),
        r"E:\workbuddy\2026-12-15-11-56-21\tools\adb.exe",
    ]
    for c in cands:
        if os.path.exists(c):
            return c
    return cands[0]


ADB = pick_adb()
DEV_USB = "AMRF026127005187"
DEV_WLAN = "192.168.2.212:8023"
CREATE_NO_WINDOW = 0x08000000

# ---------------- 配置（%APPDATA%，保证可写） ----------------
CONFIG_DIR = os.path.join(os.environ.get("APPDATA", app_dir()), "TouPingAssistant")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

# win32 修饰键数值（win32con 缺失时也能用）
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN = 0x01, 0x02, 0x04, 0x08

DEFAULT_HOTKEYS = {
    "blackout": {"enabled": True,  "mods": MOD_CONTROL | MOD_ALT, "vk": 0x42},  # Ctrl+Alt+B
    "wakeup":   {"enabled": True,  "mods": MOD_CONTROL | MOD_ALT, "vk": 0x57},  # Ctrl+Alt+W
    "show":     {"enabled": True,  "mods": MOD_CONTROL | MOD_ALT, "vk": 0x48},  # Ctrl+Alt+H
    "float":    {"enabled": True,  "mods": MOD_CONTROL | MOD_ALT, "vk": 0x46},  # Ctrl+Alt+F
    "quit":     {"enabled": False, "mods": 0, "vk": 0},
}

# 动作定义：(key, 显示名, 热键ID)
ACTIONS = [
    ("blackout", "手机黑屏 · 继续投屏", 1),
    ("wakeup",   "恢复手机亮屏",        2),
    ("show",     "显示 / 隐藏主窗口",    3),
    ("float",    "显示 / 隐藏悬浮窗",    4),
    ("quit",     "退出程序",            5),
]
ACTION_NAME = {k: n for k, n, _ in ACTIONS}
ACTION_ID = {k: i for k, _, i in ACTIONS}
ID_ACTION = {i: k for k, _, i in ACTIONS}


def default_config():
    return {
        "hotkeys": json.loads(json.dumps(DEFAULT_HOTKEYS)),
        "float_enabled": False,
        "float_x": None,
        "float_y": None,
        "float_dock_side": None,   # 悬浮球贴边方向：None / "top" / "left" / "right"
        "edge_dock_main": True,    # 主窗口贴边隐藏开关
        "edge_dock_float": True,   # 悬浮球贴边隐藏开关
    }


def load_config():
    cfg = default_config()
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data.get("hotkeys"), dict):
            for k, v in data["hotkeys"].items():
                if k in cfg["hotkeys"] and isinstance(v, dict):
                    cfg["hotkeys"][k].update(v)
        for k in ("float_enabled", "float_x", "float_y", "float_dock_side",
                  "edge_dock_main", "edge_dock_float"):
            if k in data:
                cfg[k] = data[k]
    except Exception:
        pass
    return cfg


def save_config(cfg):
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


VK_NAMES = {}
for _i in range(0x30, 0x3A):
    VK_NAMES[_i] = chr(_i)
for _i in range(0x41, 0x5B):
    VK_NAMES[_i] = chr(_i)
for _i in range(1, 13):
    VK_NAMES[0x70 + _i - 1] = "F%d" % _i
VK_NAMES.update({
    0x20: "Space", 0x0D: "Enter", 0x1B: "Esc", 0x09: "Tab", 0x08: "Backspace",
    0x2E: "Del", 0x2D: "Ins", 0x24: "Home", 0x23: "End", 0x21: "PgUp", 0x22: "PgDn",
    0x25: "左", 0x26: "上", 0x27: "右", 0x28: "下", 0x2C: "PrintScr", 0x13: "Pause",
})


def fmt_hotkey(mods, vk):
    parts = []
    if mods & MOD_CONTROL:
        parts.append("Ctrl")
    if mods & MOD_ALT:
        parts.append("Alt")
    if mods & MOD_SHIFT:
        parts.append("Shift")
    if mods & MOD_WIN:
        parts.append("Win")
    name = VK_NAMES.get(vk) or (chr(vk) if 32 <= vk <= 126 else "VK%d" % vk)
    parts.append(name)
    return "+".join(parts)


# ---------------- 配色 ----------------
BG = "#12141f"
BG2 = "#1b1d2b"
CARD = "#212438"
CARD_BORDER = "#2f3350"
TXT = "#f2f3fa"
TXT_SUB = "#9aa0bd"
TXT_DIM = "#6f7592"
PURPLE = "#7b5cff"
PURPLE2 = "#a04bff"
TEAL = "#0e9f8a"
TEAL2 = "#14b89a"
GREEN = "#4ade80"
RED = "#f87171"
YELLOW = "#fbbf24"
GRAY = "#6b7089"


def res_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def run_adb(args, serial=None, timeout=30):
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
    out, _, _ = run_adb(["devices"])
    devs = []
    for row in out.splitlines():
        if "\tdevice" in row:
            devs.append(row.split("\t")[0].strip())
    return devs


def query_status(serial):
    d = {}
    out, _, _ = run_adb(["shell", "dumpsys", "power"], serial)
    m = re.search(r"mWakefulness=(\w+)", out)
    d["wake"] = m.group(1) if m else "?"
    m = re.search(r"mHoldingDisplaySuspendBlocker=(\w+)", out)
    d["render"] = m.group(1) if m else "?"
    out, _, _ = run_adb(["shell", "dumpsys", "display"], serial)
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


# ---------------- 通用黑屏控制（scrcpy 原生机制，兼容任意投屏软件） ----------------
# 原理：只改 SurfaceFlinger 面板电源(setDisplayPowerMode)，不改 Wakefulness、不改逻辑屏状态。
# 这样镜像投屏(Escrcpy)、虚拟屏投屏(Android_Dex)、第三方投屏的捕获源都不受影响。
# 通过 app_process 在手机端反射执行；jar 随 exe 打包，运行时推到 /data/local/tmp。
SCRCPY_JAR = "assets/screenctl.jar"
REMOTE_JAR = "/data/local/tmp/cast_screenctl.jar"
JAR_PUSHED = {"done": False}   # 每次运行推一次即可


def _ensure_screenctl(serial):
    """把 screenctl.jar 推到手机（每个设备会话推一次）。返回是否成功。"""
    if JAR_PUSHED["done"]:
        return True
    src = res_path(SCRCPY_JAR)
    if not os.path.exists(src):
        return False
    out, err, code = run_adb(["push", src, REMOTE_JAR], serial)
    if code == 0 or "1 file pushed" in out:
        JAR_PUSHED["done"] = True
        return True
    return False


def set_panel_power(serial, on):
    """
    设置物理面板电源（scrcpy 原生方式）。
    返回 (ok, detail)。ok=True 表示命令确实执行成功。
    """
    if not _ensure_screenctl(serial):
        return False, "screenctl.jar 未就绪"
    mode = "on" if on else "off"
    # app_process 在 shell 上下文有 hidden API 豁免
    args = ["shell", "app_process",
            "-Djava.class.path=" + REMOTE_JAR,
            "/data/local/tmp", "com.cast.ScreenCtl", mode]
    out, err, code = run_adb(args, serial)
    text = (out or "").strip()
    if "OK" in text:
        return True, text
    return False, (text or err or ("返回码 " + str(code))).strip()


# ---------------- 托盘 + 全局热键（共用消息循环窗口） ----------------
try:
    import win32gui
    import win32con
    import win32api
    HAS_WIN32 = True
except Exception:
    HAS_WIN32 = False


class Tray:
    WM_TRAY = (win32con.WM_USER + 20) if HAS_WIN32 else 0

    NIM_ADD = getattr(win32gui, "NIM_ADD", 0) if HAS_WIN32 else 0
    NIM_DELETE = getattr(win32gui, "NIM_DELETE", 2) if HAS_WIN32 else 2
    NIF_ICON = getattr(win32gui, "NIF_ICON", 2) if HAS_WIN32 else 2
    NIF_MESSAGE = getattr(win32gui, "NIF_MESSAGE", 1) if HAS_WIN32 else 1
    NIF_TIP = getattr(win32gui, "NIF_TIP", 4) if HAS_WIN32 else 4

    def __init__(self, on_event):
        self.on_event = on_event            # on_event(kind, payload)
        self.hwnd = None
        self.hicon = None

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == self.WM_TRAY:
            if lparam == win32con.WM_LBUTTONDBLCLK:
                self.on_event("show", None)
            elif lparam == win32con.WM_RBUTTONUP:
                menu = win32gui.CreatePopupMenu()
                win32gui.AppendMenu(menu, win32con.MF_STRING, 1, "显示 / 隐藏主窗口")
                win32gui.AppendMenu(menu, win32con.MF_STRING, 2, "手机黑屏 · 继续投屏")
                win32gui.AppendMenu(menu, win32con.MF_STRING, 3, "恢复手机亮屏")
                win32gui.AppendMenu(menu, win32con.MF_STRING, 4, "显示 / 隐藏悬浮窗")
                win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, "")
                win32gui.AppendMenu(menu, win32con.MF_STRING, 5, "退出")
                pos = win32gui.GetCursorPos()
                try:
                    win32gui.SetForegroundWindow(hwnd)
                except Exception:
                    pass
                cmd = win32gui.TrackPopupMenu(
                    menu, win32con.TPM_LEFTALIGN | win32con.TPM_RETURNCMD,
                    pos[0], pos[1], 0, hwnd, None)
                win32gui.DestroyMenu(menu)
                m = {1: "show", 2: "blackout", 3: "wakeup", 4: "float", 5: "quit"}
                if cmd in m:
                    self.on_event(m[cmd], None)
            return 0
        if msg == getattr(win32con, "WM_HOTKEY", 0x0312):
            self.on_event("hotkey", wparam)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def start(self):
        if not HAS_WIN32:
            return
        try:
            h_inst = win32api.GetModuleHandle(None)
            wc = win32gui.WNDCLASS()
            wc.hInstance = h_inst
            wc.lpszClassName = "CastAssistantShellCls"
            wc.lpfnWndProc = self._wndproc
            try:
                win32gui.RegisterClass(wc)
            except Exception:
                pass
            self.hwnd = win32gui.CreateWindow(
                "CastAssistantShellCls", "CastAssistantShell", 0, 0, 0, 0, 0,
                0, 0, h_inst, None)
            ico = res_path("app.ico")
            if os.path.exists(ico):
                try:
                    self.hicon = win32gui.LoadImage(
                        0, ico, win32con.IMAGE_ICON, 0, 0, win32con.LR_LOADFROMFILE)
                except Exception:
                    self.hicon = None
            if not self.hicon:
                self.hicon = win32gui.LoadIcon(0, win32con.IDI_APPLICATION)
            self._notify(self.NIM_ADD)
        except Exception as e:
            self.hwnd = None
            print("托盘初始化失败（不影响主界面）:", e)

    def _notify(self, code):
        if not self.hwnd:
            return
        try:
            nid = (self.hwnd, 1, self.NIF_ICON | self.NIF_MESSAGE | self.NIF_TIP,
                   self.WM_TRAY, self.hicon, "投屏助手")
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


# ---------------- 自绘圆角卡片 / 渐变按钮 ----------------
class StatusCard(tk.Frame):
    def __init__(self, master, title, subtitle):
        super().__init__(master, bg=BG2, highlightthickness=0)
        self.title = title
        self.subtitle = subtitle
        self.canvas = tk.Canvas(self, bg=CARD, highlightthickness=0, height=96)
        self.canvas.pack(fill="both", expand=True)
        self.dot = None
        self.value_item = None
        self._draw("—", GRAY, subtitle)

    def _round_rect(self, x1, y1, x2, y2, r=14, **kw):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
               x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
               x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.canvas.create_polygon(pts, smooth=True, **kw)

    def _draw(self, value, color, sub):
        c = self.canvas
        c.delete("all")
        self._round_rect(2, 2, 398, 94, r=14, fill=CARD, outline=CARD_BORDER, width=1)
        self.dot = c.create_oval(18, 16, 30, 28, fill=color)
        c.create_text(40, 22, text=self.title, anchor="w", fill=TXT_SUB,
                      font=("Microsoft YaHei UI", 10, "bold"))
        self.value_item = c.create_text(18, 58, text=value, anchor="w", fill=TXT,
                                        font=("Microsoft YaHei UI", 20, "bold"))
        c.create_text(18, 84, text=sub, anchor="w", fill=TXT_DIM,
                      font=("Microsoft YaHei UI", 9))

    def set_state(self, value, kind, sub=None):
        color = {"ok": GREEN, "warn": YELLOW, "bad": RED}.get(kind, GRAY)
        self._draw(value, color, sub if sub is not None else self.subtitle)


class GradientButton(tk.Canvas):
    def __init__(self, master, text, c1, c2, command, width=200, height=54):
        super().__init__(master, width=width, height=height,
                         bg=BG2, highlightthickness=0, cursor="hand2")
        self.text = text
        self.c1 = c1
        self.c2 = c2
        self.command = command
        self.hover = False
        self.disabled = False
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<Button-1>", lambda e: self._click())
        self._draw()

    @staticmethod
    def _hex(h):
        h = h.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

    def _blend(self, a, b, t):
        return tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3))

    def _round_rect(self, x1, y1, x2, y2, r=12, **kw):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
               x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
               x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.create_polygon(pts, smooth=True, **kw)

    def _draw(self):
        self.delete("all")
        w = int(self["width"])
        h = int(self["height"])
        if self.disabled:
            c1, c2, fg = "#3a3a52", "#3a3a52", "#7a7a90"
        else:
            c1, c2, fg = self.c1, self.c2, "#ffffff"
            if self.hover:
                ca, cb = self._hex(c1), self._hex(c2)
                c1 = "#%02x%02x%02x" % tuple(min(255, v + 18) for v in ca)
                c2 = "#%02x%02x%02x" % tuple(min(255, v + 18) for v in cb)
        a, b = self._hex(c1), self._hex(c2)
        for x in range(2, w - 2):
            t = x / (w - 4)
            col = self._blend(a, b, t)
            self.create_line(x, 6, x, h - 6, fill="#%02x%02x%02x" % col)
        self._round_rect(2, 2, w - 2, h - 2, r=12, outline=c2, width=1, fill="")
        self.create_text(w / 2, h / 2, text=self.text, fill=fg,
                         font=("Microsoft YaHei UI", 13, "bold"))

    def _set_hover(self, v):
        if self.disabled:
            return
        self.hover = v
        self._draw()

    def _click(self):
        if not self.disabled:
            self.command()

    def set_disabled(self, d):
        self.disabled = d
        self._draw()


# ---------------- 贴边隐藏（主窗口 / 悬浮球共用） ----------------
class EdgeDocks:
    """
    三向贴边隐藏：窗口拖到屏幕上/左/右边缘自动吸附并藏到屏幕外，
    只留一条 peek 宽的“把手”；鼠标靠近对应边缘自动滑出，离开窗口且远离边缘后缩回。

    参数：
      win         : 需要贴边的 tk 窗口
      peek        : 隐藏时露出的像素宽度
      trigger     : 鼠标距屏幕边缘多少像素内视为“靠近”
      edge_margin : 拖动结束时距边缘多少像素内判定为贴边
      size        : 可选回调，返回 (宽, 高)；悬浮球用固定尺寸
      enabled     : 功能开关
    """

    def __init__(self, win, peek=14, trigger=30, edge_margin=14,
                 size=None, enabled=True):
        self.win = win
        self.peek = peek
        self.trigger = trigger
        self.edge_margin = edge_margin
        self._size_cb = size
        self.enabled = enabled
        self.side = None       # None / "top" / "left" / "right"
        self.peeked = False    # 当前是否滑出（完整显示）

    # ---- 基础信息 ----
    def _screen(self):
        return self.win.winfo_screenwidth(), self.win.winfo_screenheight()

    def _wh(self):
        if self._size_cb:
            return self._size_cb()
        try:
            return self.win.winfo_width(), self.win.winfo_height()
        except Exception:
            return 0, 0

    def _pointer(self):
        try:
            import ctypes
            from ctypes import wintypes
            pt = wintypes.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            return pt.x, pt.y
        except Exception:
            return self.win.winfo_pointerx(), self.win.winfo_pointery()

    # ---- 对外接口 ----
    def apply_dock(self, x, y):
        """拖动结束时调用：按当前 x 决定是否贴边。"""
        if not self.enabled:
            self.side = None
            self.peeked = False
            return False
        w, h = self._wh()
        sw, sh = self._screen()
        if y <= self.edge_margin:
            self.side = "top"
        elif x <= self.edge_margin:
            self.side = "left"
        elif x + w >= sw - self.edge_margin:
            self.side = "right"
        else:
            self.side = None
        self.peeked = False
        self._position()
        return self.side is not None

    def detach(self):
        """解除贴边，恢复正常窗口。"""
        self.side = None
        self.peeked = False

    def peek_out(self):
        """主动滑出（例如单击悬浮球把手时）。"""
        if self.enabled and self.side and not self.peeked:
            self.peeked = True
            self._position()

    def restore_side(self, side):
        """启动时恢复上次贴边方向。"""
        if self.enabled and side in ("top", "left", "right"):
            self.side = side
            self.peeked = False
            self._position()

    def tick(self):
        """定时轮询：根据鼠标位置自动滑出 / 缩回。"""
        if not self.enabled or not self.side:
            return
        mx, my = self._pointer()
        sw, sh = self._screen()
        w, h = self._wh()
        wx, wy = self.win.winfo_x(), self.win.winfo_y()
        if self.side == "top":
            near = my <= self.trigger
        elif self.side == "left":
            near = mx <= self.trigger
        else:
            near = mx >= sw - self.trigger
        inside = (wx <= mx <= wx + w) and (wy <= my <= wy + h)
        if not self.peeked:
            if near:
                self.peeked = True
                self._position()
        else:
            if not inside and not near:
                self.peeked = False
                self._position()

    def _position(self):
        if not self.side:
            return
        w, h = self._wh()
        sw, sh = self._screen()
        x = self.win.winfo_x()
        y = self.win.winfo_y()
        if self.side == "top":
            y = 0 if self.peeked else (-h + self.peek)
        elif self.side == "left":
            x = 0 if self.peeked else (-w + self.peek)
        else:  # right
            x = (sw - w) if self.peeked else (sw - self.peek)
        try:
            self.win.geometry("+%d+%d" % (x, y))
        except Exception:
            pass


# ---------------- 悬浮球 ----------------
class FloatBall(tk.Toplevel):
    SIZE = 60
    TRANS = "#ff00ff"   # 透明键色：窗口/画布里这个颜色会被 Windows 抠成透明

    @staticmethod
    def _mix(c1, c2, t):
        """把两个 #rrggbb 颜色按 t(0~1) 线性混合，用于画球面渐变。"""
        r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
        r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
        r = round(r1 + (r2 - r1) * t)
        g = round(g1 + (g2 - g1) * t)
        b = round(b1 + (b2 - b1) * t)
        return "#%02x%02x%02x" % (r, g, b)

    def __init__(self, master, on_action, get_pos, on_pos,
                 get_dock_side=None, dock_enabled=True):
        super().__init__(master)
        self.master_ref = master
        self.on_action = on_action
        self.get_pos = get_pos
        self.on_pos = on_pos
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        # 圆形透明：把窗口四角抠成透明，视觉上只剩一个球
        self.configure(bg=self.TRANS)
        try:
            self.attributes("-transparentcolor", self.TRANS)
        except Exception:
            pass
        px, py = self.get_pos()
        if px is None or py is None:
            px = master.winfo_screenwidth() - self.SIZE - 24
            py = 150
        self.geometry("%dx%d+%d+%d" % (self.SIZE, self.SIZE, px, py))

        self.canvas = tk.Canvas(self, width=self.SIZE, height=self.SIZE,
                                bg=self.TRANS, highlightthickness=0, cursor="hand2")
        self.canvas.pack()
        self._draw_normal()

        self._dx = 0
        self._dy = 0
        self._moved = False
        self.canvas.bind("<ButtonPress-1>", self._down)
        self.canvas.bind("<B1-Motion>", self._move)
        self.canvas.bind("<ButtonRelease-1>", self._up)

        self.menu = tk.Menu(master, tearoff=0, bg=CARD, fg=TXT,
                            activebackground=PURPLE, activeforeground="#ffffff",
                            bd=0, font=("Microsoft YaHei UI", 10))
        self.menu.add_command(label="◈  显示 / 隐藏主窗口",
                              command=lambda: self.on_action("show"))
        self.menu.add_separator()
        self.menu.add_command(label="🌙  手机黑屏 · 继续投屏",
                              command=lambda: self.on_action("blackout"))
        self.menu.add_command(label="☀  恢复手机亮屏",
                              command=lambda: self.on_action("wakeup"))
        self.menu.add_separator()
        self.menu.add_command(label="⚙  快捷键设置",
                              command=lambda: self.on_action("settings"))
        self.menu.add_command(label="◌  关闭悬浮球（恢复主窗口）",
                              command=lambda: self.on_action("close_float"))
        self.menu.add_command(label="✕  退出程序",
                              command=lambda: self.on_action("quit"))

        # 贴边隐藏（上/左/右）
        self.edge_dock = EdgeDocks(
            self, peek=2, trigger=30, edge_margin=36,
            size=lambda: (self.SIZE, self.SIZE),
            enabled=bool(dock_enabled))

        # 确保尺寸/位置落地（避免个别环境以 1x1 显示）
        self.update_idletasks()
        side = get_dock_side() if get_dock_side else None
        if side in ("top", "left", "right"):
            self.edge_dock.restore_side(side)
        else:
            self.geometry("%dx%d+%d+%d" % (self.SIZE, self.SIZE,
                                           max(0, px), max(0, py)))
        self.after(120, self._tick_loop)

    def _tick_loop(self):
        try:
            self.edge_dock.tick()
        except Exception:
            pass
        self.after(120, self._tick_loop)

    def _draw_normal(self, hover=False):
        """液态玻璃球：球面径向渐变 + 顶部高光 + 玻璃描边，四角透明。"""
        c = self.canvas
        c.delete("all")
        s = self.SIZE
        m = 3                       # 球体外留白，保证圆外区域是透明键色
        x0, y0, x1, y1 = m, m, s - m, s - m

        # 球面主体：外圈深 -> 中心亮，多层同心圆叠加出立体渐变
        edge = "#5b40d4" if not hover else "#7d63f0"
        core = "#a98dff" if not hover else "#cbbaff"
        layers = 14
        span = x1 - x0
        for i in range(layers):
            t = i / (layers - 1.0)          # 0 外圈 -> 1 中心
            col = self._mix(edge, core, t)
            inset = span * 0.5 * (i / layers) * 0.92
            c.create_oval(x0 + inset, y0 + inset, x1 - inset, y1 - inset,
                          fill=col, outline="")

        # 顶部弧形高光（玻璃反光）
        hl = self._mix(core, "#ffffff", 0.5)
        c.create_oval(x0 + 11, y0 + 6, x1 - 12, y0 + 23, fill=hl, outline="")

        # 玻璃描边（亮白紫）
        c.create_oval(x0 + 1, y0 + 1, x1 - 1, y1 - 1,
                      outline=self._mix("#ffffff", edge, 0.3), width=2)

        # 中心图标
        c.create_text(s / 2, s / 2 + 1, text="◈", fill="#ffffff",
                      font=("Segoe UI Symbol", 22, "bold"))

    def _down(self, e):
        self._dx = e.x
        self._dy = e.y
        self._moved = False
        self._draw_normal(True)

    def _move(self, e):
        x = self.winfo_pointerx() - self._dx
        y = self.winfo_pointery() - self._dy
        self.geometry("+%d+%d" % (x, y))
        self._moved = True

    def _up(self, e):
        self._draw_normal(False)
        if not self._moved:
            # 单击贴边把手：先滑出完整悬浮球再弹菜单
            if self.edge_dock.side and not self.edge_dock.peeked:
                self.edge_dock.peek_out()
            try:
                self.menu.tk_popup(e.x_root, e.y_root)
            finally:
                self.menu.grab_release()
        else:
            # 拖动结束：判定是否贴边，并保存位置/方向
            self.edge_dock.apply_dock(self.winfo_x(), self.winfo_y())
            self.on_pos(self.winfo_x(), self.winfo_y())


# ---------------- 设置面板（录制快捷键） ----------------
class SettingsDialog(tk.Toplevel):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.title("快捷键设置")
        self.configure(bg=BG)
        self.geometry("560x620")
        self.resizable(False, False)
        self.transient(master)
        self.recording = None
        self._build()
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self.close)

    def _build(self):
        bar = tk.Frame(self, bg=PURPLE, height=56)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Label(bar, text="⌨  快捷键设置", bg=PURPLE, fg="#ffffff",
                 font=("Microsoft YaHei UI", 14, "bold")).pack(side="left", padx=18)
        tk.Label(self, text="点击「录制」后按下组合键（如 Ctrl + Alt + B），勾选启用即全局生效",
                 bg=BG, fg=TXT_SUB, font=("Microsoft YaHei UI", 9)).pack(
                     anchor="w", padx=20, pady=(14, 6))

        wrap = tk.Frame(self, bg=CARD, highlightbackground=CARD_BORDER, highlightthickness=1)
        wrap.pack(fill="x", padx=20, pady=4)

        hdr = tk.Frame(wrap, bg=CARD)
        hdr.pack(fill="x", padx=14, pady=(10, 2))
        tk.Label(hdr, text="功能", bg=CARD, fg=TXT_SUB, width=20, anchor="w",
                 font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
        tk.Label(hdr, text="快捷键", bg=CARD, fg=TXT_SUB, width=16,
                 font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
        tk.Label(hdr, text="启用", bg=CARD, fg=TXT_SUB,
                 font=("Microsoft YaHei UI", 10, "bold")).pack(side="left", padx=(10, 0))

        self.hk_btns = {}
        self.hk_vars = {}
        for key, name, _id in ACTIONS:
            row = tk.Frame(wrap, bg=CARD)
            row.pack(fill="x", padx=14, pady=5)
            tk.Label(row, text=name, bg=CARD, fg=TXT, width=20, anchor="w",
                     font=("Microsoft YaHei UI", 10)).pack(side="left")
            cfg = self.app.hotkeys[key]
            label_text = fmt_hotkey(cfg["mods"], cfg["vk"]) if cfg["vk"] else "未设置"
            b = tk.Button(row, text=label_text, bg="#2c3050", fg="#cfd3ec",
                          activebackground="#363b60", activeforeground="#fff",
                          relief="flat", font=("Consolas", 10), width=15, cursor="hand2",
                          command=lambda k=key: self.start_record(k))
            b.pack(side="left")
            self.hk_btns[key] = b
            var = tk.BooleanVar(value=bool(cfg["enabled"]))
            self.hk_vars[key] = var
            tk.Checkbutton(row, variable=var, bg=CARD, fg=TXT, selectcolor=CARD,
                           activebackground=CARD, highlightthickness=0,
                           command=lambda k=key: self.toggle_enable(k)).pack(
                               side="left", padx=(14, 0))
            tk.Button(row, text="清除", bg=CARD, fg=TXT_DIM, activebackground=CARD,
                      activeforeground=TXT, relief="flat", font=("Microsoft YaHei UI", 8),
                      cursor="hand2", command=lambda k=key: self.clear_hk(k)).pack(
                          side="left", padx=(8, 0))

        edge_box = tk.LabelFrame(self, text="窗口贴边隐藏", bg=CARD, fg=TXT_SUB,
                                 font=("Microsoft YaHei UI", 10, "bold"),
                                 labelanchor="nw", padx=10, pady=8)
        edge_box.pack(fill="x", padx=20, pady=(12, 4))
        self.v_dock_main = tk.BooleanVar(
            value=bool(self.app.cfg.get("edge_dock_main", True)))
        self.v_dock_float = tk.BooleanVar(
            value=bool(self.app.cfg.get("edge_dock_float", True)))
        for text, var, cmd in (
            ("主窗口：拖到屏幕上/左/右边缘自动隐藏，鼠标靠近边缘滑出",
             self.v_dock_main, self._toggle_dock_main),
            ("悬浮球：拖到屏幕上/左/右边缘自动半隐藏，鼠标靠近滑出",
             self.v_dock_float, self._toggle_dock_float),
        ):
            tk.Checkbutton(edge_box, text=text, variable=var, command=cmd,
                           bg=CARD, fg=TXT, selectcolor=BG2, activebackground=CARD,
                           highlightthickness=0, font=("Microsoft YaHei UI", 9),
                           anchor="w", justify="left").pack(fill="x", pady=2)

        tip = tk.Label(self,
                       text="提示：快捷键为全局热键，即使窗口最小化或隐藏也能触发。\n"
                            "若提示被占用，请换一个组合键。",
                       bg=BG, fg=TXT_DIM, font=("Microsoft YaHei UI", 9), justify="left")
        tip.pack(anchor="w", padx=20, pady=(14, 4))

        self.status = tk.Label(self, text="", bg=BG, fg=YELLOW,
                               font=("Microsoft YaHei UI", 9))
        self.status.pack(anchor="w", padx=20)

        btnbar = tk.Frame(self, bg=BG)
        btnbar.pack(fill="x", padx=20, pady=(10, 18))
        tk.Button(btnbar, text="完成", bg=PURPLE, fg="#ffffff", activebackground=PURPLE2,
                  activeforeground="#fff", relief="flat", font=("Microsoft YaHei UI", 11, "bold"),
                  padx=26, pady=6, cursor="hand2", command=self.close).pack(side="right")

        self.bind("<KeyPress>", self.on_key)

    def start_record(self, key):
        self.recording = key
        self.status.config(text="正在录制… 请按下组合键（Esc 取消）", fg=YELLOW)
        for k, b in self.hk_btns.items():
            b.config(text="按下组合键…" if k == key else
                     (fmt_hotkey(self.app.hotkeys[k]["mods"], self.app.hotkeys[k]["vk"])
                      if self.app.hotkeys[k]["vk"] else "未设置"))
        self.focus_set()

    def on_key(self, event):
        key = self.recording
        if not key:
            return
        if event.keysym == "Escape":
            self.recording = None
            self.status.config(text="已取消录制", fg=TXT_DIM)
            self._refresh_btns()
            return "break"
        state = event.state
        mods = 0
        if state & 0x0001:
            mods |= MOD_SHIFT
        if state & 0x0004:
            mods |= MOD_CONTROL
        if state & 0x0008:
            mods |= MOD_ALT
        vk = event.keycode
        if vk in (0x10, 0x11, 0x12, 0x5B, 0x5C):  # 纯修饰键忽略
            return "break"
        if not mods:
            self.status.config(text="请按带 Ctrl / Alt / Shift 的组合键", fg=YELLOW)
            return "break"

        self.recording = None
        self.app.hotkeys[key] = {"enabled": True, "mods": mods, "vk": vk}
        self.hk_vars[key].set(True)
        ok, msg = self.app.apply_hotkeys()
        self._refresh_btns()
        self.status.config(text=("已设置 " + fmt_hotkey(mods, vk) +
                                 ("  ✓ 生效" if ok else "  ⚠ " + msg)),
                           fg=GREEN if ok else RED)
        self.app.save()
        return "break"

    def toggle_enable(self, key):
        self.app.hotkeys[key]["enabled"] = bool(self.hk_vars[key].get())
        ok, msg = self.app.apply_hotkeys()
        self.status.config(text=("已保存" if ok else "⚠ " + msg),
                           fg=GREEN if ok else RED)
        self.app.save()

    def clear_hk(self, key):
        self.app.hotkeys[key] = {"enabled": False, "mods": 0, "vk": 0}
        self.hk_vars[key].set(False)
        self.app.apply_hotkeys()
        self._refresh_btns()
        self.status.config(text="已清除", fg=TXT_DIM)
        self.app.save()

    def _refresh_btns(self):
        for k, b in self.hk_btns.items():
            cfg = self.app.hotkeys[k]
            b.config(text=fmt_hotkey(cfg["mods"], cfg["vk"]) if cfg["vk"] else "未设置")

    def _toggle_dock_main(self):
        self.app.cfg["edge_dock_main"] = bool(self.v_dock_main.get())
        ed = getattr(self.app, "edge_dock", None)
        if ed:
            ed.enabled = self.v_dock_main.get()
            if not ed.enabled and ed.side:
                ed.detach()
                self.app._center()
        self.app.save()

    def _toggle_dock_float(self):
        self.app.cfg["edge_dock_float"] = bool(self.v_dock_float.get())
        win = self.app.float_win
        if win and hasattr(win, "edge_dock"):
            ed = win.edge_dock
            ed.enabled = self.v_dock_float.get()
            if not ed.enabled and ed.side:
                ed.detach()
                self.cfg_clear_float_side()
        self.app.save()

    def cfg_clear_float_side(self):
        self.app.cfg["float_dock_side"] = None

    def close(self):
        self.recording = None
        self.grab_release()
        self.destroy()


# ---------------- 关闭确认对话框 ----------------
class CloseDialog(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.choice = None
        self.overrideredirect(True)
        self.configure(bg=PURPLE)
        self.resizable(False, False)
        W, H = 400, 250
        master.update_idletasks()
        x = master.winfo_rootx() + (master.winfo_width() - W) // 2
        y = master.winfo_rooty() + (master.winfo_height() - H) // 2
        self.geometry("%dx%d+%d+%d" % (W, H, max(0, x), max(0, y)))

        card = tk.Frame(self, bg=CARD)
        card.pack(fill="both", expand=True, padx=1, pady=1)
        tk.Label(card, text="关闭投屏助手", bg=CARD, fg=TXT,
                 font=("Microsoft YaHei UI", 15, "bold")).pack(anchor="w", padx=22, pady=(20, 4))
        tk.Label(card, text="你想怎样关闭？最小化后程序会驻留在托盘 / 悬浮球，可随时唤回。",
                 bg=CARD, fg=TXT_SUB, font=("Microsoft YaHei UI", 9),
                 wraplength=350, justify="left").pack(anchor="w", padx=22, pady=(0, 16))

        b1 = tk.Button(card, text="最小化到托盘", bg=PURPLE, fg="#ffffff",
                       activebackground=PURPLE2, activeforeground="#fff", relief="flat",
                       font=("Microsoft YaHei UI", 11, "bold"), cursor="hand2",
                       command=lambda: self.pick("tray"))
        b1.pack(fill="x", padx=22, pady=4, ipady=6)
        b2 = tk.Button(card, text="直接退出程序", bg="#2c3050", fg="#cfd3ec",
                       activebackground="#363b60", activeforeground="#fff", relief="flat",
                       font=("Microsoft YaHei UI", 11, "bold"), cursor="hand2",
                       command=lambda: self.pick("quit"))
        b2.pack(fill="x", padx=22, pady=4, ipady=6)
        b3 = tk.Button(card, text="取消", bg=CARD, fg=TXT_DIM, activebackground=CARD,
                       activeforeground=TXT, relief="flat", font=("Microsoft YaHei UI", 9),
                       cursor="hand2", command=lambda: self.pick("cancel"))
        b3.pack(pady=(4, 10))

        self.transient(master)
        self.grab_set()
        self.bind("<Escape>", lambda e: self.pick("cancel"))

    def pick(self, choice):
        self.choice = choice
        self.grab_release()
        self.destroy()


# ---------------- 主程序 ----------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("投屏助手")
        self.overrideredirect(True)
        self._fix_taskbar()
        self.configure(bg=PURPLE)
        W, H = 760, 660
        self.geometry(f"{W}x{H}")
        self._center()
        self.resizable(False, False)

        self.cfg = load_config()
        self.hotkeys = self.cfg["hotkeys"]
        self.busy = False
        self.serial = None
        self.q = queue.Queue()
        self._drag = {"x": 0, "y": 0, "moved": False}
        self.float_win = None
        self.edge_dock = EdgeDocks(
            self, peek=2, trigger=30, edge_margin=40,
            enabled=bool(self.cfg.get("edge_dock_main", True)))
        self.settings_win = None
        self._hotkey_ids = set()
        self._hotkey_map = {}

        self._build()
        ico = res_path("app.ico")
        if os.path.exists(ico):
            try:
                self.iconbitmap(ico)
            except Exception:
                pass

        self.tray = Tray(self._on_sys_event)
        self.tray.start()
        self.after(150, self.apply_hotkeys)

        self.after(120, self._pump)
        threading.Thread(target=self._device_worker, daemon=True).start()
        threading.Thread(target=self._status_loop, daemon=True).start()

        if self.cfg.get("float_enabled"):
            self.after(300, self.show_float)

    # ---------- 窗口样式 ----------
    def _fix_taskbar(self):
        def apply():
            try:
                import ctypes
                u = ctypes.windll.user32
                hwnd = u.GetParent(self.winfo_id()) or self.winfo_id()
                GWL_EXSTYLE = -20
                ex = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
                ex = (ex & ~0x00000080) | 0x00040000  # 去 TOOLWINDOW，加 APPWINDOW
                u.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)
                u.ShowWindow(hwnd, 0)
                time.sleep(0.15)
                u.ShowWindow(hwnd, 5)
                u.SetForegroundWindow(hwnd)
            except Exception:
                pass
        self.after(100, apply)

    def _center(self):
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"+{(sw - 760) // 2}+{(sh - 660) // 2}")

    # ---------- UI ----------
    def _build(self):
        bar = tk.Frame(self, bg=BG2, height=60)
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        bar.bind("<ButtonPress-1>", self._drag_start)
        bar.bind("<B1-Motion>", self._drag_move)
        bar.bind("<ButtonRelease-1>", self._drag_end)

        icon_lbl = tk.Label(bar, text="◈", bg=BG2, fg=PURPLE2, font=("Segoe UI Symbol", 24))
        icon_lbl.pack(side="left", padx=(22, 8))
        icon_lbl.bind("<ButtonPress-1>", self._drag_start)
        icon_lbl.bind("<B1-Motion>", self._drag_move)
        icon_lbl.bind("<ButtonRelease-1>", self._drag_end)
        ttl = tk.Frame(bar, bg=BG2)
        ttl.pack(side="left")
        for lbl in (
            tk.Label(ttl, text="投屏助手", bg=BG2, fg=TXT,
                     font=("Microsoft YaHei UI", 15, "bold")),
            tk.Label(ttl, text="黑屏继续投屏 · 自定义快捷键 · 悬浮球", bg=BG2, fg=TXT_SUB,
                     font=("Microsoft YaHei UI", 9)),
        ):
            lbl.pack(anchor="w")
            lbl.bind("<ButtonPress-1>", self._drag_start)
            lbl.bind("<B1-Motion>", self._drag_move)
            lbl.bind("<ButtonRelease-1>", self._drag_end)

        # 标题栏右侧工具按钮：设置 / 悬浮球 / 最小化 / 关闭
        def tool_btn(txt, cmd, fg=TXT_SUB, hover="#2b2e44"):
            b = tk.Label(bar, text=txt, bg=BG2, fg=fg, font=("Segoe UI Symbol", 14),
                         cursor="hand2")
            b.pack(side="right", padx=(0, 2))
            b.bind("<Button-1>", lambda e: cmd())
            b.bind("<Enter>", lambda e: b.config(bg=hover))
            b.bind("<Leave>", lambda e: b.config(bg=BG2))
            return b

        closeb = tool_btn("✕", self.ask_close, fg=TXT_SUB, hover=RED)
        closeb.config(font=("Segoe UI", 12))
        closeb.pack_configure(padx=(0, 14))
        self.float_btn = tool_btn("◉", self.toggle_float)
        self._update_float_btn()
        tool_btn("⚙", self.open_settings)
        minb = tool_btn("—", self.hide_window)
        minb.config(font=("Segoe UI", 14))

        body = tk.Frame(self, bg=BG2)
        body.pack(fill="both", expand=True, padx=0, pady=(4, 0))

        dbar = tk.Frame(body, bg=CARD, highlightbackground=CARD_BORDER, highlightthickness=1)
        dbar.pack(fill="x", padx=22, pady=(14, 10), ipady=8)
        tk.Label(dbar, text="设备", bg=CARD, fg=TXT_SUB,
                 font=("Microsoft YaHei UI", 10, "bold")).pack(side="left", padx=(14, 8))
        self.dev_choice = tk.StringVar(value="自动检测")
        combo = ttk.Combobox(dbar, textvariable=self.dev_choice, state="readonly", width=16,
                             values=["自动检测", "USB 连接", "无线连接"])
        combo.pack(side="left", padx=(0, 10))
        combo.bind("<<ComboboxSelected>>", lambda e: self._on_device_change())
        self.btn_rescan = tk.Button(dbar, text="重新检测", bg="#2c3050", fg="#cfd3ec",
                                    activebackground="#363b60", activeforeground="#fff",
                                    relief="flat", font=("Microsoft YaHei UI", 9),
                                    padx=10, pady=3, cursor="hand2", command=self._rescan)
        self.btn_rescan.pack(side="left")
        self.dev_status = tk.Label(dbar, text="检测中…", bg=CARD, fg=YELLOW,
                                   font=("Microsoft YaHei UI", 9))
        self.dev_status.pack(side="left", padx=(14, 0))

        grid = tk.Frame(body, bg=BG2)
        grid.pack(fill="x", padx=22)
        self.c_wake = StatusCard(grid, "系统唤醒状态", "Awake = 手机未休眠")
        self.c_render = StatusCard(grid, "屏幕渲染锁", "true = 持续渲染画面")
        self.c_builtin = StatusCard(grid, "手机内置屏幕", "OFF = 已黑屏")
        self.c_cast = StatusCard(grid, "投屏通道", "含 scrcpy 虚拟屏")
        self.c_wake.grid(row=0, column=0, padx=(0, 6), pady=(0, 10))
        self.c_render.grid(row=0, column=1, padx=(6, 0), pady=(0, 10))
        self.c_builtin.grid(row=1, column=0, padx=(0, 6))
        self.c_cast.grid(row=1, column=1, padx=(6, 0))
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        btns = tk.Frame(body, bg=BG2)
        btns.pack(fill="x", padx=22, pady=(16, 12))
        self.btn_black = GradientButton(btns, "🌙  手机黑屏 · 继续投屏", PURPLE, PURPLE2,
                                        self.do_blackout, width=358, height=54)
        self.btn_wake = GradientButton(btns, "☀  恢复手机亮屏", TEAL, TEAL2,
                                       self.do_wakeup, width=358, height=54)
        self.btn_black.pack(side="left", padx=(0, 6))
        self.btn_wake.pack(side="left", padx=(6, 0))

        hint = tk.Label(body,
                        text="快捷键：黑屏 Ctrl+Alt+B ｜ 亮屏 Ctrl+Alt+W ｜ 悬浮球 Ctrl+Alt+F ｜ 可在 ⚙ 自定义",
                        bg=BG2, fg=TXT_DIM, font=("Microsoft YaHei UI", 9))
        hint.pack(anchor="w", padx=24, pady=(0, 8))

        logframe = tk.Frame(body, bg=CARD, highlightbackground=CARD_BORDER, highlightthickness=1)
        logframe.pack(fill="both", expand=True, padx=22, pady=(0, 18))
        lh = tk.Frame(logframe, bg=CARD)
        lh.pack(fill="x", padx=12, pady=(8, 2))
        tk.Label(lh, text="操作日志", bg=CARD, fg=TXT_SUB,
                 font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
        tk.Button(lh, text="清空", bg=CARD, fg=TXT_DIM, activebackground=CARD,
                  activeforeground=TXT, relief="flat", font=("Microsoft YaHei UI", 8),
                  cursor="hand2", command=lambda: self.logbox.delete("1.0", "end")).pack(side="right")
        self.logbox = tk.Text(logframe, bg="#10121c", fg="#c7cbe0", relief="flat",
                              font=("Consolas", 9), height=7, padx=8, pady=6)
        self.logbox.pack(fill="both", expand=True, padx=12, pady=(2, 10))
        for tag, col in [("info", "#c7cbe0"), ("ok", GREEN), ("warn", YELLOW),
                         ("err", RED), ("ts", "#5f6580")]:
            self.logbox.tag_config(tag, foreground=col)
        self.log("投屏助手已启动", "info")
        if not HAS_WIN32:
            self.log("未加载 pywin32：托盘/全局热键不可用，其余功能正常", "warn")

    def _drag_start(self, e):
        self._drag["x"] = e.x
        self._drag["y"] = e.y
        self._drag["moved"] = False

    def _drag_move(self, e):
        x = self.winfo_pointerx() - self._drag["x"]
        y = self.winfo_pointery() - self._drag["y"]
        self.geometry(f"+{x}+{y}")
        self._drag["moved"] = True

    def _drag_end(self, e):
        if not self._drag.get("moved"):
            return  # 只是单击：交给 tick 自动滑出
        self.edge_dock.apply_dock(self.winfo_x(), self.winfo_y())
        self._drag["moved"] = False

    # ---------- 日志 ----------
    def log(self, text, level="info"):
        ts = datetime.now().strftime("%H:%M:%S")
        self.logbox.insert("end", f"[{ts}] ", "ts")
        self.logbox.insert("end", text + "\n", level)
        self.logbox.see("end")

    # ---------- 配置 / 热键 ----------
    def save(self):
        self.cfg["hotkeys"] = self.hotkeys
        save_config(self.cfg)

    def apply_hotkeys(self):
        """注册所有启用的全局热键；返回 (是否全部成功, 提示)"""
        if not (HAS_WIN32 and getattr(self, "tray", None) and self.tray.hwnd):
            return False, "热键组件不可用"
        try:
            for hid in list(self._hotkey_ids):
                try:
                    win32gui.UnregisterHotKey(self.tray.hwnd, hid)
                except Exception:
                    pass
            self._hotkey_ids.clear()
            self._hotkey_map.clear()
            errs = []
            for key, cfg in self.hotkeys.items():
                if not cfg.get("enabled") or not cfg.get("vk"):
                    continue
                hid = ACTION_ID[key]
                try:
                    win32gui.RegisterHotKey(
                        self.tray.hwnd, hid, int(cfg["mods"]), int(cfg["vk"]))
                    self._hotkey_ids.add(hid)
                    self._hotkey_map[hid] = key
                except Exception:
                    errs.append(ACTION_NAME[key])
            if errs:
                return False, "被占用：" + "、".join(errs)
            return True, "生效"
        except Exception as e:
            return False, str(e)

    def _on_sys_event(self, kind, payload):
        # 托盘/热键回调来自消息循环（主线程），统一入队后处理，避免重入
        self.q.put(("sys", kind, payload))

    def _handle_sys(self, kind, payload):
        if kind == "show":
            self.toggle_window()
        elif kind == "hotkey":
            action = self._hotkey_map.get(payload)
            if action:
                self.log("快捷键触发：" + ACTION_NAME.get(action, action), "info")
                self.run_action(action)
        else:
            self.run_action(kind)

    def run_action(self, action):
        if action == "blackout":
            self.do_blackout()
        elif action == "wakeup":
            self.do_wakeup()
        elif action == "show":
            self.toggle_window()
        elif action == "float":
            self.toggle_float()
        elif action == "close_float":
            self.hide_float(restore_main=True)
        elif action == "settings":
            self.open_settings()
        elif action == "quit":
            self.quit_app()

    # ---------- 队列 ----------
    def _pump(self):
        self.tray.pump()
        try:
            self.edge_dock.tick()
        except Exception:
            pass
        try:
            while True:
                item = self.q.get_nowait()
                typ = item[0]
                if typ == "log":
                    self.log(item[1], item[2])
                elif typ == "status":
                    self._apply_status(item[1])
                elif typ == "dev":
                    self._apply_devices(item[1])
                elif typ == "sys":
                    self._handle_sys(item[1], item[2] if len(item) > 2 else None)
                elif typ == "done":
                    self.busy = False
                    self.btn_black.set_disabled(False)
                    self.btn_wake.set_disabled(False)
                    if item[1]:
                        self.log("===== 操作完成，状态已刷新 =====", "ok")
                    else:
                        self.log("===== 部分命令未成功，请查看日志 =====", "warn")
                    threading.Thread(target=self._status_once, daemon=True).start()
        except queue.Empty:
            pass
        self.after(120, self._pump)

    # ---------- 设备 ----------
    def _device_worker(self):
        devs = list_devices()
        self.q.put(("dev", devs))

    def _rescan(self):
        self.dev_status.config(text="检测中…", fg=YELLOW)
        threading.Thread(target=self._device_worker, daemon=True).start()

    def _apply_devices(self, devs):
        if not devs:
            self.dev_status.config(text="⚠ 未检测到已授权设备", fg=RED)
            self.log("未检测到设备，请确认 USB/无线已连接并授权调试", "err")
            self.serial = None
            return
        self.dev_status.config(text=f"● 已连接 {len(devs)} 台设备", fg=GREEN)
        self.log("检测到设备：" + ", ".join(devs), "ok")
        self.devs = devs
        self._resolve_serial()

    def _resolve_serial(self):
        choice = self.dev_choice.get()
        devs = getattr(self, "devs", [])
        if not devs:
            self.serial = None
            return
        if choice == "USB 连接":
            self.serial = next((d for d in devs if ":" not in d), devs[0])
        elif choice == "无线连接":
            self.serial = next((d for d in devs if ":" in d), devs[0])
        else:
            self.serial = next((d for d in devs if ":" not in d), devs[0])
        self.log("当前操作设备：" + self.serial, "info")

    def _on_device_change(self):
        self._resolve_serial()
        threading.Thread(target=self._status_once, daemon=True).start()

    # ---------- 状态 ----------
    def _status_loop(self):
        while True:
            if self.serial and not self.busy:
                d = query_status(self.serial)
                self.q.put(("status", d))
            time.sleep(4)

    def _status_once(self):
        if self.serial:
            d = query_status(self.serial)
            self.q.put(("status", d))

    def _apply_status(self, d):
        wake = d.get("wake", "?")
        if wake == "Awake":
            self.c_wake.set_state("Awake", "ok", "手机保持清醒，未休眠")
        elif wake in ("Dozing", "Asleep"):
            self.c_wake.set_state(wake, "bad", "已休眠，投屏会中断")
        else:
            self.c_wake.set_state(wake, "warn", "未知状态")

        render = d.get("render", "?")
        if render == "true":
            self.c_render.set_state("已锁定", "ok", "屏幕持续渲染")
        elif render == "false":
            self.c_render.set_state("已释放", "bad", "显示被系统挂起")
        else:
            self.c_render.set_state(render, "warn", "未知状态")

        builtin = d.get("builtin", "?")
        if builtin == "OFF":
            self.c_builtin.set_state("已黑屏", "ok", "屏幕电源已关闭")
        elif builtin == "ON":
            self.c_builtin.set_state("亮屏中", "warn", "屏幕当前点亮")
        else:
            self.c_builtin.set_state(builtin, "warn", "未知状态")

        scrcpy = d.get("scrcpy", "?")
        displays = d.get("displays", "?")
        if scrcpy == "ON":
            self.c_cast.set_state("正常", "ok", f"虚拟屏在线 · 显示设备 {displays}")
        elif scrcpy == "OFF":
            self.c_cast.set_state("已关闭", "bad", "虚拟屏未运行")
        else:
            self.c_cast.set_state(f"{displays} 个", "warn", "未识别到 scrcpy 屏")

    # ---------- 动作 ----------
    def _busy_on(self):
        self.busy = True
        self.btn_black.set_disabled(True)
        self.btn_wake.set_disabled(True)

    def do_blackout(self):
        if not self.serial:
            self.log("没有可用设备，请先检测", "err")
            return
        self._busy_on()
        self.log("===== 执行：手机黑屏 · 继续投屏（兼容任意投屏软件）=====", "info")
        serial = self.serial

        def step_panel_off():
            # 1) 先唤醒系统到 Awake，scrcpy 机制要求非 Dozing 状态
            run_adb(["shell", "input", "keyevent", "224"], serial)
            time.sleep(0.8)
            # 2) scrcpy 原生面板关屏：只灭面板，不动逻辑屏/唤醒态，投屏捕获不中断
            ok, detail = set_panel_power(serial, False)
            if ok:
                self.q.put(("log", "  面板电源已关闭（投屏捕获不受影响）", "ok"))
                return True
            # 3) 回退：极少数机型不支持 app_process 反射，退回旧命令
            self.q.put(("log", "  原生机制不可用(" + detail + ")，回退兼容模式", "warn"))
            run_adb(["shell", "cmd", "display", "power-off", "0"], serial)
            return True

        steps = [
            ("关闭物理屏幕（保持系统清醒、投屏继续）", step_panel_off, 1.0),
        ]
        threading.Thread(target=self._action_worker, args=(steps, True), daemon=True).start()

    def do_wakeup(self):
        if not self.serial:
            self.log("没有可用设备，请先检测", "err")
            return
        self._busy_on()
        self.log("===== 执行：恢复手机亮屏 =====", "info")
        serial = self.serial

        def step_panel_on():
            ok, detail = set_panel_power(serial, True)
            if ok:
                self.q.put(("log", "  面板电源已恢复", "ok"))
            else:
                # 回退：用电源重置命令
                self.q.put(("log", "  原生机制不可用，回退兼容模式", "warn"))
                run_adb(["shell", "cmd", "display", "power-reset", "0"], serial)
            # 确保系统唤醒 + 物理点亮
            run_adb(["shell", "input", "keyevent", "224"], serial)
            return True

        steps = [
            ("恢复屏幕电源并点亮", step_panel_on, 0.8),
        ]
        threading.Thread(target=self._action_worker, args=(steps, True), daemon=True).start()

    def _action_worker(self, steps, need_status):
        ok = True
        for label, args, delay in steps:
            self.q.put(("log", "▶ " + label, "info"))
            if callable(args):
                try:
                    step_ok = args()
                    if step_ok is False:
                        ok = False
                except Exception as e:
                    ok = False
                    self.q.put(("log", "  ✗ " + str(e), "err"))
            else:
                out, err, code = run_adb(args, self.serial)
                if code != 0:
                    ok = False
                    self.q.put(("log", "  ✗ " + (err.strip() or ("返回码 " + str(code))), "err"))
            if delay:
                time.sleep(delay)
        self.q.put(("done", ok))

    # ---------- 窗口显隐 / 悬浮球 / 设置 ----------
    def hide_window(self):
        self.withdraw()

    def toggle_window(self):
        if self.state() == "withdrawn":
            # 从托盘唤回时解除贴边并居中，避免停在屏幕外只露一条边
            if self.edge_dock.side:
                self.edge_dock.detach()
                self._center()
            self.deiconify()
            self.lift()
            self.attributes("-topmost", True)
            self.after(300, lambda: self.attributes("-topmost", False))
        else:
            self.withdraw()

    def ask_close(self):
        dlg = CloseDialog(self)
        self.wait_window(dlg)
        if dlg.choice == "tray":
            self.hide_window()
            self.log("已最小化到托盘 / 悬浮球", "info")
        elif dlg.choice == "quit":
            self.quit_app()

    def _update_float_btn(self):
        if getattr(self, "float_btn", None):
            self.float_btn.config(fg=GREEN if self.float_win else TXT_SUB)

    def show_float(self, autostart=False):
        if self.float_win and self.float_win.winfo_exists():
            return
        self.float_win = FloatBall(
            self, self.run_action,
            lambda: (self.cfg.get("float_x"), self.cfg.get("float_y")),
            self._save_float_pos,
            lambda: self.cfg.get("float_dock_side"),
            bool(self.cfg.get("edge_dock_float", True)))
        self.cfg["float_enabled"] = True
        self.save()
        self._update_float_btn()
        # 悬浮球模式：主窗口收进托盘，只留一个小图标
        if self.state() != "withdrawn":
            self.withdraw()
        self.log("悬浮球已开启，主窗口已收进托盘（可拖动悬浮球，单击弹出菜单）", "ok")

    def hide_float(self, restore_main=False):
        if self.float_win:
            try:
                self.float_win.destroy()
            except Exception:
                pass
        self.float_win = None
        self.cfg["float_enabled"] = False
        self.save()
        self._update_float_btn()
        self.log("悬浮球已关闭", "info")
        # 从悬浮球菜单关闭时，把主窗口唤回
        if restore_main and self.state() == "withdrawn":
            if self.edge_dock.side:
                self.edge_dock.detach()
                self._center()
            self.deiconify()
            self.lift()
            self.attributes("-topmost", True)
            self.after(300, lambda: self.attributes("-topmost", False))

    def toggle_float(self):
        if self.float_win and self.float_win.winfo_exists():
            self.hide_float(restore_main=True)
        else:
            self.show_float()

    def _save_float_pos(self, x, y):
        self.cfg["float_x"] = x
        self.cfg["float_y"] = y
        self.cfg["float_dock_side"] = (
            self.float_win.edge_dock.side if self.float_win else None)
        self.save()

    def open_settings(self):
        if self.settings_win and self.settings_win.winfo_exists():
            self.settings_win.lift()
            return
        self.settings_win = SettingsDialog(self, self)

    def quit_app(self):
        try:
            if HAS_WIN32 and self.tray.hwnd:
                for hid in list(self._hotkey_ids):
                    try:
                        win32gui.UnregisterHotKey(self.tray.hwnd, hid)
                    except Exception:
                        pass
                self.tray.stop()
        except Exception:
            pass
        if self.float_win:
            try:
                self.float_win.destroy()
            except Exception:
                pass
        self.destroy()


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
