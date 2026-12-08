#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
电脑亮度控制 · GPU Gamma Ramp 版（第 4 版，带系统托盘）
适用：独显直连的笔记本（核显 phantom，Windows 亮度滑块被系统隐藏）

第 4 版新增：
  1. 关闭窗口 → 隐藏到系统托盘，不退出、亮度保持；
  2. 托盘图标纯代码自绘（Pillow 画太阳），不依赖任何外部图片；
  3. 托盘菜单可勾选「开机自动启动」（写 HKCU Run，无需管理员权限）；
  4. 再次双击程序 = 把已隐藏的窗口唤回前台（单实例，不会重复应用 gamma）；
  5. 「--tray」参数启动 = 直接静默进托盘（开机自启用这个）。

关键实现约束（别乱改）：
  * 必须一直持有 HDC 不释放，否则 DWM 会把 gamma 重置回默认；
  * 只在「打开时」和「用户动滑条时」写 gamma，静止绝不后台轮询；
    因为每次 SetDeviceGammaRamp 都会让面板闪一下。
"""
import ctypes
import json
import math
import os
import sys
import threading
import tkinter as tk
from ctypes import wintypes
from tkinter import ttk

try:
    import pystray
    from PIL import Image, ImageDraw
    HAS_TRAY = True
except Exception:  # 极端情况下没有 Pillow / pystray，退化成无托盘
    HAS_TRAY = False

APP_NAME = "DfyBrightnessCtl"
WINDOW_TITLE = "电脑亮度"

kernel32 = ctypes.windll.kernel32
user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

user32.GetDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
user32.ReleaseDC.restype = ctypes.c_int
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
gdi32.SetDeviceGammaRamp.restype = ctypes.c_int
gdi32.SetDeviceGammaRamp.argtypes = [wintypes.HDC, ctypes.c_void_p]
gdi32.GetDeviceGammaRamp.restype = ctypes.c_int
gdi32.GetDeviceGammaRamp.argtypes = [wintypes.HDC, ctypes.c_void_p]

# ── 单实例：已有实例就把它唤回前台，然后自己退出 ─────────────────
_MUTEX = kernel32.CreateMutexW(None, True, APP_NAME + "_Mutex_v4")
if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
    try:
        user32.FindWindowW.restype = wintypes.HWND
        hwnd = user32.FindWindowW(None, WINDOW_TITLE)
        if hwnd:
            user32.ShowWindow(hwnd, 9)      # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
    except Exception:
        pass
    os._exit(0)


def _base_dir():
    """PyInstaller onefile 下 __file__ 指向临时解包目录，必须用 exe 自身位置"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


CONF = os.path.join(_base_dir(), "电脑亮度控制.json")

HDC = user32.GetDC(None)          # 一直持有，绝不释放（释放 = 亮度立刻被 DWM 复位）
_lock = threading.Lock()
_ramp_cache = {}


# ── gamma 曲线 ──────────────────────────────────────────────
def make_ramp(factor):
    """factor 0.2~2.0；<1 线性压暗，>1 幂函数提亮（高光不削顶）"""
    key = round(factor, 4)
    hit = _ramp_cache.get(key)
    if hit is not None:
        return hit
    ramp = (wintypes.WORD * 768)()
    for i in range(256):
        x = i / 255.0
        v = x * factor if factor <= 1.0 else x ** (1.0 / factor)
        val = int(min(65535, max(0, round(v * 65535))))
        for c in range(3):
            ramp[c * 256 + i] = val
    _ramp_cache[key] = ramp
    return ramp


def apply_gamma(factor):
    with _lock:
        if not HDC:
            return False
        try:
            return bool(gdi32.SetDeviceGammaRamp(HDC, ctypes.byref(make_ramp(factor))))
        except Exception:
            return False


# ── 配置 ────────────────────────────────────────────────────
def load_conf():
    try:
        with open(CONF, "r", encoding="utf-8") as f:
            d = json.load(f)
        return int(d.get("percent", 100))
    except Exception:
        return 100


def save_conf(pct):
    try:
        with open(CONF, "w", encoding="utf-8") as f:
            json.dump({"percent": pct}, f)
    except Exception:
        pass


# ── 开机自启（HKCU\...\Run，普通用户权限即可） ────────────────
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _self_cmd():
    target = sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__)
    if not getattr(sys, "frozen", False):
        # 脚本模式：需要解释器全路径 + 脚本全路径
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        interp = pyw if os.path.exists(pyw) else sys.executable
        return f'"{interp}" "{target}" --tray'
    return f'"{target}" --tray'


def autostart_enabled():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, APP_NAME)
            return bool(val)
    except Exception:
        return False


