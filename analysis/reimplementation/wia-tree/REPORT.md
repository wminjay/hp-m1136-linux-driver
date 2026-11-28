# WIA2 基础设备树、初始化与同步

2026-11-26。**完整驱动未完成，S07 不关闭。** 本轮将基础 Root/Flatbed 树、条件 Feeder、WIA Initialize/Uninitialize、Synchronize、事件排队、STI 锁转发及私有上下文释放接到 COM。它创建软件树，尚未初始化扫描属性或硬件，也没有执行 Windows PE、真实扫描或系统安装。

新增 [wia_tree.h](../../../driver_reimplementation/native/wia_tree.h)、[wia_tree.c](../../../driver_reimplementation/native/wia_tree.c)、[wia_tree_win32.h](../../../driver_reimplementation/native/wia_tree_win32.h) 和 [wia_tree_win32.c](../../../driver_reimplementation/native/wia_tree_win32.c)，并修改 [默认 COM 适配](../../../driver_reimplementation/native/wia_com_win32.c)。既有属性、格式、能力和独立 COM 引用核心未修改。

## 原始依据与行为

[original-contract.json](original-contract.json)保存两种原包的摘要、入口、字段和资源事实。x86 原 DLL SHA256 为 `84932a8593a78433b6e5abff40d1638b856d045de5612c657a71d589d0cab50b`，x64 为 `e80564189ec99135be09c0b68fb3044b6fb8c11890472eaa269c5c2c47821735`。原始 [Initialize 指令](x86-5940.asm)、[构树指令](x86-7d70.asm)、[子项指令](x86-8d40.asm)及 x64 对照在本目录；没有执行原厂二进制。

| 项目 | 实现依据与当前行为 |
|---|---|
| 基础树 | Root 标志 `0x4c`，Flatbed `0x82007`，条件 Feeder `0x82003`；子项完整名为父完整名加反斜杠和子名称 |
| 私有上下文 | x86 28 字节、x64 40 字节；category 在 0，filename 在 20/24，initialized 在 24/32；由服务持有存储 |
| Initialize | 复制首次设备 ID/根完整名，借用首次非空 STI 控制指针；有效调用清空 root/error，保留 inner 输出；返回根指针不额外 AddRef，递增 32 位客户端计数 |
| 部分树 | 子项失败后原包保留非空根；下次 Initialize 复用部分树，不补齐子项，本轮保留并测试这一行为 |
| Synchronize | 只接受原同步 GUID；断开旧树、释放本方根引用、重建，随后尝试 TREE_UPDATED；已知构树失败也尝试通知，通知失败不改变命令 HRESULT |
| Uninitialize | 非空上下文使计数减一，负数钳制为零，零时断开并释放根；**始终返回 E_INVALIDARG**，包括清理成功时 |
| Lock/Unlock | 有借用 STI 时转发到 IStiDevice 第 10/11 槽，锁超时 1000ms；无 STI 时有效参数返回成功，保留原始行为，不代表真实锁定 |
| FreeDrvItemContext | 只释放并清空非空 filename BSTR；不释放服务拥有的上下文存储；正常返回 S_OK |

默认 Feeder 开关保持零，不给 M1136 增加 ADF。通用 Feeder 分支仅用合成能力标志验证。子项 AddItemToFolder 后消费本方子项引用，根在最后客户端反初始化、同步或对象处置时清理。STI 和驱动身份是借用指针，调用者须保证其有效期。

接口分别与微软 [wiasCreateDrvItem](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamdef/nf-wiamdef-wiascreatedrvitem)、[AddItemToFolder](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamindr_lh/nf-wiamindr_lh-iwiadrvitem-additemtofolder) 和 [wiasQueueEvent](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamdef/nf-wiamdef-wiasqueueevent) 核对。通知适配依次读取 `0x1003` 完整项名、取得根上下文、读取根属性 2 的设备 ID、排队事件，最后释放两个 BSTR。没有复制微软示例实现。

## 明确差异与限制

新的完整名拼接使用 SysAllocStringLen 和显式 UTF-16 拷贝，替代原 C++ 格式化暂存区；九个字符串故障位置属于本实现，不是原厂分配器图的逐次差分。新上下文完整清零后设置 category，避免依赖服务返回未初始化存储。

