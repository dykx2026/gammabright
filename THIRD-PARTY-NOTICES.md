# 第三方组件与授权声明 / Third-Party Notices

## 一句话结论

本项目（GammaBright）**全部代码为自行编写**，不存在任何第三方代码或二进制，
因此整体以 **MIT-0（MIT No Attribution）** 授权发布，不附署名义务。

依赖清单如下，全部是「操作系统自带」或「Python 标准库」，随程序分发时无需另行授权：

| 依赖 | 类型 | 授权 | 是否随包分发 |
|---|---|---|---|
| `ctypes` / `tkinter` / `json` / `os` / `sys` / `time` | Python 标准库 | PSF License | 否（由 Python 运行时/打包器提供） |
| `gdi32.dll`（`SetDeviceGammaRamp` / `GetDeviceGammaRamp`） | Windows 系统 DLL | 随 Windows 授权 | 否（系统自带） |
| `user32.dll`（`GetDC` / `EnumDisplayMonitors`） | Windows 系统 DLL | 随 Windows 授权 | 否（系统自带） |
| `kernel32.dll`（互斥体） | Windows 系统 DLL | 随 Windows 授权 | 否（系统自带） |

## 关于「MyAPP」——重要边界说明

排查本机亮度问题的过程中，参考对比过一个名为 **MyAPP** 的厂商工具集
（其目录下含 `MyColor` / `MyFan` / `MyOC` / `MyTDR` 等多个子模块，
并带有 `inpoutx64.dll` 之类的内核态端口读写组件）。

**本项目与 MyAPP 没有任何代码、二进制或授权上的关联**：

- GammaBright **不包含、不调用、不依赖** MyAPP 的任何文件，包括 `inpoutx64.dll`；
- 本项目**不读写 EC（嵌入式控制器）端口**。走 EC 曾经尝试过并判定无效
  （详见 README「走过的四条死路」），最终方案只调用 `gdi32`；
- MyAPP 及其子模块可能采用**各自不同、且与本项目不兼容的授权条款（混合协议）**，
  因此它们**不得**被合并进本仓库、也不得与本项目打包在一起再分发。
  本项目也没有反过来借用它的任何代码，所以不存在传染性问题。

如果你在别处看到把 GammaBright 与 MyAPP 组件打成一个包的版本，那不是本仓库的产物。

## English summary

GammaBright is 100% original code (Python standard library + Windows system DLLs only).
It contains **no** third-party source code or binaries, in particular **no** files from
the vendor toolset known as "MyAPP" (which is under mixed/proprietary licenses and
includes kernel-level port I/O components such as `inpoutx64.dll`).
Released under **MIT-0**; no attribution required.
