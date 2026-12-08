# GammaBright · 电脑亮度

> 给「独显直连」笔记本用的屏幕亮度调节工具。
> 当 Windows 设置里**根本没有亮度滑块**时，用它把屏幕调暗或调亮。

- 语言：Python（标准库 + Windows 系统 DLL，零第三方依赖）
- 授权：**MIT-0**（MIT No Attribution，随便用，不用署名）
- 平台：Windows 10 / 11 x64

---

## 一、这个工具解决什么

某些游戏本（尤其是开了 **MUX 独显直连**的机型）会出现这个现象：

- 「设置 → 系统 → 显示」里**找不到亮度滑块**——不是灰掉，是整条不存在；
- `Fn + 亮度键` 没反应；
- 第三方调亮度小工具（走 WMI 或 EC 的）全部无效。

GammaBright 换一条完全不同的路：**改显卡输出末段的 gamma 曲线**。
它不碰背光，只说“把画面整体压暗/提亮”，但视觉上就是你要的效果。

实测有效机型：机械革命 23090RA98C（i7-12650H + RTX 4060 Laptop，独显直连）。

---

## 二、快速开始

### 方式 A：下载成品（推荐）

1. 到 [Releases](../../releases) 下载 `GammaBright-<版本>-win64.zip`；
2. 解压到任意目录（**不要放在需要管理员权限才可写的目录**，配置要写同目录）；
3. 双击 `GammaBright.exe`。

### 方式 B：从源码跑

```bat
:: 需要 Python 3.8+
python gammabright.pyw
```

想让它不弹黑框，把扩展名改成 `.pyw`，或用 `pythonw.exe` 启动。

### 操作

| 操作 | 效果 |
|---|---|
| 拖滑条 | 20% ~ 200%，即时生效 |
| `←` / `→` | 每次 ±5% |
| 预设按钮 | 极暗 30 / 夜间 50 / 舒适 75 / 日常 100 / 最亮 140 |
| `Esc` 或关窗 | 退出并**自动复位到 100%** |

设置存在程序同目录的 `gammabright.json`，下次打开接着用。

### 命令行（脚本 / 开机自启）

```bat
GammaBright.exe --set 60 --exit     :: 设成 60% 立刻退出，不留窗口
GammaBright.exe --set 100 --exit    :: 复位
GammaBright.exe                     :: 打开界面
GammaBright.exe --help
```

开机自动调暗：`Win+R` → `shell:startup` → 放一个快捷方式，目标写
`"...\GammaBright.exe" --set 50 --exit`。

---

## 三、技术原理

### 3.1 为什么独显直连之后亮度滑块会消失

笔记本屏幕的背光通常由**核显（iGPU）的显示管线**驱动，Windows 通过核显驱动暴露
`WmiMonitorBrightnessMethods` 和 GDI 的亮度控制入口。

开了 **MUX 直连**之后，这条链路被物理旁路：

```
混合模式：  GPU 渲染 → iGPU 合成 → iGPU 显示控制器 → 面板背光（Windows 能控）
直连模式：  dGPU 渲染 → dGPU 显示控制器 → 面板背光（Windows 管不着）
```

用设备管理器可以验证：本机 Intel UHD Graphics 的状态是 **`CM_PROB_PHANTOM`（幽灵设备）**——
驱动还在，但设备不在位。此时 Windows 认定“本显示器不支持亮度控制”，
于是把滑块整条隐藏，`Fn` 键发出去的 HID 事件也没有接收方。

### 3.2 走过的四条死路（为什么只能走 gamma）

按“侵入性从低到高”的顺序试过，前四条全部被证伪，记录在此免得后来人重踩：

| # | 通道 | 现象 | 为什么不行 |
|---|---|---|---|
| 1 | **WMI** `WmiMonitorBrightnessMethods.WmiSetBrightness` | 调用返回成功，读回值确实从 100 变成 20 | 驱动注册了“我有这个能力”，但值只落在驱动内部，**EC 里没有任何字节跟着动**，屏幕纹丝不动。典型的“僵尸接口” |
| 2 | **直接读写 EC**（`inpoutx64.dll`，端口 `0x62/0x66`） | 能读全表、能写、能读回 | 把 `0x0C`、`0x0E` 等候选偏移逐个写入（这两个字节平时恰好是 `0x64` = 100，很像背光值），屏幕无变化 |
| 3 | **EC 全表监听 + 人工按键** | 让用户按 `Fn` 亮度键，20 秒内全程采样 EC | **没有任何寄存器跟随亮度单调变化**。说明这块主板的 EC 根本没暴露背光寄存器 |
| 4 | **厂商控制软件** | 本机的风扇控制工具（`MyFanBoost.exe`）只有一个风扇页 | 没有亮度项；厂商的完整控制中心未安装 |
| 5 | ✅ **GPU gamma ramp** | `SetDeviceGammaRamp` 写入后**用户肉眼可见变化** | 唯一真正有效的通道 |

