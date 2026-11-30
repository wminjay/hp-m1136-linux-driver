# WinPE TWAIN 绑定数据源验收

## 拦截 WIA 与 TWAIN 的并发扫描

复刻 WIA 与 TWAIN 在发出首条 ASP 命令前，通过 Windows 全局命名对象取得同一机型的扫描占用。WIA 的 STI 端口名和 TWAIN 的 SetupAPI 路径可能使用不同别名，因此当前对同机型串行化。请求遇到占用时，WIA 返回 `WIA_ERROR_BUSY`，TWAIN 返回 `TWCC_MAXCONNECTIONS`。若 USB 传输或设备占用未能确认结束，仍在运行的采集进程会保留占用。该占用由进程持有，进程退出后的设备恢复仍需单独验收。[传输实现](../../../driver_reimplementation/native/scanner_usb_win32.c) · [WIA 错误码](https://learn.microsoft.com/en-us/windows/desktop/wia/-wia-error-codes)

x86 和 x64 WinPE 均用复刻 WIA 采集探针暂停在 START 应答之后，再让官方 DSM 2.5.1 加载新版 TWAIN 数据源并发起扫描。两架构的第二进程仍能打开 USBSCAN 句柄。竞争扫描在 `DAT_IMAGEINFO` 失败，未产生图像，也没有发送扫描命令或触发 STALL。x86 诊断探针在退出前读到 `TWCC_MAXCONNECTIONS`（4）。两边均确认 WIA 取消、ABORT 和 RELEASE，随后完成四次 WIA 采集及一次 TWAIN 原生采集。TWAIN 重试输出的 78 字节 BMP 与参考图一致。两边移除数据源、WIA 注册和 DLL，驱动清单逐字节恢复。[x86 回执](../../../toolchain/windows-driver-lab/wia-guard-x86.ZCQ5mW/verification.json) · [x64 回执](../../../toolchain/windows-driver-lab/usbscan-guard.D7chVy/binding-retry-export/Contend/result.txt)

两架构均使用测试签名的 WIA 0.2.0.10 绑定 USBSCAN 并通过 COM 激活，采集探针链接包含占用保护的新代码。x86 的证书登记返回 `0x80070005`，该目录的五个成员已在 x64 通过 WinVerifyTrust。WIA 被占用时返回忙并可重试，已通过主机回归。两架构的 WIA 微型驱动及 TWAIN 数据源均从对应源码包逐字节重建。27 项主机测试和 12 项 USB 夹具测试通过。用纸 0 张。[WIA 对应源码](../../../toolchain/windows-driver-lab/usbscan-guard.D7chVy/wia-release/m1136-wia-scanner-source.zip) · [TWAIN 双架构包](../../../toolchain/windows-driver-lab/usbscan-guard.D7chVy/twain-final-package/m1136-twain-dsm-lab.zip) · [主机回归](../../../toolchain/windows-driver-lab/usbscan-guard.D7chVy/tests-final.log)

## LocalService 与 LocalSystem 的占用交接

在 x86、x64 WinPE 中，用 SCM 启动临时 LocalService 进程。服务和控制进程分别验证本进程的 LocalService 和 LocalSystem SID。双方都运行生产 `sw_borrow` 和 `sw_close`。探针使用两个事件句柄作为未使用的传输参数，无 USB 请求。任一方持有占用时，对方均收到 `SW_BUSY` 和 `ERROR_ALREADY_EXISTS`。两种方向都在释放后重新取得占用，SCM 确认临时服务已移除。完整 Windows 中普通桌面账户与 WIA 服务的跨会话联动，以及实体扫描仍待验收。[探针源码](../../../test_scanner_lease_accounts_win32.c) · [双架构回执](../../../toolchain/windows-driver-lab/scan-lease-accounts.7AzZ8Q/verification.json) · [SCM 服务删除语义](https://learn.microsoft.com/en-us/windows/win32/api/winsvc/nf-winsvc-deleteservice)

## 普通账户的跨会话探测

探针的 `--desktop` 入口为隔离 WinPE 创建临时标准本地账户，用交互式登录令牌启动独立客户端。在 x64 WinPE，客户端位于会话 1，进程令牌包含已验证用户和交互登录组，管理员组检查为假。LocalService 持有扫描占用时，客户端的 `sw_borrow` 返回 `SW_FAILED` 和 `ERROR_ACCESS_DENIED`。独立探测中，`OpenMutexW(SYNCHRONIZE)` 打开同一对象也被拒绝。释放后，普通客户端创建无关的本地和全局命名互斥体均被拒绝，使用默认安全描述符和与生产相同的描述符结果一致。该差异将后续验证定位到完整 Windows 上由系统正常建立的用户会话及其对象权限。[x64 原始回执](../../../toolchain/windows-driver-lab/scan-desktop-account.5AwrGt/export-x64/VerifyAccounts/desktop.log) · [命名对象对照](../../../toolchain/windows-driver-lab/scan-desktop-account.5AwrGt/export-x64/NamespaceDiagnostic/run.log) · [Windows 对象命名空间](https://learn.microsoft.com/en-us/windows/win32/termserv/kernel-object-namespaces)

x86 WinPE 创建账户后，`LogonUserW` 返回 1355，未进入普通账户采集探测。两种架构的 LocalService 和 LocalSystem 对照均通过，临时账户及服务均核对已移除。本次探测没有发出 USB 请求。完整 Windows 的普通用户会话、WIA 服务和实体设备仍待验收。[双架构核验](../../../toolchain/windows-driver-lab/scan-desktop-account.5AwrGt/verification.json)

## WIA 活动采集期间的 TWAIN 竞争

x86 和 x64 WinPE 各用同一签名 WIA 0.2.0.9 和官方 TWAIN DSM。WIA 探针在取消回调处暂停，USB 日志确认此前已发出 START 并收到应答。原先将第二次打开应返回共享冲突当作检查条件，但实测 `CreateFileW` 返回有效句柄。首轮 x86 因该检查跳过竞争步骤，释放后 TWAIN 采集成功，输出与原参考图一致。修改探针记录实际打开结果后重新验收。[探针源码](../../../test_wia_usb_win32.c) · [首轮 x86 记录](../../../toolchain/windows-driver-lab/usbscan-contention.x8uTzr/x86-export/Contend/result.txt)

两种架构的生产 TWAIN 数据源均在 WIA 活动期间提交了 32 字节扫描写入，夹具返回 STALL。DSM 客户端在 `DAT_IMAGEINFO` 失败，未生成图像。x86 诊断客户端读到 `TWCC_OPERATIONERROR`。两种架构的 WIA 等待均返回 258，USB 日志没有确认 ABORT 或 RELEASE，因此没有执行后续采集。两边移除 TWAIN 数据源，驱动清单回到初始值，卸载工具给出需要重启的 3010。两个隔离来宾随后关机。[x86 总线](../../../toolchain/windows-driver-lab/usbscan-contention.x8uTzr/retry-x86-fixture.log) · [x64 总线](../../../toolchain/windows-driver-lab/usbscan-contention.x8uTzr/x64-fixture.log) · [核验摘要](../../../toolchain/windows-driver-lab/usbscan-contention.x8uTzr/verification.json)

探针在交接超时时仍请求正常取消，并单独报告等待结果。该探针修订已通过两架构交叉构建。12 项夹具回归和 4 项采集回归通过。生产驱动跨进程占用保护、同一设备的竞争后恢复、完整 Windows 服务和实体扫描仍待验证。

## WIA 与 TWAIN 交替使用同一 USBSCAN 绑定

x86 和 x64 WinPE 分别将 WIA 0.2.0.9 绑定到虚拟 M1136 的 `MI_02`，在同一次启动中运行同架构的官方 DSM 2.5.1 和复刻 TWAIN 数据源。顺序为 WIA、TWAIN FILE、WIA、TWAIN MEMORY、WIA、TWAIN NATIVE，移除 TWAIN 数据源后再跑 WIA。每次 WIA 探针均通过跳过、取消、BMP、彩色 RAW、1 位和 8 位 RAW。夹具按该顺序记录每架构 23 次 START、4 次取消和 23 次 RELEASE。整个序列中扫描设备的实例 ID、Started 状态和发布 INF 一致。[x86 核验](../../../toolchain/windows-driver-lab/shared-usbscan-fixture.HyBfLX/x86-verification.json) · [x64 核验](../../../toolchain/windows-driver-lab/shared-usbscan-fixture.HyBfLX/x64-verification.json) · [x86 总线](../../../toolchain/windows-driver-lab/shared-usbscan-fixture.HyBfLX/x86-fixture.log) · [x64 总线](../../../toolchain/windows-driver-lab/shared-usbscan-fixture.HyBfLX/x64-fixture.log)

两架构的 FILE 与 NATIVE 均导出同一份 78 字节 BMP，主机独立提取 RGB 后与两份 MEMORY 的 18 字节输出均一致。两个来宾均移除 TWAIN 数据源、WIA COM 注册、DLL 和驱动包，驱动清单恢复。x64 还移除实验信任并关闭测试签名。x86 的本机证书登记返回 `0x80070005`，目录信任由既有的 x64 原生验收覆盖。12 项夹具回归和 9 项采集回归通过。[x86 回滚](../../../toolchain/windows-driver-lab/shared-usbscan-fixture.HyBfLX/x86-export/SharedScan/result.txt) · [x64 回滚](../../../toolchain/windows-driver-lab/shared-usbscan-fixture.HyBfLX/x64-export/SharedScan/result.txt)

TWAIN 使用生产数据源及原生 DSM。WIA 采集探针提供应用回调和扫描项属性，并单独核验 COM 激活。本次验证顺序使用，完整 Windows WIA 服务、并发抢占和实体扫描仍待验收。用纸 0 张。

## WinPE 官方 DSM 经 USBSCAN 采集图像

用现有构建入口重建 x86 和 x64 的绑定数据源及应用探针，加载官方 TWAIN DSM 2.5.1。两架构均在 WinPE 将 Microsoft USBSCAN 绑定至 QEMU 虚拟 M1136 的 `MI_02`，再将同架构复刻数据源暂存到 DSM 的标准发现目录。x64 使用已验证的本地测试签名 USBSCAN 包。两份数据源和探针均通过验收包的 PE 和 SHA-256 校验。[双架构构建](../../../toolchain/windows-driver-lab/twain-usb-fixture/package/m1136-twain-dsm-lab.zip) · [USBSCAN 装载](../scan-win32/REPORT.md)

应用通过 DSM 枚举、打开数据源并设置一次隐藏的原生 RGB 传输。探针选用 0.200×0.140 英寸的平板区域和 150 dpi，以匹配虚拟夹具协议设置。实际 USB 记录 GET、LOCK、SET、START、图像和 RELEASE。应用收到 `MSG_XFERREADY`，读取 `DAT_IMAGEINFO` 和 `DAT_IMAGENATIVEXFER`，在写 78 字节 BMP 前逐字节核对底向上 BGR 像素及每行三个零填充字节。两架构均完成 `ENDXFER` 并关闭数据源和 DSM，暂存目录清理成功。[x86 回执](../../../toolchain/windows-driver-lab/twain-usb-fixture/probe-x86.png) · [x64 回执](../../../toolchain/windows-driver-lab/twain-usb-fixture/probe-x64.png) · [x86 USB 日志](../../../toolchain/windows-driver-lab/twain-usb-fixture/usb-x86.log) · [x64 USB 日志](../../../toolchain/windows-driver-lab/twain-usb-fixture/usb-x64.log)

从 x64 来宾磁盘以只读方式导出 BMP，在主机独立核对文件头、3×2 尺寸、24 位色深、每米 5906 像素及全部 24 个像素与填充字节。SHA-256 为 `ded3c404de985079ea4a6268da5c070f0e7ff6cf1596e24cf521aeaf8d96485c`。x86 另复跑普通枚举入口，读回 `CAP_XFERCOUNT=-1`，总线无新增扫描传输。[导出的 x64 BMP](../../../toolchain/windows-driver-lab/twain-usb-fixture/capture-x64.bmp) · [x86 普通枚举回执](../../../toolchain/windows-driver-lab/twain-usb-fixture/enum-x86.png)

复现时用 `--scan-page` 启动 USB 夹具，在 WinPE 启动探针前设置 `M1136_TWAIN_FIXTURE_FRAME=1`，并为 `M1136_TWAIN_CAPTURE_PATH` 指定新文件。该模式使用固定的合成图像。完整 Windows 安装及实际扫描器仍待验收。

## WinPE 经 USBSCAN 的文件和内存传输

同一生产数据源与官方 DSM 2.5.1 在 x86 和 x64 WinPE 经同一虚拟扫描器分别执行 FILE、MEMORY 和 NATIVE。FILE 由数据源写入 78 字节 BMP，应用重新打开核对文件头、底向上 BGR 像素和零行填充。MEMORY 由应用提供 16 KiB 缓冲区，数据源报告两行、12 字节步幅和 24 字节占用。应用核对 18 个顶向下 RGB 像素字节，逐字节确认行尾、剩余容量及前后保护区仍为 `0xa5`，随后将紧凑 RGB 写入 18 字节文件。NATIVE 使用相同图像与 DIB 校验。三种方式均完成 ENDXFER，关闭及退役数据源成功。[x86 回执](../../../toolchain/windows-driver-lab/twain-usb-transfers/ready-x86.png) · [x64 回执](../../../toolchain/windows-driver-lab/twain-usb-transfers/probe-x64.png) · [双架构验收包](../../../toolchain/windows-driver-lab/twain-usb-transfers/package/m1136-twain-dsm-lab.zip)

x64 的三个实际输出文件经只读导出后在主机独立比对。FILE 与 NATIVE 的 BMP 逐字节一致，从 BMP 解出的 RGB 与 MEMORY 的 18 个输出字节一致。[FILE BMP](../../../toolchain/windows-driver-lab/twain-usb-transfers/readback-x64/m1136-run-file.bmp) · [NATIVE BMP](../../../toolchain/windows-driver-lab/twain-usb-transfers/readback-x64/m1136-run-native.bmp) · [MEMORY RGB](../../../toolchain/windows-driver-lab/twain-usb-transfers/readback-x64/m1136-run-memory.rgb)

x86 首轮批处理查找子程序标签时漏跑 MEMORY，已改为逐项调用后复跑三种传输。x86 记录的最终三次及 x64 的三次 USB 事务均包含完整 GET、LOCK、SET、START、图像和 RELEASE。复现可将 `M1136_TWAIN_FIXTURE_FRAME` 设为 `file` 或 `memory`，分别给出新的 ASCII BMP 路径或 RGB 输出路径。完整 Windows 安装和实体扫描仍待验收。[x86 USB 日志](../../../toolchain/windows-driver-lab/twain-usb-transfers/usb-x86.log) · [x64 USB 日志](../../../toolchain/windows-driver-lab/twain-usb-transfers/usb-x64.log)

## x64 发现及能力查询

基线为 `0efb95f`。探针通过 Windows 的 `LoadLibraryExW` 在探针目录和系统目录中查找 `TWAINDSM.dll`。隔离环境可将可信的官方 DSM 放在探针旁，常规 Windows 安装也可使用系统目录中的 DSM。[双架构验收包](../twain-dsm-package/REPORT.md)

在 Windows 10 LTSC 2021 x64 安装介质的 WinPE 控制台执行 `D:\go.cmd`。虚拟机没有连接打印机 USB。脚本从已读回核验的 ISO 将 x64 官方 DSM 和探针复制到 `X:\m1136-production-dsm`，将绑定 USBSCAN 的数据源暂存到 `X:\Windows\twain_64\m1136-production-dsm`。探针由 DSM 枚举并打开唯一匹配的数据源，读取 `CAP_XFERCOUNT` 当前值，再关闭数据源及 DSM。脚本把数据源移出发现路径并移除空子目录。以下为控制台目视抄录。

```text
Microsoft Windows [Version 10.0.19041.1288]
DSM_EXIT=0
RETIRE_EXIT=0
EMPTY_DIR_EXIT=0
PASS Independent M1136 capture, CAP_XFERCOUNT=-1, source and DSM closed
```

介质中的官方 `TWAINDSM.dll` 为 2.5.1 x64。测试后关闭了验收控制台并换回原 Windows 安装镜像。该测试覆盖已绑定数据源的发现、身份匹配、启动和能力查询。x86 原生执行、已安装 Windows 上的注册与卸载、USBSCAN 和图像传输仍待验收。采集路径测试另有合成传输的原生记录。[TWAIN DSM 2.5.1](https://github.com/twain/twain-dsm/releases/tag/v2.5.1) · [合成传输验收](../windows-real-dsm/REPORT.md)

验收包重新构建了 x86 和 x64 探针，主机模型通过唯一匹配、缺失匹配、重复匹配和能力值错误四项，并检查相应的关闭及容器释放。ISO 五个文件提取后与写入源逐字节一致。

| 本地验收输入 | SHA-256 |
| --- | --- |
| x64 `TWAINDSM.dll` | `25869f88a2bc76ded62a13aaea9f2084f0165bfdbbb7f46b9c3a43298938d467` |
| x64 `m1136-twain-dsm-probe.exe` | `3ea9808ec714d6c46c9264d4d6a3daa5f654d73374443b2ba6503c5278af7ebb` |
| x64 `m1136_twain_capture_partial.ds` | `895413d470a0803385c8a5c58e3c81d13776543942b5774c51221f264c613e8d` |
| `go.cmd` | `2ced245575898d05ab4fb21a40171e50376f61e5b8e2511bce9a6374976c1b14` |
| `m1136-production-dsm.iso` | `2fa64d9287b0de72d8bc75aed01ea0e94de7c62d7710d2132a77183af50724aa` |
| `m1136-twain-dsm-lab.zip` | `57f5fd0e574889147ac20d5b0c9fb9ab4d534a52a82e06c389e0a8f6efc71378` |

## 新版 x64 探针的单页验收

基线为 `8cf0e69`。新建无硬盘的 x86-64 WinPE 测试机，使用两个只读光驱，关闭网络、主机 USB、剪贴板和目录共享。原 Windows 10 LTSC 2021 x64 评估镜像副本的 SHA-256 与已核验版本一致。验收 ISO 的 8 个文件解包后与源目录逐字节一致，其中 5 个 PE 均确认为 AMD64。x64 探针取自与 x86 单页验收同一版的通用介质。[x86 单页验收](../windows-x86-driver-lab/REPORT.md) · [x64 介质摘要](../../../toolchain/windows-driver-lab/windows-twain-stream-x64.7P49Gs/hashes.txt) · [PE 审计](../../../toolchain/windows-driver-lab/windows-twain-stream-x64.7P49Gs/pe-audit.json)

在 `E:\go.cmd` 中先用官方 DSM 2.5.1 枚举绑定 USBSCAN 的发布候选源，读取 `CAP_XFERCOUNT=-1`，关闭数据源和 DSM。然后指向 RAM 盘已存在的输出文件，探针按预期拒绝。将候选源移出发现目录后，再暂存只提供单页合成输入的测试源。实际 TWAIN 前端、流式解码和原生 DIB 传输生成 300 × 300、150 dpi 的 24 位 BMP。独立 x64 比较程序确认全部 270,054 字节与预生成参考相同。

以下为控制台目视抄录。

```text
PASS Independent M1136 capture, CAP_XFERCOUNT=-1, source and DSM closed
BOUND_ENUM_EXIT=0
FAIL capture output path is not new
EXISTING_PATH_EXIT=1
Microsoft Windows [Version 10.0.19041.1288]
ARCH=AMD64
SYNTHETIC_SCAN_SOURCE=1
PASS Independent M1136 native BMP transfer, source and DSM closed
PROBE_EXIT=0
EXACT_BMP_COMPARE_EXIT=0
RETIRE_EXIT=0
EMPTY_DIR_EXIT=0
```

另有 16 项主机 TWAIN 及 Windows 证据回归通过。用 `wpeutil shutdown` 关闭测试机，核对 UTM 启动前和关机后的虚拟机状态一致。两种架构的单页探针已通过 WinPE 合成图像验收。完整系统上的驱动签名、安装、应用绑定和真实 USB 扫描仍待验证。[x64 关机状态](../../../toolchain/windows-driver-lab/windows-twain-stream-x64.7P49Gs/vm-after.txt)
