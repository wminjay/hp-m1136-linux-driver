# 全范围复刻与验收矩阵

当前发布验收针对 M1136 的独立 Linux 驱动。下文继续保留 Windows 候选、接口与包的证据和历史差异，供对应 Linux 功能对照使用。[交付范围](../../GOAL.md#1-交付范围)

S07 的 WIA RAW 采集按扫描项的位深属性区分线稿和灰度。x86 和 x64 WinPE 经原生 USBSCAN 验证两种输出和释放，WIA 属性由探针提供。W02 的 0.2.0.9 测试签名候选已通过原生目录成员校验、SetupAPI 回滚、x86 和 x64 WinPE 虚拟设备绑定和卸载。完整 Windows 应用、服务和实体采集仍待验收。[RAW 位深修复](../reimplementation/wia-acquire/REPORT.md#raw-线稿与灰度的位深选择) · [测试签名](../reimplementation/wia-installation/REPORT.md#0209-测试签名与驱动存储回滚)

S07 的 Windows 应用验收已增加 1 位和 8 位 RAW，主机按指定深度验证单通道图像及 USBSCAN 绑定。合成导出和拒绝对照通过，完整 WIA 服务仍待验收。[单通道 RAW 验收](../reimplementation/wia-acquire/REPORT.md#从-windows-应用验收单通道-raw)

W02 的完整 Windows 合并介质含打印 0.1.1.1、WIA 0.2.0.10 及原生 USBSCAN 验证过的 TWAIN 包。ISO 已核对 91 个文件，WIA 新版通过 x86/x64 WinPE 绑定和回滚，完整来宾实测仍开放。[合并验收介质](../reimplementation/windows-lab-external/REPORT.md#加入-wia-02010-和新版-twain-的合并验收介质)

G04 新增打印 0.1.1.1 对应源码归档，102 份输入及说明全部核对，隔离重建的 12 个驱动文件与签名包相同。完整组合发行仍待验收。[打印对应源码](../reimplementation/print-installation/REPORT.md#0111-对应源码与隔离重建)

G04 新增 WIA 0.2.0.9 对应源码包，64 份输入已核对，隔离重建的 INF 和四个 DLL 与签名包相同。[WIA 对应源码](../reimplementation/wia-installation/REPORT.md#0209-对应源码与隔离重建)

G04 的 Windows 10 双架构组合 ZIP 已更新至 WIA 0.2.0.10 和配套 TWAIN。打印、WIA、TWAIN 和 EWS 候选及对应源码均已核对，验证器拒绝新旧扫描组件混装。完整 Windows 安装、回滚和正式签名仍待验收。[组合验收包](../reimplementation/windows-candidates/REPORT.md#wia-02010-与配套-twain)

U01/U02 的 x64 WinPE 已在同一虚拟复合设备验证 USBPRINT、EWS 和 WIA 0.2.0.9 共存。复位后的 ZJS 传输、扫描探针和 EWS 查询通过，三个包已回滚。[三接口联动](../reimplementation/ews-usb-fixture/REPORT.md#x64-winpe-三接口绑定与复位后作业)

S06/S07 已验证 x86/x64 WinPE 同一 USBSCAN 绑定上交替采集。WIA 探针及 TWAIN FILE、MEMORY、NATIVE 均完成，每架构 23 次 RELEASE，包及数据源已回滚。[交替采集](../reimplementation/twain-production-winpe/REPORT.md#wia-与-twain-交替使用同一-usbscan-绑定)

S04/S06/S07 的双架构 WinPE 使用共享占用保护后，TWAIN 在 WIA START 后被判忙，未发出扫描命令。WIA 确认取消并释放后，TWAIN 重试图像与参考一致。完整 Windows 的 WIA 服务与桌面客户端联动和实体设备恢复仍待验收。[扫描占用与恢复](../reimplementation/twain-production-winpe/REPORT.md#拦截-wia-与-twain-的并发扫描)

S04/S06/S07 的双架构 WinPE 另用 LocalService 和 LocalSystem 双向核对忙与释放后重试。两种进程均使用生产占用代码，临时服务清理通过。普通桌面账户与完整 WIA 服务的跨会话路径仍待验收。[账户交接](../reimplementation/twain-production-winpe/REPORT.md#localservice-与-localsystem-的占用交接)

普通账户在 x64 WinPE 会话 1 访问共享占用和无关的命名互斥体均被拒绝，x86 WinPE 未能登录临时标准本地账户。完整 Windows 桌面路径需要在实际用户会话中继续验收。[普通账户探测](../reimplementation/twain-production-winpe/REPORT.md#普通账户的跨会话探测)

P02/P04 的 Windows 队列验收已加入 RAW 和 IMF 的 `GetPrinterDataW` 查询以及提交前和完成后的回执比较。本机 P/Invoke 替身、队列回滚与主机证据核验通过。完整 Windows 上的实际 Spooler 调用仍待验收。[队列能力查询](../reimplementation/print-installation/REPORT.md#从实际队列查询打印处理器能力)

W02 的打印候选 0.1.1.1 已在 x64 WinPE 完成双架构目录生成与 12 项 WinVerifyTrust 检查。SetupAPI 暂存、成员读回和回滚通过。完整 Windows 的注册和队列作业仍待验收。[新版签名与回滚](../reimplementation/print-installation/REPORT.md#0111-测试签名与驱动存储回滚)

P02/P04 的 RAW 和 IMF 处理器支持两版 Windows 能力结构。x86 和 x64 WinPE 直接加载 0.1.1.1 候选中的 DLL，核对结构、长度和份数。完整 Windows 的队列能力查询和实体打印仍待验收。[打印处理器能力](../reimplementation/print-processor-win32/REPORT.md#raw-和-imf-能力查询)

P04 新增 x86 和 x64 WinPE 的 MONITOR2 原生端口回执。同签名 DLL 使用探针提供的下层回调，通过打开、双向请求转发、关闭和资源清理。隔离 x64 WinPE 的 Spooler 能启动，普通队列与监视器枚举触发退出。完整 Windows 的安装、队列回调和实体 USB 仍待验收。[原生端口与 Spooler 诊断](../reimplementation/language-monitor-factory/REPORT.md#winpe-原生端口与-spooler-诊断)

P04 的 Windows 文件端口验收增加启用双向支持的队列模式。模拟端口执行生产 MONITOR2 作业回调，外层 PJL 和内层六页 ZJS 均有独立核验。完整 Windows 的实际回调与 USB 双向状态仍待验收。[双向文件端口验收](../reimplementation/print-installation/REPORT.md#启用双向支持的文件端口验收)

P04/W02 的打印候选 0.1.1.0 将语言监视器和状态程序加入双架构安装与签名。WinVerifyTrust 核对 12 个成员，测试签名包通过 x64 WinPE 驱动存储暂存、成员核对及回滚。完整 Windows 的 Spooler 注册、启用双向支持的队列作业及实体输出仍待验收。[打印安装候选](../reimplementation/print-installation/REPORT.md#0110-语言监视器与状态程序随包安装)

P04 的语言监视器增加 Windows 10 的 MONITOR2 入口。x86 与 x64 WinPE 原生核对入口、实例及依赖失败后的清理，本机模拟下层端口核对作业与双向请求。完整 Windows 的 INF 关联、队列、USB 与实体打印仍待验收。[MONITOR2 入口](../reimplementation/language-monitor-factory/REPORT.md#当前-windows-的-monitor2-入口)

S07/U01/W02 新增 x86 WinPE 回执。WIA 0.2.0.8 已绑定虚拟 `MI_02`、启动 USBSCAN、激活两个 COM 类，并通过 BMP、RAW、跳过及取消探针。驱动包、注册和 DLL 已回滚。完整 Windows 的签名信任、WIA 服务、应用与实体扫描仍待验收。[x86 WIA 验收](../reimplementation/wia-installation/REPORT.md#测试签名候选在-x86-winpe-的绑定与回滚)

S07/U01/W02 的签名 WIA 0.2.0.8 在补齐依赖的 x64 WinPE 已绑定虚拟 `MI_02`、启动 USBSCAN、激活已注册的两个 COM 类。采集探针验收 BMP、RAW、跳过及取消。驱动包及注册已回滚。完整 Windows WIA 服务、客户端和实体扫描仍待验收。[WIA 绑定与回滚](../reimplementation/wia-installation/REPORT.md#签名-wia-候选在-x64-winpe-的实际绑定)

S07/W02 的 WIA 0.2.0.8 候选通过 x64 WinPE 原生目录生成及签名验证，覆盖 INF、两架构微型驱动与滤镜。x64 SetupAPI 暂存和回滚成功。完整 Windows 的 WIA 绑定、服务加载与应用采集仍待验收。[WIA 签名与暂存](../reimplementation/print-signing/REPORT.md#wia-0208-原生目录签名与驱动存储)

W02 的打印候选已在 x64 WinPE 逐项通过原生目录签名校验，覆盖 INF、SDD 和双架构六个 DLL。未信任证书和篡改 DLL 各自被 WinVerifyTrust 拒绝。SetupAPI 暂存和回滚已单独核验，完整 Windows 的打印机注册和实际作业仍待验收。[Windows 签名信任与驱动存储](../reimplementation/print-signing/REPORT.md#windows-签名信任与驱动存储)

W02 的双架构打印候选通过原生 InfVerif 和 Inf2Cat。测试签名、六个 DLL 的 Authenticode 摘要、INF 和 SDD 的文件摘要均核对通过。完整 Windows 的签名信任、驱动注册、队列及卸载仍待验收。[打印目录与签名](../reimplementation/print-signing/REPORT.md#打印候选的原生目录与测试签名)

P01/P02 的 IMF 处理器核对生效的 DEVMODE 与页尾记录。原厂记录中 10 个起始设置、2 个流内重置与 46 页匹配，合成作业仍验证跨页纸型、介质、分辨率与方向。完整 Windows 应用与实际队列仍待验收。[跨页设置验收](../reimplementation/print-zimf-job/REPORT.md#核对跨页-devmode)

P01/P02 的 PDEV 迁移在失败时保留新设备原地址和旧文档所有权。四个故障场景分别验证活跃页、两处分配失败及配置记录短写后失败。实际 Windows 应用的 ResetDC 调用与队列验收仍待完成。[PDEV 迁移失败与恢复](../reimplementation/print-ddi-document/REPORT.md#失败后的-pdev-迁移与重试)

P01/P04 的 IMF 转换器已按接收的记录核对 ZIMF 文档索引。损坏的索引会在打开输出端口前被拒绝，9 份原厂索引覆盖的 46 页均符合该规则。完整 Windows 的安装与原生 Spooler 验收仍待完成。[ZIMF 作业索引](../reimplementation/print-zimf-job/REPORT.md#核对-zimf-文档索引)

P01/P04 的文档 DDI 处理已确认的短写并逐段检查取消。x86 和 x64 WinPE 的合成输出覆盖 46 页，并逐字节核对 ZIMF。实际 GDI 队列调用、Spooler 消费及实体打印仍待验收。[文档短写修复](../reimplementation/print-ddi-document/REPORT.md#windows-文档-ddi-续写已确认的短写)

P04/U01 的语言监视器写入核心已在两种 WinPE 架构通过实际 USBPRINT 验收。确认的短写只续传剩余字节。端点 01 STALL 后只报告此前确认的 257 字节，原作业拒绝续写。完整 Windows 的 Spooler 作业及实体链路继续验收。[短写与失败验收](../reimplementation/ews-usb-fixture/REPORT.md#winpe-语言监视器短写与-usbprint-失败)

P04 的复刻语言监视器已在 x86 和 x64 WinPE 中通过 DLL 加载、原名入口表、启动参数及缺少 `spoolss.dll` 时的两次资源清理。完整 Windows 的 Spooler 注册、下层端口打开与作业仍待验收。[语言监视器原生探针](../reimplementation/language-monitor-factory/REPORT.md#winpe-工厂入口与依赖清理)

P01/U01 的 x86 和 x64 WinPE 探针用复刻 C 编码器生成 ZJS 作业，直接经系统 USBPRINT 写到虚拟设备。端点 `01` 完整确认 257 和 2,454 字节，整份作业与 Python 参考一致。P04 的 Windows Spooler、语言监视器和打印端口组合仍待验收。[USBPRINT 作业验收](../reimplementation/ews-usb-fixture/REPORT.md#winpe-usbprint-作业传输)

U01/S04/S07 的 WIA 回调在 x86 和 x64 WinPE 通过原生 USBSCAN 验收。跳过无 ASP 命令，取消在 START 后确认 ABORT 和 RELEASE，均为空流，原句柄随后成功采集 BMP 和 RAW。完整 Windows WIA 服务尚待验收。[WIA 跳过、取消和重试](../reimplementation/wia-acquire/REPORT.md#winpe-wia-跳过取消和重试)

U01/S01–S04/S07 的 WIA 采集层在 x86 和 x64 WinPE 经实际 USBSCAN 写入 Windows IStream。BMP、RAW、进度、像素和释放通过。测试避开 WinPE 缺失的 WIA 服务属性接口，完整 Windows 注册与客户端还需验收。[WIA USB 采集](../reimplementation/wia-acquire/REPORT.md#winpe-经-usbscan-的-wia-bmp-与-raw-流)

U01/S01–S06 的生产 TWAIN 数据源在 x86 和 x64 WinPE 通过官方 DSM，经原生 USBSCAN 分别完成 FILE、MEMORY、NATIVE。探针校验文件头、像素、行填充与内存边界，三条路径均完成 RELEASE 和 ENDXFER。[三种 USB 传输](../reimplementation/twain-production-winpe/REPORT.md#winpe-经-usbscan-的文件和内存传输)

U01/S01–S06 的生产 TWAIN 数据源已在 x86 和 x64 WinPE 中通过官方 DSM 2.5.1 打开系统 USBSCAN，并从虚拟设备完成原生 DIB 传输。应用端验证 3×2、150 dpi 的像素与填充并写出 BMP，USB 日志记录完整采集及 RELEASE。完整 Windows 安装和实体扫描继续验收。[TWAIN USB 传输](../reimplementation/twain-production-winpe/REPORT.md#winpe-官方-dsm-经-usbscan-采集图像)

U01/S03/S04 的 x86 和 x64 WinPE 已通过图像传输中取消。解码首行时下一份 ASP 图像帧尚未收齐。复刻采集层完成在途帧、处理 ABORT4 并确认 RELEASE1，未发布残页。原句柄随后的采集通过 18 字节 RGB 校验。完整 Windows 客户端与实体设备仍待验收。[传输中取消](../reimplementation/scan-win32/REPORT.md#winpe-图像传输中取消与重试)

U01/S01–S04 的 x86 和 x64 WinPE 已验收原生 USBSCAN 取消与同句柄重试。CANCEL3 在 START 应答后发送，ABORT4 和 RELEASE1 确认结束，页面未发布。随后同一文件句柄读到匹配的 3×2 RGB。两架构也通过连续两次正常采集。完整 Windows TWAIN/WIA 与实体扫描仍待验收。[取消与重试](../reimplementation/scan-win32/REPORT.md#winpe-原生-usbscan-取消和重试)

U01/S01–S04 的 x86 WinPE 已通过系统 USBSCAN 和复刻采集层连续读出两页合成图像。USB 短读和 ASP 图像分帧均实际发生，输出 18 字节 RGB 与参考一致，两个作业均完成 RELEASE。完整 Windows 的 TWAIN/WIA 应用、x64 图像和实体采集仍待验收。[原生图像采集](../reimplementation/scan-win32/REPORT.md#x86-winpe-原生-usbscan-图像采集)

U01/U02/S01/S02 的复刻 USBSCAN 传输在 x86 WinPE 通过原生设置读取。同一虚拟复合设备已合并验证 PRINT、EWS 与 SCAN，复位前后分别读取了打印状态和两份扫描设置，EWS 原句柄随后完成两次耗材查询。图像、x64 和实体链路仍待验收。[USBSCAN 实测](../reimplementation/scan-win32/REPORT.md#x86-winpe-原生-usbscan-设置读取)

U01/U02/M04 的状态通道已在 x86 和 x64 WinPE 对两台同型号虚拟设备验证端口分流。两个端口分别读回对应设备的合成序列号。x64 的同端口冲突返回 183 且无 EWS 读写，恢复登记后均可查询。[双设备验收](../reimplementation/ews-usb-fixture/REPORT.md#winpe-两台同型号设备的-ews-端口分流)

U01/U02/M04 的状态通道在 x86 和 x64 WinPE 中使用实际 SetupAPI、配置管理器和 USBPRINT 注册表完成设备匹配。模拟队列给出 `USB001` 时在同机 EWS 发出一次成功的耗材查询，给出未登记的 `USB999` 时返回 1168。完整 Windows 的 Winspool 队列调用与实体链路仍待验收。[原生拓扑验收](../reimplementation/ews-usb-fixture/REPORT.md#winpe-打印端口到-ews-接口的原生匹配)

P04/U01/U02 的 x86 和 x64 WinPE 已在虚拟复合设备上同时绑定 USBPRINT 与复刻 EWS。EWS 整端口复位前后，重新打开的 USBPRINT 接口均返回相同的 IEEE 1284 身份与打印就绪状态。复刻 EWS 在原查询句柄上完成两次耗材查询。x64 打印子节点的 `Device Parameters` 含 `PortName=USB001`。完整 Windows 队列、扫描联动与实体行为仍待验收。[x86 联动](../reimplementation/ews-usb-fixture/REPORT.md#x86-winpe-打印与-ews-端口复位联动) · [x64 联动](../reimplementation/ews-usb-fixture/REPORT.md#x64-winpe-打印与-ews-端口复位联动)

U02/W02 的 x86/x64 WinPE 的虚拟 USB 整端口复位均通过。复位结束挂起读取，Windows 重新选择配置并恢复中断接收，原查询句柄随后成功完成两次耗材查询。实体复位及复合设备的其他功能联动待验收。[整端口复位](../reimplementation/ews-usb-fixture/REPORT.md#winpe-整-usb-端口复位)

U02/W02 的 x86/x64 WinPE 的复刻 EWS 候选均通过批量 IN 中止与复位。中止结束被暂扣的读取，复位在端点 82 触发清除停滞，两次操作之后各通过一次耗材查询。实体管道仍待验收。[管道中止和复位](../reimplementation/ews-usb-fixture/REPORT.md#winpe-批量管道中止与复位)

W02 的 测试签名的 Windows 10 x64 EWS 候选已在隔离 WinPE 启动，并通过两次虚拟 USB 耗材查询和描述符读取。共用签名脚本已拦截退出为 0 但目录未变的调用。实体 USB 和完整 Windows 仍待验收。[x64 测试签名和加载](../reimplementation/ews-kernel-legacy/REPORT.md#x64-测试签名pnp-启动和传输)

W02 的 Windows 10 x64 EWS 候选已在带 WMI 和 NetFX 的隔离 WinPE 中用原生 Inf2Cat 生成目录。可签名性检查通过，导出后已核对 INF 和 SYS 成员摘要。后续测试签名与加载结果见上。[原生目录生成](../reimplementation/ews-kernel-legacy/REPORT.md#x64-winpe-目录生成环境)

U02/W02 的 x86 WinPE 的原厂与复刻 EWS 驱动均返回相同的 USBCCGP 功能描述符和三个 UTF-16 字符串。复刻版通过恰好足够及短一个字节的缓冲区验收。[描述符契约](../reimplementation/ews-usb-fixture/REPORT.md#x86-winpe-描述符返回契约)

U02/W02 的 原厂 x86/x64 与复刻 x86 的空闲中断对照通过。选择器 2 的 40 ms 和 120 ms 均读回成功，挂起请求在调用方等待 800 ms 后仍可显式取消。已核对默认的队列等待行为。[空闲中断对照](../reimplementation/ews-usb-fixture/REPORT.md#中断超时选择器的原厂对照)

U02/W02 的 x86 WinPE 的复刻 EWS 驱动以 1000 ms 超时读虚拟 USB，1015 ms 后返回 121，夹具确认收到相同请求 ID 的取消。夹具清除暂扣的回复后，同句柄完成两次新查询并恢复原超时。实体设备的超时恢复仍待验收。[批量读超时验收](../reimplementation/ews-usb-fixture/REPORT.md#x86-winpe-批量读超时)

U02/W02 的 原厂 EWS 在 x86/x64 WinPE 上使用非零写入超时时，两架构均在发送 USB 请求前返回 121。仅将写入超时设为 0 后，两架构均完成耗材 GET。同一 x86 来宾中的复刻版使用 3000 ms 相对超时也成功完成查询。[原厂对照](../reimplementation/ews-usb-fixture/REPORT.md#原厂双架构与复刻版的超时对照)

U02/W02 的 x86 WinPE 已通过虚拟 USB 意外拔除与同端口重连。挂起的 EWS 请求收到设备未就绪，通知事件触发，旧接口消失。重连后复用已暂存的驱动，并在新句柄上完成两次耗材 GET。实体与完整 Windows 验收继续开放。[拔除与重连验收](../reimplementation/ews-usb-fixture/REPORT.md#x86-winpe-意外拔除与重连)

U02/W02 的 x86 WinPE 已经在虚拟 USB 上确认 EWS 中断等待取消、取消后重新等待、8 字节中断交付及一次性事件通知。实体中断和完整 Windows 上的并发与设备移除仍待验收。[中断验收](../reimplementation/ews-usb-fixture/REPORT.md#x86-winpe-中断和取消)

U01/U02/W02 的 x86 WinPE 通过虚拟 USB EWS 驱动连续完成两次耗材 GET。现有 Windows HTTP/XML 解析器均收到 HTTP 200 并读出合成耗材序列号，三个传输超时也通过设置和恢复回读。实体传输与完整 Windows 的队列发现仍待验收。[批量传输验收](../reimplementation/ews-usb-fixture/REPORT.md#x86-winpe-批量数据传输)

U01/U02/W02 的 x86 WinPE 在 QEMU xHCI 上枚举 M1136 的三个虚拟 USB 子接口。独立 EWS 候选在 `MI_01` 上显示 `Started`，夹具确认系统登记了中断端点 `83`。实体 USB 仍待验收。[虚拟 USB 验收](../reimplementation/ews-usb-fixture/REPORT.md)

P04/U02 的 lab53 在 Pi ARMv6 私有 CUPS 验证了五种 USB 暂挂情形、IPP 作业原因和后续成功作业。G04 的 lab53 从同一源码两次原生构建一致，与 lineart8 的隔离升级、回退和卸载通过。[暂挂验收](../reimplementation/linux-print-status/REPORT.md) · [成对包验收](../reimplementation/linux-deb/REPORT.md#lab53-的-cups-暂挂诊断)

S02/S08 的 Pi ARMv6 lineart8 隔离验证了 13 种不合规选区无采集 worker，以及三个有效选区的 PNG 尺寸。显式 600 dpi 整幅返回 5100 × 7014 的合成图像，高熵输入解码的 107,314,200 个 RGB 字节与原摘要一致。整幅实扫仍待验收。[整幅候选](../reimplementation/linux-full-platen-600/REPORT.md#lineart8-原生-armv6-候选)

S03 的 lab54 在 Pi ARMv6 通过真实 `scanimage` 核对六组灰度和彩色对比度输出、原始 worker 输入以及线稿拒绝。G04 的 lab54／lineart8 成对回退通过。P02 的 Bookworm PDF 文件端口在 aarch64 容器与 Pi ARMv6 上核对了 21 个作业的 26 页，单独的缩放、页码范围和多页合一均按测试预期处理。两处均复现了组合页码范围与 2 合 1 选择错误源页以及默认 PDF 自动旋转合并方向的现象。相关实体效果待验收。[对比度](../reimplementation/linux-sane-backend/REPORT.md#sane-灰度和彩色对比度) · [Pi PDF 布局基线](../../toolchain/windows-driver-lab/pi-pdf-layout.CfLgg3/pi-layout-audit.txt) · [PDF 布局](../reimplementation/linux-print-layout/REPORT.md) · [成对候选](../reimplementation/linux-deb/REPORT.md#lab54-扫描对比度候选)

P02 的 lab55 修复 PDF 先选源页再拼版。Pi ARMv6 上包内筛选器通过 21 个作业的逐像素核对，两个组合目标正确，其他 19 个完整打印流与基线一致。G04 的 lab55 两次原生构建一致，与 lineart8 的成对回退通过。PDF 自动旋转及实体介质和布局仍需验收。[包验收](../reimplementation/linux-deb/REPORT.md#lab55-的-pdf-源页选择)

S04/S08 的 Pi 连续扫描已核对彩色、偏移灰度、线稿和再次彩色。补齐 SANE 忙碌句柄登记后，竞争请求收到 503，实体扫描仪与原作业均保持 Processing。[并发与连续扫描](../reimplementation/linux-airsane-service/REPORT.md)

S05/S08 的 Pi 独立 eSCL 通过 150 dpi 实体线稿 PDF，USB 源像素经阈值转换后与 1 位嵌入图像及 MuPDF 实渲染一致。S04 的 Mac 界面取消仍待解决，连接证据确认 DELETE 出现在最终 200 之后。[PDF 实扫](../reimplementation/linux-airsane-service/REPORT.md) · [Mac 取消时序](../reimplementation/mac-native-graphics/REPORT.md)

S04/S08 的独立 eSCL 活动取消已通过 Pi/M1136 实验。DELETE 后取得设备 ABORT 和 RELEASE，原取图以空响应体结束，同一服务进程的下一次取图通过像素校验。[eSCL 取消验收](../reimplementation/linux-airsane-service/REPORT.md)

S04/S05 的 Pi lab32 完成 START 后实体取消及后续独立 eSCL 作业，同时核对 300 dpi A4 整页灰度的 USB 源像素、PGM 和 PNG。[取消与恢复](../reimplementation/scan-config/REPORT.md) · [灰度整页](../reimplementation/linux-scan-300/REPORT.md)

S05/S08 的 Mac 图像捕捉经 Bonjour 完成 150 dpi 和 300 dpi A4 实扫彩色 JPEG。300 dpi 连接在采集及归档期间收到五次 HTTP 102，随后收到 2480 × 3506 的整页图像。[Mac 实体验收](../reimplementation/mac-native-graphics/REPORT.md)

L01/L02 的独立加载器已通过 x86 WinPE 实际装载测试。用 38 个合成 DLL 检查名称及序号、重复装卸、模块引用和向量调用。缺失其中一个 DLL 时按预期退出，恢复后复跑成功。[原生加载器验收](../reimplementation/loader-native/REPORT.md)

S02/S05/S08 的 AirSane `0.4.16+lineart2` 保留 SANE 定点毫米坐标的小数。相同的 300 dpi 灰度偏移请求通过实扫，设备回报四条边均匹配，1200 × 1500 的 PGM 与 eSCL PNG 均和 USB 原始像素一致。通过验收的版本已安装到 Pi。[偏移选区实体验收](../reimplementation/linux-airsane-service/REPORT.md)

G04 的 lab31 对应源码已在 Pi ARMv6 的新目录重建，安装包与当前部署采用的原文件逐字节相同。系统中的 lab31 和 AirSane 线稿包均通过包文件校验。[重建回执](../reimplementation/linux-deb/REPORT.md)

S03–S05/S08 的 Pi lab31 完成 150 dpi A4 黑白线稿实扫。独立验收从原始灰度帧恢复源像素，再以阈值 128 对照 1240 × 1760 的 1 位 eSCL PNG，全部像素一致。[线稿实体验收](../reimplementation/linux-airsane-service/REPORT.md)

S01–S05/U01/S08 的 Pi lab31 完成 300 dpi A4 彩色实扫。独立验收比对 234 个原始图像帧、2480 × 3506 的 PPM 与 eSCL PNG，确认设备释放和原服务恢复。[300 dpi 实体验收](../reimplementation/linux-scan-300/REPORT.md)

S01–S05/U01/S08 的 Pi 独立 SANE／AirSane 完成 150 dpi A4 灰度和彩色实体采集。设备 GET 的旧作业字段经规范化产生完全相同的已审查 SET。灰度的 176 个图像帧和彩色的 117 个图像帧各自与 USB 原始输入和 eSCL PNG 像素一致。彩色使用系统已安装的 lab31。协议及接口释放、原服务恢复均通过。更多模式、尺寸量测和异常恢复继续验收。[实体扫描验收](../reimplementation/linux-print-held-one-sheet/REPORT.md)

S06/W02 的官方 DSM 2.5.1 在 x86 和 x64 WinPE 各通过 20 页合成图像的真实 Win32 句柄容量、拒绝后解锁和同页重试。完整系统和实体 USBSCAN 仍待验收。[TWAIN 原生句柄验收](../reimplementation/twain-export-staging/REPORT.md)

S02/S03/S07 的 WIA 采集对齐 75 和 150 dpi 的选区起点，避免设备向下取整跨度时丢失边缘像素。合成设置记录、BMP 和 RAW 像素及不足覆盖失败通过检查，两架构候选已重新打包。设备实际取整仍待实测。[WIA 选区验收](../reimplementation/wia-acquire/REPORT.md)

S07/W02 的 WIA 绑定验收覆盖无选定 INF 且 PnP 问题代码为 28 的扫描接口。PowerShell 模型和主机验收器验证候选安装后可核对原状态，并拒绝恢复状态不匹配的回执。原生 PnP 及图像采集待验收。[WIA 首次绑定](../reimplementation/wia-client-probe/REPORT.md)

S06/W02 的新版 x86 和 x64 TWAIN 探针均通过隔离 WinPE 单页传输。官方 DSM 枚举发布候选源，探针拒绝已存在的输出路径。单页合成源的 BMP 逐字节相符，数据源和 DSM 正常关闭，临时发现目录已移除。完整 Windows 与实体 USB 采集待验收。[x86 验收](../reimplementation/windows-x86-driver-lab/REPORT.md) · [x64 验收](../reimplementation/twain-production-winpe/REPORT.md)

S06/W02 的新版 TWAIN x86 探针在隔离 WinPE 通过官方 DSM 枚举、能力查询与关闭。采集模式在打开源前拒绝已存在的输出路径。完整 Windows 和实体传输待验收。[原生回归](../reimplementation/windows-x86-driver-lab/REPORT.md)

S06/W02 的 Windows 验收介质新增一次 TWAIN 原生 RGB 传输及 BMP 校验。C 和 PowerShell 模型验证传输、异常及清理，两架构探针已构建。完整 Windows 实机传输待验收。[TWAIN 图像验收](../reimplementation/twain-dsm-package/REPORT.md)

S07/W02 的 Windows 验收介质新增单次 WIA BMP 采集和证据校验。模拟客户端通过取图、导出及回滚核验，79 个介质文件读回一致。原生图像和实体纸面仍待验收。[WIA 图像验收](../reimplementation/wia-client-probe/REPORT.md)

M05/U01 的 Pi lab30 新增 `management` 占用重连恢复。Pi 用实际内核重连记录验证隔离标记的时间约束和同一 inode 的清理。生产共享占用与服务前后一致。[管理重连验收](../reimplementation/management-usb/REPORT.md)

M05/U01 的 Pi lab29 修复管理入口因输出目录冲突留下 USB 占用的问题。隔离 Pi 验证新版在申请接口前拒绝时锁为空，回归覆盖未完成回复和未确认释放仍保留占用。[管理占用检查](../reimplementation/management-usb/REPORT.md)

M05/S05 的 Pi lab28 新增 EWS 扫描仪状态查询。实体 USB 返回 HTTP 200 与 `Idle`，安装后的解析器通过保存的实机响应和旧计划回归。实体图像采集待验收。[扫描仪状态验收](../reimplementation/management-usb/REPORT.md)

M05 的 Pi lab27 在实体 USB 上完成资源发现、产品状态和纸盒附件三个固定 GET。均返回 HTTP 200，原始字节和接口释放通过回执核验，生产服务和队列保持原状态。[EWS 实体验收](../reimplementation/management-usb/REPORT.md)

S06/W02 的 Windows 验收介质可导出 TWAIN x86 和 x64 的枚举、关闭及数据源移除回执。Mac 来宾模型和主机核验已通过，79 个介质文件读回一致。完整 Windows 原生运行和图像传输待验收。[TWAIN 导出验收](../reimplementation/windows-lab-external/REPORT.md)

G04/G05 的 Pi lab27 对应源码在 ARMv6 重建出逐字节相同的安装包，并与系统已安装文件清单核对。隔离 dpkg 验证安装、升级、回滚和卸载，模拟 USB 占用及打印回执保留，生产状态一致。[安装包验收](../reimplementation/linux-deb/REPORT.md)

P04/U01 的 Pi lab27 验证实际 CUPS 账号可申请被 `usblp` 占用的打印接口，并在释放后恢复绑定。候选包已安装，两个独立服务、空闲队列及原作业记录通过升级前后核对。探针无打印载荷。纸面确认和实体扫描待完成。[打印接口实机验证](../reimplementation/linux-print-held-one-sheet/REPORT.md)

P01/P04/U01 的 Pi lab26 在验证实体 USB 重连后恢复独立服务，实际 CUPS 单页作业完成，3079 字节尝试记录与独立解码的 A4 单面单份流一致。首轮因内核打印接口已绑定而暂挂，解除该接口绑定后恢复同一个作业。纸面确认和实体扫描待完成。[单页打印记录](../reimplementation/linux-print-held-one-sheet/REPORT.md)

U01/G05 的 Pi lab26 通过实际主机重启，未确认的 USB 占用拒绝自动启动四个旧 CUPS 和 AirSane 单元。恢复工具拒绝仅有开机枚举的序列，隔离单元证明占用解除后可启动。打印机独立重连后的实体恢复待验证。[启动检查验收](../reimplementation/linux-scan-reconnect-retry/REPORT.md)

S05/S08 的 AirSane 线稿包已在 Pi lab24 装载。实际 systemd 服务公布 `BlackAndWhite1`，隔离环境已验证合成 PNG/PDF 的 1 位像素及 JPEG、灰度和彩色输出。实体采集待重连。[AirSane 线稿验收](../reimplementation/linux-airsane-service/REPORT.md)

S03/S05 的 Pi SANE 后端新增 `Lineart`。Pi 的 `scanimage` 使用合成灰度帧验证 1 位 PBM 的阈值、行尾填充及异常流拒绝，真实设备采集仍待重连。[线稿验收](../reimplementation/linux-sane-backend/REPORT.md)

S04/S05/U01/G05 的 Pi 重连恢复可选择直接启动独立服务，检查模板和待处理文档，在启动期间持有设备锁，经 Pi 模型验证部分启动失败时可清理和重试。Pi 使用模拟重连记录实际启动了 lab22 独立 CUPS 和 AirSane，核对了无待处理作业和 eSCL 型号，正式切换等待实体重连。[恢复验收](../reimplementation/linux-scan-reconnect-retry/REPORT.md)

P01/P04 的 Pi 纯文本路径已验证选定的 UTF-8 简体汉字。安装 CUPS 映射所需的字体后，实际文件端口生成两页 ZJS，独立解码核对倒序字形。lab20 将字体加入推荐依赖。[中文文本验收](../reimplementation/linux-cups-service/REPORT.md)

P01/P04 的 Pi lab19 接通 `text/plain`。Pi 文件端口完成带分页的两页纯文本，并用独立解码核对输出和字形。其他字符集和实体输出仍待验证。[纯文本验收](../reimplementation/linux-cups-service/REPORT.md)

S04/S05/U01/P04 的 Pi 系统安装 lab18 实测首次实扫留下的未确认占用。独立 CUPS 后端返回 HOLD，AirSane 取图返回 503 且无输出，保持生产占用和持久记录。实体恢复及完成作业仍待重连。[实际占用验收](../reimplementation/linux-airsane-service/REPORT.md)

P04/U01 的 Pi lab18 在 PWG 和 Apple Raster 转换前核对每页像素行和已声明页数。三个截断样本在实际 CUPS 文件端口产生零字节，完整样本仍通过独立解码。[光栅预检验收](../reimplementation/linux-cups-service/REPORT.md)

P01/P04 的现行 lab17 已在 Pi 文件端口完成 PWG Raster 和 Apple Raster 的 150 dpi A4 灰度输入。两份 600 dpi A4 输出经独立解码核对，逐字节一致。真实 USB 与纸面仍待验收。[光栅输入验收](../reimplementation/linux-cups-service/REPORT.md)

P01/P04 的 Pi lab17 在独立 CUPS 接通 JPEG 和 PNG。实际文件端口完成两份同像素输入，600 dpi A4 输出逐字节一致，并经独立 JBIG 解码核对图案。lab17 已安装，实体出纸仍待重连。[图像输入验收](../reimplementation/linux-cups-service/REPORT.md)

P04/S04/S08 的 Pi 系统已安装服务通过本地启动。独立 CUPS 接收并取消一份暂挂的单页 PDF，独立 AirSane 返回扫描能力。原 USB 占用保持，验收后两服务停止。实物输出与采集仍待重连。[Pi 服务验收](../reimplementation/linux-deb-deploy/REPORT.md)

S04/S05 的 lab16 修复了前端屏蔽 SIGTERM 导致采集进程无法处理取消的问题。Pi 原生回归验证同句柄可继续取得完整合成图像。系统升级保留待恢复占用。真实 USB 取消仍待验收。[SANE 原生回归与升级](../reimplementation/linux-sane-backend/REPORT.md)

S04/S05/U01 的 Pi 重连恢复已纳入端口最后连接事件和当前连接标识。Pi 回归覆盖连接已断开、地址被复用和清除占用前连接变化，实际设备仍等待重连。[重连验收](../reimplementation/linux-scan-reconnect-retry/REPORT.md)

P04/S06/S07/W02 的外置 Windows 来宾已准备可单独挂载的 FAT32 证据盘。Mac 模拟导出并只读核验原始打印数据和日志，现行 ISO 的 77 个文件通过核对。来宾写盘、完整 Windows 验收及实体输出仍待验证。[离线证据导出](../reimplementation/windows-lab-external/REPORT.md)

P04/S06/S07/W02 的完整 Windows 外置来宾验收介质已合并打印签名与 GDI 文件端口、WIA 签名、安装、查询及回滚，以及双架构 TWAIN 与官方 DSM。现行 ISO 的 76 个文件已通过解包核对，WIA 生命周期通过九个主机模型。完整 Windows 实际安装和验收仍待外置来宾许可确认。[外置来宾和验收介质](../reimplementation/windows-lab-external/REPORT.md)

P04/S04/G04 的 lab15 已安装在 Pi 系统。打印描述文件及普通用户的扫描、管理计划通过，保留了原扫描占用和队列。原服务仍等待实体 USB 重连；独立服务上线和实体打印、完整扫描待验收。[Pi 系统升级](../reimplementation/linux-deb-deploy/REPORT.md)

G04 的 Pi lab15 已交付对应源码及构建说明，从源码归档在实际 ARMv6 Pi 重建的 Debian 安装包与候选件逐字节一致。完整 Windows 发行与签名仍待验收。[Pi 源码发行](../reimplementation/linux-deb/REPORT.md)

P04/S02/S03/S04/S06/G03 的 Pi lab15 支持 300 dpi 整页彩色。Mac“预览”原生打印菜单发现独立队列，“图像捕捉”以默认参数保存合成 Letter 彩色 JPEG。Pi 回归覆盖 A4 原始源行和无损 PPM。生产网络启用、实体出纸与扫描及完整 Windows 仍待验收。[Mac 图形应用验收](../reimplementation/mac-native-graphics/REPORT.md)

P04/S04/S06/U02/G03 的 Pi lab14 在临时 LAN 服务完成 Mac 原生 Bonjour 解析、IPP 暂挂及 eSCL 合成图像验收。Apple Raster 已经由独立 CUPS 转换到后端，并按模拟 USB 占用暂挂。[Mac 网络验收](../reimplementation/linux-lan-profile/REPORT.md)

P04/S04/S05/U01/U02 的 Pi lab13 新增独立 CUPS 系统服务和持久队列。两个独立服务在 Pi 并行运行并验证了双向锁争用，CUPS 重启保留暂挂作业。隔离安装通过，生产切换、实体与 Mac 发现继续开放。[独立 CUPS 服务验收](../reimplementation/linux-cups-service/REPORT.md)

S04/S05/U01/G03 的 Pi lab12 候选接通独立 AirSane 服务账号、SANE 入口及共享锁。Pi 用真实 `saned` 与 `lp` 进程验证锁争用，从私有套接字验证 eSCL 忙态返回 503。实体 USB 并行、生产切换和 Mac 发现继续开放。[独立服务协调](../reimplementation/linux-airsane-service/REPORT.md)

S02/S03/S04/S05/G03 的 Pi lab11 新增独立 SANE 后端。Pi 的 `scanimage` 通过合成灰度、彩色和失败/取消流程，隔离 AirSane eSCL 的 PNG 像素及单页生命周期通过。实体扫描、常驻 AirSane USB 协调及客户端发现仍待验收。[SANE 接口验收](../reimplementation/linux-sane-backend/REPORT.md)

P04/U01/U02 用已安装的 lab9 组件在隔离 CUPS 验证一份已知低覆盖率 A4 作业的手工暂挂、显式恢复、后端 HOLD 和取消。筛选流与已验证样张一致，模拟占用清除后没有自动重新提交。生产服务和队列配置通过前后核对，纸面仍待重连后确认。[单页暂挂演练](../reimplementation/linux-print-held-one-sheet/REPORT.md)

S02/S03/S04 的 Pi 扫描候选新增 300 dpi A4 Gray8 和限区域 RGB8。当前完成 CLI、封存参数和独立原始字节到图像核验，实体分辨率和区域仍需重连后测量。[扫描验收](../reimplementation/linux-scan-300/REPORT.md)

S04/S05/U01 的 Pi lab9 更新已安装。GET 后发现 USB 输入有尾随字节时保留原始数据并停止，在实机旧故障记录中确认该 GET 答复没有尾随字节。真实图像传输和重连恢复待验收。[扫描设置答复验收](../reimplementation/linux-scan-settings-tail/REPORT.md)

P01/P02/P04 的 Pi lab8 新增 CUPS Letter 和 Legal。隔离文件端口完成 PDF 提交，独立解码核对有效像素和白色填充，三种纸型混合作业保留页序。lab9 安装包内打印组件逐字节一致，生产队列、实物纸面和精度待验收。[纸型验收](../reimplementation/linux-print-paper-sizes/REPORT.md)

P04/U01/U02 已在 Pi 安装 lab7。CUPS 后端在申请 USB 接口前持久化设备占用。未确认的申请或释放继续阻止后续任务，有明确清理证据的申请失败或取消可解除占用。已验证原生错误收据、后端故障模型和隔离安装的暂挂入口，实体出纸仍待重连。[CUPS 接口占用验收](../reimplementation/linux-print-claim-lease/REPORT.md)

S04/S05/P04/U01 已在 Pi 生产安装 lab6，检查安装文件、扫描占用状态、队列配置和两个扫描计划入口。真实设备仍使用故障前 USB 地址，恢复工具拒绝解除占用。[lab6 部署](../reimplementation/linux-scan-lab6-deploy/REPORT.md)

S04/S05/U01 增加设置 GET 结束后、采集通道打开前的取消检查。仅在 GET 和本地关闭均有明确证据时识别为已知取消，可清理共享锁并由封存窗口保留退出码 130。实机待验证。[设置读取后的取消](../reimplementation/linux-scan-cancel-after-settings/REPORT.md)

S04/S06/G03 的 x86 WinPE 官方 DSM 验收进一步覆盖 36 个图像传输流程、60 页合成图像和 3 个采集中取消流程，另核对 DSM 关闭、测试 DS 退役及空目录移除。实际设备和完整 Windows 安装仍开放。[x86 图像传输](../reimplementation/twain-dsm-transfer-x86/REPORT.md)

P01/P02/P04/G03 在原生 x86 WinPE 载入当前候选的设备 DLL，核对 DDI 表并用系统 GDI 验证 80 个 PDEV、480 个图案位图、560 次句柄退休和一次 ResetPDEV。设备与文档模型同时通过。主表面关联、像素读回及队列仍开放。[x86 打印 DDI 验收](../reimplementation/print-ddi-x86/REPORT.md)

P04/S06/S07/W02 已启动独立 x86 WinPE 并通过官方 DSM 的绑定数据源发现、打开、能力读取和关闭。完整 x86 WIM 所有 114 条 WIA 和打印直接导入均找到对应导出。完整系统中的服务加载、安装和真实 USB 采集仍待验收。[x86 验收](../reimplementation/windows-x86-driver-lab/REPORT.md)

P04/W02 在 WinPE x64 验证打印处理器的四个 `KERNEL32` 同步导入和 `l1-2-0` API set 动态解析。两条调用路径均返回预期超时，四个相关系统文件与完整安装 WIM 一致。Spooler 内加载和并发作业仍待实测。[同步 API 验收](../reimplementation/print-sync-winpe/REPORT.md)

P04/S07/W02 已用微软 LTSC 2021 x64 安装镜像核对 WIA 和打印候选的直接导入。两套完整系统映像均找到 113 条导入对应的导出，七条命名转发查到目标，另有一条 API set 版本映射待原生确认。WinPE 缺两个系统服务 DLL，x86 原生目标仍需同架构映像。[Windows 依赖核对](../reimplementation/windows-system-imports/REPORT.md)

S04/S05/U01 串行化 Pi 的同一轮异常重连恢复，原子发布恢复收据，核对已完成的收据并只启动仍缺失的服务。Mac 和 Pi 模型通过。实机只读复查仍拒绝旧 USB 地址，生产恢复待重连。[重连重试验收](../reimplementation/linux-scan-reconnect-retry/REPORT.md)

P01/P02/U01/U02 的 Pi `0.1.0~lab5` 安装包已用隔离 CUPS 文件端口处理同一张 A4 实体候选。捕获作业通过独立 USB 后端的格式检查，只有一页一份，JBIG 解码与 Pi 的 CUPS 光栅逐字节相同。生产直连和物理纸面待实测。[单页验收报告](../reimplementation/print-cups-single-sheet/REPORT.md)

S06/W02/G04 在隔离 WinPE x64 使用官方 DSM 2.5.1 枚举并打开绑定 USBSCAN 的数据源，读回 `CAP_XFERCOUNT=-1`，关闭数据源与 DSM，再移除 RAM 中的发现路径。x86 原生运行、完整 Windows 上的安装与真实图像传输仍待验收。[WinPE 验收报告](../reimplementation/twain-production-winpe/REPORT.md)

S04/S05 的封存扫描执行入口已将图像结果与服务恢复状态共同用于退出判定。通过封存启动代码的模型测试覆盖正常图像、取消、图像拒绝和设置变化。设备确认仍待实扫。[扫描退出状态验收](../reimplementation/linux-scan-exit-status/REPORT.md)

S04/U01 已接通独立扫描遇到完整但不合格图像时的协议清理。该路径保留原失败，只有确认取消、释放与关闭后可恢复服务。已验证取消应答、设备中止和应答缺失模型，实际硬件仍待验收。[扫描拒绝后的清理](../reimplementation/linux-scan-reject-cleanup/REPORT.md)

P04/W02 新增 Windows GDI 文件端口队列验收脚本。流程按签名收据暂存候选，通过作业 ID 核对 Spooler，保留 ZJS 供独立解码，清除本次创建的队列、端口和驱动。主机模型及介质读回通过，原生 Windows 结果待验证。[打印队列验收报告](../reimplementation/print-gdi-queue/REPORT.md)

S07/W02 的 Windows WIA 介质新增应用端检查，用具体 MI_02 实例和发布 INF 绑定驱动，再通过 WIA 枚举平板项。已完成 ISO 读回及模型测试，原生 COM、PnP 和扫描传输仍待验收。[WIA 应用验收报告](../reimplementation/wia-client-probe/REPORT.md)

S02/S03/U01 在 Pi 以 lab4 对实际扫描的 USB 入站记录进行离线回放，前八帧与存档逐字节相同，已损坏的尾部被拒绝。独立验收现将设备回报的选项与扫描计划绑定。完整实扫和重连恢复仍待验收。[扫描回放报告](../reimplementation/linux-scan-replay/REPORT.md)

U01/S05 增加扫描启动前失败的服务恢复。停止失败和占用检查失败均可恢复原运行集合，原本停止的服务仍保持停止。已进入启动调用的失败保留现场。本轮通过主机和 Pi 模型验证。[扫描启动失败恢复](../reimplementation/linux-scan-prelaunch/REPORT.md)

U01/S05 已加入 Pi 扫描中断后的 USB 重连恢复。原扫描的进程回执、重连事件、设备身份和共享锁共同约束恢复。Pi 实际通过故障旧地址的拒绝验证，设备重连后的恢复仍待实测。[重连恢复报告](../reimplementation/linux-scan-reconnect/REPORT.md)

S01–S05/U01 在 Pi 首次独立彩色实扫中取得真实格式 10 图像段；USB 丢段及未确认释放保留为失败证据。lab4 已部署较小 USB 接收块、接收期间延后磁盘同步及已停止调用的主机关闭。完整图像和异常恢复继续待验收。[实扫与恢复报告](../reimplementation/linux-scan-rgb-live/REPORT.md)

S01–S05/U01 的 Pi 扫描命令新增 150 dpi RGB8。模式选择、格式 10 行重组、完整 PPM 写入和独立回执验证已接通，ARMv6 回归及包更新通过。真机图像、物理范围和 SANE 客户端继续待验收。[彩色扫描报告](../reimplementation/linux-scan-rgb/REPORT.md)

S07/WIA 的 Windows 10 21H2 x86/x64 候选现有目录签名介质。签名脚本按三个驱动成员逐项核对，主机验证了完整控制流程及失败路径。Windows 原生签名、目录信任、MI_02 安装和回滚仍待验收。[WIA 介质报告](../reimplementation/wia-signing/REPORT.md)

P04/U01/U02 的 armhf 包已安装到 Pi。CUPS 根据 USB 端口和设备身份发现打印机。设备离线时，后端在装载原生库和记录发送尝试前让作业进入 HOLD。Pi 隔离调度器验证了共享锁未确认状态下的作业保留。实机队列、纸面及独立图像扫描继续开放。[部署报告](../reimplementation/linux-deb-deploy/REPORT.md)

**P04/U01/U02 Pi 打印和扫描安装候选：** 同一 armhf 包固定原生库摘要并为各入口配置共享锁。Pi 两次构建一致，隔离 dpkg 安装、重装、卸载及 CUPS 保留作业通过。系统常驻部署与设备验收仍开放。[安装报告](../reimplementation/linux-deb/REPORT.md)

**U01/U02 Linux USB 跨入口协调：** 配置同一共享设备锁后，独立打印、扫描和管理入口互斥，未确认操作记录可跨进程退出保留。Pi 不同服务用户的真实进程验证通过，常驻部署与实机扫描待验收。[验证报告](../reimplementation/usb-shared-lease/REPORT.md)

**P01/P02/P04/U01 CUPS 直接后端：** Pi 隔离调度器用 `m1136usb:/printer` 提交 PDF，后端确认物理 USB 写入 503 字节并关闭接口，CUPS 报告作业完成。失败模型覆盖短写、取消和持久防重发。跨服务生产部署、更多文档实测和纸面验收继续开放。[实机报告](../reimplementation/print-cups-direct-usb/REPORT.md)

**P01/P02/P04/U01 CUPS 文件端口到独立 USB：** 三页 PDF 在隔离 CUPS 队列展开两份，捕获的 2483 字节经独立 libusb 一次完整发送，计数增加 6，接口和原服务均恢复。常规队列直连与物理纸面验收待完成。[实机报告](../reimplementation/print-cups-usb/REPORT.md)

**P01/P02/P04 CUPS 队列：** 原生独立筛选器接收 A4 CUPS Raster，经 libcups 和自有 JBIG 生成 ZJS。Pi 的隔离 CUPS 调度器完成 PDF 三页两份到文件端口，独立解码验证页序。系统队列与自有 USB 后端的部署以及纸面测试仍开放。[验收报告](../reimplementation/print-cups-filter/REPORT.md)

**P01/P02/P04 PGM 逐份整理导出：** 独立作业导出选项可展开完整页序，清单记录逻辑页、套数和 ZJS 页数。全尺寸导出与已发送的 Pi 固定作业逐字节一致，通用队列入口及纸面顺序待验收。[导出报告](../reimplementation/print-collate-export/REPORT.md)

**P04/U01 Pi 启动前恢复：** 设备持有检查中的进程清单变化可触发原服务恢复，保留窗口失败状态。Pi 实际服务恢复、活动状态和队列空闲已验证，未开始 USB 传输。[验收报告](../reimplementation/print-copies-recovery/REPORT.md)

**P01/P02/P04/U01 Pi 多页逐份整理：** 独立合成作业字节验证页序 1、2、3、1、2、3，设备一次接收全部 2483 字节，计数从 5767 增至 5773。原始查询、USB 正常释放和四项服务恢复已核对。纸面内容和实际页序、Windows 及扫描仍待验收。[实机报告](../reimplementation/print-collate-pi/REPORT.md)

**P02/P04 Windows 打印目录签名：** 微软工具、候选和目录签名脚本已放入读回核验的 ISO。主机执行验证候选摘要、工具调度、八个成员的检查和失败记录。来宾原生 CAT 签名、驱动存储和 Spooler 安装回滚仍待验证。[签名介质](../reimplementation/print-signing/REPORT.md)

**P01/P02/P04 Windows Spooler 验收探针：** GDI 客户端可提交带逐份整理请求的三页作业，主机核验器检查捕获的页序、设备份数和解码像素。双架构构建及合成正反例通过，实际系统捕获、安装回滚与物理输出待验收。[验证报告](../reimplementation/print-spooler-gdi/REPORT.md)

**P01/P02/P04 Windows 逐份整理：** 通过重复完整的已压缩页序列支持多份作业，逐页设备份数为 1。Windows 配置与处理器模型覆盖旧模式、作业顺序和输出边界。原生应用、Spooler 及设备上的份数与页序继续开放。[验证报告](../reimplementation/print-collate/REPORT.md)

**P01/P02/P04 Windows 边缘增强：** RET 接入 CPSUI、私有模式合并、PDEV 模式和逐页输出。原 SD 指令已核对条目编号与出现条件，既有公开作业编码接口回归通过。真实 Windows 与设备效果仍开放。[验证报告](../reimplementation/print-ret/REPORT.md)

**P01/P02/P04 Windows 作业介质：** 属性页和公开模式支持原固定列表的 12 种介质。原 SD 指令确认介质属性来源和 ZJS 字段编号。独立作业按页保留选择，旧模式继续使用普通纸回退。真实队列和介质搭配仍待实机验收。[验证报告](../reimplementation/print-media/REPORT.md)

**P01/P02/P04 Windows 横向输出：** 方向选择经配置 DLL、DEVMODE 与 PDEV 接入 IMF 输出，默认和反向横页可与纵页混排。原 GC 的 90°/270° 查询分支与定向点阵模型已复核。完整 Windows 队列和设备效果仍开放。[验证报告](../reimplementation/print-landscape/REPORT.md)

**P02/P04 Windows 打印安装元数据：** 当前 v3 INF 已在 WinPE x64 实际通过 WDK InfVerif `/v` 和 `/h /v`。仅 INF 变更，双架构候选两次重建一致。签名、完整系统的队列生命周期、属性页与设备验收继续开放。[验证报告](../reimplementation/print-infverif/REPORT.md)

**Windows 原生验收环境：** 外置卷上已注册隔离 x64 虚拟机副本，并从官方 LTSC 镜像启动安装。已创建打印候选与 InfVerif 的只读测试介质。完整系统、打印 Spooler、扫描服务以及驱动安装结果仍待取得。[环境记录](../reimplementation/windows-lab-external/REPORT.md)

**P01/P04 Windows IMF 单色渲染：** 全页 BGR24 路径新增 BT.601 亮度与 Bayer 4×4 半色调。包含灰阶和彩色像素的正负行距作业均与固定点阵直接编码一致。x86/x64 候选已更新，Windows 原生应用、实机纸面和原厂半色调对照继续开放。[验证报告](../reimplementation/print-imf-halftone/REPORT.md)

**P02/P04 Windows 交互式打印首选项：** `DrvDocumentPropertySheets` 接入独立配置 DLL，编辑纸型、纸盒、份数和省墨。模型验证确认后的 W DEVMODE 能经 `DrvDocumentEvent` 进入打印参数解析。双架构 SDK 结构断言和候选包重建通过，实际 Windows 属性页、打印机管理页和设备验收仍开放。[验证报告](../reimplementation/print-document-ui/REPORT.md)

**P02 Windows DEVMODE 转换：** 新增默认、旧公共字段迁移、私有省墨与 RET 保留、短缓冲重试和同址输出。真实配置应用、交互属性和包安装仍待验证。[验证报告](../reimplementation/print-devmode-convert/REPORT.md)

**P02 Windows 设备能力：** 独立配置模块提供一致的纸张、盒、介质、分辨率和默认 W 模式属性查询。六个列表通过原厂输出对照。完整配置 UI、原生 Windows 应用和设备结果仍待验证。[验证报告](../reimplementation/print-device-capabilities/REPORT.md)

**P02/P04/Windows 打印安装候选：** 独立 Printer INF、SDD 和双架构打印 DLL 已可重建。模型验证 A4 输出和队列初始化，待原生 WDK 检查、签名、真实队列、设备能力和卸载回滚。[验证报告](../reimplementation/print-installation/REPORT.md)

**P01/P04 全尺寸多页 IMF：** 处理器逐页压缩，三张实际 SDD 尺寸的合成 A4 光栅经生产序列化器和读入器输出一致，转换同时只保留一页光栅。完整 Windows 与设备验收仍开放。[验证报告](../reimplementation/print-imf-multipage/REPORT.md)

**P01/P04 Windows 打印处理器：** 新增独立 RAW 转发和有界 IMF→ZJS 转换。可构建不依赖原 GC 的专用 DDI，经队列处理器及数据类型检查后向 Winspool 输出。合成作业和双架构 ABI 检查通过，安装注册、实际 spooler、完整渲染及设备验收仍待完成。[验证报告](../reimplementation/print-processor-win32/REPORT.md)

**P01/P02 ZIMF 页面参数：** 符合 M1136 纵向单面普通纸模式的黑白栅格可从每页 W DEVMODE 生成 ZJS 作业。18 个纸型与 M1136 PPD 对应，实际 SDD 验证 A4 默认模式。完整参数、原渲染、默认 Windows 打印入口及设备验收继续开放。[验证报告](../reimplementation/print-zimf-job/MODE.md)

**P01 独立 ZIMF 光栅输出：** 纯黑白 BGR24 整页 SRCCOPY 可离线转换为完整 PJL/ZJS，支持正负行距和显式每页参数。生产文档核心生成的两页合成作业经本机和 Pi 验证，Windows x86/x64 已交叉链接。Windows 参数映射、原半色调及完整打印链继续开放。[验证报告](../reimplementation/print-zimf-job/REPORT.md)

**P02 打印属性合并：** 非交互式 `DrvDocumentProperties` 支持以队列默认模式为基底合并应用指定的公开字段。优化和 sanitizer 模型通过，Windows 双架构 DLL 已链接。私有设置合并、交互属性页与真实 spooler 仍开放。[合并验证](../reimplementation/print-queue-win32/MERGE.md)

**P02 Windows 队列入口：** 独立配置 DLL 导出 `DrvDocumentEvent` 与非交互式 `DrvDocumentProperties`。本机 Win32 API 模型用实际 SDD 验证从队列元数据到 PDEV 的路径。WinPE x64 成功装载 DLL 并调用导出，来宾缺少 spoolsv.exe。x86 已链接，完整 Windows 队列、GDI 调用、原渲染和安装验收继续开放。[报告](../reimplementation/print-queue-win32/REPORT.md)

**P02 SDD 配置与标准默认值：** 纸盒、自动送纸纸型、介质、分辨率、功能字段和 N-up 从实际 DataFile 内容解析。六个列表以及三份 ANSI 默认模式通过原 GC 对照，独立 W 默认模式可直接供 SU 包装与 PDEV 使用。Windows 实际队列、原对象 ABI、spooler 与安装仍待验收。[验证报告](../reimplementation/print-sdd/PROFILE.md)

**P02 SDD 纸张配置：** HPM1130SD.SDD 文件值已替换纸张尺寸和区域测试替身，并可由默认值、GC/SD 参数和 W 模式包装共同使用。624 项原指令几何对照与现有 PDEV 消费测试通过。完整 SDD 配置解析、Windows DataFile 发现、队列覆盖和正式事件调用仍开放。[验证报告](../reimplementation/print-sdd/REPORT.md)

**P02 Win32 打印事件适配：** x86/x64 原生结构映射与堆所有权已接进 SU 独立包装。WinPE x64 实际调用 ACP 转换及 LocalAlloc/HeapAlloc，CreateDC 和 ResetDC 两组完整前后事件退出 0。x86 已构建对象，配置、默认值提供器、真实驱动导出、spooler 与安装验收继续开放。[验证报告](../reimplementation/print-mode-win32/REPORT.md)

**P02 打印模式的 WinPE x64 验证：** 480 组封存用例在 WinPE x64 原生进程实际通过，含 160 份完整 W 模式进入生产 PDEV 解析器并匹配能力字段。代码页、配置和 DocumentProperties 使用合成服务。Win32 驱动入口、系统服务、x86 运行、原渲染与安装验收继续开放。[运行报告](../reimplementation/print-mode-winpe/REPORT.md)

**最新SU模式包装增量：** [A/W转换、四事件所有权与完整W输出](../reimplementation/print-mode-packaging/REPORT.md)新增独立C，直接组合既有GC校验与上下文构造，再交给原样生产PDEV解析器。480份原SU/GC/SD用例两次独立对照一致，新实现匹配475份原返回，另5份原版除零用例返回失败并释放临时区。160份完整W输出匹配PDEV能力字段，5份触及生产解析器限制而被正确拒绝。本机、Pi和隔离源码包通过。配置/DocumentProperties/ACP为显式服务，原对象ABI与Win32入口接线、原渲染/FED、spooler/安装和全驱动仍开放。

**最新P02标准默认值增量：** [完整默认流程与155条上下文连续调用](../reimplementation/print-defaults/REPORT.md)新增独立C公开尺寸选择和标准默认值计算，512份完整原GC对照含880次真实SD默认调用，四种ANSI结构尺寸及配置节覆盖/纸型/颜色/字段/超时规则一致。本机优化/ASan+UBSan、Pi32位O0/O2与隔离源码包状态由阶段审计确认；每版另512份非对齐、1024次尺寸操作及979项边界。155份原默认输出继续经原GetDDMInfo/校验/SD参数，独立组合逐字节一致。原配置后端/对象ABI、W包装/Win32入口、原渲染/FED、spooler/安装和全驱动仍开放。

**最新P02上下文增量：** [完整GetDDMInfo计算与五种页面变换](../reimplementation/print-context/REPORT.md)新增独立C构造核心，640份完整原GC入口实际走过原GC/SD校验、SD参数及几何辅助分支，五种模式各128份；独立重跑完全一致。本机O2/ASan+UBSan、Pi32位O0/O2与隔离源码包通过，另640份非对齐输入和1723项边界检查；596份计算结果经合成W封装进入生产PDEV解析器，44份正确容量拒绝。上下文地址为引用标记，配置服务、原GC ABI/标准默认/完整W包装、原渲染/FED、spooler/安装和全驱动仍开放。

**最新P02 GC规则增量：** [模式校验/加和确认与3号标签工作副本接线](../reimplementation/print-mode-validation/REPORT.md)在960份原GC数据上实现独立C规则，含真实SD子校验及失败子替身；本机两版、Pi32位O0/O2和隔离包通过。子校验失败时仍保留修改和新校验值，原Confirm尺寸/版本门槛未放宽。配置服务、GC完整默认与GetDDMInfo扩展、方向缩放/渲染、原模块ABI、spooler/安装和P01/P02/全驱动仍未完成。

**最新P02 SD流程增量：** [DevParams计算与656份完整原入口对照](../reimplementation/print-devparams/REPORT.md)新增独立C控制流程，原SD实际调用重定位的原GC几何函数；本机O2/ASan+UBSan、Pi32位O0/O2通过1312次A/W布局、缺失打印机/零DPI状态及602份PDEV解析接线。配置服务与完整W载体扩展头仍为合成，原SD导出ABI/GC配置和私有DEVMODE生成未接通；方向/缩放、原渲染、spooler/安装及P01/P02/全驱动继续开放。

**最新P02参数计算增量：** [原SD私有默认/校验与GC页面尺寸](../reimplementation/print-parameters/REPORT.md)新增独立C叶函数，160份默认/1000份校验/722份几何原指令结果重现一致；本机O2及ASan+UBSan、Pi32位O0/O2通过，573份几何进入生产DEVMODE/PDEV解析接线。配置/Locale/MulDiv仍为合成服务，Unicode仅转换布局对照，原DevParams/GC配置重建/渲染、Windows原生参数链及spooler/安装和全驱动未完成。

**最新P01独立接收基础：** [ZIMF接收库与文档核心回调接线](../reimplementation/print-zimf-receiver/REPORT.md)已在本机两版、Pi32位两版和WinPE x64自身DLL通过48组分块、46标签、927拒绝/截断和20契约检查。原GC32分帧入口的渲染分派是明确替身，实际取得20次运行/235记录及原标签访问；7份29页生产文档核心→新接收库的元数据/原像素摘要一致。泛型记录保留绘图含义给下游处理，原FED/字形/矢量和最终编码未实现；12项pz接口不关闭原Imf/完整GC ABI，P01/P02、spooler/安装和全驱动继续开放。

**最新P01/P02文档链路：** [四项文档DDI、原ZIMF/整页24bpp记录与Reset迁移](../reimplementation/print-ddi-document/REPORT.md)已进入生产C设备对象，表中现10项。10份原SD32+GC32标签指令完整流（46页、3Reset）在本机两版、Pi32位两版及WinPE x64模型逐字节一致，另34项输出/取消、6项分配和21项无效状态通过；160/113设备回归和原生80PDEV/480位图/560退休句柄通过。原待刷标签Reset返回0但实际迁移的缺陷已记录，新实现成功返回1；原生像素读回仍0。GC的WritePrinter路由/解释及最终编码仍依赖原模块且本轮没有真实调用，原绘图hooks/完整参数、系统注册/spooler/安装与全驱动继续开放。

**最新P01/P02设备基础：** [私有DEVMODE与六项PDEV/表面DDI](../reimplementation/print-ddi-device/REPORT.md)取得160份原SD32能力表对照；本机两版、Pi32位O0/O2与WinPE x64模型均通过160份对照及113项场景，双架构各198项公开SDK布局断言通过。WinPE自身DLL实际创建80个PDEV、480个图案位图，560次已退休句柄检查通过；EngLockSurface/GetDIBits无法读回，不计原生像素通过。主表面关联仅为模型，原24项DDI中本轮只提供6项基础入口；StartDoc/SendPage/EndDoc、原渲染、完整参数/Reset迁移、spooler和安装仍缺，P01/P02及全驱动保持开放。

**最新P01差异定位：** [原GC64寄存器保护与编码分支](../reimplementation/print-jbig-row-context/REPORT.md)在WinPE完成26项/52次RBX改写，测试调用侧已保存RBX。19份原生流摘要与原指令重建一致，其中10项正确、9项解码失败或像素不同；7份其他原生流仍无解码依据。三组同图仅清首像素的无TP配对通过；三行首个上下文、无TP初次哨兵转换与七组分配填充敏感性已定位。当前正确候选26幅解码通过，生产接口未扩域或复制故障输出；旧15项差异保留。完整GC故障兼容/七个不稳定原流、SD/DDI/参数/原渲染、spooler/完整Windows和全驱动仍开放。

**最新P01原厂原生差异：** [原GC x64的22场景WinPE对照](../reimplementation/print-jbig-native-reference/REPORT.md)已实际通过标准Windows加载器执行四JBIG接口，22项均完成End/卸载；7项字节和回调一致，15项不同。当前受限接口接受的无典型预测、32像素宽度也有差异，不能把缺口缩为三行/窄TX或笼统归因模拟器。生产实现未变，22候选独立解码通过；15个原不同流未导出/独立解码，r1/r2退出255根因未定位。完整GC/SD/DDI、原渲染/参数、spooler/完整Windows及全驱动继续开放。

**最新P01原模块边界增量：** [受限JBIG_Start/StartEx/Write/End与原序号/条带回调](../reimplementation/print-jbig-abi/REPORT.md)已接共享C编码核心，75场景（67原指令观察+8拒绝）、457回调在本机两版、Pi32位两版和WinPE x64通过；362整作业回归通过。原MX16/TX0不自动移动，与公开即时AT策略分开。三行、非DWORD及窄宽度非零TX尚未覆盖，原部分优化观察疑点保留；不是完整GC替代或24项SD/DDI接线。完整原渲染/参数、spooler/完整Windows、设备/纸面及P01/P02/全驱动门槛继续开放。

**最新P01/P02原生增量：** [C三种JBIG与PJL/ZJS完整作业核心](../reimplementation/print-native-job/REPORT.md)已从Python路径移植为可链接、无分配/无I/O的生产C实现，支持1…32页、正int32每页设备份数、典型行与即时AT16、64KiB分块。362场景在本机优化/ASan+UBSan、Pi32位O0/O2、WinPE x64实际一致；306幅图像经已披露边界修正的公开JBIG编码/解码核对。x86仅交叉构建，尚未接Windows渲染DDI/参数入口；原厂半色调/自适应策略、真实spooler、完整Windows/设备与纸面范围未关闭，P01/P02与全驱动保持开放。

**最新S06/L/G官方DSM增量：** [真实DSM 2.5.1接入与保存身份路由](../reimplementation/windows-real-dsm/REPORT.md)在WinPE x64经过官方发现、打开、回调、消息/传输及关闭，36个流程/60页和3个取消通过。生产通知按DF_DSM2选TWAINDSM，旧式路径保留；USB为有限内存对端。真实DSM已取得这一版本/范围的原生样本，全部DSM/第三方应用、x86原生、USB实扫、完整Windows/安装回滚及整个S06/驱动继续开放。

**最新S05/S06/L/G原生增量：** [生产TWAIN协议/异步/流/通知与取消](../reimplementation/windows-native-pipeline/REPORT.md)在WinPE x64完成36个传输流程/60页及3个采集中取消流程。40个生产编译单元保持未变，USB为有限内存对端，DSM为同目录通知替身；默认隐藏流与私有配置的旧worker回退分别验证。真实DSM应用、USB/非敏感实扫、x86原生、完整Windows和所有参数/故障、安装签名回滚与完整驱动仍未验收，不能将本增量当作关闭整个条目。

**S05/S06有界多图预览：** [批次接收、独立每页像素/编辑/ROI及横向切页](../reimplementation/twain-multi-preview/REPORT.md)已接绑定窗口，保留新图空编辑与独立作业默认，修正连续编辑顺序和最新排队切页目标。本机、Pi和源码重建通过；这不关闭完整S05/S06。原预览向量/pending/export桥接、共享ADF已编辑传输、完整界面/SDK、Windows原生、非敏感实扫及全驱动门槛仍开放。

**S05/S06每图记录与切页组件：** [原标量逐页/默认路由、OnHScroll与独立实现](../reimplementation/scan-image-edits/REPORT.md)已取得1512组原读写、144组选择及连续两页编辑证据，并通过本机、Pi O0/O2及私有PE组件检查。尚未接入绑定设置窗口；完整多图接收、像素/ROI/控件恢复、逐页编辑传输及完整驱动验收继续开放。既有NoUI/Accept活跃多页接线见[采集阶段报告](../reimplementation/scan-live-provider/REPORT.md)。

**最新S05/S06图像列表与预览所有权：** [原列表3070步与当前平板保存/释放/重置接线](../reimplementation/scan-image-list/REPORT.md)保留原追加时current加一、弹头时索引递减及New Scan清空；实际释放失败停止后续操作，不重复释放未知所有者。共享多图窗口/传输/每图编辑、完整原分配器/SDK ABI、Windows/实扫、WIA/内核/打印剩余模式、安装恢复及全驱动继续开放。

**最新S05/S06选中图像区域：** [原首次归一化、选中/全局区域分离与预览元数据](../reimplementation/selected-image-region/REPORT.md)已接入源对象和窗口。144份原选择/重复及672份Layout参考，当前主机/Pi/PE/源码验证见报告；保留接收mils及奇数多出的边界，不再经像素反推丢失。完整多图/原界面、SDK失败/ABI、Windows原生/实扫、WIA/内核/打印剩余模式、安装恢复及全驱动继续开放。

**最新S05/S06像素裁剪与预览：** [原SDK行拷贝、EndPage几何与零尺寸fit回退](../reimplementation/scan-crop/REPORT.md)已接入当前预览；2240像素/360物理坐标/1750接收几何、64份新预览及8份隐藏平板无裁剪传输检查见报告。原隐藏平板线程只应用编辑，不进入CropImage。完整选中图像/归一化坐标/多图生命周期、完整SDK/界面、Windows原生/实扫、WIA/内核/打印剩余模式、安装卸载恢复及全驱动继续开放。

**最新S05/S06原始选区：** [Size有符号发布、Layout GET与扫描端点换算](../reimplementation/twain-layout-roi/REPORT.md)补齐当前窗口到Source的原始ROI，保留原无符号回绕、除十及底/右端点上限。轻微越界和负值截零已有合成最终传输；更负端点的物理适配、原SDK像素裁剪/多图、完整界面/原生Windows/实扫及全驱动仍开放。

**S05/S06 Size宽高接线：** [54控件宽高输入、原数字tracker/物理缓存与比例生命周期](../reimplementation/twain-size-ui/REPORT.md)已接入当前窗口。22624份原提交、2300份tracker、336份比例、512份新界面参考，本机21+2方法/每构建2364场景及172476次PE调用通过；Pi930命令/9 ELF/899界面流程、265文件源码包117方法/18 PE重建通过。越界逻辑结果独立保留，源接口仍为最后有效ROI；原后续裁剪/越界语义、完整Size/UI、多图、Windows/实扫与整个驱动仍未完成。

**S05/S06 原Size文本解析：** [默认C UTF16数字前缀、指数与原扩展精度转换](../reimplementation/twain-size-parser/REPORT.md)已独立实现。9202份原CRT值、本机优化/检测、36748次PE调用、Pi O0/O2及251文件源码包的2方法/4新PE逐字节重建通过；既有110方法/18 PE按未变源码复用，本轮未重跑。新文本/尺寸核心尚未接入窗口；tracker、扫描边界、完整Size/UI、Windows/实扫及整个驱动仍未完成。

**S05/S06 尺寸绑定修正与独立输入核心：** [实际DDX/SetRotation、只读Output与原Selection失焦数学](../reimplementation/twain-size-edit/REPORT.md)修正上轮points方向误判，新增独立输入核心。14848组绑定尺寸、13408组原失焦结果、19712组读数，本机14方法/每构建1837场景及169730次PE调用通过；Pi的387条命令/5 ELF/372个界面流程及242文件源码包110方法/18 PE逐字节重建通过。新核心尚未接入窗口/采集；文本解析、完整Size/UI、多图、Windows/GDI/实扫与整个驱动仍未完成。以下旧阶段数字及描述保留当时状态，本段和新报告给出当前纠正。

**S05/S06 四单位尺寸显示：** [原英寸/cm/points/pixels、17位小数规则与52控件窗口](../reimplementation/twain-output-dimensions/REPORT.md)已接只读Selection/Output显示。4096组原尺寸、6013组原CRT字符串、19712组读数、本地12方法/每构建1837绑定场景及56888次当前私有/绑定PE调用通过；Pi 的381条命令/372个界面流程/240份预览参考、232文件源码包108方法/18 PE逐字节重建通过。完整Size编辑、原完整界面/本地化、多图、Windows/GDI/实扫及整个驱动仍未完成。

**S05/S06 最终输出合并缩放：** [百分比与 DPI 合成一次重采样、46 控件及预览跳过](../reimplementation/twain-output-scale/REPORT.md)已接采集与设置窗口。5,828 组原始维度、336 份最终参考、本地29方法/每构建1,829绑定场景及11,678次私有PE调用通过；Pi 的703条命令、672份参考，以及222文件源码包105方法/18 PE逐字节重建通过。原完整输出尺寸显示/界面、多图、原生 Windows/GDI/实扫、SDK/WIA/内核/打印/安装及整个驱动仍未完成。

**S05/S06 原预览顺序与锐化补偿：** [未编辑 fit 缓存、逐条补偿及仅绘制缩放](../reimplementation/twain-preview-sharpen/REPORT.md)已接当前独立窗口。37,710 参数、1,920 master 预览、240 DIB/绘制及 1,500 viewport 原组件对照通过，21 本地方法、每构建 1,485 绑定场景和 111,892 次私有 PE 调用通过。Pi 的 809 条命令、432 份参考及源码包 102 方法/18 PE 隔离重建通过；输出缩放、原完整界面/本地化、多图、原生 Windows/GDI/实扫及完整驱动验收继续开放。

**S05/S06 有序空间/颜色接线（验证中）：** [镜像/旋转/锐化/对比度/饱和度流水线与 44 控件窗口](../reimplementation/twain-edit-pipeline/REPORT.md)已接保留原图预览及最终采集。本地 27 方法、1,469 绑定场景/构建、1,944 顺序向量、768 预览及 112 传输/显示图对照通过；双架构私有数学 ABI 通过。原版预览高度比补偿尚未接入，不能据此关闭完整预览；Pi 的 1,855 条命令和 288 份参考图像已通过，当前源码隔离发行及完整有序编辑验收继续进行，输出缩放、原完整 UI、多图、Windows/实扫和完整驱动仍开放。

**S05/S06 饱和度及顺序执行：** [整数 RGB/色表饱和度、42 控件窗口和对比度/饱和度顺序](../reimplementation/twain-saturation/REPORT.md)已接预览及最终采集。4,020 组原版对照、630 组顺序向量和本地 1,354 场景优化/检测通过；Pi、双架构 PE 和源码隔离结果见报告。锐化、输出缩放、原完整界面/多图、原生 Windows/实扫及 SDK/WIA/内核/打印/安装全范围验收仍开放。以下为历史阶段记录。

**S05/S06 灰度亮度色表修正：** [Native/FILE 索引保留、实际色表缩放及传输字节](../reimplementation/twain-edit-order/GRAY-CHECKPOINT.md)已通过原版 SDK、本地/Pi，16 项旧高 DPI 参考已修订。完整编辑、原完整界面/多图、原生 Windows/实扫及完整驱动验收保持开放。

**S05/S06 反相/RGB 接线验收进行中：** [拥有记录、40 控件窗口、原图重算及最终颜色处理](../reimplementation/twain-edit-order/COLOR-CHECKPOINT.md)已通过本地、原版组件/图像、双架构预览指令和 Pi 核对。灰度色表后续修正见上；完整有序处理/锐化/饱和度/缩放及完整驱动验收保持开放。

**最新 S05/S06 未编辑预览与实时参数：** [独立原图缓存、亮度/对比度/类型重算及原预览分支](../reimplementation/twain-live-preview/REPORT.md)已接当前窗口，零编辑快照与最终参数分离，连续操作从原图重算且不新增扫描。黑白预览使用灰度索引/阈值色表，256色预览保留RGB；方向/选区及最终三种传输保持原职责。完整有序编辑、颜色/反相/锐化/饱和度、输出尺寸/缩放、原全界面/多图、Windows/实扫和完整SDK/WIA/内核/打印/安装验收继续开放，不关闭完整驱动。

**最新 S05/S06 方向与固定比例：** [八方向像素/选区变换、原比例手柄及窗口接线](../reimplementation/twain-orientation/REPORT.md)已接预览和最终采集；四格式/三传输与高 DPI 路径保持排列顺序，扫描床 ROI 不随显示方向改变。原 8,000 组/SDK 图像、当前两架构回调、Pi 和源码证据见报告。完整编辑列表、未编辑原图/实时编辑、输出尺寸/缩放、原完整布局/本地化、多图、Windows/实扫和完整 SDK/WIA/内核/安装仍开放，不关闭完整驱动。


**最新 S05/S06 选区与尺寸增量：** [原坐标换算、独立鼠标回调及扫描区域提交](../reimplementation/twain-selection/REPORT.md)已接当前紧凑设置窗口。未旋转/未镜像/自由比例支持八手柄缩放、平移、取消恢复、完整图像复位与三位小数英寸尺寸；端点按原除十截断进入请求。原完整编辑页、固定比例、旋转镜像、输出尺寸/缩放、多图、原生 Windows/实扫及完整驱动验收继续开放。


**最新 S05/S06 主设置/预览接线：** [原型主窗口、独立预览图像及最终扫描流](../reimplementation/twain-settings-ui/REPORT.md)已接绑定 DS。预览使用全床150dpi、应用线程持有独立原图/显示图并释放采集页，Accept 再采集选定参数并通知 DSM；取消/窗口引用/过期消息已有验证。当前为独立紧凑参数区，原完整编辑页、ROI 工具、所有布局/本地化、多图、Windows 原生/实扫与 S05/S06 完整条目继续开放。


**最新 S05/S06 预览基础增量：** [原版 fit、Q10 缩小及统一四格式准备](../reimplementation/scan-shrink-preview/REPORT.md)补齐预览所需的纯图像处理，保留横纵舍入差异、unsigned32 溢出、转换及色表量化。原指令、当前 PE、Pi 和源码验证见报告。尚无主设置窗口/原生预览渲染或采集/Accept 接线；S05/S06、Windows/实扫与完整驱动不关闭。


**最新 S06/G 原生进度窗口：** [CAP_INDICATORS、modeless dialog、取消/消息路由与独立窗口引用](../reimplementation/twain-progress-window/REPORT.md)已接绑定源；35 资源场景、454 绑定、160 原进度消息/117 指示器操作、双架构回调及 Pi/源码证据见报告。主设置/预览、居中/本地化、真实 Windows 窗口与实扫、完整 SDK/其余功能和发行仍未验收，不关闭完整驱动。

**最新 S06/L 模块生命周期保护：** [线程至页面结束的模块自引用与 finish](../reimplementation/twain-module-lifetime/REPORT.md)已接绑定 DS，启动前取计数引用，采集和 GDI 所有权确认后仅归还一次，未知清理保留引用。32 实线程场景、450绑定、两架构计数/ABI、Pi与源码证据见报告。计数/导入模型不替代原生 Windows/DSM 实际卸载；UI、完整 SDK/实扫/发行及全范围验收仍开放。

**最新 S06 异步采集接线：** [worker 快照、合作取消、终态发布与关闭](../reimplementation/twain-async-capture/REPORT.md)已接绑定 DS，state6 提前返回，页面/调色板仅在确认线程结束后发布；ENDXFER 修正state6/关闭请求。22 真实线程、450绑定场景及当前两架构回调/Pi/源码证据见报告。Pending5秒等待、应用线程通知与原行为差异明确保留；真实 UI、Windows/模块卸载、SDK/多图/实扫及完整驱动仍未验收。

**最新 S06 DSM 与事件接线：** [原通知、事件分派、身份所有权和重入](../reimplementation/twain-dsm-events/REPORT.md)已接两个前端，成功无界面采集进入state6，0x108a经DSM通知、未消费事件保留TWMessage；DisableDS修正5..7。原 x86 620/原 x64 80案例、当前 PE CPU调用、绑定回归及 Pi/源码证据见报告。采集仍同步；完整 EnableDS 线程/错误通知、真实 UI/预览、SDK/WIA/Windows/实扫和发行验收仍开放，不关闭完整条目。

**最新 S06 MEMORY 传输修正：** [原四字节行宽/填充、HGLOBAL 与进度/取消](../reimplementation/twain-memory-transfer/REPORT.md)已接共享核心及两个前端。192 流/215 调用与原行传输指令对照、18 组 C 检查、56 次独立解码、450 绑定场景、204 次完整传输与 Pi/源码证据见报告。原外层会话/SDK C++ 对象/OS 不在该对照内；正常完成保留现有页面所有权。真实预览/UI、原生 Windows/实扫、完整 SDK/WIA/内核/打印与安装卸载回滚仍开放，不关闭完整驱动条目。

**最新 S05/S06/G 索引采集与三传输：** [Palette8 主链路、缓存与 Native/FILE/MEMORY](../reimplementation/twain-indexed-capture/REPORT.md)已接线并恢复四种像素类型，identity 转换重读系统色；原组件51图像、原能力147例/原DIB64例、396绑定场景、完整字节/解码/Pi/源码见报告。真实 UI/预览、完整 SDK/ABI/CRT、原生 Windows/非敏感实扫、WIA/内核/打印及安装卸载回滚仍开放；整个驱动未完成。

**此前 S05/S06/G 索引帧处理：** [整帧转换及 palette-aware cubic enlargement](../reimplementation/indexed-frame/REPORT.md)已实现；48 转换与192 组完整原缩放比较色表/像素及最终三误差数组，Pi/CPU/源码证据见报告。实际采集资源/颜色顺序/编辑/缓存/三传输/UI 接线、TWPT_PALETTE 开放、完整 SDK/Windows/实扫/安装及完整驱动仍开放。

**此前 S05/S06/G 自适应色表基础：** [exact/RGB555/identity palette 构造与匹配表](../reimplementation/adaptive-palette/REPORT.md)已独立实现，保留加权整数分箱、主色剥离、排序与系统色布局；112 组完整输出原指令对照及 Pi/CPU/源码证据见报告。索引采集/缩放/编辑/传输/UI 接线、TWPT_PALETTE 开放、完整 SDK/Windows/实扫/安装及完整驱动仍开放。

**此前 S05/S06/G 索引量化基础：** [mode1 8 位索引成行、原最近色和可选查找表](../reimplementation/palette-quantize/REPORT.md)已独立实现固定/web/任意 palette、reserved 筛选、缓存预种/5 位桶、端点/并列和误差反馈；2,500 最近色、120 图/1,191 行/全误差数组实际原指令对照（分配/copy/clear 替身）、Pi/CPU/纯源码见报告。索引缩放/编辑/传输/UI 接线与 TWPT_PALETTE 开放、完整 SDK/Windows/实扫/安装及完整驱动仍开放。

**此前 S06 调色板初始化增量：** [web/fixed/identity 初始化和 GDI 保留色](../reimplementation/twain-palette-init/REPORT.md)已在 owner EnableDS 状态检查前接线，补齐此前空缓存的正常生成；259 组原 InitializePalette/SDK palette/count/partial-GetColors 指令对照采用 C++ 对象、黑色映射行、分配/TLS/GDI 替身，保留缩表后 fixed 尾部与 Index 不写。两个前端 GDI 资源失败分支、15 组合成/Pi/源码构建见报告。实际预览/UI、TWPT_PALETTE、完整 SDK 分配/ABI/回调、Windows/实扫/安装及完整条目仍开放。

**此前 S06 TW_PALETTE8 查询增量：** [公开结构、独立缓存与预览优先](../reimplementation/twain-palette-query/REPORT.md)已接共享核心，保留 GET 的 4/5/6 状态、状态检查前预览转换、Index 保留和不支持消息 failure/CC0；659 组原入口/选择/转换指令对照（MFC/日志/完整预览元数据替身）、15 合成案例及 Pi/构建证据见报告。SDK InitializePalette/GDI 缓存生成、真实预览 UI、TWPT_PALETTE 和完整公共 palette 验收仍开放；当前前端启用后还需生产者供表，不关闭 S06/完整驱动条目。

**此前 S05/S06 对比度接线：** [内部编辑值、源持有调色板与缩放后处理](../reimplementation/twain-edit-palette/REPORT.md)已接采集器及 NATIVE/FILE；MEMORY 索引按 SDK palette 分支保留，RGB 映射分量。240 绑定场景、12 所有权案例、99 原 SDK 位图分支（CRT/存储/无区域回调替身）、60 解码及 Pi/源码构建见报告。DAT_PALETTE8 原逻辑按 preview/default/system/web 选色，不等于当前 held page；该公共查询、TWPT_PALETTE、UI/编辑列表/完整 SDK/Windows/实扫仍未完成，不关闭完整条目。

**最新 S05/G SDK 对比度增量：** [整数 LUT、signed 转换、8/16 位标量行和 BGR 调色板处理](../reimplementation/scan-contrast/REPORT.md)已实现独立 API；2,169 受限原对比度流程 LUT（CRT transcendental/截断与 bitmap sink 为替身）、168 原 palette 指令及两架构/Pi/源码证据见报告。原 TWAIN ICAP_CONTRAST 五种消息均不支持，未虚增能力。完整 UI/采集编辑接线、SDK bitmap/回调/ABI/CRT、Windows/DSM/实扫和驱动仍开放，不关闭完整条目。

**最新 S05/S06 高 DPI 采集接线：** [原 11 档 DPI、物理/输出请求分离及观测尺寸放大](../reimplementation/twain-high-dpi/REPORT.md)已接绑定 DS；高档 DPI 用 1200 物理采集后按实际行列数插值，三块缓冲原所有权释放保留。990 次原能力操作、47,009 个高 DPI 坐标、三格式/三传输/亮度/失败合成用例与 Pi/纯源码构建证据见报告。完整条目仍开放：大区域资源预算、不等轴、palette/缩小/其他编辑、SDK ABI、Windows/DSM/UI/实扫及全范围驱动验收均未关闭。

**最新 S05/G 三格式插值增量：** [线性 Gray8/固定 BW1 与 RGB24 的转换、mode1 抖动和放大](../reimplementation/twain-resample-color/REPORT.md)已独立实现；144 份原转换向量/288 次独立调用、275 状态行及 180 图原代码对照通过，Pi 与两架构代码/源码复建见报告。仍未接物理采集或开放新 DPI；完整输出预算/不可变请求/观测尺寸接线、palette/其他编辑与 SDK ABI、Windows/DSM/UI/实扫继续开放，不关闭完整条目。

**最新 S05/G SDK 插值增量：** [横向样条/纵向系数与 RGB 整图放大内核](../reimplementation/twain-resample/REPORT.md)已独立实现；394 行/系数、1,008 纵向与 60 份原 SDK RGB 图像对照通过。Pi、两架构数值代码 CPU 和源码复建见报告。尚未接物理采集；原 Gray/BW 转换、抖动、缩小、11 档 DPI 输出规划与预算/请求接线、Windows/DSM/UI/实扫继续开放，不关闭完整 S05/S06 或 SDK 条目。

**最新 S06 参数协商修正：** [枚举家族、当前默认值、独立槽 RESET、SET 解码和尺寸缓存](../reimplementation/twain-cap-negotiation/REPORT.md)已接两种前端；原包 QuerySupport 不支持，返回 failure/CC0，不再将其列为待新增扩展。26 项本机方法、153 会话/4,284 原代码状态及支持范围描述对照、六 PE 源码复建通过，Pi 结果见报告。525 份原容器移除未实现的 palette/高 DPI 项后比较；完整能力、图像编辑/高 DPI 插值、不等 X/Y 采集、Windows/DSM/UI/实扫仍开放，不关闭 S06。

**最新 S06 单位兼容修正：** [原容器类型、GETDEFAULT 当前值、进程路径选择器和尺寸 RESET](../reimplementation/twain-units-compat/REPORT.md)已接两个前端，保留显式 4/5 容器优先级与 RESET 分配失败顺序。24 本机方法、1,000 原选择器路径/8,640 描述对照及六 PE 复建通过，Pi 结果见报告。其他能力容器/默认值、分辨率重置/尺寸缓存、完整 QuerySupport、Windows/DSM/UI/实扫仍缺。

**最新 S05/S06 亮度增量：** [−1000…1000 协商与原始三分支处理](../reimplementation/twain-brightness/REPORT.md)已接不可变请求和当前采集器，Gray MEMORY、其余 Gray/RGB、BW 分别保留原计算/舍入。24 项本机/隔离、84 份新增图像解码及六 PE 复建通过，Pi 结果见报告。真实图像/Windows、预览与其余编辑、完整能力/SDK/UI/安装仍开放。

**最新 S03/S05/S06 黑白增量：** [默认亮度 Gray6→BW1](../reimplementation/twain-bw/REPORT.md)已进入绑定 DS，包含位深联动、对齐/MSB-first 位流、1 位 DIB 与 BMP24 文件扩展。20 项本机/隔离检查、264 份独立图像解码及六 PE 复建通过，Pi 结果见报告。完整亮度/图像编辑、palette、Windows 与真实图像仍缺，不关闭完整条目。

**最新 S05/S06 单位增量：** [六单位容器与原始换算](../reimplementation/twain-units/REPORT.md)已进入两个 TWAIN 前端，物理尺寸和区域按各自原始路径处理，保留 points 设置十倍不对称与单位 4/5 区域不支持行为。13 项本机/隔离检查、六 PE 源码复建通过，Pi 合成结果见报告。没有 Windows 或独立真实图像验收；完整条目继续开放。

**最新 P01/P03 数值增量：** [独立 fdlibm 幂内核、旧路径特殊值和显式 gamma 渲染](../reimplementation/print-pow/REPORT.md)已接本方作业生成；8,120 组高精度对照，本机 32 方法、Pi 当前 `.so` 实际加载/27 方法和四 PE 源码复建通过。**CPU 模拟器的 FYL2X/F2XM1 降为 double，不能当原生 x87 数值差分；原 ST0 ABI/FPU/CRT 异常与 P03 完整验收继续开放。**

**最新状态启动增量：** [NT 监视器固定同目录启动链路](../reimplementation/language-monitor-launch/REPORT.md)已接输入管道/printerid、调用者/本进程/控制台选择、工作线程和端口引用；失败启动不直接改变打印结果。212 本机/206 当前 Pi32 位模型、十 PE 纯源码复建通过。**Windows 真实运行、原控制总线/C++ ABI、完整 UI/跨作业和 P04/G01 完整范围继续开放。**

**最新状态初始化增量：** [NT监视器上下文与晚连接重放](../reimplementation/language-monitor-context/REPORT.md)已补齐端口/打印机身份帧，接现有解码器/控制器模型；停止发布竞态和释放失败返回已修正。217本机/212当前Pi32位模型、四组八PE源码复建通过。私有IPC为配套ABI2模块；Windows执行、自动启动器/原C++ ABI、真实spooler/UI/安装与P04/G01完整范围仍开放。

**最新EWS架构构建增量（未验收）：** [Win7/Win10 x86/x64候选](../reimplementation/ews-kernel-legacy/REPORT.md)已通过编译/分析、x86 stdcall/x64展开、KMDF绑定及目标INF核对，五项SYS/INF从纯源码包复建一致；Win7绑定1.9.7600/396、Win10绑定1.15/444，原Win10 x64默认SYS不变。Windows加载/签名/设备验收仍为零；XP/Vista、U02/G03/G04及完整目标继续开放。下方保留此前阶段状态。

**最新EWS实机正常子项：** [当前原生Linux所有者](../reimplementation/status-ews-live/REPORT.md)已在Pi/M1136单次写114字节GET、读3121字节HTTP 200，独立XML数值一致，已知原生清理及四单元恢复正常。仅正常固定GET；错误/取消/重复/争用及共享库/原ABI不关闭。[Windows安装/探针准备](../reimplementation/windows-lab/REPORT.md)已推进，安装恢复待确认，运行验收尚未确认；U02及整个驱动继续开放。

**最新EWS内核候选（未验收）：** [独立KMDF源码、Windows 10 x64构建及PE结构检查](../reimplementation/ews-kernel/REPORT.md)已加入。原系统驱动绑定1.5.6000，原INF要求1.9；候选使用1.15。11个IOCTL/读写/中断路径均尚待Windows和设备运行验证；x86/旧系统、原SDK/安装与U02及完整驱动继续开放。

**最新默认EWS用户态通道：** [本地USB队列映射、设备所有者及状态默认接线](../reimplementation/status-ews-channel/REPORT.md)已实现，原双互斥量/IOCTL与资源失败边界有模型和静态对照。兼容EWS内核提供者仍必需；内核/原库ABI、网络/SCSI、Windows/物理与整个驱动验收继续开放。

**最新EWS状态增量：** [固定GET/取消POST、HTTP/XML、Linux EWS所有者及显式状态服务绑定](../reimplementation/status-ews/REPORT.md)已加入，初始查询非零序列号进入耗材历史；两架构原模板独立对照。默认Windows EWS通道/自动发现、原库/内核接口、Windows/物理取消验收及完整G01/U02仍开放。

**最新状态中心增量：** [控制器、五记录耗材历史、设置服务及独立文本窗口/入口](../reimplementation/status-controller/REPORT.md)已接已有接收线程。x86/x64独立应用、部分DLL和探针可构建；原始通知筛选和自动/持久弹窗生命周期已有模型验证。原图文/本地化/全部动作、EWS默认效果、监视器启动器、Windows执行及P04/G01完整目标仍开放。

**最新状态应用增量：** [原参数规则、消息克隆/租约队列及接收线程](../reimplementation/status-runtime/REPORT.md)已接已有管道客户端；区分原始与修正切分模式，Stop/ResetEvent同锁、确认join和原I/O完成后释放。窗口/控制器、C++ ABI/监视器启动、Windows运行及P04/G01完整目标仍开放。

**最新状态服务器增量：** [ZLMS消息及原生管道客户端](../reimplementation/status-message/REPORT.md)已实现printerid过滤、字段解码、1MiB保存/超限丢弃、收发并行与完成确认。原CLI/C++总线、窗口和监视器启动器仍未接线；Windows运行、P04/G01与完整驱动保持开放。

**最新P04计数修复：** [按接纳作业状态消费一次](../reimplementation/language-monitor-counting/REPORT.md)解决标准工厂class-3计数回绕；保留内部原逐次模式及控制命令顺序，连续TCP与模式切换模型通过。该修复不代表原DLL行为变成一次，也不是Windows/设备验收；特殊请求、状态服务器、UI/SDK/安装及P04完整目标继续开放。

**最新P04入口组装：** [原双导出与NT标准作业](../reimplementation/language-monitor-factory/REPORT.md)已接已有核心、默认系统效果、模块/端口引用和消息；13/14槽及MONITOREX尺寸按原二进制核对。class-3计数回绕、特殊HTTP/共享请求、状态服务器与可选模型hook仍未闭环，Windows加载/安装及P04完整目标保持开放。

**最新P04通知增量：** [原生命名管道投递与端口绑定](../reimplementation/language-monitor-ipc/REPORT.md)已接回复notify和完成broadcast/job_signal，新增监听/重叠写/取消确认及资源引用。Windows调用仍仅经合成模型和静态构建验证；原工厂/StartDoc、状态服务器启动/请求、默认UI/监听hook、其他默认效果和Windows实际spooler/安装仍缺，P04及完整目标保持开放。

**最新P04缓存接线：** [原三格式状态缓存与实际文件后端](../reimplementation/language-monitor-cache/REPORT.md)已提供默认store_report，含UTEnc、目录/命名、暂存发布、备份和worker引用。60新场景/1,458向量经独立数学、优化/sanitizer/线程及Pi模型通过，474命令与四PE源码复建通过。没有Windows执行，原工厂/StartDoc、其他默认效果、IPC/上层所有者及实际spooler/安装仍缺，P04保持开放。

**最新P04线程/队列：** [Win32原生所有者](../reimplementation/language-monitor-workers/REPORT.md)已接读线程、手动复位事件、独立完成队列、EndDoc控制快照与早到回复；44新场景+19复测通过优化/ASan/UBSan/ThreadSanitizer及Pi模型，340旧场景与四PE源码复建通过。没有Windows PE执行，原工厂/StartDoc计数、IPC/缓存/上层默认所有者及实际spooler和安装仍缺，P04保持开放。

**最新P04回复/读循环：** [PJL作业、状态、纸盒/耗材及批次分派](../reimplementation/language-monitor-replies/REPORT.md)已有可移植C核心；79新场景、261旧场景、本机/Pi独立数值对照和四PE源码复建通过。Windows原生线程、完成队列/IPC/缓存所有者、原工厂/StartDoc/计数、实际spooler与安装仍缺，P04保持开放。

**最新P04系统策略：** [Win32作业/队列/设置及完成服务](../reimplementation/language-monitor-system/REPORT.md)已有原生调用、计数/事件、版本化释放与20字节通知帧；89新场景、172既有场景、两组各1,600向量本机/Pi和四PE源码复建通过。读线程、回复解析、队列/IPC所有者、工厂/StartDoc/计数及Windows真实spooler和安装仍缺，P04保持开放。

**最新P04作业结束核心：** [EndDoc/EOJ服务注入流程](../reimplementation/language-monitor-end/REPORT.md)已有命名/通用EOJ、延迟完成、同步与设置收尾控制；70新增场景、53流层与49基础回归及两组各1,600向量本机/Pi通过，四PE源码复建一致。原生线程、队列/完成服务、状态解析、工厂/StartDoc/IPC、Windows真实spooler和安装仍缺，P04保持开放。

**最新P04流层增量：** [HPM1210LM读写与默认PJL启动](../reimplementation/language-monitor-stream/REPORT.md)已有独立C和Windows默认属性/时间/取消后端；53个新增场景、49个基础回归、1,600组字节对照本机/Pi通过，两架构部分DLL与源码复建完成。原工厂、StartDoc分类、状态/IPC/线程、上层EndDoc及Windows真实spooler仍缺，P04和完整目标保持开放。

**最新P04监视器基础增量：** [HPM1210LM基础端口/作业层](../reimplementation/language-monitor-base/REPORT.md)已有独立C、NT系统后端及两架构部分DLL；13/14槽差异和49个场景本机/Pi通过，四PE源码复建一致。原工厂、PJL/状态/线程覆盖及Windows真实spooler仍缺，不关闭P04或完整驱动。下方为此前阶段记录。

**最新S07/G01滤镜默认接线：** [系统属性/流、RAW及原四导出](../reimplementation/image-filter-win32/REPORT.md)已接通并生成两架构部分DLL；50个新场景、61个既有COM场景及RAW头对照本机/Pi通过，源码包四PE复建一致。预览顺序与原包一致，但没有Windows实际运行、服务桥接或真实图像，不关闭完整条目。下方保留阶段记录。

**最新S07/G01滤镜COM增量：** [注入服务的类工厂/回调/缓存层](../reimplementation/image-filter-com/REPORT.md)已有实现；61个场景、既有处理核心集成、Pi32位和两架构对象源码复建通过。默认Windows服务、RAW转换和原DLL导出未接通，没有Windows或真实GDI+执行，不关闭完整条目。下方保留阶段记录。

**最新S07/G01滤镜核心增量：** [HPImgFlt处理核心](../reimplementation/image-filter-core/REPORT.md)新增原始色调系数及几何/GDI+/BMP24调用链，分开保留x87/SSE舍入；1,002,001组输入和50个合成场景、Pi32位/11份合成BMP及四PE源码复建通过。原滤镜COM、回调/缓存/RAW/预览未接通，Windows实际图像和完整条目继续开放。

**最新S07参数兼容修正：** [WIA采集输入与滤镜分层](../reimplementation/wia-processing-inputs/REPORT.md)取消原包采集层不存在的非零亮度/对比度拒绝；七组整文件基线比较、本机八项、Pi96流场景/46解码及四PE源码复建通过。原INF明确注册独立HPImgFlt，该滤镜尚未复刻，参数接受不代表最终色调效果已实现；完整条目继续开放。

**最新U01/S04/S07 ABI修复：** [WIA及已有端口x64展开表](../reimplementation/windows-unwind/REPORT.md)补齐三个模块/客户端构建，176条记录及110个代码目标经静态核对；六个x86 PE不变，源码包12个PE复建一致、八项合成回归通过。没有Windows运行或实扫，完整条目继续开放。

**最新S05/S06架构增量：** [TWAIN x64与构建ABI](../reimplementation/twain-x64/REPORT.md)补齐两种DS和客户端的x64构建；14种结构各143项对照、x64入口展开记录、64位高句柄合成回归与Pi32位回归通过，六PE源码复建一致，x86当前基线字节不变。没有Windows执行、DSM/实扫/安装验收，完整条目继续开放。

**最新S02/S04实机增量：** [独立GET/LOCK/SET/RELEASE](../reimplementation/scan-config/REPORT.md)已在Pi实际完成，150dpi Gray8请求区域0/0/100/100、OUT/IN各228字节，14次原生调用正常，四服务恢复。仅启动前取消，未发START或设备CANCEL。普通/优化各323项、Pi36项及包内源码库字节一致复建通过。实际图像、启动后取消、更多参数/恢复及完整Windows范围继续开放。

**最新S07方法增量：** [写属性、删除和引用接线](../reimplementation/wia-item-actions/REPORT.md)使默认COM支持标准Lock→Write→Acquire→Unlock顺序，复用ITEM_DELETED事件helper，并用显式AddRef/Release处理本方引用。本机八项检查、25动作场景/旧stream与COM组、两架构各58布局通过；当前源码Pi32位验证及包内源码四PE复建通过。删除保留原始忽略文件/事件失败的返回规则；没有Windows实际文件/服务证明，不关闭S07或全包目标。

**此前U01/S04/S07端口复用增量：** [已有Windows端口采集核心](../reimplementation/scan-port/REPORT.md)提供不重新打开STI独占端口的借用传输、完整原生采集会话和Gray/RGB页面；x64传输布局已支持。优化/sanitizer及Pi16+3组传输/31场景、本地旧TWAIN14场景通过，两架构15项布局断言/四PE源码复建一致。WIA COM参数/流/回调仍缺，没有Windows真实传输或图像验收，不关闭完整条目。

**此前S07端口初始化增量：** [STI Initialize与设备/配置生命周期](../reimplementation/wia-hardware/REPORT.md)接入控制接口设备名、独占重叠端口、三事件和DeviceData读取，ADF决定条件Feeder树。优化/sanitizer和Pi12组新场景及既有组通过，两个架构38项布局断言/四PE源码复建一致。仅验证替身系统API，没有Windows真实端口或图像传输验收；采集/取消、完整平台/恢复仍缺，不关闭S07。

**此前S07属性初始化增量：** [WIA根/扫描/文件项属性](../reimplementation/wia-init/REPORT.md)已接到COM，包含Root4、Flatbed38、Feeder44、Film38/39、文件/文件夹/派生项及三阶段属性发布。优化/sanitizer与Pi32位12组初始化和既有组通过，两个架构布局/四PE源码复建一致。原始默认值、错误映射及实现清理差异已记录；硬件采集/取消、Windows服务运行及完整生命周期未验收，不关闭S07。

**此前S07树增量：** [基础树及初始化/同步生命周期](../reimplementation/wia-tree/REPORT.md)接入Root/Flatbed/条件Feeder、STI锁转发、上下文释放及TREE_UPDATED服务排队；本地优化/sanitizer和Pi各12组树/9字符串故障及既有组通过，四PE源码复建一致。原始部分树/异常返回与清理差异已记录；尚无属性/硬件初始化、采集或Windows运行证明，不关闭S07。

**此前S07能力增量：** [WIA事件/命令枚举与资源](../reimplementation/wia-capabilities/REPORT.md)已接入COM，含三个通知事件和同步命令元数据、筛选、部分缓存与释放；英文资源表两架构均与原包字节一致。优化/sanitizer和Pi各12组能力、25分配/25释放故障及既有组通过，四PE源码复建一致。没有命令执行、事件投递、设备树/采集或Windows运行验收，不关闭S07。

**此前S07格式增量：** [WIA2格式枚举和属性同步回调](../reimplementation/wia-formats/REPORT.md)按原始x86/x64指令提供BMP/UNDEFINED/TYMED_FILE及零长度分配/异常行为。优化/sanitizer及Pi32位各12组格式、12组COM/33路由/4,000次并发引用和既有12组180次属性请求通过；四PE源码复建一致。能力枚举、树/硬件采集与Windows验收仍缺，不关闭S07。

**此前S07 COM增量：** [WIA2类工厂、聚合与属性接线](../reimplementation/wia-com/REPORT.md)提供IUnknown/IStiUSD/IWiaMiniDrv、原子引用和33个方法路由，含未确认释放资源的隔离处理。优化/sanitizer及Pi32位各12组COM、4,000次并发引用循环、既有12组/180次属性请求通过；x86/x64模块和客户端源码复建四PE一致。硬件初始化、设备树/属性初始化、格式/能力与采集未接通，没有Windows或实扫验收，S07不关闭。以下为此前阶段记录。

**此前S07增量：** [WIA2原生属性校验及服务适配](../reimplementation/wia-properties/REPORT.md)覆盖意图/数据类型/位深、分辨率和馈纸、区域、RAW/BMP扩展名及部分原始异常行为。优化/sanitizer、Pi32位各12组/180次合成请求通过，x86/x64部分模块与ABI客户端可从源码复建四PE。尚无COM设备对象、树/属性初始化或WIA采集，没有Windows/实扫验证，S07不关闭。

**最新S05/S06文件增量：** [TWAIN FILE/BMP24](../reimplementation/twain-file/REPORT.md)接入绑定DS，三种传输及16项能力；原包文件设置副作用和异常返回有指令对照。行式BMP编码、文件错误与释放处理通过本地15项/Pi15文件和14绑定场景、192例独立解码，源码包三个PE可复建一致。没有Windows或实扫验收，不关闭完整条目。

**最新S05/S06原生位图增量：** [TWAIN NATIVE0/MEMORY2](../reimplementation/twain-native/REPORT.md)已接入绑定数据源，默认原生DIB；Gray8/RGB24格式、独立句柄所有权及分配失败重试有12项本地、192例独立解码和Pi32位验证。独立源码重建三个PE字节一致。没有Windows或真实图像验收，file/BW1/SDK等完整传输仍缺，不关闭完整条目。

**最新S05/S06参数增量：** [TWAIN动态参数与采集透传](../reimplementation/twain-settings/REPORT.md)已实现：RGB150默认、75–1200dpi软件候选、Gray/RGB、inch区域与15项能力子集进入原生请求。最终本地9项/Pi12组参数、12组既有核心、10个模拟绑定场景及12,917例数学对照通过。原11档分辨率和剩余插值档、大页预算、原包异常返回/差异均保留记录；没有Windows或实扫验收，不关闭完整条目。

**最新S03/S04/S06采集增量：** [原生会话/行重组/绑定TWAIN](../reimplementation/scan-acquire/REPORT.md)已将GET、LOCK/SET/START、图像/结束与RELEASE接到Windows USBSCAN及TWAIN快照回调，新x86 DS22528字节。两种本地构建各12组核心/6个绑定场景、19例Python对照及Pi32位最终版本通过。Windows仅配置150dpi Gray8；没有执行PE或真实扫描，完整条目继续开放。

**最新U01/S04/S06平台增量：** [Windows USBSCAN传输层](../reimplementation/scan-win32/REPORT.md)已独立实现并交叉编译x86 DLL；两种本地构建和Pi32位各16组合成Win32 API场景通过。具备发现/打开、重叠读写、超时、取消和完成确认，但尚未接入原生扫描会话/TWAIN采集，也未执行Windows程序或真实扫描，相关完整条目不关闭。

**最新S06增量：** [TWAIN原生会话和内存前端](../reimplementation/twain-core/REPORT.md)已实现，10项能力子集、Gray8/RGB24快照、取消/错误与容器所有权进入独立C；x86数据源和直接调用测试客户端已编译。两种本地构建及Pi32位各12组合成场景、11项公开结构对照通过。Windows后端未绑定，未执行Windows PE或实扫；完整S06不关闭。

**当前S03/S04/L02增量：** [一次性实扫入口与恢复判定](../reimplementation/scan-usb/capture-entry-prep/20261126-095913-20997b/REPORT.md)已在Pi准备，24项合成测试/实际CLI预览通过；尚未启动真实图像扫描。入口保存原生IN、原帧、命令和PGM，对已知正常/取消或完整GET后的设置变化分别判定恢复，未知结果不重发。新增[SDK卸载控制](../reimplementation/loader-unload/20261126-100230/REPORT.md)，37项相关测试通过；本轮340项回归通过。Windows运行环境与扫描原稿信息均未确认，完整验收项不因此关闭。

**最新 S01/S02/S04/U01 增量：** [独立SCAN通道及单页采集](../reimplementation/scan-usb/REPORT.md)已接通。一次真实GET6读回32+100字节，native/root wait0，四服务恢复；新增同步C核心、Python通道适配、150dpi Gray8单页流程及源字节/PGM输出。Pi37个C替身、6项原生接线及6项采集模型通过，本地412项相关回归和新增6项通过。**未启动独立图像扫描**；尚待非敏感原稿状态及具体实机采集入口。相关条目只关闭设置读取和接线子门槛，独立图像、完整扫描及Windows不关闭。

**最新授权与 P04/U01 实机证据：** 用户明确“pi你可以任意操作”。[新代次固定页](../reimplementation/print-usb/first-page-execution/20261126-080024-822dac/REPORT.md)实际进入独立 native allow 和真实 libusb：一次 bulk 确认全部 2807 字节，native/root/issuer wait 均为 0，39 帧原生日志与正常 stdout 一致，原四个 active 单元恢复。此前 [Linux32 authority 模型及 Linux 不覆盖移动](../reimplementation/print-usb/authority-model-pi/20261126-075045-de47f6/REPORT.md)通过，[旧记录归档/新代次](../reimplementation/print-usb/epoch-renewal-pi/20261126-075433-df395c/REPORT.md)实际成功。本次已消费，旧记录保留。

此结果关闭固定页首次真实 USB 正常返回及恢复子门槛。**纸面待用户确认**，更多参数、异常/取消/断连与重复/闲置恢复仍缺；P01/P02/P04/U01 不整体关闭，独立扫描与 Windows 范围保持。以下段落保留此前阶段结果，其中“尚未执行”属于当时状态。

**本轮 P04/U01 控制增量：** [维护代理、专用父流程与隔离 root RPC](../reimplementation/print-usb/first-page-control/20261126-021934-565c61/REPORT.md)已有实现，接入状态生产者、独立签发实际 wait、运行代码页、持久意图与一次决定；条件恢复只接受已知 child 退出和被识别的结果。本地普通/优化各 189 项，Pi 52 项模型和一个真实 inert pidfd child 通过。正式根空、单元 bookend 相同；没有实际维护/授权/USB/出纸。实现缺口不再笼统记为“维护代理与允许父流程完全缺失”；具体隔离首次运行包装器、错误诊断与正向现场验收仍缺，P01/P02/P04/U01 不关闭，Windows与独立扫描范围保持。

**本轮 P04/U01 运维接线增量：** [受限签发器与实际状态生产者](../reimplementation/print-usb/first-page-status/20261126-014319-4394c1/REPORT.md)已实现，15 项签发临时文件/模拟特权事实专项通过。固定发行源码/调度器/策略范围下，Pi 四次队列查询和一次同机扫描状态请求实际给出 0/0、Idle/0，服务/策略 bookend 匹配；本地普通/优化各 160 项。未签发正式授权、修改服务、发送 GO 或 USB；维护代理与允许路径父控制仍缺，P01/P02/P04/U01 不关闭，Windows/独立扫描范围不缩减。

**本轮 P04/U01 增量：** [专用真实后端子进程](../reimplementation/print-usb/first-page-supervised/20261126-010028-b77203/REPORT.md)已获得 Pi 的 READY、1,961,984 字节代码页匹配及零决定/EOF/实际 wait2 证据；程序有真实 checked/libusb 与独立授权 gate 强定义，已不止 ET_REL。本地普通/优化各 92 项、Pi 17 项通过，无传输、正式名额消费或独立出纸。root 授权签发/正向文件门槛、维护、允许父流程和真实结果仍待完成，P01/P02/P04/U01 继续开放。

**最新 Pi 运行时增量（2026-11-25）：** [文件支持的实际可执行页核验](../reimplementation/print-usb/runtime-text/20261126-004527-20f098/REPORT.md)已在独立子进程中通过。测试程序及六个实际加载库的 1,929,216 字节匹配；私有代码改动在磁盘/maps 不变时被拒绝，两个实际 wait0。本地普通/优化各 75 项、Pi 30 项通过。未运行项目真实后端或 USB，没有独立出纸；重定位数据、特殊内核页、持续身份及生产准入/维护仍缺，P01/P02/P04/U01 不关闭。旧映射检查不再是唯一的运行时观察能力。

此前打印优先级记录：[首张独立打印的最短功能路径](../reimplementation/print-usb/FIRST-PRINT-CRITICAL-PATH.md)。复用已有编码/checked核心/日志，Linux正常fake启动已实测，剩余工作聚焦真实批准/运行身份/结果接线、当前现场状态和一次受控纸面验收。已生成[固定验收页](../reimplementation/print-usb/first-paper/20261115-042641/REPORT.md)，完整作业与公开参考相同，实际JBIG回解逐像素相同；该候选页增量仅是本地数据与相关回归，不是新核心能力或设备通过；后续Pi fake接线结果单列如下。P01/P02/P04/U01仍未关闭，其他完整包条目不缩减。

最新本地控制流增量：[有限Linux子进程映射观察](../reimplementation/print-usb/child-maps/20261117-144131-908590/REPORT.md)已接入GO前两轮检查；仅读取已知child的有界stat/maps与exe元数据，未知或变化即拒绝。22专项/22优化模型及旧32普通/32 sanitized、14优化、115相邻回归通过。Linux分支没有实际执行，ARM gate资格仍空；不验证映射内存或持续身份，不是授权/维护。没有Pi/ARM/生产动作，P01/P02/P04/U01仍开放。

此前本地控制流增量：[READY/GO父流程接线](../reimplementation/print-usb/gated-parent/20261117-131321-708880/REPORT.md)将停点接到复用Linux helpers的新fake父控制器：立即保留child、版本化11阶段日志、GO前file/root同步返回、再检查、先清pipe再wait。32普通/32 sanitized（各14模型+18实际Mac C场景）、14优化与115相邻回归通过，完整GO返回丢失与实际fake完成分开保留。Linux五fd/procfd仅模型、新ARM gate资格为空；不是实际批准/运行映像/维护或生产结果路径，没有Pi/ARM/生产动作，P01/P02/P04/U01仍开放。

此前本地控制流增量：[原生READY/决定停点](../reimplementation/print-usb/fake-admission/20261117-024539-341123/REPORT.md)已实现fake C入口在旧事务之前等待父决定，完整帧+EOF才放行；旧发送器/日志/生产守卫与执行允许表均不改。34普通/34 ASan+UBSan（各19实际Mac C场景）、15优化通道、100相邻回归通过；父侧close返回丢失但fake已完成的事实不被抹掉。不是实际批准/运行身份/维护或Linux父日志接线，没有新Pi/ARM/生产动作；P01/P02/P04/U01仍开放。

最新实际Pi进展：[B1只编译/静态审核](../reimplementation/print-usb/gate-b1-pi/20261118-134649/REPORT.md)通过，一个SSH返回43824字节新ARM fake gate。未执行产物，没有五fd/proc组合运行、服务操作或设备访问；本次许可已消费，P01/P02/P04/U01仍开放。

此前实际Pi进展：[另行获准的Linux父启动接线B](../reimplementation/print-usb/linux-parent-pi/20261115-075949/REPORT.md)已完成。一个SSH、一个ARM normal fake child，通过procfd执行/三个fd继承/实际wait0，7条父记录/39帧native记录/2807字节一致；同根新ID无spawn拒绝，51项返回证据核验。不是Darwin模型，也没有生产或真实USB执行；无新C构建/全套重跑/服务更改。只关闭该修订的正常Linux启动/fake事务接线子门槛，真正批准、运行身份、维护及真实结果路径仍缺，P01/P02/P04/U01和独立扫描/Windows整包验收均不关闭；本次许可已消费。

此前更新：[native收据离线评估](../reimplementation/print-usb/native-receipts/20261114-193541-601714/REPORT.md)完成可观察顺序/计数及部分收据交叉检查，35专项/隔离35及旧32/36/36/37/39/1147通过。6组旧Pi fake只读数据、9组合成trace分账，完整帧不代表checkpoint/close返回；无新Pi/ARM/native/USB动作。不属于完整native语义、运行/纸面认证或重试许可，P04/U01、Linux启动及C/D仍未关闭。

此前更新：[合作根内一次性fake准备](../reimplementation/print-usb/sealed-preparation/20261114-182554-332616/REPORT.md)实现占位同步先于不可执行数据快照、同根跨编号/名称拒绝及双Python进程竞争；32专项/隔离32及旧36/36/37/39/1147通过。只在Mac验证，无Pi/ARM/native/USB变化；不是可信固定根、系统级独占、完整结果日志或Linux启动链，P04/U01及C/D仍未关闭。

此前更新：[私有fake数据快照](../reimplementation/print-usb/image-snapshot/20261114-175237-851528/REPORT.md)完成独占落盘/0400/同步返回/关闭写端后只读核验，新36专项/隔离36及旧36/37/39/1147回归通过。首轮APFS目录链接数误判与测试辅助方法重名保留并修正；无Pi/ARM执行/native改动。不是可执行快照、Linux启动、全局锁或持久性/运行身份认证，P04/U01、生产授权/维护及C/D不关闭。

此前更新：[只读fake映像文件绑定](../reimplementation/print-usb/image-binding/20261114-171703-372326/REPORT.md)完成借入私有锚点下的只读fd/名称身份/字节复核及未知取得/close保守处理。新36专项/隔离36、旧37/隔离37、39包及1147/隔离34通过。仅Mac验证，无Pi/ARM执行或native变化；不是真正固定根、全局锁、fd-exec/生产启动或运行身份认证。P04/U01及C/D不关闭。

此前更新：[Linux映像离线检查层](../reimplementation/print-usb/linux-image/20261114-074322-736491/REPORT.md)完成有界程序头/动态信息解析与5个历史fake数据pin分类，37专项/隔离37、39包边界及旧1147/隔离34通过。没有新Pi联系/ARM执行/C构建；不授予执行，不是Linux父启动链、实际依赖闭包或运行身份认证。P04/U01、生产授权/维护及C/D仍未关闭。

此前更新：[单独获准v2 Pi构建/fake验证](../reimplementation/print-usb/pi-v2-build/20261114-052202-412301/REPORT.md)通过，当前SHA/审计/journal/受阻断CLI已在ARMv6/32位构建；170/309例及6组故障样例通过。真实后端只编译/静态检查，未执行；无服务修改/打印。300项取回证据核验，Pi没有全套Python/sanitizer或Mac父控制器运行。只关闭当前版本的构建/fake子门槛，P04/U01、生产启动/授权/维护及C/D仍未关闭。

此前更新：[v2 Pi build-only/fake包](../reimplementation/print-usb/pi-v2-prep/20261114-033058-416422/REPORT.md)已本机备齐，39项包边界及新5个Mac普通fake的170/309例、6组故障样例通过；全套1147/隔离34回归通过。没有改既有native源码，无新sanitizer；没有Pi联系/上传或生产后端执行。新版Linux/ARMv6构建仍待单独批准，P04/U01及C/D不关闭。

此前更新：[仅fake父控制器](../reimplementation/print-usb/parent-rehearsal/20261114-025433-299540/REPORT.md)通过1147项全套、34项聚焦/34项隔离；启动前持久封存、固定fake快照、同根跨ID/两父进程拒绝及丢失收据unknown已验证。无新C编译，复用已审计sanitized fake；不是实际授权/固定根提供者、运行映像认证或全局设备独占，生产保持关闭。P04/U01及C/D没有关闭，无Pi/USB/服务/用户文档操作。

此前更新：新增[原生持久sink/受阻断CLI](../reimplementation/print-usb/native-journal/20261114-011735-748736/REPORT.md)，1113项全套、29项隔离/新C sanitizer组合通过；绑定计划及注册根、持久占位/记录、重复拒绝已验证。生产仍拒绝`production_policy_not_enabled`，真实批准/构建/runtime及全局/服务协调未完成。此前新增[原生摘要/审计钩子](../reimplementation/print-usb/native-audit/20261113-204103-336848/REPORT.md)，170个新C场景普通/ASan+UBSan、全套1084项通过；生产sink/CLI仍未接线，Linux旧无审计入口拒绝。新版C未Pi构建。此前新增[PRINT事务离线基础](../reimplementation/print-usb/transaction-core/20261113-193357-675256/REPORT.md)，48项隔离/1076项全套通过；核验不可变字节并记录持久模型事件，尚未接入原生CLI或设备。第二次获准的B构建/fake子阶段已在Pi ARMv6通过；真实USB后端已编译/链接并静态审核，但未执行。随后已完成[对应6.12.109发行源码的生命周期静态审查](../reimplementation/print-usb/kernel-review/20261113-184811/REPORT.md)，不等于现场副作用测试；生产日志/服务协调和实机门槛仍未完成，C/D未授权。目标是已取得Windows驱动包的功能兼容复刻，不以Pi基本打印/扫描可用作为完成标准。材料边界仍是2012 CAB；未取得的新安装包、可选SDK库和设备固件另列，不纳入已完成数量。

## 证据等级与完成规则

就当前 Linux 交付，另见 [lab80 证据与未闭合门槛](../reimplementation/linux-deb/ACCEPTANCE.md)，其中分列历史实机、当前候选隔离结果和剩余现场工作。下列矩阵同时保留 Windows 行为参考与历史试验。

- **静态证据**：资源、原始指令、伪代码、公开源码对照；不等于行为正确。
- **独立代码**：本项目实现，包括明确来源/许可的公开算法适配；“独立于HP运行时”不等于clean-room。直接使用既有HPLIP/HP插件路径完成的功能不能计为新核心；JBIG公开算法移植的GPL义务另行记录。
- **离线测试**：合成输入、捕获回复回放、模拟系统接口；不等于真实Windows/设备差分。
- **既有栈实机**：现有HPLIP/SANE/AirSane/CUPS路径实际工作，需注明依赖。
- **兼容验收**：还需对参数、输出、错误、取消、生命周期等做覆盖；每一项单独关闭，不用“有伪代码”替代验收。

首轮85,215个识别函数中，补齐原3个失败后80,224个有C伪代码，4,991个为thunk/external。2026-11-04另发现并导出首轮未识别的扫描线程入口0x10001000，单列记录、不改写首轮统计。没有据此计算全代码覆盖率或驱动复刻完成百分比。

## 核心打印、传输与管理

P01 输入增量：[严格 raw PBM/P4 的 1 位直通页](../reimplementation/print-usb/postboot-port/20261123-115249/REPORT.md)可复用三种既有编码，无需 Gray8 展开。固定整页经新入口得到与候选相同的 2807 字节；是库输入能力，不是纸面通过或 Windows 渲染兼容验收。

| ID | 范围/主要材料 | 当前独立程度与证据 | 待完成的验收 |
|---|---|---|---|
| P01 | 打印光栅编码/压缩、HPM1210SD→HPM1210GC管线 | 已有ZJS数值封装、Gray8阈值/Bayer4与几何处理、三种JBIG（含MX=16即时ATMOVE）及完整多页作业；新增严格P5/255文件入口和本地CLI导出。公开样图的显式Gray8派生测试副本与整页文件通过C渲染模型、公开参考完整作业和二值回解核验；新渲染非HP FED，AT策略非Windows等价；另有[显式 gamma 强度表与原生幂核心](../reimplementation/print-pow/REPORT.md)接现有离线作业，未实机打印。新固定独立作业已真实USB确认2807字节，纸面待确认 | 最终BIH/翻页/极性、Windows自适应策略与原厂渲染、更多文档格式、更多模式真实USB与纸面输出；已有即时ATMOVE/PGM不再列为全缺，P01仍未关闭 |
| P02 | 纸张、方向、缩放、份数等作业参数 | 显式单色单面14项页面封装及离线1…32页作业；每页设备份数与离线--copies，1份字节兼容，固定A4/600dpi单页2份真实一次OUT2807、设备计数5761→5763及服务恢复。[实机回执](../reimplementation/print-copies/REPORT.md)。Pi lab17 的独立 CUPS 文件端口验证三页单份、两份逐份整理和两份不整理，解码核对页序及重复页像素。[多页验收](../reimplementation/linux-cups-service/REPORT.md)。Mac IPP 的独立 A4 单份作业由用户确认纸面标记完整。11 种介质选项通过离线 CUPS 和独立 JBIG 解码。Pi ARMv6 隔离队列另确认 IPP media-col 标签投影及 ZJS 数据一致。省墨和 RET 组合通过 macOS 与 Pi lab47 离线核验，默认作业逐字节一致。PPD 0.7 经隔离 Bookworm 实际 IPP 核对 Draft 和 Normal，包含四种输入格式及 600 dpi 省墨、显式省墨和 RET 优先级。Pi lab51 的 18 种固定纸型及信封手动进纸路径通过 CUPS 光栅和独立 JBIG 核对。lab64 的 Pi ARMv6 包内滤镜通过隔离 IPP，17 页两份的两种整理模式均输出 34 页，独立核对顺序、像素和 ZJS 摘要。另由包内滤镜核对 16 MiB 输出预算。[多份边界](../reimplementation/linux-print-copies-boundary/REPORT.md)。lab65 的 Pi 隔离 CUPS 验证显式与自动识别直通的额外份数请求均在设备准入前取消，保留单份诊断。[直通份数](../reimplementation/linux-print-status/REPORT.md#zjs-直通的份数边界)。lab67 的独立 CUPS 隔离回放确认同一作业内多份 PDF 的完整接收及跨文档逐份和非逐份页序，首末文件渲染失败时均零写入。[多文档基线与回放](../reimplementation/linux-print-layout/REPORT.md#ipp-jobs-with-more-than-one-document)。lab68 完成 gzip PDF 的 Pi 包内对照，并在光栅转换器先输出完整页再失败时验证零写入。PDF、PNG、文本混合件在隔离 IPP 按顺序输出。[渲染异常与混合格式](../reimplementation/linux-print-layout/REPORT.md#renderer-exit-after-a-complete-raster-page)。lab69 在 ARM64 和 Pi ARMv6 隔离 IPP 核对未压缩 PDF 无匹配页时保留其余页，整份为空时正常结束且零写入，畸形件仍取消整份作业。[空页选择](../reimplementation/linux-print-layout/REPORT.md#verified-empty-pdf-selections)。[A4 实体](../reimplementation/linux-lan-profile/REPORT.md#mac-pdf-到实体-usb) · [介质类型](../reimplementation/linux-print-media/REPORT.md)。lab70 在 ARM64 和 Pi ARMv6 隔离 CUPS 上已验证 gzip PDF 的空选择与损坏成员零写入。[回放](../reimplementation/linux-print-layout/GZIP-IPP.md#verified-empty-selections-in-compressed-pdf-jobs)。lab71 在 ARM64 和 Pi ARMv6 隔离 IPP 上验证 gzip 解压字节／成员超限时不提交部分作业。lab73 另通过 PNG、纯文本、单份直通 ZJS 和混合件的 25 项 gzip 对照。[非 PDF 回放](../reimplementation/linux-print-layout/GZIP-IPP.md#png-plain-text-and-explicit-raw-zjs)[暂存上限](../reimplementation/linux-print-layout/GZIP-IPP.md#gzip-spool-limits-after-lab70) | 多个输入文件的实体出纸、其他上游阶段异常待验证；普通管道 EOF 不作为空选择完成凭据。纸面尺寸（[已备同图参考量测方法](../reimplementation/print-cups-single-sheet/GEOMETRY.md#同图独立长度参考)，未取得实体读数）、其他实体介质、最大份数、整理及其余参数的实体输出，完整Windows参数映射、无效组合和输出对照；PGM不携带DPI或纸型 |
| P03 | x87数学运行库路径0x1004523d | 已确认 `_CIpow`/幂调用与 gamma 用途，新增[独立 binary64 内核/特殊值和显式曲线](../reimplementation/print-pow/REPORT.md)，本机/真实 Pi 数值与加载通过 | 原 ST0 ABI、完整 FPU/CRT 异常、pre-SSE2/其他变体和物理 x87 差分仍缺；模拟器降精度，不能关闭完整条目 |
| P04 | Windows语言监视器/端口与spooler生命周期 | 原双入口及NT标准作业已组合基础/PJL、系统、回复、线程/队列、缓存、IPC和模块引用；新增按接纳状态计数的工厂策略，TCP连续作业及TCP到双向模型可关闭，原始逐次模式保留；新增[PJLPass/AppRequest原前缀请求](../reimplementation/language-monitor-requests/REPORT.md)分派、读写/EOJ与请求/双向切换；新增[HTTP共享映射消费端](../reimplementation/language-monitor-shared/REPORT.md)、结束join和队列停止竞态修复；新增[身份上下文及晚连接初始化](../reimplementation/language-monitor-context/REPORT.md)；新增[固定同目录状态程序启动](../reimplementation/language-monitor-launch/REPORT.md)，仅模型/构建验证 | Windows与物理TCP/请求作业未测；HTTP映射生产应用、状态服务器、可选UI/模型hook与安装未闭环；Linux CUPS 等待滤镜输出时的 `Cancel-Job` 已在 ARM64 和 Pi lab72 隔离 IPP 验证，不进入 USB。[取消回放](../reimplementation/linux-print-status/REPORT.md#等待滤镜输出时取消打印)。更多模式、实体活动传输取消、其他异常/长期恢复及纸面验收仍需完成，不关闭 |
| U01 | USB PRINT/EWS/SCAN通道 | PRINT 固定独立 2807 字节实机确认，PRINT/EWS 五个管理查询实机通过。SCAN 在 Pi 实测 GET/LOCK/SET/START、图像及 RELEASE，已核对 150 dpi 灰度、150 dpi 和 300 dpi 彩色原始字节。独立 Windows USBSCAN 发现、打开及重叠 I/O 已接线。Pi 实测活动扫描断开和同一设备重新枚举，设置 GET 仍返回 I/O 错误。lab60 在同一窗口通过扫描、一次完成的独立打印和第二次扫描，核对两次扫描源数据及三次 USB 结算。用户确认中间的 A4 作业出纸一张且标记完整。[交替实机](../reimplementation/linux-cups-service/REPORT.md#同一-usb-上的扫描打印扫描) | Windows 实际 USB，PRINT 更多模式，打印机整机断电后的重连恢复与闲置恢复。同步超时和接口 claim 的边界仍需按平台核对 |
| U02 | 双向协议、异步状态、资源争用 | 独立PJL/扫描模型；新增[固定EWS请求、HTTP/XML、Linux会话所有者与显式状态服务绑定](../reimplementation/status-ews/REPORT.md)，初始序列号进入历史，另接[Windows默认本地USB EWS所有者](../reimplementation/status-ews-channel/REPORT.md)，[原生Linux EWS正常GET已实机通过一次](../reimplementation/status-ews-live/REPORT.md)；pending/spill时拒绝OUT，防止已缓冲ACK归错后发命令；未实现跨服务总锁 | 原EWS库/内核兼容验收（Win10 x86 候选在虚拟 USB 上启动并通过耗材 GET）、网络/SCSI分支、默认用户态通道的Windows实测、真实取消/作业关联、陈旧回复、错误恢复及并发策略；本地ticket不冒充设备job_id |
| M01 | 电源查询PJL INQUIRE | 独立生成/解析与PRINT原生传输已接通，实机匹配读回15/0，正常关闭并恢复服务；中文通知、分段和错误停止已有回放覆盖 | 固定硬件二参数读链路通过；更多状态/长期与异常恢复、Windows管理接口仍需验证 |
| M02 | 电源设置/RecentChange及发送时机 | 独立离线命令生成；未发送Linux设置写入 | 单独授权的可逆写入、读回、恢复和掉电保持；不扰动当前15/0 |
| M03 | 状态/页数 | 独立PRINT传输及INFO匹配查询实机采集到10407、ONLINE=TRUE、5761页；UTF-8 DISPLAY 和异步回复原样保留。lab38 的单次状态入口通过实体读取，保留 10407、ONLINE 及设备通知，并标记原厂参考映射未知。[Pi 实机](../reimplementation/linux-deb/REPORT.md#lab38-原生重建与维护窗口) | 更多实机状态、错误语义、陈旧回复关联。PJL 无请求唯一编号 |
| M04 | 耗材EWS XML | 独立EWS原生传输与严格HTTP/XML解析已实机通过；HTTP200、3121字节原回复、报告余量60%、正常关闭与恢复 | 更多有效/异常数据、状态语义；未知百分比不能变0，报告百分比不是独立物理测量 |
| M05 | EWS产品配置及其他管理接口 | `--product-status`、`--media-handling` 和 `--discovery-tree` 在 Pi 获得三个 HTTP 200 实体 USB 回复，核对原始状态、纸盒、附件、资源清单及接口释放。分段 HTTP 200、404 和兼容性合成核验通过。ProductConfigDyn 与 ProductUsageDyn 各在实体 USB 发送一次固定只读 GET，均返回 HTTP 200，独立核对四个配置标识、总印次和接口释放。纸盒详情通过原生 ARMv6 候选回放历史实体回应，核对默认纸盒、出纸口和 A4 普通纸。[验收记录](../reimplementation/management-usb/REPORT.md) | 新入口实体调用与发现清单中的其余端点待验证 |

## 扫描与客户端接口

| ID | 范围/主要材料 | 当前独立程度与证据 | 待完成的验收 |
|---|---|---|---|
| S01 | Marvell/ASP 32字节消息头 | 独立头/帧编解码、有界增量分帧。Pi 已核对 GET6 的 32 字节头、100 字节负载以及实扫图像和结束事件的完整帧 | 更多操作、错误消息和其他模式的实体帧序 |
| S02 | 100字节作业设置、get/set/default | 独立25字无损编解码及 WIA 字段变换。Pi 取得实体 GET6 模板，验证 1 英寸 Gray8 区域的 SET 和释放。150 dpi A4 灰度实扫核对设备报告的分辨率、格式和区域。1200 dpi 固定 Gray8 一英寸选区已通过实体 SET、释放及匹配资格下的单次采集。[资格与采集](../reimplementation/scan-config/REPORT.md#1200-dpi-实机资格与采集)。同一固定区域的 1200 dpi RGB8 已确认配置和释放，实体采集收到 START、设置和页开始事件后读取超时，图像和协议释放未确认。[RGB8 配置资格](../reimplementation/scan-config/RGB-1200.md#1200-dpi-rgb8-实机设置资格) | 剩余字段语义、默认设置和更多模式。设备支持的平板范围待物理测量 |
| S03 | 24字节图像子头、行布局、图像传输 | 独立 Python 编解码、行重组及原帧/PNM 入口，原生 C 实现 Gray6/BRG10 重组、源填充保留和 TWAIN 快照绑定。Pi 的 A4 Gray8/RGB8 实扫从 176/117 个原始图像帧验证每个像素 | 其他模式及布局的实体图像，Windows USBSCAN 运行 |
| S04 | 资源锁定、开始、取消、中止、事件状态机 | 已接通 Python 及 Windows 采集。Pi 已实测启动前取消，以及命令行和 eSCL 发起的活动扫描 CANCEL3→ABORT4→RELEASE1。eSCL 取消后同一个服务进程完成新选区实扫。新候选实测竞争取图返回 503，原作业及扫描仪仍为 Processing。ACK3 路径通过模型。Pi 实测活动扫描端口断开后保留占用，短时重新枚举后的新作业在设置 GET 时失败。lab35 在 LOCK 前区分只读查询占用。整机重新上电后，Pi 核对 GET 及接口关闭，清除故障占用并恢复现场打印，随后独立 eSCL 完成两次实扫。[实机和回滚](../reimplementation/linux-scan-reconnect-retry/REPORT.md#整机断电后的恢复与-75600-dpi-实扫)。lab65 的 Pi 隔离恢复模型验证未结算 GET6 在同一 USB 连接上不重发，已结算结果可在进程中断后续接。[设置请求重试](../reimplementation/linux-scan-reconnect-retry/REPORT.md#活动扫描恢复的设置请求重试)。lab77 包内恢复脚本在 Pi 隔离验证替换或改写租约后不接受旧探测结算；lab79 包内回归又验证落盘时换连接或出现服务任务会保留占用；lab80 包内回归验证只读预检和实际恢复共用暂停条件。[租约结算检查](../reimplementation/linux-scan-reconnect-retry/REPORT.md#探测回执绑定到原扫描租约) | Mac 界面取消、实体 ACK3、其他并发及异常分支的实机验证 |
| S05 | 灰度/彩色、dpi/区域、图像格式 | Pi 独立 SANE／AirSane 已完成 150 dpi A4 Gray8、RGB8 和 BlackAndWhite1、300 dpi A4 Gray8 和 RGB8 以及 300 dpi Gray8 偏移选区。PNM 和 eSCL PNG 已与原始帧逐像素核对，150 dpi 线稿另验阈值 128、PNG 与 PDF 位深、PDF 页面尺寸及实际渲染。亮度处理、75–1200 dpi 软件候选、六单位协商和区域换算通过选定的合成验证。75 dpi Gray8 整幅和 600 dpi RGB8 有界选区通过实体 eSCL 及原始 USB 像素核对。ARMv6 验证 25% 和 75% 线稿阈值。lab45 的归档和像素分块通过 3600 × 2592 合成输入。lab48 的 600 dpi 整平板候选在 ARMv6 合成链路逐字节核对 107,314,200 字节与 EOF。600 dpi RGB8 整幅的实体 USB 和 eSCL 图像均通过源字节、行列和释放核对。1200 dpi 固定 Gray8 一英寸选区在同引导和同设备资格回执下取得 1200 × 1200 PGM，像素、源布局及释放独立复核。lab60 的真实 scanimage 也取得 1200 × 1200，逐样本与两阶段 USB 证据核对。[1200 dpi SANE 实机](../reimplementation/linux-sane-backend/1200-ROI.md#pi-armv6-实体-scanimage-验收)SANE 75／150 dpi 预览及 Gray8／RGB8 亮度在 Pi 通过真实客户端合成像素核验。600 dpi 整幅 Gray8／线稿候选在 Bookworm 的 C SANE 与模拟 USB 路径通过图像逐字节校验、RELEASE 和关闭。lab58 实体 Gray8 和线稿整幅经 eSCL 分别完成 5072 × 7013，核对原始数据和全部 35,569,936 个灰度样本，以及线稿的 1 位 PNG 与阈值 128。[灰度及线稿候选](../reimplementation/linux-full-platen-600/GRAY.md)[SANE 验收](../reimplementation/linux-sane-backend/REPORT.md) 1200 dpi Gray8 右缘纵带通过 ARMv6 隔离 scanimage，1200 × 14,028 的全部像素与模拟 USB 数据独立核对。ARM64 和 Pi ARMv6 已验证 SANE 在末次像素交付后释放匿名暂存，保留实际图像参数及 EOF；客户端取消后续读取也会释放未读图像，[回放](../reimplementation/linux-sane-backend/REPORT.md#客户端取消读取时丢弃未读图像)。lab78 包内工作进程与 SANE 库分别通过隔离回放：收到交付取消时不再发送剩余像素，SANE 不发布不完整的帧。[交付取消](../reimplementation/linux-sane-backend/REPORT.md#usb-已释放后的交付取消)[暂存回收](../reimplementation/linux-sane-backend/REPORT.md#最后像素交付后立即释放暂存)。[SANE 纵带验证](../reimplementation/scan-config/GRAY-1200-STRIP.md#隔离-sane-客户端) | 1200 dpi 的更大扫描范围和彩色、线稿模式、其他选区与图像处理、预览、更多容器的实机验证。物理位置、缩放、颜色及重复性待量测 |
| S06 | TWAIN数据源及会话接口 | 独立 C 会话、可配置 DPI/BW-Gray-RGB/亮度/ROI、六单位、USBSCAN/ASP 绑定及 NATIVE/FILE/MEMORY。x86 与 x64 WinPE 官方 DSM 已通过四种像素类型的合成传输及每架构 20 页的原生句柄检查。新版实扫介质已在模型中核对 USBScan 绑定前后和 BMP 回执 | 完整 Windows 安装和实际 USB 图像、其余能力/默认值/状态、palette/高 DPI 和不等轴成图、CRT locale 变体、完整传输/界面、多个设备、并发及恢复 |
| S07 | WIA设备属性、回调、COM边界 | 独立属性/WIASERVC、COM、树/项属性、STI端口、平板采集/回调、写属性/删除等已接线；96流场景/46合成图像、当前源码Pi32位和包内源码复建已有证据。WIA 非对称 DPI 的 BMP、旋转 RAW 和源图覆盖失败通过合成及 ARMv6 验证。平板 BMP／RAW 枚举、属性联动及协商后采集通过合成 COM 验证。RAW BGR 原生 WIA 2 来宾探针和证据核验已装入 ISO，导出链通过模型。[WIA 采集与协商](../reimplementation/wia-acquire/REPORT.md)。独立HPImgFlt系统属性/流、RAW、预览及原四导出已实现并交叉构建，[滤镜证据](../reimplementation/image-filter-win32/REPORT.md)。滤镜核心在 x86 和 x64 WinPE 经系统 GDI+ 逐像素核对亮度、对比度、裁剪和旋转，[原生验收](../reimplementation/image-filter-core/REPORT.md)。独立 RAW 滤镜支持 RGB／BGR、8 位灰度和 1 位线稿，保留行序与两轴 DPI。彩色、灰度和线稿通过双架构 WinPE 的系统 GDI+ 核验，灰度和线稿另通过采集器格式对照及 Pi ARMv6 回归。独立 BMP 滤镜保留 BGR24、Gray8 和一位线稿、调色板、行序与两轴密度，28 份采集器 BMP 完成头部对照，三个 BMP 位深均通过双架构 WinPE 像素验收。0.2.0.1 候选将滤镜接入 x86/x64 INF 和签名介质，新 INF 通过 WinPE 原生 InfVerif，[RAW 滤镜](../reimplementation/image-filter-win32/REPORT.md) | Windows真实端口/服务/事件/安装、WIA桥接、真实图像及完整 WIA 滤镜处理链、Windows WIA 服务下的 RAW 应用枚举、属性联动和实扫、Feeder/Film/多页/存储、非对称 DPI 实扫、WIA1、完整取消/恢复/并发及剩余包功能；不关闭 |
| S08 | eSCL/Bonjour共享 | Mac 图像捕捉已从 Pi 独立后端保存 150 dpi 和 300 dpi A4 实扫彩色 JPEG。Pi 本地 eSCL 已通过 150 dpi A4 灰度、彩色、1 位线稿 PNG 和 PDF，以及 300 dpi A4 彩色实体传输。75 dpi Gray8 整幅及 600 dpi RGB8 选区通过 Pi 实体 USB 和 eSCL PNG 像素核验。600 dpi 默认整幅超过预算时不启动采集。ARMv6 的 lineart7 隔离验收核对了精确长度和像素，并确认五种不完整输入返回空的 HTTP 503。真实候选 SANE 与 lineart7 还从合成输入完整交付一份 600 dpi 整幅 PNG，解码后的 107,314,200 个像素字节与源摘要一致。lab56 整平板与 lineart9 实体交付 5072 × 7013 彩色 PNG，106,709,808 个 RGB 字节与原始 USB 数据一致，RELEASE 和关闭通过。初次 lineart9 取图缺少终态。lineart10 实体复验确认 133 秒时同一作业仍 Processing，完整 HTTP 200 后为 Completed／1 张，像素、释放及回退均核对。[状态复验](../reimplementation/linux-airsane-service/JOB-RETENTION.md#600-dpi-整幅实体复验)。lab61／lineart11 的显式 1200 dpi Gray8 固定选区真实 eSCL 完成 1200 × 1200 和 1,440,000 个匹配像素，默认能力表最高 600 dpi；已核对两阶段回执与回退。[1200 dpi 实机](../reimplementation/linux-airsane-service/FIXED-1200.md#pi-上的-1200-dpi-固定选区实机-escl)[整幅实体回执](../reimplementation/linux-full-platen-600/REPORT.md#实体-600-dpi-rgb8-经-escl-完整交付)。lineart12 经 ARMv6 隔离 eSCL 交付 1200 dpi Gray8 右缘纵带，验证 16,833,600 个模拟像素、密度及终态。[纵带 eSCL](../reimplementation/linux-airsane-service/GRAY-STRIP.md)。lineart13 经 ARMv6 隔离 eSCL 核对 1200 dpi RGB8 底缘横带，完整交付 10,200 × 1,200 PNG、密度和全部 36,720,000 个模拟颜色字节。[横带 eSCL](../reimplementation/linux-airsane-service/RGB-BOTTOM-STRIP.md) | lineart10 的实体长作业取消，75 和 600 dpi 的 Mac 客户端实扫、更多客户端、格式及长期服务验收，1200 dpi 库的更大区域、其他模式与客户端能力协商 |

## 已开始实现的支持逻辑

| ID | 范围/主要材料 | 当前独立程度与证据 | 待完成的验收 |
|---|---|---|---|
| L01 | Ltwvc15u LoadLibraries/GetLoadedLibraries | 已核对 38 库、1603 绑定及三个 x86 生命周期入口，主机和 Pi 的控制核心通过回归。x86 WinPE 用合成 DLL 验证实际装载、名称和序号、重复请求及报告掩码 | 原版 SDK 的运行差分、x64 ABI、并发及完整 SDK 全局交互 |
| L02 | UnloadLibraries与全局生命周期 | Python 与 C 覆盖 38 组计数、1595 个清零槽、8 个保留槽和句柄时序。x86 WinPE 用合成 DLL 验证重复释放、选定模块的实际 OS 引用及向量临时对象生命周期 | 原版 SDK 的卸载差分、x64 ABI、并发、SEH 及完整全局清理 |
| L03 | LEADTOOLS图像、文件格式及其他SDK函数 | 1603项绑定只是接口索引，**函数算法未复刻** | 逐组还原契约并采用独立实现或许可合适的开源替代，验证输出和错误 |
| L04 | 包外SDK依赖 | 38个被引用DLL中16个在当前提取包内，22个未找到 | 单列缺失材料/可选能力；不把引用名称当成已有实现 |
| W01 | WDF版本号、驱动名、目录/文件路径构造 | 独立 Python 与 C 实现，x86/x64 WinPE 调用实际 Win32 目录 API 并检查容量边界，两架构探针均返回 0。[原生验收](../reimplementation/wdf-native/REPORT.md) | 原厂运行差分、无效指针、SEH 及 cookie 边界待单独验证 |
| W02 | INF、SetupAPI、框架安装/升级/卸载 | x86/x64 WinPE 通过 EWS 的 KMDF 门槛、同版本复用、`MI_01` 选择及原版包暂存回滚。x86 用 `DiInstallDevice` 将独立包绑定到临时根设备，读取发布 INF 与服务，移除节点和驱动包后记录服务待清理。x64 拒绝暂存无 CAT 候选。x86 与带测试签名的 19041 x64 候选均在 WinPE 的虚拟 USB 子接口上启动。五套签名介质已核对。[虚拟 USB 验收](../reimplementation/ews-usb-fixture/REPORT.md) · [x86 绑定和卸载](../reimplementation/wdf-native/REPORT.md#x86-winpe-设备绑定与卸载探针) · [驱动存储验收](../reimplementation/wdf-native/REPORT.md#驱动存储暂存与回滚) | 独立包原生目录生成与签名、旧系统原生验证、实体设备绑定和启动、完整 Windows 的卸载与重启后服务清理 |

## UI、共享代码及整体交付

| ID | 范围 | 当前状态 | 待完成的验收 |
|---|---|---|---|
| G01 | EcoSMART、属性页、状态中心及本地化资源 | 新增消息/管道、参数/租约队列/接收线程，以及[控制器、耗材历史、设置写回、独立英文文本窗口和应用入口](../reimplementation/status-controller/REPORT.md)；新增[EWS显式绑定与初始查询历史写回](../reimplementation/status-ews/REPORT.md)，Windows仅交叉编译；[监视器身份帧/晚连接](../reimplementation/language-monitor-context/REPORT.md)及[自动启动器](../reimplementation/language-monitor-launch/REPORT.md)已有模型接线 | 原图文/本地化及全部按钮动作、原EWS内核/用户库ABI和网络/SCSI分支（本地USB默认用户态通道已接线）、原C++ ABI/控制总线、启动器真实会话/桌面联调、可访问性/视觉与Windows真实集成；完整条目仍开放 |
| G02 | 家族共享传真/网络等模块 | 纳入全包分析，但M1136没有相应硬件能力 | 软件契约/离线模拟另验；不能据共享代码宣传M1136支持传真/Wi-Fi/ADF |
| G03 | x86/x64等变体 | 71代码组已静态导出；已实现部分参考Windows x86及Linux x86-64静态材料，在Mac arm64验证Python逻辑；新增[EWS内核Win7/10两架构构建与结构核对](../reimplementation/ews-kernel-legacy/REPORT.md)，仍未加载 | 逐变体语义/布局对照，不能默认x86模型即验证x64 ABI |
| G04 | 独立发行物、许可证及签名 | 新代码与原厂材料分离，JBIG移植保留GPL全文；新增仅装载生命周期的x86合成测试ZIP，含对应源码/构建记录/GPL，独立源码重建40个PE一致；新增[EWS九项纯源码包及五目标SYS/INF复建一致](../reimplementation/ews-kernel-legacy/REPORT.md)，没有Microsoft/原厂材料或凭据；Linux lab38 原生两次重建一致。lab44 已在真实 Pi 跨重启启动独立 CUPS 和 AirSane，Mac IPP 和重启后实扫通过，原队列及 AirSane 单元文件已恢复。[Linux 安装候选](../reimplementation/linux-deb/REPORT.md#lab38-原生重建与维护窗口)。Pi lab80 原生重建逐字节一致，lab80／lineart11 验收归档包括对应源码和已测试的回退包；旧 AirSane 切换检查所需 `iproute2` 已声明并通过隔离缺包对照，解包校验九项通过。[Pi 验收归档](../reimplementation/linux-deb/REPORT.md#当前-pi-验收组合) | lab74 归档只读审计在 Mac 和 Pi 的结果一致；审计列出包级版权文件和逐文件标记缺口，但未认定可公开发行。[归档审计](../reimplementation/linux-deb/LICENSES.md#lab74-offline-release-readback)。继续核对 Linux 完整发行和依赖许可。lab40 成对卸载已在 Pi 隔离根验证；测试包不是整个驱动，不将原厂材料重新授权 |
| G05 | Pi长期稳定性/重启恢复/备份 | 历史候选已通过独立服务重启后实扫、同窗口扫描／打印／扫描及超过五小时自然空闲后的首次扫描。lab80 的成对回退已通过隔离包管理检查。 | 仍需当前候选实机的恢复、持续使用与现场回退证据；历史实机和隔离检查不能替代当前验收。 |

G04 的历史 lab56 Pi 验收包包含 lab56、可选整平板构建、两份对应源码及 lineart9。两种驱动均通过成对 ARMv6 隔离升级、回退和卸载，源码与实际安装内容已逐项核对。Pi 用 lineart9 包内上游源码及补丁构建，按原始时间重放后得到逐字节一致的历史 Debian 包。新版入口在原生 Pi 的两个不同目录从源码构建出逐字节相同的 Debian 包，安装及色调回归通过。驱动的整体许可及源文件的许可记录仍待核对。[验收包与回执](../reimplementation/linux-deb/REPORT.md#当前-pi-验收组合) · [历史包重建](../reimplementation/linux-airsane-service/TONE.md#pi-armv6-安装包与网络后端) · [可复现包](../reimplementation/linux-airsane-service/REPRODUCIBLE.md#pi-原生可复现包) · [源码与许可清单](../reimplementation/linux-deb/LICENSES.md)

## 当前可运行成果

新增[第二次获准Pi构建/fake验证](../reimplementation/print-usb/pi-build/20261113-053622-014930/REPORT.md)：修订包在新私有目录构建，64个fake C场景、56,455字节内存比较及3项fake CLI检查在ARMv6/32位通过；真实USB后端已编译/链接系统libusb，并通过ELF/20个导入符号检查，但未执行。现有服务状态一致，无安装、USB、打印或用户文档使用；前次失败和Mac修复回归保留。本次不把Mac全套Python/sanitizer计为Pi通过。只关闭构建/fake阻塞，P04/U01和其他B门槛仍未关闭，C/D未授权。

后续[Pi只读预检](../reimplementation/print-usb/preflight/20261110-162850-001437/REPORT.md)已获明确授权并完成：ARMv6/32位、实际kernel6.12.109、GCC/libusb1.0.26开发环境、头文件/20个函数符号和缓存PRINT配置已核对。没有部署/构建/USB打开；全局持有者可见性不足、扫描状态未知。只关闭此次预检动作，不关闭P04/U01或Pi实机验收，也不改变此前1028项离线测试的性质。

新代码：[`../../driver_reimplementation/`](../../driver_reimplementation/README.md)。最新[Linux PRINT原生输出阶段](../reimplementation/print-usb/REPORT.md)：**1028项（1016+12）Python测试通过**，12项新增隔离通过；64个C场景分别通过普通/ASan+UBSan，56,455字节整页作业逐字节进入fake bulk。实际API绑定及独立CLI已写出，但所有测试仅链接fake符号，没有真实libusb/内核运行或设备访问。151份旧源码保持不变；P04/U01未关闭。

此前[PGM输入/离线导出阶段](../reimplementation/print-input/REPORT.md)：**1016项（978+38）通过**，38项隔离通过（37项无原生依赖）。严格真实文件→Gray8→JBIG→完整作业已有CLI，保留原文件、PBM、作业与manifest；公开样图显式Gray8副本及整页文件经参考编码/解码对照。147份旧源码、62份原始证据及历史JSON未改。无新native/sanitizer构建、设备访问或Pi验收。

此前[即时ATMOVE阶段](../reimplementation/print-atmove/REPORT.md)：**978项（961+17）通过**。MX=16即时模板移动已实现并接入渲染/作业；109组图像和3份混合codec作业对照、实际移动见证及整页回解通过。参考JBIG-KIT的y-2边界修正与旧失败保留；非Windows启发式/延迟策略等价。

此前[Gray8渲染阶段](../reimplementation/print-render/REPORT.md)：**961项（938+23）通过**，23项隔离通过（20项无原生依赖）。328组与另写C模型相同，整页合成灰度→二值→JBIG→作业回解通过；灰度量化有损，原图/padding保留。模型不是厂商渲染器；该阶段发现派生MX=16，当时尚缺ATMOVE（后续即时ATMOVE阶段已补上）。135旧源码不变，62原始证据/21历史JSON核验，无设备访问。

此前[两行TP与完整离线作业阶段](../reimplementation/print-job/REPORT.md)：**938项（913+25）通过**，新增25项隔离通过，18项无原生依赖；283组TP、51份完整作业对照与整页尺寸两页回解通过。130旧源码未改，62原始证据/20历史JSON核验；新参考C/C++普通/ASan+UBSan构建，不覆盖Python/Windows/设备。仍缺完整渲染/参数语义与真实USB后端，没有独立实机接受证明。

此前[JBIG压缩阶段](../reimplementation/jbig-core/REPORT.md)：**913项（895+18）通过**，新增18项隔离通过，含13项无原生依赖。332组有效图像与公开编码器逐字节一致并解码还原，T.82固定向量及全页尺寸合成栅格通过；Mac编码约6.1秒。123旧源码全部未改，62原始证据/19历史JSON核对；新参考C普通/ASan+UBSan与上游自测构建，sanitizer仅覆盖20组参考C图像，不覆盖Python/Windows/设备。P01获得有效压缩功能，但实际配置、完整渲染/作业、Pi/Windows验收仍未关闭。

此前[打印二进制封装阶段](../reimplementation/print-wire/REPORT.md)：**895项（867+28）通过**，新增28项隔离通过，公开HPLIP函数909组字节对照一致。该阶段只增加P01/P02的封装，未实现压缩；119旧源码全部未改，62原始证据/18历史JSON核对；当时新编译普通公开参考程序，无新sanitizer构建。

此前[进程中断边界阶段](../reimplementation/process-boundary/REPORT.md)：**867项（859+8）通过**，39项进程测试隔离通过。原版5个断言失败复现后修正未知消耗性读取、close尝试标记窗口和select后期限；仅代理显式修订，worker/读取协调/日志/C不变。没有新增生产launcher、Linux设备入口或设备访问。

此前[独立进程provider接线阶段](../reimplementation/process-provider/REPORT.md)：**Python859项（828+31）通过**。真实exec/管道/仅worker持有匿名映射，固定合成身份，经原读取协调层保存私有文件。31项隔离通过，首轮控制字节计入原请求的问题已修复并保留失败。111旧源码/62原始证据/16历史JSON未改；无新native/sanitizer构建。VMA引用和延迟fput使子进程退出不等于内核reader注销；安全launcher、真实Linux source/身份监测仍未完成。

此前[匿名映射/worker生命周期阶段](../reimplementation/mapped-owner/REPORT.md)：**Python828项（820+8）通过**。8集成方法组织24原生场景，真实匿名mmap、子进程、只读父映射和waitpid/借用屏障；新普通24项、ASan+UBSan 23项通过，只读页故意崩溃仅普通构建。106份旧源码/62原始证据/15历史JSON未改。尚未接入读取器，不证明内核usbmon/USB完成或全局资源归零。

此前[读取协调阶段](../reimplementation/usbmon-reader/REPORT.md)：**Python820项（776+44）通过**。显式generic ioctl编解码与注入式MFETCH/选择读取/文件checkpoint/显式flush已接通，仍无Linux设备provider、共享映射所有权或现场身份验证。新C探针不是ARM32运行证明。旧writer增加两次目录同步，有基线与哈希；其他98份既有源码未改。62原始证据/14历史JSON未改，6条修订链核验，首41项及新增3项失败反例保留。

此前[私有证据/采集边界阶段](../reimplementation/capture-io/REPORT.md)：**Python776项（719+57）通过**，其中57项隔离运行通过。真实本机0700目录/0600文件、短写/ENOSPC注入/同步失败/中断、子进程SIGKILL、未知open/close均有测试；不可变ring与所给身份观察接入原筛选核心。没有真正Linux读取/监测器，不能以本地批次确认代替MFLUSH；始终不证明capture_complete。62份原始证据、92份旧源码/工具/基线、13份历史验证JSON未变；本轮没有原生或sanitizer新构建。

此前usbmon离线阶段：**Python719项（663+56）通过**；新Mac64位usbmon布局探针通过。原10个C模拟ABI/20个异步/15个内存ABI/22个owner场景用哈希核对后的普通/ASan+UBSan/TSan产物重跑，本轮没有新sanitizer构建。资源及数据仍为合成，新C使用真实libusb头文件但未链接/执行libusb库，没有live USB后端或新增设备操作。检查器未覆盖实际libusb/内核及整个CPython/ctypes进程。本轮62份原始证据、86份此前源码/工具/基线及12份历史验证JSON未变，5条既有修订链核验。新报告保留首轮52项中的4个断言失败及相同测试方法的旧快照预期失败；旧660/661中间结果与3+2项预期失败亦保留。C注册表/代码pin、票据接线和真实SIGINT收尾已验证，不代表整个生产USB生命周期完成。故障注入的一份未知对象有意保留到测试进程退出；捕获方案尚未授权/执行。

详细结果：[第一批支持核心](../reimplementation/FIRST-CORES-20261104.md)、[扫描字节层](../reimplementation/scan-core-20261104/REPORT.md)、[像素行重组](../reimplementation/scan-rows/REPORT.md)、[事务与资源确认](../reimplementation/scan-session/REPORT.md)、[抽象传输与本地租约](../reimplementation/scan-transport/REPORT.md)、[受限同步桥接](../reimplementation/scan-bridge/REPORT.md)、[主机完成确认](../reimplementation/scan-completion/REPORT.md)、[原生所有权验证](../reimplementation/native-owner/REPORT.md)、[跨语言适配](../reimplementation/native-adapter/REPORT.md)、[USB契约与包边界](../reimplementation/usb-contract/REPORT.md)、[异步模拟ABI接线](../reimplementation/usb-sim-adapter/REPORT.md)、[异步票据/通道/扫描桥接](../reimplementation/usb-bridge/REPORT.md)、[选择性usbmon记录/离线配对](../reimplementation/usbmon-offline/REPORT.md)。目前没有任何“整个打印核心/整个扫描核心已独立完成”的验收项。
