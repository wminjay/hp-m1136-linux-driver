# 独立 PRINT/EWS 管理读取已在 Pi 跑通

## 纸盒详情和独立管理回执重放

`m1136-management --media-details` 向既有 `/DevMgmt/MediaHandlingDyn.xml` 端点发送一条固定 GET。默认进纸盒、出纸口及各纸盒的介质类别和尺寸保留设备原值。缺失字段为 `null`，重复字段或嵌套标量保留解析诊断。原 `--media-handling` 保留纸盒和附件输出。历史实机 HTTP 200 回包重算为 Tray1、OutputBin1、`plain` 和 `iso_a4_210x297mm`。[原始回包重放](../../../toolchain/windows-driver-lab/management-media-details.avoOhW/archive-replay.json)

独立回执核验逐字检查所有固定 PJL 与 EWS 请求，从原生 IN 回包重算每项完成的查询，再和子进程事件及最终值核对。等长请求篡改、重封的错误结果和部分完成记录里的错误值都被拒绝。默认五查询及三个历史 EWS 实机回执通过复验。维护入口与管理子进程共用原 USB 租约，服务只在同一空租约和已核验本地关闭后恢复。[核验器](../../../tools/management_verify.py) · [回归](../../../test_management_evidence_replay.py)

Pi ARMv6 的普通用户构建通过 123 项固定 USB 及 7 项 usblp 替身场景和 50 项 Python 回归。旧构建脚本的测试输出预期及缺失模块已修正。新计划只列一条 147 字节 GET，在无设备访问的模式下验证计划，并在相同的候选模块重放上述 1515 字节实体 HTTP 回复。当前 USB 地址仍为 5，原扫描租约保留，CUPS 仍暂停。候选尚未安装或实体执行。[ARMv6 构建及回放](preparation/20261201-011902-a404a2/management-media-review.json) · [隔离封存加载](../../../toolchain/windows-driver-lab/management-media-details.avoOhW/sealed-loader-replay.json)

## lab56 产品配置和总印次的实体 USB 验收

2026-11-30（太平洋时间），在 Pi ARMv6 上从校验过的 lab56 安装包解出管理入口。以普通用户在同一个服务暂停窗口执行两项只读查询，每项发送一次固定 EWS GET。独立核验确认实际请求逐字节正确、进程退出码为 0、原始 HTTP 回包重新解析一致、接口成功释放，且无标准错误。序列号等原始标识保留在 Pi 私有目录。

| 端点 | 请求／回包字节 | 设备回复 | 独立核验清单 SHA-256 |
| --- | ---: | --- | --- |
| `ProductConfigDyn.xml` | 147／5196 | HTTP 200，型号、产品编号、序列号和服务 ID 均有值 | `9a4ab786417b2c30b0f9e5592f3efb4b7b53434b8e3eefb2ef5ca677b7208986` |
| `ProductUsageDyn.xml` | 146／2203 | HTTP 200，总印次 5789 | `299755aeb82234eb6324c1afbdd122c6d344cb6956385c95872a89678a7aebb7` |

初次普通用户解包得到属主为 jamie、权限为 0555 的原生库，加载器在打开 USB 前拒绝，传输计数仍为 8139。恢复原队列后改为由 root 解包，以安装态的 root:root／0555 核对库及摘要，并在下一窗口前先验证普通用户能加载该库。成功窗口的 USB 传输计数从 8139 到 8150。窗口结束后，原 CUPS 三个单元全部恢复，`HP_M1136` 空闲并接收作业，USB 租约为原 inode 且为空，lab33 和 lineart5 仍为已安装版本。两项管理读取用纸 0 张。[查询摘要](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/physical-ews-receipt/pi-window.txt) · [恢复后检查](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/physical-ews-receipt/pi-window-postcheck.txt)

## EWS 产品配置的设备标识

`m1136-management --product-config` 在 EWS 接口发送一条固定的 `GET /DevMgmt/ProductConfigDyn.xml`。结果保留 `ProductInformation` 中的 `MakeAndModel`、`SerialNumber`、`ProductNumber` 和 `ServiceID`。缺失或空字段为 `null`，重复字段产生解析诊断。其他组、同名的其他命名空间及未知字段留在原始响应中。HTTP 错误保留状态码。[协议实现](../../../driver_reimplementation/management_protocol.py) · [Linux 管理入口](../../../tools/management_once.py)

