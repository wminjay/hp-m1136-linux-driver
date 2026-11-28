# WIA2 能力枚举、资源与 COM 接线

2026-11-26。**完整驱动尚未完成，S07 不关闭。** 本轮实现 WIA 能力表、事件/命令筛选、英文资源和缓存/释放，并接到实际 COM 方法。x86/x64 部分模块与客户端已构建，尚未执行 Windows PE、发送事件、执行同步命令或采集图像。

## 契约与实现

新增 [wia_capabilities.h](../../../driver_reimplementation/native/wia_capabilities.h)、[wia_capabilities.c](../../../driver_reimplementation/native/wia_capabilities.c)、[wia_capabilities.rc](../../../driver_reimplementation/native/wia_capabilities.rc)，修改 [Windows COM 适配](../../../driver_reimplementation/native/wia_com_win32.c)。每个默认驱动对象拥有独立能力状态，和既有格式状态一起管理生命周期。

原始 x86 `m1130wia2.dll` SHA256 为 `84932a8593a78433b6e5abff40d1638b856d045de5612c657a71d589d0cab50b`，x64 为 `e80564189ec99135be09c0b68fb3044b6fb8c11890472eaa269c5c2c47821735`。入口分别为 `0x10007ea0`、`0x180009ab0`，对应 [x86 指令](x86-7ea0.asm)、[x64 指令](x64-9ab0.asm)、辅助函数及资源事实见 [original-contract.json](original-contract.json)。没有执行原厂二进制。

| 返回顺序 | GUID | 记录 flags | 资源名称 ID / 描述 ID |
|---|---|---:|---|
| Device disconnected | `143e4e83-6497-11d2-a231-00c04fa31809` | 1 | 201 / 203 |
| WIA item tree updated | `c9859b91-4ab2-4cd6-a1fc-582eec55e585` | 1 | 204 / 205 |
| Device connected | `a28bbade-64b6-11d2-a231-00c04fa31809` | 1 | 200 / 202 |
| WIA Synchronize command | `9b26b7b2-acad-11d2-a093-00c04f72dc3c` | 0 | 206 / 207 |

初始化按连接、树更新、断开、同步的顺序构造，事件插入表头，因此得到上表顺序。记录布局为 GUID 指针、32 位 flags、三个 UTF-16 字符串指针，x86 大小 20，x64 大小 40。原始资源只有英语 `0x409`，八个功能标签/描述已写入新的资源源码，包含原始 `instrcuts` 拼写，未声称额外语言支持。

输入 flags 的 bit0 筛选命令，bit1 筛选事件，两位都置位返回完整表，高位忽略。两位都未设置时仍初始化空缓存，但不写 count/输出指针；NULL 项目上下文允许，内容被忽略。**原包始终不修改 device_error，成功也不清零**，本轮保留该差异。接口形状、驱动持有返回内存及筛选契约另与微软 [WIA_DEV_CAP_DRV](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamindr_lh/ns-wiamindr_lh-_wia_dev_cap_drv)、[drvGetCapabilities](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wiamindr_lh/nf-wiamindr_lh-iwiaminidrv-drvgetcapabilities) 核对；微软契约期望成功清零 device_error，这里没有假装原包符合该要求。

表在 count 为零时才尝试初始化；后续条目分配失败可能留下部分缓存，下次调用沿用部分表，不自动补齐。首次表分配失败被原包忽略，继续尝试其他条目，可能成功返回缺项表。本轮保留这一可观察行为，同时释放未插入条目的资源，避免复制原包的泄漏。

字符串缓冲每项 524 字节，拷贝上限 260 个 UTF-16 单元（含终止符）；名称/描述截断状态被原调用方忽略。资源读取从 1024 扩至最多 32768 个单元，首次临时分配 2082 字节；缺失资源返回空标签，临时缓冲分配失败也可留下空标签而继续构建。事件图标为 `sti.dll,-1001`，命令为 `sti.dll,-2000`。

默认适配用进程堆替代原来的 CoTaskMem/C++ 分配器，返回数组及其 pointee 都由驱动持有，调用者只借用到对象释放。释放不能确认时保留所有有关指针、阻止后续方法、返回 E_UNEXPECTED，最终 COM 对象进入隔离链、CanUnloadNow 为 S_FALSE；没有自动重试或恢复。无效输出和能力方法失败不修改输出值。零初始化部分记录及释放未插入资源是明确的清理改进，不能据此称原厂故障运行时差分通过。

## 验证

