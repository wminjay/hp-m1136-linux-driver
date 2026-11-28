# 使用已有 Windows 端口的原生扫描采集

2026-11-26。**完整驱动未完成；本轮是 WIA 图像采集接线所需的端口复用与采集核心，不是完整 WIA 传输。** STI 已独占打开设备，原 TWAIN 适配会再发现/打开设备，不能直接用于这个端口。本轮新增借用句柄的传输入口、每次调用独立的采集状态和 x86/x64 布局支持；WIA COM 采集方法仍未接入这个核心，继续返回 E_NOTIMPL。

新增 [scanner_capture_port_win32.h](../../../driver_reimplementation/native/scanner_capture_port_win32.h) / [scanner_capture_port_win32.c](../../../driver_reimplementation/native/scanner_capture_port_win32.c)，复用原生 `scanner_acquire` 和 `scanner_usb_win32`。原传输层新增 `sw_borrow`，原 `sw_open` 继续拥有并关闭自己的文件/事件；借用路径不会发现、打开或关闭外部文件，也不会创建/关闭外部事件。共享 Win32 声明扩展为两种架构，既有 TWAIN 和扫描引擎核心没有修改。

## 采集与数据生命周期

`cp_acquire` 接受已打开的私有 overlapped file、专用 event、显式分辨率/Gray8 或 BRG8/区域/尺寸与预算，执行 GET6→LOCK0→SET7 头和正文→START2→设置/事件/图像→RELEASE1。返回紧密排列的自上而下 Gray8 或 RGB24 页面，沿用既有引擎的行/平面重组与完整性检查，不裁剪、填白或补造缺失图像。

来源沿用 [扫描采集原始契约](../scan-acquire/protocol-contract.json)与 [采集报告](../scan-acquire/REPORT.md)中的已取得原包指令。端口借用服务于 [STI Initialize 的独占端口](../wia-hardware/REPORT.md)。新模块无厂商 DLL/算法依赖；没有执行原厂二进制。

每次调用独立分配引擎、三个数据缓冲区和传输 context，替代旧 TWAIN 适配的 module-global 状态。参数采用既有引擎的单位：区域为百分之一英寸，边界 `top<bottom<=1169`、`left<right<=850`；frame 上限 16MiB，source/pixels 各 64MiB。三者同时存在，另有约 64KiB 输入区、1MiB 传输缓冲区和状态开销；这是软件容量限制，不是新设备能力实测或内存预留保证。

成功返回的 page 仅借用内部像素，在 `cp_release` 成功前有效。source 中保留行/平面 padding，但此接口不导出完整 wire journal。一个输入块在引擎提出下一条命令时停止消费，剩余字节会保留到后续读取阶段；不会被下一次 ReadFile 覆盖。页面结束后多余未消费数据使状态保留，不能静默丢弃。

回调只取得时间/动作/行数/字节数等计数：0 继续，1 请求协议取消，其他值请求取消并返回失败。已提交的请求先结算，再发送下一条协议命令；回调取消可能等到当前命令截止，不能视为即时取消。最终 RELEASE 期间的普通取消可输给已完成的采集，回调错误仍传播失败；终态后不再回调。

未完成 I/O 达到预算后请求一次 CancelIo，再观察同一请求最多 5 秒；取消请求本身不证明完成。CP_UNKNOWN 保留 owner、数据、OVERLAPPED 和句柄借用，调用方不得关闭句柄、卸载代码、重新提交、重试或复用端口。初次 GET 的短写/失败也保留，因为即使扫描 ownership 仍为零，设备字节流也可能已经失去同步。协议/行完整性失败、待完成请求和未知释放同样不提供自动恢复。已知未提交的首条写入失败可以清理。

