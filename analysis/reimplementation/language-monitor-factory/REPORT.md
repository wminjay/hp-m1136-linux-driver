# Original monitor entry names and standard native lifecycle

## WinPE 原生端口与 Spooler 诊断

x64 隔离来宾补入同一 Windows 10 LTSC 安装镜像中的 Spooler 组件和本地打印配置。服务可以进入 Running。在安装任何复刻打印包之前，使用默认参数调用 `EnumPrintersW` 或 `EnumMonitorsW` 都返回 1726，服务随后变为 Stopped，SCM 报告 1067。进程退出状态为 0。补入镜像的提供程序注册及 `inetpp.dll`，再用安装镜像的同版本 `winspool.drv` 分别复试，监视器枚举结果相同。独立 `LoadLibrary` 已确认 `spoolss.dll`、`localspl.dll`、`win32spl.dll` 与 `inetpp.dll` 可加载。此实验尚未取得可用的 Windows 打印队列。[队列枚举](../../../toolchain/windows-driver-lab/print-spooler-service.G0rkvL/receipt/trace-printer.log) · [同版本客户端对照](../../../toolchain/windows-driver-lab/print-spooler-service.G0rkvL/receipt/trace-matching.log) · [模块加载](../../../toolchain/windows-driver-lab/print-spooler-service.G0rkvL/receipt/loader.log) · [Windows 打印提供程序](https://learn.microsoft.com/en-us/windows-hardware/drivers/print/introduction-to-print-providers)

在 Spooler 停止时，x86 和 x64 WinPE 分别使用原版 `spoolss.dll` 与签名包 0.1.1.0 中逐字节相同的复刻监视器 DLL，通过了两轮 MONITOR2 原生打开、双向请求转发和关闭。下层探针核对监视器实例、端口、访问权限、请求与响应指针。每次关闭后，端口、后台代理和持有的资源均归零，DLL 成功卸载。原版 x86 WinPE 也用同一个新探针复验了缺少 `spoolss.dll` 时的失败清理。探针没有提交打印作业。完整 Windows 的注册、作业和实体 USB 仍待验收。[探针源码](../../../test_language_monitor_factory_windows.c) · [x64 回执](../../../toolchain/windows-driver-lab/print-spooler-service.G0rkvL/receipt/native-monitor.log) · [x86 成功回执](../../../toolchain/windows-driver-lab/print-spooler-service.G0rkvL/x86-native-result.png) · [x86 缺依赖对照](../../../toolchain/windows-driver-lab/print-spooler-service.G0rkvL/x86-absent.png)

## 当前 Windows 的 MONITOR2 入口

基线为 `f0de219`。新增 `InitializePrintMonitor2`，为每个语言监视器实例分配句柄，Shutdown 释放实例。OpenPortEx 核对下层回调表声明的长度，使用 Spooler 给出的下层实例调用 OpenPort。后续作业使用下层打开的端口句柄。双向请求由下层支持时直接转发，下层缺少该回调时返回 50。既有两个入口的名称和序号保持兼容。[监视器实现](../../../driver_reimplementation/native/language_monitor_factory.c) · [微软初始化契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/winsplp/nf-winsplp-initializeprintmonitor2) · [微软 OpenPortEx 契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/print/language-and-port-monitor-interaction)

Windows SDK 10.0.26100.0 对照确认 x86 和 x64 MONITOR2 分别为 92 和 184 字节。两种架构的只读 WinPE 19041 来宾均成功加载新 DLL，核对三个入口、MONITOR2 实例创建和释放，并验证缺少 `spoolss.dll` 时两次 OpenPortEx 返回 126，输出句柄和工厂资源均清零。两次探针均退出 0。本机 25 项相关回归通过，新增场景覆盖较短下层表、打开后复制的回调、模拟作业和双向请求。[SDK 核对](../../../toolchain/windows-driver-lab/language-monitor2.cwEkLs/sdk-layout.log) · [x86 WinPE 回执](../../../toolchain/windows-driver-lab/language-monitor2.cwEkLs/x86-result.png) · [x64 WinPE 回执](../../../toolchain/windows-driver-lab/language-monitor2.cwEkLs/x64-result.png) · [回归源代码](../../../test_language_monitor_factory.c)

两种架构分别重建，DLL 和探针逐字节相同。Pi 回归首轮因远程测试包遗漏两个夹具头文件而无法编译。补齐后，ARMv6 的 195 条命令全部通过，覆盖 55 项工厂测试、36 项 IPC 测试、44 项工作线程测试和额外并发复测。MONITOR2 使用模拟 Spooler，本轮回归未打开真实 USB 接口。[x86 重建](../../../toolchain/windows-driver-lab/language-monitor2.cwEkLs/x86-repeat-match.log) · [x64 重建](../../../toolchain/windows-driver-lab/language-monitor2.cwEkLs/x64-repeat-match.log) · [Pi 回执](pi-validation/20261130-040749-e8502d/ssh.stdout)

打印签名包的 INF 关联、完整 Windows 中由 Spooler 发起的回调以及实体打印仍待验收。Pi 的只读恢复预检确认实体设备仍在上次扫描故障后的地址，原扫描占用仍在。本轮未启动实扫或打印。[Pi 恢复预检](../../../toolchain/windows-driver-lab/language-monitor2.cwEkLs/pi-recovery-check.log)

## WinPE 工厂入口与依赖清理

基线为 `94a8bb2`。在两台隔离的 Windows 10 WinPE 19041 来宾中，从只读 ISO 加载现行语言监视器 DLL。x86 和 x64 探针均核对 `InitializeMonitorEx` 与 `InitializePrintMonitor` 的回调表、空工厂状态和状态进程启动计划，也确认错误管道名返回 123。[Win32 探针](../../../test_language_monitor_factory_windows.c) · [x86 控制台](../../../toolchain/windows-driver-lab/language-monitor-native.PeAtkJ/x86-final.png) · [x64 控制台](../../../toolchain/windows-driver-lab/language-monitor-native.PeAtkJ/x64-final.png)

两台来宾均缺少 `spoolss.dll` 与 `spoolsv.exe`。探针先用系统目录中的绝对路径复核模块加载错误 126，再通过原名工厂连续调用两次 `OpenPortEx`。两次都返回 126、输出句柄清零、未调用下层。工厂快照中的端口、隔离对象、后台代理引用及未完成作业均为零。最终 `FreeLibrary` 后用 `GetModuleHandleA` 确认 DLL 已卸载。两架构均退出 0。[x86 构建记录](../../../toolchain/windows-driver-lab/language-monitor-native.PeAtkJ/x86-final/build-result.json) · [x64 构建记录](../../../toolchain/windows-driver-lab/language-monitor-native.PeAtkJ/x64-final/build-result.json)

本轮只修改探针及其导入表，复刻 DLL 与本轮基线构建逐字节一致。主机工厂普通及 ASan/UBSan 测试通过。探针初次链接时因局部缓冲区叠加引入 `__chkstk`，改用静态路径缓冲区后完成两架构构建和实测。实际 Spooler 注册、队列作业和 USB 端口联调仍待完整 Windows。[主机测试](../../../toolchain/windows-driver-lab/language-monitor-native.PeAtkJ/host-tests.log)

## 初版实现与历史验收

本轮新增[原名工厂与端口所有者](../../../driver_reimplementation/native/language_monitor_factory.c)及[接口](../../../driver_reimplementation/native/language_monitor_factory.h)，把已有基础/PJL/EndDoc、系统、回复、线程/队列、缓存和IPC组合到spooler回调表。两架构部分DLL现在导出原`InitializeMonitorEx`/`InitializePrintMonitor`及原序号1/2，另有一个临时诊断入口。**Windows PE仍未执行；class-3计数、特殊请求、状态服务器、可选模型hook、平台/UI/SDK/安装及完整驱动继续开放，不可注册替换生产驱动。**

主要实现：

- `InitializeMonitorEx`返回原13槽基础表；`InitializePrintMonitor`返回14槽NT MONITOREX。广告尺寸为Monitor成员56/112字节，全结构60/120字节。空/未使用槽与原表一致。基础表走基础作业路径；NT表接标准Start/Write/Read/End/Close/Data。尺寸含义依微软[MONITOREX](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/winsplp/ns-winsplp-_monitorex)及原两架构数据表核对。
- OpenPortEx验证下层表并拥有下层端口，取得自身代码模块引用，从SystemDirectory绝对路径加载spooler模块；上层拥有两事件、两锁、系统端口、缓存、worker和IPC绑定/共享broker引用。回调与模块保持驻留直到异步用户结束，依据[GetModuleHandleExW](https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getmodulehandleexw)的引用语义处理。
- 标准StartDoc维护计数、委托下层并按NulPort、注册表中的TCP/IP端口、timeout提供者或零长度读分类。读/写超时与Status取实际打印机DWORD设置；状态决定读线程和通知。首次计数打开监听标记并发送Unicode作业/文档通知。默认效果有实际Get/SetPrinterData、GetJob、online事件、SetPort/SetPrinter、缓存和IPC调用。
- EndDoc经现有系统绑定和独立完成队列收尾；延迟作业保持独立副本及端口引用。Close除等待作业计数，还等待队列节点清理，再join线程、释放缓存/IPC/下层端口/系统模块及自身代码引用。完成事件早于节点清理的竞态在集成检查中暴露并已补等待；未确认资源不会因“完成事件已触发”而提前释放。
- 公共句柄先查所有者列表再解引用；活作业/调用拒绝关闭。失败打开若留下未知下层句柄/清理状态，保留隔离对象与模块引用。失败close/free不重放。临时诊断返回端口、隔离对象、broker引用/状态、未完成计数和连接数，供验证及排查。

[原始契约](original-contract.json)固定两架构30段代码、原公开/基础表与覆盖项；原DLL只读取/反汇编。默认通知GUID由原配置取得，没有猜测一个新协议名。Windows接口参照[MONITOR回调](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/winsplp/ns-winsplp-_monitor)、[多作业端口生命周期](https://learn.microsoft.com/en-us/windows-hardware/drivers/print/opening-and-closing-a-port)、[打印机控制](https://learn.microsoft.com/en-us/windows/win32/printdocs/setprinter)及[端口状态结构](https://learn.microsoft.com/en-us/windows/win32/printdocs/port-info-3)；[参考记录](windows-reference.json)保留具体用途。

**已知未闭环：** [class-3记录](class3-counter-open.json)显示，当前组装会在一次StartDoc计数后调用两次完成，剩余计数变成`0xffffffff`，Close以170保留端口。原静态控制流也包含这两次调用，但原Windows下的实际可达条件尚未执行验证。测试确认的是这个已知问题及保留行为，不能称TCP生命周期通过，也没有人为多加一次StartDoc计数来掩盖它。后续必须查清原回调/计数契约。

HTTP/AppRequest/PJLPass前缀目前在下层StartDoc前返回50；共享内存、状态服务器启动/请求及可选模型readback/UI/status-gate等hook仍待实现。当前为NT Unicode/Windows 6.0子系统，未验ANSI/Windows 5.x。相较原版，broker提前到上层OpenPortEx创建，队列改名拒绝170，文档通知限2,045个UTF16单元含终止符，其他资源与清理保护差异见[BUILD](BUILD.md)。这些是明确限制，不用原名导出来代替完整功能验收。

验证结果：

| 检查 | 结果及范围 |
|---|---|
| 本机优化、ASan/UBSan与旧回归 | 25项unittest检查通过；新增21个工厂场景，含基础入口、双向/单向、多作业、多端口、文档消息、模块/句柄失败保留及已知TCP计数问题；旧IPC/缓存/worker/回复/系统/EndDoc/流/基础回归在范围内 |
| ThreadSanitizer | 当前21工厂场景，真实pthread、无报告 |
| Pi ARMv6/GCC12，uid1000 | 当前29份源码、161条命令均0退出且无超时：21工厂场景+19次延迟完成复测，36 IPC场景+19次并发复测，44 worker场景+19次竞态复测，310.893秒 |
| 两架构静态检查 | x86 DLL92,160字节/探针3,072字节；x64 DLL108,544字节/探针3,584字节；DLL52个系统导入，原两导出及一个诊断入口；x64共174条展开记录，DLL110初始目标加4尾目标覆盖 |
| 源码独立复建 | 四PE逐字节一致；包内工厂两项检查通过；48份源码/说明/许可证，62个归档条目 |

详见[本机](host-final-result.json)、[线程](thread-sanitizer-result.json)、[Pi](pi-summary.json)、[Windows静态核对](windows-audit.json)和[源码复建](source-only-rebuild/result.json)。Windows探针仅构建，未执行。Pi使用合成spooler/管道及真实pthread，工厂夹具按原UTEnc=4关闭缓存；三格式缓存已有独立测试。没有root、USB、真实队列/服务改动、打印或私人图像读取，也没有Windows spooler/安装/物理图像证据。

失败与修正均留档：[首轮](first-failures.json)包括timeout夹具未使用导致的严格告警，以及完成事件早于队列清理的集成失败。[ThreadSanitizer记录](before-final-fixes/thread-sanitizer.stderr)定位到复用的合成内核对象注册数组，现已加模型锁并在夹具清理前join已知线程。x64大结构初始化导致隐式memset依赖，改为显式清零；不是新增厂商或加密依赖。[Pi首轮](pi-validation/20261127-010042-13d1e2/failure-retrieval/ssh.stdout)在特殊请求夹具失败，改为静态UTF16样例后后续快照通过；其生命周期/优化归因属于源审查推断，产品解析未因此放宽。最后显式写出既有class-3零返回并补断言；原helper已经返回0，四PE与该澄清前相同，不将它称行为修复。[修正说明](corrections.json)区分产品、夹具与源说明变化。

[交付包](m1136-language-monitor-factory-partial.zip)共278,781字节，SHA256 `4610012cb89dd2e93619c2964626e3d09b719f488d509c15f38e5af3db4ab3b9`，含当前相关独立源码、两架构部分DLL/探针及证据摘要，不含原厂二进制。原全部范围继续；当前没有足以关闭P04或“完成整个驱动复刻”的证据。