8854 字节的 M1136 实机发现回包登记该端点及 2009/03/16 修订。原 x86 `mvhlewsi.dll` 的 `GetPrinterInformationA`（`0x100127c0`）经 `GetPage` 调用 `GetResource`（`0x1000d3c0`）发送 GET，解析函数 `0x10006cc0` 读取上述四项。x64 `GetPrinterInformationA`（`0x180016110`）使用同一路径。HP 也以该端点验证 USB 连接设备的 Web Jetadmin 读取。[实机发现归档](../../../toolchain/windows-driver-lab/pi-ews-live.Lp2sC5/raw-and-receipts.tar.gz) · [HP Web Jetadmin 文档](https://kaas.hpcloud.hp.com/pdf-public/pdf_2788027_en-US-1.pdf#page=17)

本机通过 61 项管理与设备协议回归。覆盖单次固定 GET、拆分 HTTP/XML、4 个标识字段、原始回执和接口释放，以及 HTTP 404 与畸形 XML。六种既有查询计划逐字节一致。实体回包见下方的 lab56 验收。

## EWS 打印总印次

`m1136-management --product-usage` 在 EWS 接口发送一条固定的 `GET /DevMgmt/ProductUsageDyn.xml`。M1136 实机发现清单登记 2007/12/11 修订，原 x86 与 x64 `HPM1210SU.DLL` 通过 `GetPage` 读取同一路径，并提取 `PrinterSubunit/dd:TotalImpressions`。当前实现仅读取该字段，保留设备文本及原始 HTTP 响应。明确的十进制零按零报告，缺失与非数值报告分别保留其缺失状态或原文。重复或嵌套计数器返回解析诊断。[实机发现归档](../../../toolchain/windows-driver-lab/pi-ews-live.Lp2sC5/raw-and-receipts.tar.gz) · [协议实现](../../../driver_reimplementation/management_protocol.py)

本机通过 63 项管理与设备协议回归，覆盖唯一 GET、一致的原生回执及接口释放、其它子单元忽略、空值、未知字符串、歧义以及 HTTP 404。实体回包见下方的 lab56 验收。

Pi ARMv6 在隔离 Python 进程通过其中 57 项运行、驱动协议和设备协议测试。两个新 CLI 选项在库路径不存在时仍正确返回计划，未生成采集目录。USB 传输计数前后均为 86。[ARMv6 管理核验](../../../toolchain/windows-driver-lab/pi-ews-management.aOKczZ/pi-ews-verified.txt)

在 Pi 上直接解包运行 lab56 的管理入口。两份预览分别列出 EWS 通道上的一条 147 和 146 字节 GET，无重发，未创建采集目录，缓存传输计数仍为 86。独立回执校验现逐字节检查这两个固定请求。将产品配置的请求换成等长的产品状态 GET，即使模拟设备成功回复且已释放，校验仍会拒绝。67 项管理、设备协议及原生封装回归通过。[lab56 包内入口预览](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/pi-lab56-ews-plan.txt) · [独立核验器](../../../tools/management_verify.py)

备用的只读回执工具已在 Pi 验证文件摘要和入口。它读取普通用户采集的退出码、标准输出、标准错误与原始回执，检查请求及接口释放，然后使用解包驱动从原始响应重新解析。两个模拟采集均得到完整释放和匹配结果。产品配置摘要仅列字段名，原始标识留在私有回执。[本机回放](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/physical-ews-receipt/local-rehearsal.txt) · [Pi 暂存回执](../../../toolchain/windows-driver-lab/pi-lab56-portable.9eIebL/physical-ews-receipt/pi-readback.txt)

实体比较可在同一空闲窗口和相同 USB 地址下，先执行一次 `m1136-management --product-usage --address <current> --output <new-private-ews-dir> --execute`，再执行一次默认管理计划 `m1136-management --address <current> --output <new-private-pjl-dir> --execute` 取得其中的 PJL PAGECOUNT。保留两个输出、进程退出状态、接口释放回执以及前后队列和共享 USB 占用。按 `PRODUCT_USAGE.response` 与 `PAGECOUNT.response` 独立重算两个结果，记录是否相等及有效值之差。一次空闲窗口内的相等读数只证明当次观察一致，缺失、诊断和不相等均原样记录。

## Linux 单次打印机状态查询

`m1136-management --printer-status` 在 PRINT 接口发送一次固定的 `@PJL INFO STATUS`。结果保留设备的 `CODE`、`ONLINE` 和本地化 `DISPLAY`。同批收到的完整 `USTATUS DEVICE` 和 `USTATUS TIMED` 按到达顺序列出来源、代码和在线值，完整字节保存在 `STATUS.response`。异步通知不能完成查询。相同的 INFO 回复计入 `matching_replies`，字段有冲突时拒绝。PJL 未提供请求编号，`reply_match=header-only` 表明匹配依据和新鲜性限制。[协议解析](../../../driver_reimplementation/management_protocol.py) · [Linux 管理入口](../../../tools/management_once.py)

`original_monitor_status` 报告原语言监视器默认机型表、通用表和区间对应的严重度及掩码。12 个表项与原 x64 `HPM1210LM.dll` 在 RVA `0x51670`、`0x54b50` 的字节核对一致，区间采用已有两架构分析。实机保存的 `10407` 在该映射中未知，仍报告 `ONLINE=TRUE` 和原始显示内容。已知 `10001` 的掩码也是零，可通过 `mapped` 区分。该映射仅供诊断。默认五项查询的值结构和打印准备状态判断保持兼容。[原监视器分析](../language-monitor-replies/REPORT.md)

本机逐项核对了 65,536 个低位代码和 4,096 个 32 位代码，与同一默认机型表下的原生参考映射一致。合成入口验证一次写入、分段读、异步通知分离和 USB 关闭回执。历史实机 `STATUS.response` 在本机成功回放。新选项尚待实体 USB 和目标 Linux 安装包验收。

## lab30 管理占用的重连恢复

`sudo m1136-usb-recover --check-management` 检查待恢复的管理占用，`sudo m1136-usb-recover --restore-management` 在通过检查后清除该占用。管理入口在每次查询前刷新持久占用的时间。恢复工具在同一锁 inode 上检查 `management` 标记和最后修改时间，要求之后的 USB 断开与重新枚举记录均匹配本机打印机，且当前设备节点没有打开者。仅有开机枚举、旧重连、其他操作的标记或仍被持有的锁均被拒绝。恢复过程不控制服务，也不重新提交失败查询。[恢复工具](../../../tools/scan_recover_reconnect.py) · [管理入口](../../../driver_reimplementation/management_run.py)

66 项本地回归通过。Pi 使用当前内核日志里的实物重连记录测试隔离锁。新写入的标记拒绝使用旧重连。将隔离标记的时间模拟为早于重连后，只读检查保留标记，恢复在同一 inode 清空标记。生产共享锁、队列、打印回执和服务调用 ID 的快照一致，全程未打开 USB 接口。[Pi 隔离验证](../../../toolchain/windows-driver-lab/pi-management-reconnect.cOTVb9/pi-probe.txt)

Pi 已安装 lab30。部署通过文件校验、既有管理计划比较和独立服务状态核验。安装后的恢复入口也确认当前生产共享锁没有待恢复标记。[部署回执](../../../toolchain/windows-driver-lab/pi-management-reconnect.cOTVb9/pi-deploy.txt) · [ARM 安装包](../../../toolchain/windows-driver-lab/pi-management-reconnect.cOTVb9/m1136-independent_0.1.0~lab30_armhf.deb) · [对应源码](../../../toolchain/windows-driver-lab/pi-management-reconnect.cOTVb9/m1136-independent_0.1.0~lab30_source.tar.gz)

## lab29 管理查询的 USB 占用清理

管理入口先保留输出目录与记录，再在第一次申请 USB 接口前持久化 `management` 占用。查询失败后，只有已开始的查询均已接收完整回复、且接口关闭与释放都已确认时才清除占用。申请接口失败且原生返回已确认清理也可解除占用。短写、回复未完成和释放未确认继续保留占用，后续任务不会自动重发。[管理流程](../../../driver_reimplementation/management_run.py)

Mac 通过 69 项回归。Pi 在隔离目录运行两个实际 ARM 安装包的管理入口，并以已存在输出目录触发拒绝。lab28 在申请 USB 接口前留下 11 字节占用，lab29 的隔离锁为零字节。两次均在打开 USB 前退出，实际服务、队列、共享锁和打印回执前后一致。[Pi 隔离验证](../../../toolchain/windows-driver-lab/pi-management-settlement.Tx4FR9/pi-probe.txt) · [Pi 构建](../../../toolchain/windows-driver-lab/pi-management-settlement.Tx4FR9/pi-build.txt)

Pi 已安装 lab29。旧管理计划保持一致，已安装模块通过扫描仪状态的实机响应回放。CUPS 队列空闲，两项独立服务调用与共享 USB 占用核对一致。本轮没有运行实体查询、打印或扫描。[部署回执](../../../toolchain/windows-driver-lab/pi-management-settlement.Tx4FR9/pi-deploy.txt) · [ARM 安装包](../../../toolchain/windows-driver-lab/pi-management-settlement.Tx4FR9/m1136-independent_0.1.0~lab29_armhf.deb) · [对应源码](../../../toolchain/windows-driver-lab/pi-management-settlement.Tx4FR9/m1136-independent_0.1.0~lab29_source.tar.gz)

## lab28 扫描仪状态

新增 `m1136-management --scanner-status`。它使用共享 USB 占用，通过 EWS 接口发送一次固定的 `GET /DevMgmt/ScannerStatusDyn.xml`，保留回复和接口释放回执。Pi 的实际回复为 1047 字节、HTTP 200。响应根元素为 `ScannerStatus`，设备报告 `ScannerState=Idle` 与 `ScannerStateDescription=InputBinEmpty`。最终解析器使用本次保存的实机响应验证这两个字段。设备状态不参与实扫许可判断。[实机请求与释放回执](../../../toolchain/windows-driver-lab/pi-scanner-status.MnN0Ob/pi-receipt.txt) · [原始响应](../../../toolchain/windows-driver-lab/pi-scanner-status.MnN0Ob/SCANNER_STATUS.response)

Mac 通过 69 项管理、设备 USB、打印和协议测试。覆盖项目包括单次固定请求、重复状态字段拒绝、404 和缺失值。实际查询未启动扫描，没有打印输出。[状态解析](../../../device_protocol.py) · [Pi 构建](../../../toolchain/windows-driver-lab/pi-scanner-status.MnN0Ob/pi-build.txt)

Pi 已安装 lab28。与 lab27 相比，包内仅有四个管理及协议模块的文件内容变化。安装后以系统已安装模块验证保存的实机响应，新查询计划只包含一个 EWS 请求，四个旧计划逐字节一致。独立服务的调用 ID、空闲队列、共享占用及原打印记录核对一致。[部署回执](../../../toolchain/windows-driver-lab/pi-scanner-status.MnN0Ob/pi-deploy.txt) · [ARM 安装包](../../../toolchain/windows-driver-lab/pi-scanner-status.MnN0Ob/m1136-independent_0.1.0~lab28_armhf.deb) · [对应源码](../../../toolchain/windows-driver-lab/pi-scanner-status.MnN0Ob/m1136-independent_0.1.0~lab28_source.tar.gz)

## lab27 三个只读端点的实体 USB 验收

Pi 上的 lab27 以普通用户通过 EWS 接口逐一读取三个固定端点，每个端点实际发送一次 GET。全部返回 HTTP 200，原始回复可以按已安装的解析器重算。文件清单、USB IN/OUT 字节和接口释放经独立回执核验。每次查询前后，独立 CUPS、AirSane 和四个旧单元的状态与调用 ID、空闲队列、共享 USB 占用和原打印回执均一致。未发送打印、扫描或设置命令。[端点回执](../../../toolchain/windows-driver-lab/pi-ews-live.Lp2sC5/verified.jsonl) · [私有原始记录](../../../toolchain/windows-driver-lab/pi-ews-live.Lp2sC5/raw-and-receipts.tar.gz)

| 端点 | 原始 HTTP 回复 | 设备报告 |
| --- | ---: | --- |
| `DiscoveryTree.xml` | 8854 字节 | 30 个资源 |
| `ProductStatusDyn.xml` | 2009 字节 | `incorrectCartridge` |
| `MediaHandlingDyn.xml` | 1515 字节 | `Tray1`，附件列表为空 |

`incorrectCartridge` 是设备返回的状态类别，未独立核验墨粉盒状况。发现清单还包括产品配置、打印配置、耗材能力和扫描状态等资源。本次仅记录这些 URI。

## EWS 资源发现

新增 `m1136-management --discovery-tree`，通过设备的 EWS USB 接口发送一次固定的 `GET /DevMgmt/DiscoveryTree.xml`。解析返回的资源和接口清单，按设备报告顺序记录 URI、类型、修订和原始 HTTP 回复。完整 HTTP 404 保留状态码，损坏的 XML 保留诊断，合法空清单返回空列表。报告中的 URI 只作记录，不用于发起其他请求。原来三个管理计划兼容。[HP Web Jetadmin 文档](https://kaas.hpcloud.hp.com/pdf-public/pdf_2788027_en-US-1.pdf) · [DiscoveryTree 公开响应示例](https://github.com/manuc66/node-hp-scan-to/issues/1107) · [协议实现](../../../driver_reimplementation/management_protocol.py)

Mac 通过 70 项管理、设备协议、网络和恢复回归。Pi 的 lab25 ARMHF 安装包为 110422 字节，SHA-256 为 `480f720d7fb778ef268c8ba1dca63cdd5ba92f8c8c4a0e21ae5934542b9e3c6b`。[候选构建](../../../toolchain/windows-driver-lab/pi-discovery-tree.4NB9Do/pi-build.txt) · [对应源码](../../../toolchain/windows-driver-lab/pi-discovery-tree.4NB9Do/m1136-independent_0.1.0~lab25_source.tar.gz)

从安装包解出后，Pi 核对三个现有计划逐字节一致。新选项合成回放分段 HTTP 200 和 404，每次只有一条 EWS 请求，原始回复和本地关闭均保存。Pi 已升级到 lab25，安装后通过只读计划核验，两种 AirSane、原扫描占用、服务和队列一致。实体端点响应待重连，用纸 0 张。[安装包测试](../../../toolchain/windows-driver-lab/pi-discovery-tree.4NB9Do/pi-check.txt) · [系统安装](../../../toolchain/windows-driver-lab/pi-discovery-tree.4NB9Do/pi-install.txt)

## EWS 纸盒和附件

新增 `m1136-management --media-handling`，使用现有 EWS 通道向固定路径 `GET /DevMgmt/MediaHandlingDyn.xml` 发送一次请求。读取设备原始 XML 里的纸盒和附件名称，保留顺序及未知值。合法 XML 中没有附件时返回空列表，HTTP 404 时保留状态码和缺失字段。选项与 `--product-status` 互斥，两个现有计划与 lab21 逐字节一致。[HPLIP 参考实现](../../hplip-status.py) · [管理协议](../../../driver_reimplementation/management_protocol.py)

Mac 通过 56 项回归，覆盖分块回复、未知的纸盒或附件名称、空列表及 HTTP 404。Pi ARMv6 从 lab22 安装包运行计划和合成的分段 HTTP 200、404，核对一次模拟请求、原始回复和本地关闭。计划没有打开 USB 或创建输出目录。实际设备的纸盒和附件回报待重连后验证。[安装包核验](../../../toolchain/windows-driver-lab/pi-media-handling.4w2T8o/pi-package-check.txt)

Pi 已安装 lab22，扫描、默认管理、产品状态和纸盒附件计划均通过安装后检查，原扫描占用及服务状态保持一致。本轮用纸 0 张。[系统安装](../../../toolchain/windows-driver-lab/pi-media-handling.4w2T8o/pi-production-install.txt) · [对应源码](../../../toolchain/windows-driver-lab/pi-media-handling.4w2T8o/m1136-independent_0.1.0~lab22_source.tar.gz)

## EWS 产品状态

新增可选命令 `m1136-management --product-status`。它通过现有 EWS 通道计划一次固定的 `GET /DevMgmt/ProductStatusDyn.xml`，沿用原始请求、响应和 USB 关闭证据。解析器保留设备报告的状态类别、原顺序和未知值。完整的 HTTP 404 返回状态码与空缺的类别字段，完整但无法解析的 200 XML 保留诊断，无后续请求。默认五项管理查询计划与 lab20 逐字节一致。[HPLIP 参考实现](../../hplip-status.py) · [只读请求与解析](../../../driver_reimplementation/management_protocol.py)

Mac 通过 54 项管理、协议及扫描相关回归。Pi ARMv6 从 lab21 的实际安装包解出命令，核对新选项只计划一条 EWS 请求，计划模式不加载原生库、打开设备或创建输出目录。安装包内代码另通过分段的合成 HTTP 200 和 404，只发送一条模拟请求，保留原始回复并关闭模拟通道。实际设备是否支持该端点还需 USB 重连后验证。[安装包检查](../../../toolchain/windows-driver-lab/pi-product-status.qcvlW6/pi-package-check.txt)

Pi 已安装 lab21。默认和产品状态计划通过安装后检查，保持原扫描占用、USB 地址、打印记录和服务状态。本轮用纸 0 张。[系统升级](../../../toolchain/windows-driver-lab/pi-product-status.qcvlW6/pi-production-install.txt) · [对应源码](../../../toolchain/windows-driver-lab/pi-product-status.qcvlW6/m1136-independent_0.1.0~lab21_source.tar.gz)

独立同步 libusb 核心和 Python 入口在真实 M1136 完成五个固定只读查询，使用接口0的OUT01/IN81和接口1的OUT02/IN82，无 HPLIP/HP 运行时依赖。SCAN接口2仅增加固定描述符配置及替身验证；本轮没有扫描图像、打印作业或设置写入。

本次采集到的结果：

| 查询 | 设备回复 |
|---|---|
| POWERSAVETIME | 15 |
| INACTIVEOFFTIME | 0 |
| INFO STATUS | CODE10407，ONLINE=TRUE；DISPLAY原文保留 |
| INFO PAGECOUNT | 5761 |
| 固定耗材GET | HTTP200；黑色K/CC388A，state=ok，brand=clone，报告余量60% |

耗材百分比是设备报告值。未知状态码不猜测含义，brand字段不作为独立耗材鉴真。PJL没有本次请求的唯一关联编号，不承诺通知/回复的全局新鲜性；原字节保留，忽略名称不匹配的完整回复，不用异步USTATUS代替INFO STATUS。

在[成功实机证据](execution/20261126-103232-bcb2e4/assessment.json)中，五次OUT分别46/48/36/39/150字节，六次IN分别33/33/34/72/28/3121字节，全部native返回0。两个context均成功release/close/exit；child/root/SSH实际wait0，四项原active服务恢复active/running。完整19项私有文件、原生返回、子进程stdout与清单摘要一致。主机再次解析全部原回复，值与child结果一致。INACTIVEOFFTIME阶段收到一个额外的完整POWERSAVETIME回复，已原样保留后匹配正确名称；没有把该33字节误认作INACTIVEOFFTIME值。

首次尝试[已知解析失败及恢复记录](execution/20261126-102913-c8bb9b/REPORT.md)完整保留：仅OUT46、IN65，收到中文UTF-8状态通知后严格ASCII解析失败，child wait2，正常USB关闭并恢复服务。修正仅对DISPLAY使用严格UTF-8，其余命令/控制字段保留ASCII；完整通知后半截下一帧等待FF完整后解码。原65字节已纳入回放，后续实测使用新包；旧包与标记不重置。

构建/验证：

- [Pi最终准备](preparation/20261126-103137-cb86f0/ssh.stdout)：ARMv6/32位真实libusb库12500字节，SHA256 `c0d4d3d0b447cbe17b3c65056c4323c57c3ba366631659fdc422f152609c1860`；123个C替身场景和16项Python接线/解析/文件模型通过，plan-only入口未加载真实库。
- [本地回归](validation/20261126-103207-de4b84/result.json)：43项通过，包括旧设备解析、管理解析/流程、实际ctypes边界、优化及ASan+UBSan的123个C场景。
- 随后收紧“open已claim但后续检查失败”的恢复分支，额外要求native release返回成功；5项runner专项通过，含此故障场景。该小改只在本地验证；成功实机记录经[当前验证器再次核对](execution/20261126-103232-bcb2e4/host-verification-current.json)通过，Pi运行时仍使用其准备目录封存的版本。

入口：`tools.management_once` 默认仅输出固定计划；正式执行由新包、已知空闲/暂停/持有者核对、uid1000 child、实际wait、关闭核对及原服务恢复组成。同步libusb timeout不是硬截止；没有任意端点、URL、自动重发、设备reset或detach。原生返回未观察到时保留缓冲，不尝试本地关闭。

本增量只关闭M01/M03/M04/U01中的固定设备管理读链路子门槛。完整状态映射、异步通知/陈旧回复关联、更多模式、控制设置写入、异常/断连/长期恢复和Windows接口仍未验收。整个驱动仍未完成；实扫原稿信息、纸面确认及Windows环境仍待答复。
