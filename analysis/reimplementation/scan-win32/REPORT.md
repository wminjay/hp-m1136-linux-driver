# Windows USBSCAN 扫描传输层

已实现独立 Windows 扫描传输库，补上原包使用的 SetupAPI 发现、设备打开和重叠 I/O 路径。后续的 x86 WinPE 验收见下。

## x86 WinPE 原生 USBSCAN 设置读取

从 Windows 10 LTSC x86 的 `install.wim` 中提取 `sti.inf_x86_95f9b174b9d297a5/usbscan.sys`。在隔离 x86 WinPE 10.0.19041.1288 用测试 INF 将该 Microsoft 驱动绑定至虚拟设备的 `MI_02`。INF 使用同一 STI 服务名，匹配标识限定为 M1136 扫描功能。探针只在 WinPE 中运行，先核对唯一在场的扫描接口来自夹具的合成 USB 父节点，再调用实际复刻传输代码发现、打开和完成重叠 I/O。[测试 INF](../../../tools/fixtures/m1136_usbscan_winpe.inf) · [Windows USBSCAN 接口](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/usb-driver) · [原生回执](../../../toolchain/windows-driver-lab/usbscan-fixture/probe.png)

探针通过 `IOCTL_SET_TIMEOUT` 设置三个 3 秒超时。同一句柄连续在端点 `05` 发送两次 32 字节 GET6，从端点 `85` 对 512 字节的读请求各收回 132 字节。探针逐字节核对每个 32 字节 ASP 消息头和 100 字节合成设置，并确认关闭成功。夹具只响应固定 GET6。套接字测试覆盖拒绝 SET、拒绝未读完时重发 GET、分段读回以及 SCAN 不触发 EWS 中断。[超时 IOCTL](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/usbscan/ni-usbscan-ioctl_set_timeout) · [总线日志](../../../toolchain/windows-driver-lab/usbscan-fixture/usb.log) · [8 项套接字回归](../../../toolchain/windows-driver-lab/usbscan-fixture/fixture-tests.txt)

同一虚拟复合设备上，USBPRINT、复刻 EWS 和 USBSCAN 同时绑定。EWS 整端口复位取消了悬挂读取，Windows 重选配置 1，并在原 EWS 句柄上连续完成两次耗材 GET。复位前后重新打开 USBPRINT 和 USBSCAN，打印身份、就绪状态和两份扫描设置均一致。图像采集、复位期间的活动扫描、x64 运行和实体设备仍待验收。[三接口回执](../../../toolchain/windows-driver-lab/usbscan-fixture/all.png) · [三接口总线日志](../../../toolchain/windows-driver-lab/usbscan-fixture/usb-all.log)

复现时用 `tools/build_wdf_path_win32.py` 构建探针，将测试 INF、同架构 Microsoft `usbscan.sys` 和探针复制到测试介质。夹具启用 `--scan-settings`，在隔离 x86 WinPE 用 `drvload m1136_usbscan_winpe.inf` 绑定，再执行 `ews-usb-x86.exe --scan-settings`。

## x86 WinPE 原生 USBSCAN 图像采集

在 x86 WinPE 10.0.19041.1288 中以同一测试 INF 加载 Microsoft `usbscan.sys`。原生探针打开经夹具身份核对的扫描接口，并把实际重叠文件句柄交给复刻的 `cp_acquire`。进程使用同一个文件句柄连续发起两个独立作业。每个作业完成 GET6、LOCK0、SET7 的命令头和 100 字节参数、START2、图像事件和 RELEASE1。[原生回执](../../../toolchain/windows-driver-lab/usbscan-page/probe.png) · [USB 日志](../../../toolchain/windows-driver-lab/usbscan-page/usb.log)

夹具在每次读取最多返回 127 字节。设置响应拆为 127 和 5 字节，START 回复及后续事件合计 460 字节，分四次返回。图像的两行 BRG 平面含独立的填充值，第一行跨两份 ASP 图像帧。探针逐字节确认两次输出均为 150 dpi、3×2、每行 9 字节的顶向下 RGB。每次完成后设备占用、可能活动的作业和挂起 I/O 均为零，页面释放成功。9 项套接字测试覆盖重复采集及乱序命令拒绝。实体图像、x64 运行和完整 Windows TWAIN/WIA 应用入口仍待验收。[采集层](../../../driver_reimplementation/native/scanner_capture_port_win32.c) · [套接字测试](../../../toolchain/windows-driver-lab/usbscan-page/fixture-tests.txt)

复现时沿用上节测试 INF 和 `usbscan.sys`，以 `--scan-page` 启动夹具，在 x86 WinPE 调用 `ews-usb-x86.exe --scan-page`。

