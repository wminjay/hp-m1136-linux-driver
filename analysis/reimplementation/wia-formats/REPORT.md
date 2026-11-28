# WIA2 格式枚举与属性回调接线

2026-11-26。**完整驱动仍未完成。** 新增独立格式枚举，接到 IWiaMiniDrv 的实际方法；属性校验中的同步格式回调现可返回 BMP 列表，分配失败也能向上传递。两种架构已有可重建的部分模块与客户端，没有执行 Windows PE 或真实图像扫描，S07 不关闭。

## 原始行为与实现

原始 x86 `m1130wia2.dll` 的 GetWiaFormatInfo 位于 `0x100081b0`，x64 对应 `0x180009ec0`。两者 SHA256、GUID 数据和指令摘录见 [original-contract.json](original-contract.json)、[x86 指令](x86-81b0.asm)及 [x64 指令](x64-9ec0.asm)。**x86 伪代码误删了实际可达的格式复制循环**；本轮依据指令、临时数组辅助函数和 x64 对照还原，没有依据该伪代码直接返回空列表。没有运行原厂二进制。

新增 [wia_formats.h](../../../driver_reimplementation/native/wia_formats.h)、[wia_formats.c](../../../driver_reimplementation/native/wia_formats.c)，并修改 [Windows COM 适配](../../../driver_reimplementation/native/wia_com_win32.c)。每个默认驱动对象拥有单独格式状态，构造失败释放已知分配，最终释放时清理格式数组及状态。

| 条件 | 原始指令支持的结果 |
|---|---|
| NULL 项目上下文 | 一个 BMP 格式记录 |
| 查询项目类型成功，bit0 为 1 | 一个 BMP 格式记录 |
| 查询成功，bit0 为 0 | 一个 UNDEFINED 格式记录 |
| 查询返回 S_FALSE | 按成功处理查询结果 |
| 查询失败，或临时 GUID 数组分配失败 | 忽略该失败，继续分配零字节结果；成功时 count0，指针可非 NULL |
| 最终结果分配失败 | E_OUTOFMEMORY，count0、NULL 指针、device_error0 |
| 任一必需输出指针为空 | E_INVALIDARG，不修改旧数组和输出值 |

记录大小 20 字节，GUID 在偏移 0，TYMED 在偏移 16，固定值 2/TYMED_FILE；flags 被忽略。临时 GUID 数组首次扩容十项，共 160 字节。BMP GUID 为 `b96b3cab-0728-11d3-9d7b-0000f81ef32e`；非图像分支 GUID 为 `b96b3ca9-0728-11d3-9d7b-0000f81ef32e`。枚举结果不代表已经实现对应采集/传输。