def set_autostart(enable):
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_ALL_ACCESS) as k:
            if enable:
                winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, _self_cmd())
            else:
                try:
                    winreg.DeleteValue(k, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


# ── 托盘图标可见性：Win11 默认把新图标折叠进「向上箭头」溢出区 ──
# 官方没有 API，只有 HKCU\Control Panel\NotifyIconSettings\<hash>\IsPromoted
# <hash> 由 Explorer 按可执行文件路径算出，第三方算不出来，只能枚举反查。
def promote_tray_icon():
    """把本程序的托盘图标标记为「始终显示」，返回是否成功"""
    try:
        import winreg
        target = os.path.abspath(sys.executable if getattr(sys, "frozen", False)
                                 else os.path.abspath(__file__))
        base = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                              r"Control Panel\NotifyIconSettings", 0,
                              winreg.KEY_READ)
        n = winreg.QueryInfoKey(base)[0]
        for i in range(n):
            try:
                sub = winreg.EnumKey(base, i)
                k = winreg.OpenKey(base, sub, 0, winreg.KEY_READ | winreg.KEY_WRITE)
                try:
                    try:
                        path, _ = winreg.QueryValueEx(k, "ExecutablePath")
                    except FileNotFoundError:
                        winreg.CloseKey(k)
                        continue
                    if os.path.abspath(path).lower() != target.lower():
                        winreg.CloseKey(k)
                        continue
                    try:
                        cur, _ = winreg.QueryValueEx(k, "IsPromoted")
                    except FileNotFoundError:
                        cur = 0
                    if cur != 1:
                        winreg.SetValueEx(k, "IsPromoted", 0, winreg.REG_DWORD, 1)
                    winreg.CloseKey(k)
                    winreg.CloseKey(base)
                    return True
                except Exception:
                    winreg.CloseKey(k)
            except Exception:
                continue
        winreg.CloseKey(base)
    except Exception:
        pass
    return False


# ── 托盘图标：纯代码绘制，不引用任何外部图片 ──────────────────
def draw_icon(pct):
    S = 64
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    t = max(0.0, min(1.0, (pct - 20) / 180.0))     # 20%→0, 200%→1
    color = (255, int(150 + 75 * t), int(50 + 60 * t), 255)
    cx = cy = S / 2.0
    # 8 道光芒
    for i in range(8):
        a = i * math.pi / 4.0
        x1, y1 = cx + 15 * math.cos(a), cy + 15 * math.sin(a)
        x2, y2 = cx + 28 * math.cos(a), cy + 28 * math.sin(a)
        d.line([(x1, y1), (x2, y2)], fill=color, width=5)
    # 中心圆盘
    r = 13
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color)
    return img


