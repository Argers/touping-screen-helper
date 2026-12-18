# -*- coding: utf-8 -*-
"""IFEO 挂钩的安装 / 卸载 / 查询（winreg，无需 reg.exe）"""
import os
import sys
import winreg

TARGET = "Android_Dex.exe"
# 64 位程序，写 64 位视图
IFEO_PATH = ("SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion"
             "\\Image File Execution Options\\" + TARGET)
VIEW = winreg.KEY_WOW64_64KEY


def launcher_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "dex_launcher.exe")


def status():
    try:
        k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, IFEO_PATH, 0,
                           winreg.KEY_READ | VIEW)
        v, _ = winreg.QueryValueEx(k, "Debugger")
        return v
    except FileNotFoundError:
        return None
    except Exception as e:
        return f"ERR:{e}"


def enable():
    launcher = launcher_path()
    if not os.path.exists(launcher):
        return False, f"找不到启动器：{launcher}"
    try:
        key = winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, IFEO_PATH, 0,
                                 winreg.KEY_ALL_ACCESS | VIEW)
        winreg.SetValueEx(key, "Debugger", 0, winreg.REG_SZ, launcher)
        winreg.CloseKey(key)
        return True, "已启用：Android_Dex 启动将自动带起守护"
    except PermissionError:
        return False, "权限不足：请以管理员身份运行"
    except Exception as e:
        return False, f"启用失败：{e}"


def disable():
    try:
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, IFEO_PATH, 0,
                             winreg.KEY_ALL_ACCESS | VIEW)
        try:
            winreg.DeleteValue(key, "Debugger")
        except FileNotFoundError:
            pass
        winreg.CloseKey(key)
        return True, "已关闭：Android_Dex 启动不再带起守护"
    except FileNotFoundError:
        return True, "本来就是关闭状态"
    except PermissionError:
        return False, "权限不足：请以管理员身份运行"
    except Exception as e:
        return False, f"关闭失败：{e}"


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "enable":
        ok, msg = enable()
    elif cmd == "disable":
        ok, msg = disable()
    else:
        v = status()
        msg = f"当前挂钩：{v}" if v else "当前未挂钩"
        print(msg)
        sys.exit(0)
    print(("OK " if ok else "FAIL ") + msg)