## WinPE 原生 USBSCAN 取消和重试

夹具在 START2 的应答后等待下一次主机请求。普通读取返回图像事件，CANCEL3 返回 ABORT4，然后等待 RELEASE1。取消探针只在采集层报告活动作业后请求取消。它检查 `CP_CANCELLED`、零页面字节、无保留页对象、无设备占用及无挂起 I/O，再在同一个 USBSCAN 文件句柄上以相同参数完成一页 3×2 RGB 采集。x86 和 x64 WinPE 的重试页均逐一匹配 18 个 RGB 字节，页和设备均释放。两架构另跑了连续两次正常采集，确认分开交付 START 应答后仍能接收完整图像事件。[x86 回执](../../../toolchain/windows-driver-lab/usbscan-cancel/probe.png) · [x86 USB 日志](../../../toolchain/windows-driver-lab/usbscan-cancel/usb-after-cancel.log) · [x64 回执](../../../toolchain/windows-driver-lab/usbscan-cancel/x64/probe.png) · [x64 USB 日志](../../../toolchain/windows-driver-lab/usbscan-cancel/x64/usb-after-cancel.log)

x64 使用 19041.1 平面 WinPE。Microsoft USBSCAN 二进制来自 x64 LTSC 安装介质的 `sti.inf_amd64_096c9e42fe4749d2`。将测试 INF 改用 `NTamd64` 并加入本地目录，服务保持 `usbscan`。实验二进制使用独立文件名与本地测试签名。原生 Inf2Cat 生成目录后，核对 INF 的 SHA-256 和 SYS 的 Authenticode 目录成员。在启用测试签名的隔离快照内安装并验证绑定。完成图像测试后，切换至设置读取夹具，同一系统再次识别设备，设置三个 3 秒超时并逐字节核对两次 132 字节响应。[目录生成日志](../../../toolchain/windows-driver-lab/usbscan-cancel/x64/inf2cat.log) · [SYS 签名核验](../../../toolchain/windows-driver-lab/usbscan-cancel/x64/catalog-member-sys.log) · [x64 正常采集回执](../../../toolchain/windows-driver-lab/usbscan-cancel/x64/normal.png) · [x64 设置回执](../../../toolchain/windows-driver-lab/usbscan-cancel/x64/settings.png)

复现时仍用 `--scan-page` 启动夹具，再调用 `ews-usb-<架构>.exe --scan-cancel`。该路径在 START 应答之后、首个图像读取之前取消。

## WinPE 图像传输中取消与重试

夹具先发送完整首行和下一份 ASP 图像帧的 32 字节头及 4 个负载字节。复刻采集层的进度回调见到已解码一行和 9 字节 RGB 后请求取消。USBSCAN 发送 CANCEL3，夹具交付在途帧剩余的 32 字节和 ABORT4，再确认 RELEASE1。两架构均以 `CP_CANCELLED` 结束，页面输出为空，设备占用和挂起 I/O 为零。[x86 回执](../../../toolchain/windows-driver-lab/usbscan-cancel-image/probe-x86.png) · [x64 回执](../../../toolchain/windows-driver-lab/usbscan-cancel-image/probe-x64.png) · [x86 总线](../../../toolchain/windows-driver-lab/usbscan-cancel-image/usb-x86-after-mid-cancel.log) · [x64 总线](../../../toolchain/windows-driver-lab/usbscan-cancel-image/usb-x64.log)

同一句柄紧接着重新获取设置、启动采集并生成完整 3×2 RGB 页面。两架构逐字节核对 18 个输出字节，并确认页面和设备释放。x86 还复跑了 START 应答后立即取消的用例。复现使用 `--scan-page` 夹具与 `ews-usb-<架构>.exe --scan-cancel-image`。完整 Windows 客户端的取消、挂起 USB 请求的取消和实体行为仍待验收。[x86 提前取消复跑](../../../toolchain/windows-driver-lab/usbscan-cancel-image/early-x86.png) · [套接字回归](../../../toolchain/windows-driver-lab/usbscan-cancel-image/fixture-tests.txt)

## 实现与原始依据

[`scanner_usb_win32.c`](../../../driver_reimplementation/native/scanner_usb_win32.c)提供9个C入口：发现指定序号的匹配路径、打开、开始读/写、设置超时、等待、请求取消、取回读取结果、确认完成和关闭。当前路径限定为 M1136 的 VID03f0/PID042a、MI02及扫描接口GUID，单次传输上限1MiB。只返回发现的路径，不在枚举时打开设备；这里没有实现跨进程仲裁或序列号的独立硬件读回。