class App:
    def __init__(self, root, silent=False):
        self.root = root
        self.silent = silent
        self.tray = None
        self.autostart_on = autostart_enabled()

        root.title(WINDOW_TITLE)
        root.attributes("-topmost", True)
        root.resizable(False, False)

        self.pct = int(max(20, min(200, load_conf())))
        self._pending = None
        self._throttle_id = None

        frm = tk.Frame(root, padx=18, pady=14)
        frm.pack(fill="both", expand=True)

        self.lbl = tk.Label(frm, text="", font=("Microsoft YaHei UI", 30, "bold"))
        self.lbl.pack()

        self.scale = ttk.Scale(frm, from_=20, to=200, orient="horizontal",
                               length=320, command=self.on_drag)
        self.scale.set(self.pct)
        self.scale.pack(pady=10)

        row = tk.Frame(frm)
        row.pack(fill="x", pady=(2, 0))
        for text, val in (("极暗 30", 30), ("夜间 50", 50), ("舒适 75", 75),
                          ("日常 100", 100), ("最亮 140", 140)):
            ttk.Button(row, text=text, width=9,
                       command=lambda v=val: self.set_pct(v)).pack(side="left", padx=2)

        tips = tk.Frame(frm)
        tips.pack(fill="x", pady=(10, 0))
        self.cb_auto = tk.Checkbutton(tips, text="开机自动启动", font=("Microsoft YaHei UI", 9),
                                      command=self.toggle_autostart)
        self.cb_auto.pack(side="left")
        if self.autostart_on:
            self.cb_auto.select()
        tk.Label(tips, text="关闭窗口 = 收进托盘", fg="#888",
                 font=("Microsoft YaHei UI", 9)).pack(side="right")

        tk.Label(frm, text="拖动即时生效　←/→ 微调 5%　Esc 收进托盘",
                 fg="#888", font=("Microsoft YaHei UI", 9)).pack(pady=(6, 0))

        root.bind("<Left>", lambda e: self.set_pct(self.pct - 5))
        root.bind("<Right>", lambda e: self.set_pct(self.pct + 5))
        root.bind("<Escape>", lambda e: self.hide_window())
        root.protocol("WM_DELETE_WINDOW", self.hide_window)

        apply_gamma(self.pct / 100.0)   # 打开时应用一次，之后静止不碰
        self._render()
        save_conf(self.pct)

        self._build_tray()
        # 托盘图标刚注册进系统，此时才存在 NotifyIconSettings 记录
        self._schedule_promote()
        if silent:
            root.withdraw()

    # Win11 首次启动时 Explorer 可能还没写 NotifyIconSettings 记录，
    # 单次尝试会漏，所以后台重试若干次，成功即停（用户无需任何手动配置）
    def _schedule_promote(self):
        def worker():
            import time
            for delay in (0.6, 1.5, 3.0, 5.0, 8.0, 12.0, 20.0):
                time.sleep(delay)
                try:
                    if promote_tray_icon():
                        return
                except Exception:
                    pass
        threading.Thread(target=worker, daemon=True).start()

    # ── 托盘 ────────────────────────────────────────────────
    def _build_tray(self):
        if not HAS_TRAY:
            return
        menu = pystray.Menu(
            pystray.MenuItem("显示窗口", self._tray_show, default=True),
            pystray.MenuItem("开机自动启动", self._tray_autostart,
                             checked=lambda item: self.autostart_on),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出（复位亮度）", self._tray_quit),
        )
        self.tray = pystray.Icon(APP_NAME, draw_icon(self.pct), WINDOW_TITLE, menu)
        threading.Thread(target=self.tray.run, daemon=True).start()

    def _tray_show(self, icon=None, item=None):
        self.root.after(0, self.show_window)

    def _tray_autostart(self, icon=None, item=None):
        self.root.after(0, self.toggle_autostart)

    def _tray_quit(self, icon=None, item=None):
        self.root.after(0, self.quit_app)

    def _refresh_tray(self):
        if self.tray is None:
            return
        try:
            self.tray.icon = draw_icon(self.pct)
            self.tray.update_menu()
        except Exception:
            pass

    # ── 窗口显隐 ────────────────────────────────────────────
    def show_window(self):
        try:
            self.root.deiconify()
            self.root.attributes("-topmost", True)
            self.root.attributes("-topmost", False)
            self.root.lift()
            self.root.focus_force()
        except Exception:
            pass

    def hide_window(self):
        """关闭窗口 = 收进托盘。gamma 保持不动，进程继续驻留。"""
        if self.tray is None:      # 没有托盘能力，只能真退出
            self.quit_app()
            return
        try:
            self.root.withdraw()
        except Exception:
            pass

    # ── 拖动 / 应用（48ms 节流，一次甩动只写最后一个值） ─────
    def _schedule_apply(self, pct):
        self._pending = pct
        if self._throttle_id is None:
            self._throttle_id = self.root.after(48, self._flush)

    def _flush(self):
        self._throttle_id = None
        if self._pending is None:
            return
        pct, self._pending = self._pending, None
        apply_gamma(pct / 100.0)
        self._refresh_tray()

    def set_pct(self, v):
        self.pct = int(max(20, min(200, v)))
        try:
            self.scale.set(self.pct)
        except Exception:
            pass
        self._render()
        self._schedule_apply(self.pct)
        save_conf(self.pct)

    def on_drag(self, _=None):
        try:
            v = int(float(self.scale.get()))
        except Exception:
            return
        if v == self.pct:
            return
        self.pct = v
        self._render()
        self._schedule_apply(self.pct)
        save_conf(self.pct)

    def _render(self):
        self.lbl.config(text=f"{self.pct}%", fg="#d00" if self.pct <= 40 else "#222")

    def toggle_autostart(self):
        self.autostart_on = not self.autostart_on
        if not set_autostart(self.autostart_on):
            self.autostart_on = not self.autostart_on     # 写失败，回退
        try:
            if self.autostart_on:
                self.cb_auto.select()
            else:
                self.cb_auto.deselect()
        except Exception:
            pass
        self._refresh_tray()

    # ── 退出：复位 gamma，然后干净退出 ───────────────────────
    def quit_app(self):
        try:
            if self._throttle_id is not None:
                self.root.after_cancel(self._throttle_id)
        except Exception:
            pass
        if self.tray is not None:
            try:
                self.tray.stop()
            except Exception:
                pass
        try:
            self.root.withdraw()
            self.root.update_idletasks()
        except Exception:
            pass

        def _reset():
            try:
                apply_gamma(1.0)
            except Exception:
                pass
            try:
                user32.ReleaseDC(None, HDC)
            except Exception:
                pass

        t = threading.Thread(target=_reset, daemon=True)
        t.start()
        t.join(1.5)
        try:
            self.root.destroy()
        except Exception:
            pass
        os._exit(0)


def main():
    silent = "--tray" in sys.argv
    root = tk.Tk()
    root.geometry("+%d+%d" % (620, 320))
    App(root, silent=silent)
    try:
        root.mainloop()
    except Exception:
        pass
    finally:
        os._exit(0)


if __name__ == "__main__":
    main()