NULL 根输出指针被拒绝，避免原包未检查指针的崩溃路径。成功回调缺少必需输出或失败回调遗留不明确对象时拒绝/隔离。断树失败不继续消费未知链接的根引用；引用消费无法确认时也保留所有根，阻止后续方法及最终卸载。此处没有复制原包失败 unlink 后仍 Release 的行为，也没有自动重试/恢复。BSTR 回调按正常所有权契约消费，项创建同步借用名称；树方法必须串行且不可递归进入。

属性初始化 `drvInitItemProperties`、STI 硬件 Initialize、采集/取消、写属性、删除仍返回 E_NOTIMPL。软件树与事件排队代码接通，不证明 Windows 服务已接纳该树、事件已送达应用，或扫描设备已就绪。

## 验证与交付

[本机最终记录](validation-20261126-160933/result.json)中优化与 ASan/UBSan 两项检查通过。新增 12 组树场景覆盖九个字符串分配位置、根/子项创建、完整名/连接失败、部分树复用、脏失败输出、三处引用消费失败、三类 unlink 失败、计数回绕/钳制、同步失败仍通知、FreeContext 和锁转发。实际 COM 路径测试调用 WIASERVC/项虚表/STI 的合成替身，并逐个覆盖通知链的四个失败位置。

既有 12 组能力（25 分配/25 释放故障）、12 组格式、12 组属性/180 次请求及 12 组 COM/33 方法路由/4,000 次并发引用循环也通过。180 次请求主要直接验证属性辅助层，仍是合成服务。初轮本机 fixture 因嵌套循环缩进警告编译失败，修正后通过；首轮记录保留。

[Pi 最终输出](pi-validation/20261126-160934-dd8436/ssh.stdout)记录 ARMv6/32 位指针和上述同套场景通过，编译/fixture 均 wait0；[SSH 收据](pi-validation/20261126-160934-dd8436/ssh-result.json)为 wait0、86.25 秒。只在普通用户目录构建和运行替身，没有 root、USB、服务修改、安装、注册或图像采集。

[x86](windows-x86/static-verification.json)、[x64](windows-x64/static-verification.json)与 [ABI 布局](abi-layout-probe/result.json)检查通过。每种架构 28 项断言包括 COM、格式、能力、IWiaDrvItem 16 槽、IStiDevice 使用的前缀及私有上下文大小/偏移。DLL 仍有五个原名/序号导出，导入为 KERNEL32 5 项、WIASERVC 18 项、OLEAUT32 3 项、USER32 1 项；无 CRT、厂商 DLL、TLS、延迟导入或可写可执行节。英文能力资源表继续与原包字节一致。没有使用已安装 SDK/WDK 头文件编译或执行 PE。

| 文件 | 字节 | SHA256 |
|---|---:|---|
| x86 / m1136_wia2_com_partial.dll | 21504 | `e270cd93600e38262cb98e705374c61f7e3e8c2370aa833b6f883c0b79f6b1b7` |
| x64 / m1136_wia2_com_partial.dll | 24576 | `f3e4631d88844819f35336d6e197992f5588ff100fc2071d8eb5bd942998f486` |
| x86 / test-wia-com.exe | 4608 | `771139e89cd680c6420dc53e91cd5f553441afc9b705d1dfff9804e6323acfec` |
| x64 / test-wia-com.exe | 5120 | `bc86321ebd983a0ecf27ea0068ab6c6d317667a3298866f052233080bddae8b6` |

[m1136-wia-tree-partial.zip](m1136-wia-tree-partial.zip) 为 108,718 字节，SHA256 `e501ebfc7e68a03cfd091ab206d25dcb9e8841a2f8f75602daf8a59368d89b85`，46 文件、27 个 source 文件（含说明与 GPL 全文）。独立 C/fixtures 为 GPL-2.0-or-later，资源功能文字沿用已取得契约，不含原厂可执行代码或二进制。[构建说明](package/BUILD.md)列出资源编译器、所有权约束及未来 Windows 探针步骤。

[独立源码验证](independent-source-validation/result.json)仅用 ZIP 的 source 重建四个 PE，均与包内文件逐字节一致，包内优化/sanitizer 两项检查通过。Windows 客户端只新增无效 Initialize、NULL Uninitialize/FreeContext 检查，未假造有效服务上下文，也未执行。

下一步是根/扫描项属性初始化及硬件采集接线，继续完整 WIA1/Windows 平台/安装和生命周期验证。打印其余模式、TWAIN/UI、SDK、完整包安装卸载、长期恢复等范围保持；真实独立扫描仍待非敏感原稿状态，完整驱动未完成。
