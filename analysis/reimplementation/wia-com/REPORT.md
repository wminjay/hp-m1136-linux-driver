# WIA2 COM 接口与属性接线增量

2026-11-26。**完整驱动尚未完成，S07 不关闭。** 本轮新增独立 C 类工厂、IUnknown/IStiUSD/IWiaMiniDrv 接口、聚合和引用计数，将已有属性校验接到实际 COM 方法。x86/x64 DLL 与直接调用客户端已交叉编译，尚未在 Windows 执行，也没有设备树或图像采集后端。

## 实现与原始依据

新增 [wia_com.h](../../../driver_reimplementation/native/wia_com.h)、[wia_com.c](../../../driver_reimplementation/native/wia_com.c)、[wia_com_win32.h](../../../driver_reimplementation/native/wia_com_win32.h) 和 [wia_com_win32.c](../../../driver_reimplementation/native/wia_com_win32.c)。本轮没有修改既有属性校验代码或其他产品实现。

原始 x86 `m1130wia2.dll` SHA256 为 `84932a8593a78433b6e5abff40d1638b856d045de5612c657a71d589d0cab50b`，x64 为 `e80564189ec99135be09c0b68fb3044b6fb8c11890472eaa269c5c2c47821735`。标识符、原始虚表和导出记录见 [original-contract.json](original-contract.json)，对应反汇编及伪代码保存在本目录。没有执行原厂二进制。