原始数组由驱动持有，下次有效枚举先释放旧数组。公开 WIA 契约也要求驱动负责返回数组的内存，服务不会释放它，见 [Add Image Format Support](https://learn.microsoft.com/en-us/windows-hardware/drivers/image/adding-image-format-support) 和 [drvGetWiaFormatInfo](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamindr_lh/nf-wiamindr_lh-iwiaminidrv-drvgetwiaformatinfo)。GUID 名称另与微软 [WiaDef.h](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/um/WiaDef.h) 核对；BMP 标识符也与微软 [FormatID Constants](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/wiaaut/-wiaaut-consts-formatid) 核对。本实现不复制微软示例实现。

Windows 适配使用进程堆，并保留原始零长度分配路径；因此分配器与原厂 C++ 运行库存在实现差异，故障注入证明本项目定义的分配/失败行为，不是原厂运行时差分。释放无法确认时保留有关指针、返回 E_UNEXPECTED 并清零有效输出，阻止后续方法和卸载，不重试。这是明确的保守差异；尚无恢复接口。

外部方法调用仍需串行化。WIASERVC 在属性校验期间可同步调用同对象的格式枚举，二者使用不同状态；不允许递归校验或递归进入同一格式状态。格式指针是借用值，调用者不得释放或在下次有效枚举/对象释放后继续使用。

## 验证结果

[本机最终记录](validation-20261126-153529/result.json)中的优化与 ASan/UBSan 两项检查通过。每次运行包含新增 12 组格式测试、既有 12 组 COM/33 条方法路由/4,000 次并发引用循环，以及 12 组属性/180 次合成请求。格式场景覆盖高位 flags、正负项目类型、S_FALSE、查询失败、两层分配失败、零长度分配、连续枚举、无效输出不破坏旧数组及三种释放失败后的不重试行为。

COM 测试额外覆盖默认 provider 分配失败、属性校验同步枚举成功并更新 BMP 扩展名，以及最终格式分配失败向上返回 E_OUTOFMEMORY。180 次既有请求主要直接经过属性辅助层；这些仍是合成 WIA 服务，不是实际 Windows 服务执行。

[Pi 最终输出](pi-validation/20261126-153541-b09023/ssh.stdout)记录 ARMv6/32 位指针，上述同套场景通过，编译和 fixture 均 wait0；[SSH 收据](pi-validation/20261126-153541-b09023/ssh-result.json)为 wait0、54.72 秒。仅普通用户私有目录构建/运行，没有 root、USB、服务修改、注册或图像采集。

[x86 静态核验](windows-x86/static-verification.json)、[x64 静态核验](windows-x64/static-verification.json)及 [布局核验](abi-layout-probe/result.json)通过。每种架构 13 项断言包含已有 COM 槽位和新增格式记录大小/偏移；两模块保留五个原名/序号导出及原有 21 项系统导入，没有新增厂商依赖、CRT、TLS、延迟导入或可写可执行节。此检查未使用已安装 SDK/WDK 头文件，也未执行 PE。

| 文件 | 字节 | SHA256 |
|---|---:|---|
| x86 / m1136_wia2_com_partial.dll | 12800 | `91670b1abbb8e6c51e8bd5691bf0bd883c4c26f84789707836ab49a83bb33b94` |
| x64 / m1136_wia2_com_partial.dll | 15360 | `8805aa9160a85f8277217bcdc9e7fc1a435e6b1b62e9b3be68657cbe5e2e19c6` |
| x86 / test-wia-com.exe | 3584 | `0ec5c30d46e18f2d1168f14d1778c93cae8aaab2b690a8d6132c1ce29a11a524` |
| x64 / test-wia-com.exe | 3584 | `e6278d5fef8aec36849fdfadad57c916610f5f5066ccb9d74102bd63255c39d5` |

## 源码包与后续缺口

[m1136-wia-formats-partial.zip](m1136-wia-formats-partial.zip) 为 75,527 字节，SHA256 `34c9b1f70ecb5833ef2c9cf9541fa754f615256490f032e89ad63d602d271ca5`，36 个文件、18 个 source 文件（含说明和 GPL 全文）。新增实现与 fixture 为 GPL-2.0-or-later，不含原厂二进制或微软示例实现。[BUILD.md](package/BUILD.md)说明构建、内存约束及未来隔离 Windows 客户端运行方法。

[独立源码验证](independent-source-validation/result.json)仅用 ZIP 中 source 在新临时目录构建两种架构，四个 PE 与包内文件逐字节一致，包内优化/sanitizer 两项测试也通过。客户端新增 NULL 上下文 BMP 枚举检查，但预计 Windows 输出不算实际执行证据。

能力枚举的四个原始记录、事件/命令筛选及资源字符串仍待实现，相关原始指令另保存在本目录。硬件 Initialize、设备树/属性初始化、采集/取消、写属性、完整删除/Uninitialize、GDI+ 和 WIA1 尚未补齐。Windows 实际客户端/安装集成、完整 UI/SDK、其余打印/TWAIN 模式和长期恢复仍需推进；实际扫描继续等待非敏感原稿状态，不以格式列表或合成属性成功关闭完整驱动验收。
