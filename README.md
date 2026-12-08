# 电脑亮度控制 · DfyBrightnessCtl

> 给「Windows 亮度滑块整个消失」的独显直连笔记本用的亮度调节工具。
> 单文件 EXE，**不需要安装 Python、不需要装运行库、双击就能用**。

![license](https://img.shields.io/badge/license-MIT--0-blue)
![platform](https://img.shields.io/badge/platform-Windows%2010%2F11-lightgrey)
![python](https://img.shields.io/badge/python-3.9%2B-yellow)

---

## 一、它解决什么问题

不少游戏本（尤其是开了 **MUX 独显直连** 的机型）会出现这种情况：

- `设置 → 系统 → 显示` 里**「亮度」整栏不见了**，不是灰掉，是根本没有；
- `Fn + 亮度键` 没反应；
- 网上说的「电源选项里调」也没用。

这不是系统坏了，是**硬件拓扑**导致的，见下文技术原理。本工具绕过那条断掉的链路，
直接改写显卡的输出曲线来做「亮度」调节。

## 二、快速开始

### 方式 A：直接用（推荐，零依赖）

1. 到 [Releases](../../releases) 下载 `GammaBright.exe`；
2. 放到任意目录（建议不要放 C 盘根目录或 Program Files，避免权限问题）；
3. 双击运行 → 拖滑条即可。

无需安装、无需 .NET、无需 Python、无需管理员权限。

### 方式 B：从源码跑

```bash
pip install pillow pystray
pythonw gammabright.pyw
```

## 三、功能

| 功能 | 说明 |
|---|---|
| 亮度滑条 | 20% ~ 200%，实时生效 |
| 5 个预设 | 极暗 30 / 夜间 50 / 舒适 75 / 日常 100 / 最亮 140 |
| 键盘操作 | `←` `→` 微调 5%，`Esc` 关闭 |
| **关闭 = 收进托盘** | 点 × 不退出，亮度继续保持，托盘图标常驻 |
| **托盘图标自绘** | 用 Pillow 在内存里画太阳，不引用任何外部图片文件 |
| **图标自动固定到可见区** | 首次运行自动写 `IsPromoted`，不会被 Win11 折叠进「向上箭头」溢出区 |
| **开机自启（可选）** | 托盘菜单里勾选，写 `HKCU\...\Run`，无需管理员；默认关闭 |
| 单实例 | 重复双击不会开第二个，而是把已隐藏的窗口唤回前台 |
| 配置持久化 | 亮度值存 `GammaBright.json`，下次启动恢复 |

## 四、技术原理

### 4.1 为什么系统亮度滑块会消失

Windows 的亮度控制链是：

```
设置 UI  →  ACPI 背光接口 _BCM  →  显卡驱动 (WDDM)  →  eDP 面板背光
```

其中 `_BCM` 这条 ACPI 通道**由「正在驱动显示输出的那块 GPU」负责注册**。多 GPU 笔记本
通常由**核显（iGPU）**注册，独显只做渲染、不算显示适配器。

一旦 BIOS 里把屏幕切到 **MUX 直连独显**（Discrete / dGPU only）：

| 现象 | 技术原因 |
|---|---|
| 核显变成「幽灵设备」 | `CM_PROB_PHANTOM`，PCI 总线上已经枚举不到它 |
| 亮度滑块消失 | 核显不在位 → 不再有驱动注册 `_BCM` → Windows 认为这台机器「不支持亮度控制」 |
| `Fn` 亮度键失效 | 同上，按键产生的 ACPI 事件没有接收方 |
| WMI 亮度接口「假成功」 | `WmiMonitorBrightnessMethods` 仍存在、101 档齐全、读写都返回成功，但**值写进注册表就完了，面板根本不响应** |

NVIDIA 驱动里有个开关 `EnableBrightnessControl`（DWORD），理论上可以让它接管背光接口：

```
HKLM\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0000
    EnableBrightnessControl = 1
```

**实测：在部分机型上无效。** 尤其在面板背光由 **EC（嵌入式控制器）直接驱动**、不实现
标准 `_BCM` 的机型上，加了这个值重启后滑块依然不出现。本工具作者的机器
（机械革命 `23090RA98C`，RTX 4060 Laptop，面板 `TL160ADMP11-0`）就属于这一类。

进一步实验还排除了 EC 直写：**对 EC 全表做高频采样，同时反复按 `Fn` 亮度键，
20 秒内没有任何寄存器出现跟随亮度的单调变化** —— 说明这台机器的 EC 没有暴露可写的
背光寄存器，或者说背光不归 EC 的通用寄存器管。

> 结论：在这类机器上，「系统原生亮度」这条路在硬件层面就没接上，不是设置藏起来了。

### 4.2 本工具的做法：GPU Gamma Ramp

既然显示输出一定存在，那就改**显示输出本身**。

```c
BOOL SetDeviceGammaRamp(HDC hdc, LPVOID lpRamp);
```

`lpRamp` 是 768 个 `WORD`（3 通道 × 256 项，每项 0~65535），即 R/G/B 三条查找表。
每一档输入值经查表后映射到输出值，作用于 **GPU 扫描输出（scan-out）阶段的最后一步**。

曲线生成（`make_ramp`）：

```
factor <= 1.0 :  v = x * factor          # 线性压暗，整体等比降低
factor >  1.0 :  v = x ** (1 / factor)   # 幂函数提亮，暗部抬升、高光不削顶
val = round(v * 65535)
```

为什么提亮用幂函数而不是乘法：线性放大到 1.2 倍时，`x=1.0` 会溢出到 65535 以上被截断，
高光死白一片；幂函数则以 `(0,0) (1,1)` 为不动点，只抬暗部、亮部自然收敛。

### 4.3 三个必须遵守的实现约束

这三条是踩坑换来的，改代码时别动：

**① 必须长期持有 HDC，绝不 ReleaseDC**

```python
HDC = user32.GetDC(None)   # 进程生命周期内一直拿着
```

一旦 `ReleaseDC`，DWM 会在下一次合成时把 gamma ramp 重置回默认值，表现为
「滑动条松开手，亮度自己弹回去」。

**② 静止时绝不后台轮询写 gamma**

每一次 `SetDeviceGammaRamp` 都会让面板做一次 LUT 切换，肉眼看就是**闪一下**。
如果每 2 秒重写一次做「保活」，屏幕会持续轻微闪烁。

本工具的策略：**只在「程序打开时」和「用户拖动滑条时」写**，静止时完全不碰。

**③ 拖动必须节流**

滑条 `command` 在拖动过程中每像素都会触发一次。直接用会导致几十次连续 LUT 切换，
看起来就是疯狂闪烁。所以引入 48ms 节流：拖动过程中只重置定时器，松手后才写最终值。

**附带收获**：早期版本闪烁的另一个原因是**同时跑了两个实例**，两个进程各写各的 ramp，
屏幕就在两个值之间来回跳。故引入**命名 Mutex 单实例锁**：

```python
_MUTEX = kernel32.CreateMutexW(None, True, APP_NAME + "_Mutex_v4")
if kernel32.GetLastError() == 183:   # ERROR_ALREADY_EXISTS
    # 找到已有窗口 → ShowWindow(SW_RESTORE) + SetForegroundWindow → 自己 exit
```

**这也是重复双击程序会把窗口唤回前台的原因**：不是开新窗口，是把旧窗口叫出来。

### 4.4 为什么 Gamma 和「真背光」观感不同

| | Gamma Ramp | 真背光（PWM/DC 调光） |
|---|---|---|
| 功耗 | 不变，灯管还是最亮 | 降低 |
| 黑位 | 灰的会被压成纯黑，**暗部细节丢失** | 整体等比变暗，细节保留 |
| 最小亮度 | 有个下限（再压就全黑了） | 可以到很暗 |

所以 gamma 版在低亮度下会「糊掉暗部细节」，这是原理决定的，不是实现缺陷。
对本项目的目标（滑块消失的机器上先有个能用的调节手段）来说，这是可接受的取舍。

### 4.5 托盘图标为什么需要额外处理

Windows 11 会**默认把所有新出现的托盘图标折叠进「向上箭头」溢出区**，用户第一反应
就是「图标没出现 / 这程序是不是没托盘」。

这个「是否固定显示」的状态存在：

```
HKCU\Control Panel\NotifyIconSettings\<hash>
    ExecutablePath  REG_SZ    <exe 绝对路径>
    IsPromoted      REG_DWORD 0 | 1     # 1 = 固定到托盘可见区
```

官方**没有提供任何 API** 来设置它，而 `<hash>` 是 Explorer 根据可执行文件路径等
内部规则算出来的，第三方算不出来。

解法：**枚举全部子键，按 `ExecutablePath` 反查**，命中后写 `IsPromoted=1`。

```python
for i in range(winreg.QueryInfoKey(base)[0]):
    k = winreg.OpenKey(base, winreg.EnumKey(base, i), 0, KEY_READ | KEY_WRITE)
    if winreg.QueryValueEx(k, "ExecutablePath")[0].lower() == target.lower():
        winreg.SetValueEx(k, "IsPromoted", 0, winreg.REG_DWORD, 1)
```

**时序要求**：这个注册表项是 Explorer 在图标真正出现后才创建的。程序刚启动那几百毫秒
它还不存在，只调一次必然失败。所以用退避重试：

```python
for delay in (0.6, 1.5, 3.0, 5.0, 8.0, 12.0, 20.0):
    time.sleep(delay)
    if promote_tray_icon():
        break
```

**用户视角：双击打开，图标自动固定到可见区，不需要任何手动配置。**

### 4.6 开机自启

写用户级 Run 键，不需要管理员权限、不需要计划任务、不写服务：

```
HKCU\Software\Microsoft\Windows\CurrentVersion\Run
    DfyBrightnessCtl = "<exe 全路径>" --tray
```

`--tray` 表示**静默启动，直接进托盘不开窗口**，避免开机时弹一个窗口出来。

脚本模式（未打包）会自动补上 `pythonw.exe` 的完整路径，所以两种模式共用同一份代码。

### 4.7 单文件 EXE 打包的两个坑

**坑 1：`__file__` 指向临时解包目录**

PyInstaller `--onefile` 运行时会把内容解压到 `%TEMP%\_MEIxxxx`，
此时 `os.path.dirname(__file__)` 指向那个临时目录 —— 配置文件会写到里面，
程序一退就被清理，等于配置永远存不住。

正确写法：

```python
def _base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))   # exe 自身所在目录
    return os.path.dirname(os.path.abspath(__file__))
```

**坑 2：托盘依赖必须显式确认已打进包**

`pystray` 和 `Pillow` 都是动态 import 的，PyInstaller 有时会漏。
打包后检查体积能快速判断：纯 tkinter 约 10 MB，带上 Pillow 后约 31 MB。
若仍是 10 MB，说明依赖没进去，托盘会静默失效（代码里有 `HAS_TRAY` 兜底，不崩，但没图标）。

打包命令：

```bash
pyinstaller --noconfirm --onefile --windowed \
  --name "电脑亮度控制" \
  --icon brightness.ico \
  电脑亮度控制.pyw
```

## 五、兼容性

| 环境 | 状态 |
|---|---|
| Windows 11 / Windows 10 | ✅ |
| 独显直连（核显 phantom） | ✅ 本工具的目标场景 |
| 混合模式 / 单显卡 | ✅ 可用（但系统滑块本来就有，没必须先用它） |
| 需要管理员权限 | ❌ 不需要 |
| 需要 Python / .NET / VC++ 运行库 | ❌ 都不需要 |

**已知限制**

- 全屏独占（exclusive fullscreen）游戏里，gamma 可能被游戏自己在初始化时覆盖掉。
  无边框窗口模式一般没问题。
- HDR 开启时，gamma ramp 对 SDR 内容生效路径不同，效果可能不明显。
- 多显示器时只作用于主显示器（`GetDC(None)` 拿的是主屏 DC）。
- 这是**软件层**亮度，不省电。

## 六、协议与来源声明

### 6.1 本仓库协议

**MIT No Attribution（MIT-0）** —— 见 [LICENSE](LICENSE)。

可以随便用、改、商用、闭源分发，**不需要保留版权声明**。

### 6.2 关于第三方「混合协议」的边界说明

本项目在立项时参考了作者本机另一款自研上位机软件（下称「原软件」，其自身采用
**多协议混合授权**：部分组件为自有闭源、部分组件沿用第三方协议，两者边界由原软件
自行界定）。为避免授权污染，本项目做了如下严格隔离：

| 项 | 说明 |
|---|---|
| **代码** | 100% 从零编写，未复制原软件的任何源码、二进制、资源文件 |
| **依赖** | 仅用 Python 标准库 + `pystray` + `Pillow`（MIT / HPND 协议），**未链接原软件的任何模块或 DLL** |
| **图标** | 运行时由 Pillow 在内存中绘制，**未使用原软件的任何图像资源** |
| **算法** | 调用的是 Windows 官方 Win32 API（`SetDeviceGammaRamp`）与注册表，不存在借用原软件实现的问题 |
| **配置** | 独立 JSON 文件，与原软件的配置体系无交集 |

因此：**本仓库整体可以、也只以 MIT-0 单独授权**，不继承原软件的任何协议义务。
原软件的授权条款不适用于本项目，如同它不适用于任何独立编写的第三方软件。

> 换句话说：原软件是「混合协议」，本项目是「单一 MIT-0 协议」，两者互不影响。
> 这里特别写明，只是为了让使用者放心 —— 拿到这份代码不承担任何额外义务。

## 七、排错

| 现象 | 原因 / 处理 |
|---|---|
| 拖滑条没反应 | 面板刚唤醒，等 2 秒再拖；或确认没有别的 gamma 工具在抢（f.lux、Night Light 强模式） |
| 松手亮度自己弹回去 | 有别的进程在重写 gamma ramp，检查是否开了两个实例或第三方护眼软件 |
| 屏幕持续轻微闪 | 同上，几乎一定是多实例或外部工具冲突 |
| 托盘没有图标 | 本工具已做自动 `IsPromoted`；若仍看不到，点一下「向上箭头」溢出区看看 |
| 全屏游戏里失效 | 游戏初始化时覆盖了 gamma，改无边框窗口模式 |
| 想要更暗 | 滑条下限 20%；再往下画面信息基本全丢，意义不大 |

---

**作者**：dykx2026 · **协议**：MIT-0
