# 第三方组件与授权声明 / Third-Party Notices

## 一句话结论

本项目（**GammaBright**）代码为自行编写，整体以 **MIT-0（MIT No Attribution）** 授权发布，
不附署名义务。运行时依赖分两类：随包打入的 Python 第三方包（MIT / HPND，允许闭源再分发），
以及操作系统自带的 Win32 DLL（不随包分发）。

## 依赖清单

| 依赖 | 类型 | 授权 | 是否随 EXE 分发 | 备注 |
|---|---|---|---|---|
| `ctypes` `tkinter` `json` `os` `sys` `threading` `math` | Python 标准库 | PSF License | 否（由 PyInstaller 打包运行时） | |
| `pystray` | Python 第三方包 | LGPL-3.0（仅以未修改库形式动态使用） | 是 | 系统托盘 |
| `Pillow` | Python 第三方包 | MIT-CMU (HPND) | 是 | 运行时绘制托盘图标 |
| `gdi32.dll`（`SetDeviceGammaRamp` / `GetDeviceGammaRamp`） | Windows 系统 DLL | 随 Windows 授权 | 否 | 系统自带 |
| `user32.dll`（`GetDC` / `FindWindowW` / `ShowWindow`） | Windows 系统 DLL | 随 Windows 授权 | 否 | 系统自带 |
| `kernel32.dll`（命名互斥体） | Windows 系统 DLL | 随 Windows 授权 | 否 | 系统自带 |

> 关于 `pystray`：其 LGPL-3.0 以「动态链接、不修改库本身」的方式使用，按 LGPL 第 4 条
> 允许以任何协议分发调用方代码。本项目的源码完整公开，任何人可自行替换该依赖。
> 若你不希望引入 LGPL 依赖，可删掉 `import pystray` 相关分支 —— 代码里已有 `HAS_TRAY`
> 兜底，缺少时程序退化为无托盘版本，功能不受影响。

## 关于「MyAPP」—— 重要边界说明

排查本机亮度问题的过程中，参考对比过一个名为 **MyAPP** 的厂商工具集
（其目录下含 `MyColor` / `MyFan` / `MyOC` / `MyTDR` 等多个子模块，
并带有 `inpoutx64.dll` 之类的内核态端口读写组件）。

**本项目与 MyAPP 没有任何代码、二进制或授权上的关联。**

- GammaBright **不包含、不调用、不依赖** MyAPP 的任何文件，包括 `inpoutx64.dll`；
- 本项目**不读写 EC（嵌入式控制器）端口**。走 EC 曾经尝试过并判定无效
  （详见 README「技术原理」相关章节），最终方案只调用 `gdi32`；
- MyAPP 及其子模块可能采用**各自不同、且与本项目不兼容的授权条款（混合协议）**，
  因此它们**不得**被合并进本仓库、也不得与本项目打包在一起再分发。
  本项目也没有反过来借用它的任何代码，所以不存在传染性问题。

如果你在别处看到把 GammaBright 与 MyAPP 组件打成一个包的版本，那不是本仓库的产物。

## English summary

GammaBright is original code. Runtime deps: Python stdlib, `pystray` (LGPL-3.0, used
unmodified as a separate library), `Pillow` (MIT-CMU/HPND), and Windows system DLLs.
It contains **no** third-party source code or binaries from the vendor toolset known as
"MyAPP" (which is under mixed/proprietary licenses and includes kernel-level port I/O
components such as `inpoutx64.dll`). Released under **MIT-0**; no attribution required.
