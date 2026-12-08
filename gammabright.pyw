#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GammaBright - 独显直连笔记本的屏幕亮度控制

原理：独显直连（MUX）时核显被摘除，Windows 的背光控制通道整条失效，
      设置里连亮度滑块都不显示。本程序改用显卡输出末段的 gamma ramp
      （SetDeviceGammaRamp）压低/抬高输出曲线，达到"调亮调暗"的效果。

注意：gamma 作用在扫描输出阶段，任何截图（含 mss / 打印屏幕）都抓不到变化，
      验证只能靠肉眼。

License: MIT-0 (MIT No Attribution) —— 见 LICENSE 文件。
"""
import ctypes
import json
import os
import sys
import time
from ctypes import wintypes

APP_NAME = "GammaBright"
CONF_NAME = "gammabright.json"
MIN_PCT, MAX_PCT = 20, 200

gdi32 = ctypes.windll.gdi32
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

user32.GetDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
gdi32.SetDeviceGammaRamp.argtypes = [wintypes.HDC, ctypes.c_void_p]
gdi32.GetDeviceGammaRamp.argtypes = [wintypes.HDC, ctypes.c_void_p]

MONITORENUMPROC = ctypes.WINFUNCTYPE(
    wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
    ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
user32.EnumDisplayMonitors.argtypes = [
    wintypes.HDC, ctypes.c_void_p, MONITORENUMPROC, wintypes.LPARAM]


def conf_path():
    base = os.path.dirname(os.path.abspath(sys.argv[0]))
    if getattr(sys, "frozen", False):
        base = os.path.dirname(os.path.abspath(sys.executable))
    return os.path.join(base, CONF_NAME)


# 所有显示器的 HDC，一直持有不释放：一旦释放 DWM 会立刻把 ramp 重置回默认
_HDCS = []


def acquire_dcs():
    """枚举所有显示器，各自取一个长期持有的 HDC"""
    global _HDCS
    release_dcs()
    found = []

    def cb(hmon, hdc, rect, data):
        h = user32.GetDC(hmon)
        if h:
            found.append(h)
        return True

    user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(cb), 0)
    if not found:                       # 兜底：桌面 DC
        h = user32.GetDC(None)
        if h:
            found.append(h)
    _HDCS = found
    return len(_HDCS)


def release_dcs():
    global _HDCS
    for h in _HDCS:
        try:
            user32.ReleaseDC(None, h)
        except Exception:
            pass
    _HDCS = []


def make_ramp(factor):
    """factor 0.2~2.0
    <1 线性压暗（暗部不糊成一片）
    >1 幂函数提亮（高光不削顶）"""
    ramp = (wintypes.WORD * 768)()
    for i in range(256):
        x = i / 255.0
        v = x * factor if factor <= 1.0 else x ** (1.0 / factor)
        val = int(min(65535, max(0, round(v * 65535))))
        for c in range(3):
            ramp[c * 256 + i] = val
    return ramp


def apply_pct(pct, dcs=None):
    ramp = make_ramp(pct / 100.0)
    ok = 0
    for h in (dcs if dcs is not None else _HDCS):
        try:
            if gdi32.SetDeviceGammaRamp(h, ctypes.byref(ramp)):
                ok += 1
        except Exception:
            pass
    return ok


def read_mid(h):
    buf = (wintypes.WORD * 768)()
    try:
        gdi32.GetDeviceGammaRamp(h, ctypes.byref(buf))
        return buf[128]
    except Exception:
        return -1


def load_pct():
    try:
        with open(conf_path(), "r", encoding="utf-8") as f:
            return int(max(MIN_PCT, min(MAX_PCT, json.load(f).get("percent", 100))))
    except Exception:
        return 100


def save_pct(pct):
    try:
        with open(conf_path(), "w", encoding="utf-8") as f:
            json.dump({"percent": pct}, f)
    except Exception:
        pass


def single_instance():
    """命名互斥体，避免开两个实例互相抢 ramp"""
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    h = kernel32.CreateMutexW(None, False, "Global\\GammaBright_SingleInstance")
    return h, kernel32.GetLastError() != 183      # 183 = ERROR_ALREADY_EXISTS


def cli_apply(pct):
    """命令行模式：设完立即退出（给脚本 / 开机自启用）"""
    acquire_dcs()
    ok = apply_pct(pct)
    time.sleep(0.15)                     # 等 DWM 同步一次，再补写
    apply_pct(pct)
    return ok


def run_gui():
    import tkinter as tk
    from tkinter import ttk

    acquire_dcs()
    pct = load_pct()

    root = tk.Tk()
    root.title(APP_NAME)
    root.attributes("-topmost", True)
    root.resizable(False, False)
    root.configure(bg="#f7f7f8")

    frm = tk.Frame(root, padx=18, pady=14, bg="#f7f7f8")
    frm.pack(fill="both", expand=True)

    lbl = tk.Label(frm, text="", font=("Microsoft YaHei UI", 30, "bold"), bg="#f7f7f8")
    lbl.pack()

    scale = ttk.Scale(frm, from_=MIN_PCT, to=MAX_PCT, orient="horizontal", length=320)
    scale.set(pct)
    scale.pack(pady=10)

    state = {"pct": pct, "last": None}

    def set_pct(v, from_scale=False):
        v = int(max(MIN_PCT, min(MAX_PCT, v)))
        state["pct"] = v
        if not from_scale:
            scale.set(v)
        apply_pct(v)
        state["last"] = v
        lbl.config(text="%d%%" % v, fg="#d00" if v <= 40 else "#222")
        save_pct(v)

    def on_drag(_=None):
        v = int(float(scale.get()))
        if v != state["pct"]:
            set_pct(v, from_scale=True)

    scale.config(command=on_drag)

    row = tk.Frame(frm, bg="#f7f7f8")
    row.pack(fill="x", pady=(2, 0))
    for text, val in (("极暗 30", 30), ("夜间 50", 50), ("舒适 75", 75),
                      ("日常 100", 100), ("最亮 140", 140)):
        ttk.Button(row, text=text, width=9,
                   command=lambda v=val: set_pct(v)).pack(side="left", padx=2)

    tk.Label(frm, text="拖动滑条即时生效　←/→ 微调 5%　Esc 关闭",
             fg="#888", bg="#f7f7f8", font=("Microsoft YaHei UI", 9)).pack(pady=(8, 0))

    root.bind("<Left>", lambda e: set_pct(state["pct"] - 5))
    root.bind("<Right>", lambda e: set_pct(state["pct"] + 5))
    root.bind("<Escape>", lambda e: close())

    def keep_alive():
        """全屏切换 / 改分辨率后 DWM 会重置 ramp，每 2 秒校对补写"""
        try:
            if state["last"] is not None and _HDCS:
                want = make_ramp(state["last"] / 100.0)[128]
                if abs(read_mid(_HDCS[0]) - want) > 800:
                    apply_pct(state["last"])
        except Exception:
            pass
        root.after(2000, keep_alive)

    def close():
        apply_pct(100)                    # 复位，别把系统留在暗状态
        release_dcs()
        try:
            root.destroy()
        except Exception:
            pass

    root.protocol("WM_DELETE_WINDOW", close)
    set_pct(pct)
    root.after(2000, keep_alive)

    w, h = 420, 210
    root.update_idletasks()
    root.geometry("%dx%d+%d+%d" % (w, h, (root.winfo_screenwidth() - w) // 2, 160))
    root.mainloop()


def main():
    argv = sys.argv[1:]
    if ("-h" in argv) or ("--help" in argv):
        print("用法: %s [--set 20~200] [--exit]" % os.path.basename(sys.argv[0]))
        print("  不带参数      打开图形界面")
        print("  --set 60     直接设成 60% 并打开界面")
        print("  --set 60 --exit  设完立即退出（脚本 / 开机自启用）")
        return

    pct = None
    if "--set" in argv:
        try:
            pct = int(max(MIN_PCT, min(MAX_PCT, int(argv[argv.index("--set") + 1]))))
        except Exception:
            pct = None

    if pct is not None and "--exit" in argv:
        cli_apply(pct)
        save_pct(pct)
        release_dcs()
        return

    hmutex, first = single_instance()
    if not first:
        print(APP_NAME + " 已在运行")
        return

    if pct is not None:
        save_pct(pct)
    run_gui()


if __name__ == "__main__":
    main()
