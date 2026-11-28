# WIA 写属性、文件项删除与引用边界

2026-11-26。**完整驱动未完成，S07 继续开放。** 已将 `drvWriteItemProperties` 和 `drvDeleteItem` 接入默认 COM provider，消除标准采集顺序中写属性入口始终返回 E_NOTIMPL 的阻塞。本机优化/ASan+UBSan、x86/x64 构建和静态检查通过；最终 Pi 同源检查通过，源码包记录见下文。没有执行 Windows PE、真实文件删除或图像扫描。

新增 [核心](../../../driver_reimplementation/native/wia_item_actions.c)、[接口](../../../driver_reimplementation/native/wia_item_actions.h)、[Windows 适配](../../../driver_reimplementation/native/wia_item_actions_win32.c)及其[声明](../../../driver_reimplementation/native/wia_item_actions_win32.h)。[COM provider](../../../driver_reimplementation/native/wia_com_win32.c)增加状态、两个路由及清理/阻断传播；[树适配器](../../../driver_reimplementation/native/wia_tree_win32.c)复用同一事件通知函数。[属性初始化适配器](../../../driver_reimplementation/native/wia_init_win32.c)修正了直接释放服务返回接口的引用假设。[差异](existing-source-changes.diff)和[当前源码摘要](current-source-pins.json)记录范围。

## 原始依据与实际行为

[original-contract.json](original-contract.json)和[提取脚本](extract_original.py)保存两个原始 DLL 的摘要、15 个函数区间、15 处指令、六项 GUID 与两处 WRAW 标记；其中保留前一阶段依据，并增加本轮方法及事件 helper。没有执行原始二进制。

[x86 写属性入口](x86-7c30-write-properties.asm)及[x64 写属性入口](x64-97c0-write-properties.asm)检查 item、transfer 和 device-error 指针，调用 wiasGetDrvItem、GetDeviceSpecContext，然后清零私有项偏移 x86 24/x64 32 的 32 位字段。新实现保留标志忽略、transfer 只判空不解引用、原错误码及 device-error 保持不变。字段沿用项目历史名称 `initialized`；没有把该名称扩大解释为完整初始化状态机。实际 USB SET 仍由采集核心执行，这个方法本身不提交设备命令。

这条路径对应微软 [标准 minidriver 调用顺序](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/calling-order-for-minidriver-functions)：Lock→WriteItemProperties→AcquireItemData→Unlock。[WriteItemProperties 文档](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamindr_lh/nf-wiamindr_lh-iwiaminidrv-drvwriteitemproperties)规定的成功清零 device-error 与原包行为不同；本轮保留原包的输出规则，不声称通过完整 WIA 认证或 Windows 服务验收。

[x86 删除入口](x86-80a0-delete-item.asm)和[x64 删除入口](x64-9d50-delete-item.asm)读取类别 0x101d；文件类别取私有 context 的 filename 调用 DeleteFileW。原始文件类别 GUID 和 ITEM_DELETED GUID `1d22a559-e14f-11d2-b326-00c04f68ce61` 在两个架构逐字节核对。每次成功类别读取之后，包括非文件类别，都会尝试共用事件 helper；[x86](x86-ace0-notify-item-event.asm)/[x64](x64-db50-notify-item-event.asm)读取完整项名、根 context、设备 ID，再调用 wiasQueueEvent。

删除保留原始可观察规则：类别读取失败传播；已知 context 查找失败被转为 S_OK；DeleteFileW 的 BOOL 和通知失败被忽略；成功 context 的正 HRESULT 可保留；device-error 输出保持不变。S_OK 因此不能单独证明 backing file 被删除。此方法不直接 unlink 项树、不释放服务私有 context、不清空 filename。微软 [删除契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamindr_lh/nf-wiamindr_lh-iwiaminidrv-drvdeleteitem)说明服务负责事先检查根项、目录非空和删除权限；完整服务权限、存储创建/upload 及 Windows 文件生命周期仍未验证。

## 引用与失败处理