- 两种架构使用原 CLSID `73611158-2eb8-42cc-9f6d-32e27f15f5c9`。工厂 5 槽、内部 IUnknown 3 槽、IStiUSD 19 槽和 IWiaMiniDrv 20 槽；驱动对象前三个指针依次为内部 IUnknown、STI、WIA。
- 工厂区分类不存在、接口不存在、输出参数错误及不允许聚合的 IID。聚合只允许创建内部 IUnknown；STI/WIA 的 QueryInterface/AddRef/Release 委托到 controlling unknown，外部对象不由构造器额外 AddRef。规则参照 [COM aggregation](https://learn.microsoft.com/en-us/windows/win32/com/aggregation) 和 [IClassFactory::CreateInstance](https://learn.microsoft.com/en-us/windows/win32/api/unknwn/nf-unknwn-iclassfactory-createinstance)，具体槽序以原包虚表核对。
- 16 个 STI 方法和 17 个 WIA 方法共 33 条路由保留参数宽度、顺序及返回值。接口路由已实现不表示每个默认方法都已有设备功能。
- 默认 Windows 适配实现已核对的 STI 常量能力、状态、诊断及错误行为；WIA 属性 Validate 调用已有原生校验器，并向 WIASERVC 传入实际 WIA 接口指针。ReadProperties、未初始化状态的 Lock/Unlock 和 PNP 只覆盖已核对的有限行为。
- 原包 LockServer、注册/反注册为返回成功的空操作；普通活对象存在时 CanUnloadNow 仍返回 S_OK。本轮保留这些行为，**调用方必须持有 DLL 直到所有接口释放**。STI 的在线常量也不代表设备在线观测，Reset/Lock 的成功不代表真实设备复位或排他锁。

独立核心使用可注入分配器和同步后端，引用计数与隔离链发布使用 C11 原子操作。方法调用需要串行化，后端不能重入；外部 controlling unknown 和后端 context 必须存活到相关接口释放。此约束与合成并发引用测试不能证明 Windows apartment、完整并发或设备资源生命周期。

初始化失败但遗留 provider、释放失败、属性上下文无法确认释放等情况保留分配并进入隔离链，不重试、不当作释放成功。此时 CanUnloadNow 返回 S_FALSE，与原包无条件成功存在明确差异；尚无恢复接口。后端 deallocate 失败必须保证分配仍有效。

## 验证

[本机最终记录](validation-20261126-151832/result.json)中两项 Python 检查通过，分别构建优化版本和 ASan/UBSan 版本。每次运行均通过 12 组 COM 场景、33 条方法路由、4,000 次并发引用循环，以及既有 12 组属性场景、180 次合成请求。另测实际 COM 属性路径中的根/图像校验、无效参数及嵌套格式枚举返回 E_NOTIMPL。**180 次请求主要直接测试属性辅助层，不能写成全部经过 COM 或真实 WIA 服务。**

[Pi 最终输出](pi-validation/20261126-151637-1a6760/ssh.stdout)记录 ARMv6、32 位指针，编译与上述同套场景均返回 0；[SSH 收据](pi-validation/20261126-151637-1a6760/ssh-result.json)为 wait0、49.05 秒。本轮仅普通用户构建/运行合成测试，没有 root、USB、服务修改、注册或图像采集。

[接口布局检查](abi-layout-probe/result.json)在 x86/x64 各通过 11 项编译期断言，含虚表长度及 Initialize、Validate、GetCapabilities、GetFormats、PNP、Uninitialize 等槽位。它基于原始虚表和公开 ABI，不是使用已安装 Windows SDK/WDK 头文件的编译，更不是 Windows 运行证明。

[x86 静态检查](windows-x86/static-verification.json)和 [x64 静态检查](windows-x64/static-verification.json)确认五个原名称/序号导出，GetClassObject 的 x86 `ret 0xc` 与 x64 `ret`、实际 DLL 入口及导入表。模块只导入 KERNEL32 4 项、WIASERVC 15 项、OLEAUT32 2 项；无 CRT、厂商 DLL、TLS、延迟导入或可写可执行节。实际入口仅在进程 attach 时调用 DisableThreadLibraryCalls。

客户端复核时修正了隔离资源存在仍卸载 DLL 的问题：CanUnloadNow 非 S_OK 时退出码 7，保持模块到进程结束。修正前构建目录保留，两版产品 DLL 字节相同；最终客户端摘要如下。所有 PE 的执行次数仍为 0。

| 架构 / 文件 | 字节 | SHA256 |
|---|---:|---|
| x86 / m1136_wia2_com_partial.dll | 12288 | `7b24cf74c7fa22046437e74dc2a9967edcf7923b3095baea2d2c39c750680ad8` |
| x64 / m1136_wia2_com_partial.dll | 14336 | `f20a70d68db0e9c4a22f9fb71d067dded6bd2ad9dc6412a0e9e156cd3bddd976` |
| x86 / test-wia-com.exe | 3072 | `41178ac686d64f97de0c92993fbcbd6df14d74cb6f702734ce7a90e3d9b872de` |
| x64 / test-wia-com.exe | 3584 | `b75716ec7f2a72db9f788060dbf4a11aeb4c6b392e27939344de845a326e79a6` |

## 源码测试包

[m1136-wia-com-partial.zip](m1136-wia-com-partial.zip) 为 68,798 字节，SHA256 `f5132d63a6074aa5ed9c5ebc81c7e4f3ca09b06f89e561e8f67452b5cc75542c`，共 33 个文件，含 15 个 source 文件（包含说明与 GPL 全文）、四个 PE 和证据。独立实现与测试为 GPL-2.0-or-later，未包含原厂代码或二进制。公开微软示例仅用于接口事实参照，没有复制其 MS-PL 实现。

[源码独立验证](independent-source-validation/result.json)仅提取包内 source，使用独立临时目录和指定 Clang/LLVM/lld，成功重建四个 PE 并与包内文件逐字节比较一致；包内两项优化/sanitizer 测试也通过，无需原厂材料。构建与未来隔离 Windows 客户端运行方法见 [BUILD.md](package/BUILD.md)。独立复建不执行 PE，不替代平台测试。

## 剩余工作

默认后端的硬件 STI Initialize、WIA Initialize/设备树/属性初始化、格式和能力枚举、采集/取消、写属性、删除、完整 Uninitialize/清理等仍返回 E_NOTIMPL；原始 GDI+/图像编解码器构造也未移植。格式枚举缺失会使需要它的真实图像属性校验无法完成，合成成功场景不能据此宣布支持扫描。

后续需重建并接通这些原始方法，继续 WIA1、完整生命周期、Windows 实际 COM/WIA 客户端和安装集成验证。完整包范围还包括打印兼容、TWAIN 剩余模式/UI、SDK 算法、x86/x64 全变体、安装/卸载及长期恢复。此次只增加 S07 的部分接口与属性接线证据，Pi 真实图像仍待非敏感原稿状态确认，完整驱动目标继续开放。