原始来源为已取得的 x86 `M1130.ds`，SHA256 `da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253`。[静态契约记录](original-contract.json)与旁边的指令快照保留：

- `0x1005c030` 的接口GUID为 `6bdd1fc6-810f-11d0-bec7-08002be2092f`。
- 打开路径使用读写权限 `0xc0000000`、共享读1、OPEN_EXISTING3和FILE_FLAG_OVERLAPPED `0x40000000`。
- 32位 OVERLAPPED 为20字节，接口数据结构28字节；接口详情固定部分大小6。
- `0x1000f840` 的超时请求使用 `0x8000202c` 和12字节输入。三个字段的单位为秒；0表示持续等待，本实现接受0至214的显式值，与微软的[超时结构](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/usbscan/ns-usbscan-_usbscan_timeout)及[控制码说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/usbscan/ni-usbscan-ioctl_set_timeout)对照。

USBSCAN 的块传输依据微软的[USB扫描驱动接口](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/usb-driver)。新库依赖系统 KERNEL32/SETUPAPI 和已绑定的USB扫描类驱动，没有实现或安装新的内核驱动。

## 请求与内存生命周期

每个context只允许一个未确认的操作。写入前复制调用者数据，读取使用自有缓冲区；OVERLAPPED和异步计数存储也由context持有，等待超时后仍有效。只有成功完成才公布有效计数；写短、失败或不合理计数使协议context停止接受下一条请求。没有隐式补发、续写或设备复位。

等待超时/等待失败不等于操作完成。取消使用兼容XP的 `CancelIo`，检查调用线程并只发起一次；随后仍需观察原请求。取消与正常完成竞争时保留实际成功结果。依据微软的[CancelIo](https://learn.microsoft.com/en-us/windows/win32/api/ioapiset/nf-ioapiset-cancelio)和[GetOverlappedResult](https://learn.microsoft.com/en-us/windows/win32/api/ioapiset/nf-ioapiset-getoverlappedresult)契约，不能把取消请求当成缓冲区已释放。pending时拒绝关闭，关闭失败保留context且不自动重试。调用者仍须串行化，不支持卸载DLL后保留请求或SEH恢复。

## 验证结果

- [本地4项组合验证](validation-20261126-122510/result.json)通过：新传输层优化/ASan+UBSan各16组，既有TWAIN核心两种构建各12组。测试执行实际C实现，Win32 API由合成替身提供。覆盖异步缓冲区延迟访问、短写、失败计数、取消成功/失败/竞争、错误线程、无效等待、设备路径边界、能力外的控制请求及关闭失败。
- [Pi ARMv6/32位](pi-validation/20261126-122511-3c3ef2/ssh.stdout)通过16组合成Win32 API场景；compile/fixture/SSH wait均为0。普通uid1000，无root、USB、服务变更或Windows PE执行。32位C运行不能替代Windows系统API验证。
- [最终x86 PE静态核对](windows-x86-20261126-b/static-verification.json)通过。DLL7680字节，SHA256 `24094965078e0ab1aa9f9252fd795ac843b2398aa89ced4eb84ce0ed568cc5ae`；9个C导出、19个系统API导入，无CRT、TLS、延迟导入、自动入口或可写可执行节。源码与本地/Pi测试版本一致。
- 第一轮[测试失败记录](validation-20261126-122048/result.json)保留：合成提交函数未刷新模拟GetLastError，导致重置失败后的pending测试误报，已修正替身。第一轮[链接失败记录](windows-x86-20261126-a/link.stderr)也保留：cdecl别名重复加下划线，改为标准DEF名称后通过。

[源码与部分传输DLL包](m1136-scanner-win32-partial.zip)含完整对应源码、构建工具、合成测试、GPL全文与[构建说明](package/BUILD.md)。本轮使用显式clang/dlltool/lld路径，没有安装工具或更改默认链接。包内DLL是调用库，没有已连接的TWAIN后端或安装器。

## 下一步与未完成范围

接入原生扫描消息编解码、LOCK/SET/START/图像/RELEASE会话和像素组装，再绑定TWAIN快照取得/释放回调。现有 [`twain_win32.c`](../../../driver_reimplementation/native/twain_win32.c)仍返回未绑定后端的NODS，没有因为新增这个DLL而开始扫描。完整能力协商、Windows上的设备识别/端点行为、DSM/WIA、并发与异常恢复、x64和系统安装仍开放。

Pi独立图像扫描、纸面确认及隔离Windows环境继续待验收，矩阵U01/S04/S06和整个驱动目标保持未完成。