借用的 file/event 必须保持有效且独占使用；事件不能被其他等待者消费。传输使用 `GetOverlappedResult(...,FALSE)`，不在已消耗自动复位事件后再次进行阻塞等待。请求、缓冲区、计数和借用约束依据微软 [OVERLAPPED](https://learn.microsoft.com/en-us/windows/win32/api/minwinbase/ns-minwinbase-overlapped)、[GetOverlappedResult](https://learn.microsoft.com/en-us/windows/win32/api/ioapiset/nf-ioapiset-getoverlappedresult)和 [SetupAPI 公开头文件](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/um/SetupAPI.h)核对。声明为独立重建，没有编译已安装 SDK/WDK 头文件，也没有验证真实系统上的事件/USBSCAN 行为。

## 验证

[最终本机记录](validation-20261126-170312/result.json)有四项 Python 检查：新核心与既有绑定 TWAIN 各自的优化/ASan+UBSan 构建。每种构建覆盖 16 组旧传输、3 组借用生命周期、31 个采集场景和 14 个旧 TWAIN 场景；旧 TWAIN 场景仅本机运行，不冒充本轮 Pi 验证。

[采集 fixture](../../../test_scanner_capture_port.c)执行实际 CP/SW/AC C 代码，只有 Win32 系统 API 为替身。场景包括 Gray/RGB、分包/大块、重复采集、参数/尺寸/预算、首 GET 与 SET 短写、缺行、永久 pending、设备 abort、终态多余数据、GET/SET/START 前后取消、回调错误、最终 RELEASE 的取消/错误、首写未提交失败及五处 allocation/free 失败。替身的设备发现、CreateFile/CreateEvent/CloseHandle 会直接拒绝意外调用，证明这个测试路径使用外部句柄。

[Pi 最终输出](pi-validation/20261126-170313-688236/ssh.stdout)记录 ARMv6/32 位下 16+3 组传输及 31 个采集场景通过，所有编译/执行 wait0；[SSH 收据](pi-validation/20261126-170313-688236/ssh-result.json)为 wait0、59.87 秒。本轮 uid1000 普通构建/替身运行，无 root、真实 USB、服务修改、图像采集、注册或 Windows PE 执行。较早 27 场景结果和随后回调边界修正均保留。

[x86](windows-x86-current/static-verification.json)、[x64](windows-x64-current/static-verification.json)和 [布局探针](abi-layout-probe-current/result.json)通过，每种架构 15 项断言；OVERLAPPED 为 20/32 字节，event 偏移 16/24，接口数据 28/32，详情 cbSize 6/8、路径偏移均为 4。自有 request/page/result 结构也检查两种布局。DLL 两个 C 导出 `cp_acquire` / `cp_release`、序号 1/2，仅导入 KERNEL32 16 与 SETUPAPI 4 项；无 CRT、厂商 DLL、入口、TLS、延迟导入或可写可执行节。

首次交叉构建的探针缺少 stddef.h 导致 NULL 编译失败，记录保留在旧 windows-x86/windows-x64 目录；补齐后成功，之后因回调边界修改在新的 current 目录重新构建，未覆盖旧结果。NULL 参数探针只能验证基础装载/调用，尚未执行；它不打开设备，也不是 WIA 客户端。

| 文件 | 字节 | SHA256 |
|---|---:|---|
| x86 / m1136_scanner_port_partial.dll | 17920 | `2ffecdc52d8d8ae24e28e76d1b18fcb1706a1db39b382dfd97ade04ebf00201a` |
| x86 / test-scanner-port.exe | 2560 | `71e7d9c6ff0b0e9ba3a613ebcaee321301ffd0a15dd10685fc092572a07dba7b` |
| x64 / m1136_scanner_port_partial.dll | 18432 | `d953ecd5b7c406e752056e36ac7a8386abab39f27f8b2e425d154c4202bed083` |
| x64 / test-scanner-port.exe | 2048 | `5c0f502d1425e4f47cc280f1a01750c788a50a12c67f7f2583a467fc8d11aae4` |

[m1136-scan-existing-port-partial.zip](m1136-scan-existing-port-partial.zip) 为 110,222 字节，SHA256 `6a199eb147c2d878cfb7ecdaa6f56101fe06d7836e0926479a575fbd9cafcf18`，53 文件、38 个 source 文件。含 GPL-2.0-or-later 对应源码、fixtures、构建工具、GPL 全文和 [构建说明](package/BUILD.md)。旧 TWAIN 源码用于回归，交付的四个 PE 仅为新采集 DLL/NULL 探针的两种架构；不是可安装驱动。

[仅源码独立验证](independent-source-validation/result.json)重建四个 PE 与包内逐字节一致，并通过包内四项检查。[最终核验](final-check.json)检查源码/旧版差异、Pi 与构建摘要、包内文件和报告链接。没有使用原厂二进制完成构建或运行。

## 未完成范围

仍须将 WIA 参数/类别、MINIDRV_TRANSFER_CONTEXT、IWiaMiniDrvTransferCallback、IStream、格式编码、进度/错误和取消映射接到本核心，并管理 STI 端口在未完成请求中的持有。当前原有 COM provider 和硬件初始化代码没有修改，不能因新 DLL 构建而声称 WIA 采集已接通。

真实独立图像仍等待非敏感/空白原稿状态；Windows 实际运行、TWAIN/UI/WIA1、SDK、安装/x86+x64 全包、更多打印模式及取消/断连/长期恢复继续按完整目标推进，不关闭完整条目。