> 顺带一个负结论：这台机器上**模拟鼠标输入整体失效**（`SetCursorPos` 返回 0、
> `SendInput` 返回成功但光标不动、`PostMessage` 被 UIPI 拦），所以也别指望用
> 自动化脚本去点厂商软件的按钮。

### 3.3 gamma ramp 到底改了什么

`SetDeviceGammaRamp(hdc, ramp)` 传进去的是一张 **256 × 3 通道 × 16 位** 的查找表
（共 768 个 `WORD`，范围 0~65535）：

```
输入像素值 i (0..255)  ──查表──▶  输出值 ramp[通道][i] (0..65535)
```

这张表作用在**显示控制器扫描输出的最后一级**，也就是像素已经合成完、正要送进面板的那一刻。
本程序的曲线：

| 目标 | 映射函数 | 理由 |
|---|---|---|
| 调暗（factor < 1） | `out = i × factor` | 线性缩放。暗部整体压下去但保持比例，不会糊成一片纯黑 |
| 调亮（factor > 1） | `out = i ^ (1/factor)` | 幂函数。中间调提得最多，高光段收着提，避免白色区域直接削顶成一片惨白 |

16 位精度意味着每档的量化误差极小（65536 级），所以 20% 也不会出现色带。

### 3.4 三个必须处理的坑

**(1) HDC 必须一直持有，不能释放**

`GetDC(NULL)` 拿到的 DC 一旦 `ReleaseDC`，DWM 会立即把整条 ramp 重置回线性默认值。
所以程序把每个显示器的 HDC **长期持有到退出为止**，只在关闭时统一释放。
这也是为什么它不适合做成“调用一次就退出的命令行工具”——那种做法改完就没效果。

**(2) DWM 会周期性 / 事件性地把它冲掉**

切全屏、改分辨率、显示器热插拔、GPU 驱动重启（TDR）之后，ramp 都可能被打回默认。
程序里有一个 **每 2 秒的校对线程**：`GetDeviceGammaRamp` 读回中点值，
和期望值差超过 800（满量程 65535）就立刻补写。所以中途被冲掉会自动恢复，
不需要你重开程序。

**(3) 任何截图都测不出变化**

gamma 作用在**扫描输出末段**，而截图（包括 `mss`、`BitBlt`、`Print Screen`、
OBS 的显示捕获）抓的是 **DWM 合成后的表面**——在 gamma 应用之前。

所以：

- ❌ 不要用“截图像素平均亮度不变”来验证它无效；
- ✅ 验证方法只有一个：**人眼看着屏幕**。

这一点在本项目的排查里被反复踩过：EC 写入、WMI 写入、gamma 写入，
三者在截图上全部“毫无变化”，其中只有 gamma 是真正生效的。
**测量手段不适用，不代表功能不成立。**

---

## 四、适用范围与局限（请先读）

- **它改的是画面输出，不是面板背光**。所以：
  - 省电效果远不如真背光调节（背光才是笔记本耗电大头）；
  - 调到很暗时，暗部细节会先丢掉，而不是像真背光那样整体均匀变暗；
  - OLED 屏上效果会更“硬”，因为像素本身就在发光。
- **HDR 开启时**可能被系统接管而无效，先关 HDR 再试。
- **部分独占全屏游戏**会自己重置显示模式，ramp 可能被清掉；本程序的 2 秒校对通常能补回来，
  但如果游戏用独占全屏 + 自定义刷新率，建议改成无边框窗口。
- **多显示器**：分别对每个显示器写入同一曲线，不区分彼此。
- **不会以管理员身份运行，也不需要**。只调 `gdi32`，普通用户权限即可。
- 如果程序异常退出（任务管理器强杀），ramp 可能留在暗的状态：
  重新打开程序点「日常 100」或直接跑 `--set 100 --exit` 即可复位。

---

## 五、和厂商工具的关系

本项目**不包含任何厂商工具的文件**，也**不依赖**它们（包括常见的
`inpoutx64.dll` 这类端口读写组件）。它只用 Windows 自带的 `gdi32` / `user32` / `kernel32`。

如果你机器上有厂商的完整控制中心（能调亮度的那种），优先用它——走 EC 的真背光调节
体验更好、也更省电。GammaBright 是给「厂商工具没装 / 不提供」的机型兜底用的。

详见 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)。

---

## 六、许可

[MIT-0（MIT No Attribution）](LICENSE) —— 复制、修改、商用、再发布都可以，
**不需要保留版权声明，也不需要署名**。

---

## English

**GammaBright** — screen brightness control for laptops in discrete-GPU-only (MUX) mode,
where Windows hides the brightness slider entirely.

It manipulates the **GPU gamma ramp** (`SetDeviceGammaRamp`) instead of the backlight,
which is the only channel that works when the iGPU is a phantom device.

- Keep the HDC alive for the process lifetime (DWM resets the ramp on release).
- Re-assert every 2s (fullscreen switches / resolution changes wipe it).
- **No screenshot can prove or disprove it** — gamma is applied at scan-out, after DWM composition.

Zero dependencies beyond the Python standard library and Windows system DLLs.
Licensed under **MIT-0**, no attribution required.
