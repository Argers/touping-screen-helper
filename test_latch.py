# -*- coding: utf-8 -*-
"""确定性验证守护会话锁存逻辑：注入状态序列，检查 call_bat 调用。
(running, dev, virt)  virt=scrcpy虚拟屏(app是否投屏)
要求：
  1) 手机未连上(无virt) -> 不黑屏
  2) 投屏建立(virt出现) -> 黑屏1次并锁存
  3) app反复开关(virt消失/重现, Dex仍在) -> 保持黑屏, 无切换
  4) Dex退出 -> 亮屏1次
"""
import queue
import cast_watch as cw

DEV = "TESTDEVICE"
seq = []
def add(running, dev, virt, n):
    for _ in range(n):
        seq.append((running, dev, virt))

add(False, True,  False, 3)   # A: Dex没运行              -> 无动作
add(True,  True,  False, 4)   # B: Dex运行但手机未连上(无虚拟屏) -> 不黑屏
add(True,  True,  True,  3)   # C: 投屏建立               -> 黑屏1次(锁存)
add(True,  True,  False, 3)   # D: app退出,虚拟屏消失     -> 保持黑屏
add(True,  True,  True,  3)   # E: 又开app                -> 保持黑屏
add(True,  True,  False, 3)   # F: 又关app                -> 保持黑屏
add(False, True,  False, 4)   # G: Dex退出                -> 亮屏1次

events = []
idx = [0]
w = [None]

def fake_proc_running():
    i = idx[0]
    idx[0] += 1
    if i >= len(seq):
        w[0].stop()
        return False, ""
    return seq[i][0], ""

def fake_pick_device(preferred=None):
    return seq[min(idx[0] - 1, len(seq) - 1)][1]

def fake_has_virtual_display(dev):
    return seq[min(idx[0] - 1, len(seq) - 1)][2]

def fake_screen_state(dev):
    return "ON"

def fake_call_bat(bat, dev, ui):
    events.append(("黑屏" if "黑屏" in bat else "亮屏", dev))

cw.proc_running = fake_proc_running
cw.pick_device = fake_pick_device
cw.has_virtual_display = fake_has_virtual_display
cw.screen_state = fake_screen_state
cw.call_bat = fake_call_bat
cw.POLL_SEC = 0.01

w[0] = cw.Watcher(queue.Queue())
w[0].start()
w[0].join(timeout=10)

print("=" * 56)
print("call_bat 调用序列:", events)
print("=" * 56)
ok = (len(events) == 2 and events[0][0] == "黑屏" and events[1][0] == "亮屏")
if ok:
    print("OK 通过：未连上不黑屏 -> 投屏建立黑屏1次 -> app反复开关无切换 -> Dex退出亮屏1次")
else:
    print("FAIL 失败：实际调用与预期不符（预期恰好 [黑屏, 亮屏] 两次）")