[本机最终记录](validation-20261126-155120/result.json)中的优化与 ASan/UBSan 两项检查通过。每种构建包含 12 组能力测试，逐个注入 25 个分配和 25 个释放位置故障，还覆盖筛选/高位标志/NULL 上下文、缓存/缺项、缺失资源、长字符串扩容/截断和上界、扩容旧/新指针同时保留及不重试。

COM 路径覆盖实际能力方法、命令指针偏移、DLL attach 前后资源模块选择、最终释放失败隔离，以及能力调用内释放失败后拒绝后续方法。既有 12 组格式、12 组属性/180 次请求和 12 组 COM/33 条方法路由/4,000 次并发引用循环也通过；180 次请求主要直接测试属性辅助层，全部是合成服务和分配器。

[Pi 首轮](pi-validation/20261126-154754-32061b/ssh-result.json)为 wait1，仅编译失败：新增 fixture 的四处循环同一行写法触发 GCC `-Werror=misleading-indentation`。[取回日志](pi-inspection/20261126-154754/ssh.stdout)和失败源包完整保留。修正 fixture 并补充实际 COM 隔离场景后，[最终 Pi 输出](pi-validation/20261126-155121-238840/ssh.stdout)记录 ARMv6/32 位指针及上述同套场景通过，编译/fixture 均 wait0；[SSH 收据](pi-validation/20261126-155121-238840/ssh-result.json)为 wait0、67.38 秒。没有 root、USB、服务修改、注册或图像采集。

[资源核验](resource-verification.json)确认两模块的英语字符串表与原包逐字节一致：740 字节，SHA256 `5250b4e28ea4c157ebab9363fc0fa2e6146b97842da364ab35c6200910e0f872`。新源码由现有 LLVM 20.1.2 的 llvm-rc 编译，无需 Windows SDK 头文件，没有安装新工具。LoadStringW 从 DLL attach 保存的模块句柄读取，空句柄时按原辅助逻辑使用 GetModuleHandleW(NULL)。

[x86](windows-x86/static-verification.json)、[x64](windows-x64/static-verification.json)静态检查和 [ABI 布局](abi-layout-probe/result.json)通过。每种架构 18 项断言覆盖 COM 槽位、格式结构和能力结构的大小/偏移。五个原名/序号导出保留，DLL 导入为 KERNEL32 5 项、WIASERVC 15 项、OLEAUT32 2 项及 USER32 1 项；无 CRT/厂商 DLL、TLS、延迟导入或可写可执行节。编译及静态检查不能替代 Windows 运行、SDK/WDK 头文件集成或实际服务回调验证。

| 文件 | 字节 | SHA256 |
|---|---:|---|
| x86 / m1136_wia2_com_partial.dll | 16896 | `bf6f2b3c919398216a64478a63c60e1fe4a57963e6521233278c9367bc9cafa7` |
| x64 / m1136_wia2_com_partial.dll | 19968 | `23687c3a07688b7d2de6870385499e348bc31284eec5077bbeb72ef0b8fcc06c` |
| x86 / test-wia-com.exe | 4608 | `54bfd5477e5b82ae29f8a1ef53badc2cefcdb88b5f0c73789ddc51ca07d4d344` |
| x64 / test-wia-com.exe | 5120 | `0b031a58c751f6d7f262de9c3db6364d8a16409481a6926de2ab3512ed950e97` |

## 源码包与剩余工作

[m1136-wia-capabilities-partial.zip](m1136-wia-capabilities-partial.zip) 为 91,294 字节，SHA256 `c709eaa708ae9476d00d6656f47be6d8a6e1bd90064474212ee08e40de3d560c`，41 个文件、22 个 source 文件（含说明和 GPL 全文）。独立 C/fixtures/资源源码为 GPL-2.0-or-later，八个功能字符串来自已取得的能力契约，没有放入原厂可执行代码或二进制。[BUILD.md](package/BUILD.md)含 resource-compiler 参数、构建及未来隔离 Windows 客户端说明。

[独立源码验证](independent-source-validation/result.json)只从 ZIP 的 source 重建两种架构，四个 PE 与交付文件逐字节相同，源码包两项优化/sanitizer 检查通过。客户端已加入四个能力/GUID/资源与命令筛选检查，**尚未运行客户端**。

枚举同步命令和三个事件不表示已实现它们：命令执行、事件投递和项目树重建仍未接通。硬件 Initialize、设备树/属性初始化、WIA 采集/取消、写属性、完整删除/Uninitialize、GDI+、WIA1，以及 Windows 客户端/安装、完整 UI/SDK 和其余模式/长期恢复继续开放。实际扫描仍待非敏感原稿状态，完整驱动目标保持不变。
