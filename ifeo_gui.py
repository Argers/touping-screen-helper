# -*- coding: utf-8 -*-
"""联动挂钩控制面板：一键启用/关闭 Android_Dex 带动守护"""
import os
import sys
import ctypes
import tkinter as tk
from tkinter import messagebox

import ifeo_ctl

BG = "#0f1117"
BG2 = "#171a23"
CARD = "#1b1f2a"
TXT = "#e8ebf2"
SUB = "#8b93a7"
GREEN = "#38d39f"
RED = "#ff5c7c"
CYAN = "#2dd4bf"
LINE = "#2a2f3e"


def run_as_admin():
    if ctypes.windll.shell32.IsUserAnAdmin():
        return True
    exe = sys.executable
    params = " ".join(sys.argv[1:])
    ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)
    return False


class App:
    def __init__(self, root):
        self.root = root
        root.title("投屏联动挂钩控制")
        root.geometry("460x400")
        root.resizable(False, False)
        root.configure(bg=BG)
        ico = os.path.join(ifeo_ctl.os.path.dirname(os.path.abspath(__file__)), "app.ico")
        if os.path.exists(ico):
            try:
                root.iconbitmap(ico)
            except Exception:
                pass
        self.build()

    def build(self):
        r = self.root
        bar = tk.Frame(r, bg=BG2, height=60)
        bar.pack(fill="x")
        tk.Label(bar, text="投屏联动挂钩", bg=BG2, fg=TXT,
                 font=("Microsoft YaHei UI", 16, "bold")).pack(side="left", padx=18, pady=12)

        card = tk.Frame(r, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill="x", padx=18, pady=(18, 8), ipady=10)
        tk.Label(card, text="作用", bg=CARD, fg=SUB,
                 font=("Microsoft YaHei UI", 9)).pack(anchor="w", padx=16, pady=(8, 0))
        tk.Label(card, text="打开 Android_Dex 时，自动启动「投屏联动守护」\n"
                           "连接成功即黑屏、断开即亮屏，软件更新也不失效",
                 bg=CARD, fg=TXT, justify="left",
                 font=("Microsoft YaHei UI", 10)).pack(anchor="w", padx=16, pady=(4, 10))

        self.status_lbl = tk.Label(r, text="", bg=BG, fg=SUB,
                                   font=("Microsoft YaHei UI", 10))
        self.status_lbl.pack(anchor="w", padx=20, pady=(6, 2))
        self.refresh()

        b1 = tk.Button(r, text="启用联动（需管理员）", command=self.on_enable,
                       bg=GREEN, fg="#04201c", font=("Microsoft YaHei UI", 11, "bold"),
                       relief="flat", cursor="hand2")
        b1.pack(fill="x", padx=18, pady=(10, 4), ipady=10)
        b2 = tk.Button(r, text="关闭联动", command=self.on_disable,
                       bg=RED, fg="white", font=("Microsoft YaHei UI", 11, "bold"),
                       relief="flat", cursor="hand2")
        b2.pack(fill="x", padx=18, pady=4, ipady=10)
        b3 = tk.Button(r, text="刷新状态", command=self.refresh,
                       bg=BG2, fg=SUB, font=("Microsoft YaHei UI", 10),
                       relief="flat", cursor="hand2")
        b3.pack(fill="x", padx=18, pady=4, ipady=6)

        tk.Label(r, text="提示：开启后请重启一次 Android_Dex 生效",
                 bg=BG, fg=SUB, font=("Microsoft YaHei UI", 9)).pack(pady=(8, 0))

    def refresh(self):
        v = ifeo_ctl.status()
        if not v:
            self.status_lbl.config(text="● 当前状态：未启用", fg=SUB)
        elif str(v).startswith("ERR"):
            self.status_lbl.config(text="● 读取失败：" + str(v), fg=RED)
        else:
            self.status_lbl.config(text="● 当前状态：已启用", fg=GREEN)

    def on_enable(self):
        ok, msg = ifeo_ctl.enable()
        self.refresh()
        messagebox.showinfo("结果", msg)

    def on_disable(self):
        ok, msg = ifeo_ctl.disable()
        self.refresh()
        messagebox.showinfo("结果", msg)


def main():
    if not run_as_admin():
        return
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