微软 [wiasGetDrvItem 文档](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamdef/nf-wiamdef-wiasgetdrvitem)没有明确约定返回值的引用转移；原包和 [Microsoft 示例 helper](https://github.com/microsoft/Windows-driver-samples/blob/main/wia/ProdScan/WiaUtil.cpp)均未直接 Release 该返回值。因此不把“原包未释放”当成已证明泄漏，也不继续假设服务返回的是本方拥有的一次引用。

新的 Windows adapter 在成功取得非空接口后显式 AddRef，核心只消耗这个明确取得的引用。已有属性初始化的 private/derived helper 同样增加显式 AddRef/Release 配对，保留服务本身的返回引用行为。私有 context/filename 仍由服务持有，不由新核心释放。普通测试覆盖接口计数；真实 WIASERVC/apartment/并发与可能由服务自带的引用仍待 Windows 运行验证。

已知 context 失败也结算本方引用。失败 GetDrvItem 却给出非空接口时，不 AddRef/Release 不明输出，保留该指针、阻断 provider 并隔离对象；合成 release 结算未知同样保留，不重试。成功却返回空接口/context 的情况按查找失败处理，替代原始未检查解引用；写属性返回 E_UNEXPECTED，删除沿用查找失败压成 S_OK 的策略。调用串行且不可递归，通知过程中也拒绝重新进入。

这套引用边界是明确的独立实现差异，不能用新分配/引用图证明原包逐调用等价。没有新增自动恢复、重新删除或设备复位。

## 上轮报告更正

上轮报告曾误称现有 RAW 扩展名处理为空字符串。核对 [属性核心](../../../driver_reimplementation/native/wia_properties.c)后确认实际保留原包的 `RAW` 字符串。本轮已修正[上轮报告](../wia-output/REPORT.md)，其[更正前副本](previous-report-before-raw-extension-correction.md)保留在本阶段。[更正记录](report-correction.json)保存前后报告和对应产品源码摘要，产品的原始扩展名行为没有改写。

微软 [RAW 传输契约](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/raw-format-data-transfer)要求空扩展名；当前仍是已记录的差异。BMP-only 格式枚举/default valid list、RAW6/7 未公布和服务未验收也继续开放，不将底层 RAW 编码能力误报为完整 RAW 应用支持。

## 验证与交付

[本机最终检查](validation-20261126-175847/result.json)八项通过，14.79 秒：COM、stream、capture-port、item-actions 各有优化与 ASan/UBSan 构建。[25 场景](../../../test_wia_item_actions.c)覆盖写属性、文件/非文件删除、失败映射、S_FALSE、NULL/脏输出、明确引用释放未知、非法参数与重入。目标文件名和文件 API 都是合成替身。

[COM fixture](../../../test_wia_com.c)实际调用默认 provider 和 Windows adapter，验证同一对象上的 Lock→Write→Acquire→Unlock、显式 AddRef/Release、四个事件 helper 故障、DeleteFile 返回失败被忽略、非文件通知，以及 dirty lookup→后续方法阻断/对象隔离。正向 COM acquisition 使用 capture 替身；独立 [88 场景 stream fixture](../../../test_wia_acquire.c)仍运行真实 WQ→CP→SW→AC 核心、替换系统 API。既有 20 BMP/19 RAW 逐像素解码、各 12 组旧核心、33 路由和 4,000 次引用循环继续通过。

最初本机测试发现对私有字段初值的测试假设不对：现有初始化已将它清零；随后改为显式非零 sentinel 验证写属性仅清零指定字段。初版构建/Pi 验证使用引用修正前的源码，记录保留；最终引用配对版本独立重测，不能混用旧摘要宣称当前源码通过。

[Pi 最终输出](pi-validation/20261126-180145-1e2c1f/ssh.stdout)和 [SSH 收据](pi-validation/20261126-180145-1e2c1f/ssh-result.json)为 wait0、247.08 秒：ARMv6/32 位 COM suite、25 个动作场景、88 个 stream 场景及39份图像解码全部通过，117 条命令均 wait0，当前54项输入与本机源码逐项匹配。普通 uid1000 编译/运行，没有 root、真实 USB、服务更改、实际文件删除、PE执行或真实图像。引用修正前的[早期 Pi 输出](pi-validation/20261126-175657-3ffc21/ssh.stdout)另存，未替代最终记录。

[x86 静态检查](windows-x86-current/static-verification.json)、[x64 静态检查](windows-x64-current/static-verification.json)及[各 58 项布局断言](abi-layout-probe-final/result.json)通过。新增三个断言对应 IWiaDrvItem 的 AddRef/Release/GetDeviceSpecContext 槽；私有 context 偏移保持 24/32。五项原导出、英文资源字节保持；仍只依赖八个系统 DLL，KERNEL32 增加 DeleteFileW。无 CRT/厂商 DLL、TLS、延迟导入或可写可执行节。Windows ABI 客户端只增加 NULL 写属性/删除参数检查，不提供真实 context，也未运行。

| 文件 | 字节 | SHA256 |
|---|---:|---|
| x86 / m1136_wia2_com_partial.dll | 64,000 | `8a1c2ff96d60968557d81ad25634d422b527f22a122fe58f4a40c7da3d7a5fcf` |
| x86 / test-wia-com.exe | 5,120 | `38c6c17c8ec557a09809e865371f1d6f2b2ff38d4d7106df38266ec3f6831677` |
| x64 / m1136_wia2_com_partial.dll | 70,656 | `bd618a388ac739373c507da5fc79a54d8c25aa336acf27c5dd5eb5acfbe414c4` |
| x64 / test-wia-com.exe | 5,632 | `ed8da602c754ebf991e7e4e0b7603c10dfac1448dcae81f2a9d23bc3c7c92dc1` |

[m1136-wia-item-actions-partial.zip](m1136-wia-item-actions-partial.zip) 为 236,121 字节，SHA256 `bd5dd0cba931f2c30e897c64b702e5a4667a2e5dc945df3523600e374aae723b`，81 文件、62 个 source 文件。包含 GPL-2.0-or-later 对应源码、全部测试依赖、构建工具、GPL 全文及 [BUILD 说明](package/BUILD.md)，无原厂二进制。

[独立仅源码验证](independent-source-validation/result.json)从包内 source 重建四个 PE，全部与交付二进制逐字节一致；八项检查全部通过。

[最终核验](final-check.json)检查当前源码、本机/Pi 摘要、历史输入、原始指令/GUID、资源/ABI、独立源码重建和报告链接。完整 Windows 实机/安装、真实独立扫描、其他采集/打印模式、异常恢复、WIA1/TWAIN 剩余接口、UI/SDK 与全包范围仍开放；不以两个入口的接通关闭整个驱动目标。
