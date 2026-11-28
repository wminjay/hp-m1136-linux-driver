# WIA2 根项及图像/文件属性初始化

2026-11-26。**完整驱动未完成，S07 保持开放。** 本轮实现并接通 `drvInitItemProperties`：Root、Flatbed、条件 Feeder、Film Frame、文件/文件夹和派生项的软件属性表。完成本机、Pi 的合成服务验证和 x86/x64 构建；没有执行 Windows PE、访问 USB 或采集真实图像。

新增 [wia_init.h](../../../driver_reimplementation/native/wia_init.h)、[wia_init.c](../../../driver_reimplementation/native/wia_init.c)、[wia_init_win32.h](../../../driver_reimplementation/native/wia_init_win32.h) 和 [wia_init_win32.c](../../../driver_reimplementation/native/wia_init_win32.c)，接到 [默认 COM 适配](../../../driver_reimplementation/native/wia_com_win32.c)。共享 PROPVARIANT 视图增加 BSTR/CLSID 字段而不改变布局；历史 `wa_category_auto` 名称补注其 GUID 实际为 Film。既有属性校验、格式、能力和树核心代码没有修改。

## 原始依据与兼容行为

[original-contract.json](original-contract.json)与 [提取脚本](extract_original.py)保存两架构原始摘要、16 个函数区间、57 个功能字符串各自的 RVA、根/胶片 GUID、四个 Frame 坐标和选定指令字节。原 x86 DLL SHA256 为 `84932a8593a78433b6e5abff40d1638b856d045de5612c657a71d589d0cab50b`，x64 为 `e80564189ec99135be09c0b68fb3044b6fb8c11890472eaa269c5c2c47821735`。只静态读取原包，没有执行或调用原厂算法。

[调度指令](x86-7130-dispatcher.asm)、[根项](x86-8f30-root.asm)、[图像项](x86-9090-image.asm)、[文件项](x86-a450-file.asm)、[扩展名](x86-aa30-extension.asm)和 [属性发布](x86-bac0-publish.asm)有原始字节；另存 x64 对照。接口/结构依据微软公开 [wiamdef.h](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/um/wiamdef.h) 和 [wiamindr_lh.h](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/um/wiamindr_lh.h)核对，未复制其实现，也没有使用已安装 SDK/WDK 头文件编译。

| 软件项 | 属性数 | 默认值或特殊行为 |
|---|---:|---|
| Root | 4 | 根类别、处理能力 2、状态 3、固件固定字符串 N/A |
| Flatbed | 38 | 75dpi、RGB24、637×876 像素；候选 75/100/150/200/300/600/1200dpi |
| Feeder | 44 | 300dpi、RGB24、2550×4200；Document Handling Select 32，Pages 为原始零范围 |
| Film / Frame1..4 | 38 | 原坐标 `(36,27,222,167)`、`(36,221,222,167)`、`(37,418,222,167)`、`(37,614,221,172)` |
| Film / 未识别名称 | 39 | 额外 Film Scan Mode 0；仅名称读取 S_OK 时识别 Frame |
| File / Folder | 10 / 9 | UNDEFINED 格式、TYMED_FILE、Buffer Size 1MiB、扩展名元数据 |
| Storage | 4 | Items Stored 来自私有上下文；Supports Child Item Creation 1 |
| Derived File / Folder | 1 / 2 | 类别；文件夹另加子项创建能力 |

这张表是共享软件分支，不代表 M1136 增加 ADF 或胶片硬件。默认设备树仍仅启用 Root/Flatbed。N/A、固定处理状态、光学分辨率默认值和候选分辨率均不是新硬件查询结果。

属性发布顺序是 `wiasSetItemPropNames → wiasWriteMultiple → wiasSetItemPropAttribs`，失败后停止后续发布。保留访问标志、数值范围/列表、GUID 列表、BMP/UNDEFINED 和三字节 `[8,8,8]` 通道向量布局；胶片 DeskewX/Y 最大值取当前 Frame 宽高。失败映射为 E_INVALIDARG→设备错误 `0x8021000b`，其他失败→`0x80210001`；成功保持设备错误输出不变。

初次非派生上下文读取失败被原包忽略，零类别会 S_OK 且不写属性；派生项类别 GUID 读取失败同样忽略。图像构建的 GetItemType 失败也忽略；之后构建上下文和发布失败继续传播。Flatbed 的子项能力只在标志读取恰为 S_OK 且具有 folder 位时为 1。未知类别成功不发布。传入 flags 忽略，保留原始行为。图像分支要求 DLL attach 时取得的 module handle，这个全局变量不是硬件 SDK 初始化句柄。

扩展名仅查找整个字符串最后一个点，要求点索引大于零，再由 CharUpperBuffW 大写；不按目录分隔符过滤。因此 `dir.ext/name` 得 `EXT/NAME`，`.hidden` 得空，NULL filename 得 `UNDEFINED`。本实现只读取元数据字符串，不打开该路径。替身验证 ASCII 大写，Windows Unicode 大写行为尚未运行验证。

## 实现差异与生命周期

新的实现使用最大 64 项的单一堆工作区及 BSTR，替代原 C++ 每项分配和发布暂存数组；故障位置和内存分配图不等价。BSTR 分配失败明确返回 E_OUTOFMEMORY，必需的成功输出缺失被拒绝。新的 GetDrvItem 适配在使用后释放所得 COM 引用，修正原辅助路径遗留引用的问题。以上不宣称已与原运行时逐次差分验证。

服务同步借用属性数组、GUID、列表和字符串，方法要求串行且不可重入。发布完成或失败后清理 BSTR 与工作区；若工作区释放不能确认，保留该分配、阻止后续调用，最终 COM 处置隔离对象并阻止卸载，没有自动重试或恢复。已有树/能力/格式的所有权约束仍适用。

STI 硬件 Initialize、WIA acquisition/取消、写属性和删除尚未移植，默认仍返回 E_NOTIMPL。软件属性回调接通不证明 Windows 服务接受属性或扫描设备就绪；完整 COM 并发、平台和资源生命周期也没有完成验收。

## 验证与交付

[最终本机记录](validation-20261126-163152/result.json)中优化与 ASan/UBSan 两项检查通过。新增 [12 组初始化场景](../../../test_wia_init.c)覆盖上述类别、四个 Frame、六种扩展名、派生限制、9 个服务失败位置、OOM、module guard、错误映射、未知类别和释放失败隔离。COM 路径另验证 root、flatbed、derived folder、项引用平衡和发布后释放失败隔离。

既有 12 组树/9 个字符串故障、12 组能力/25 分配与 25 释放故障、12 组格式、12 组属性/180 次请求及 12 组 COM/33 路由/4,000 次并发引用循环也通过。180 次请求主要直接测试属性辅助层，所有服务均为合成替身。初次调试曾因 API 替身未补齐而链接失败；早期 fixture 将历史 Film GUID 当未知类别的断言失败记录保留在 `validation-20261126-162544`。随后根据原字节修正 Deskew 上限和初次上下文失败行为，再完成最终验证。

[Pi 输出](pi-validation/20261126-163152-b96730/ssh.stdout)记录 ARMv6、32 位指针下同套场景通过，编译/fixture 均 wait0；[SSH 收据](pi-validation/20261126-163152-b96730/ssh-result.json)为 wait0、127.35 秒。只在普通用户目录构建/运行，没有 root、USB、服务修改、注册、安装或图像采集。仅将编译等待上限从 90 秒增至 180 秒以容纳新增代码。

[x86](windows-x86/static-verification.json)、[x64](windows-x64/static-verification.json)和 [布局探针](abi-layout-probe/result.json)通过；每架构 35 项断言，包括 40 字节 WIA_PROPERTY_INFO、联合体、长整数/GUID 列表指针及 BSTR/CLSID/向量偏移。DLL 有五个原名/序号导出，导入 KERNEL32 5 项、WIASERVC 22 项、OLEAUT32 3 项、USER32 2 项；无 CRT、厂商 DLL、TLS、延迟导入或可写可执行节。英文能力资源表仍与原包字节一致。

| 文件 | 字节 | SHA256 |
|---|---:|---|
| x86 / m1136_wia2_com_partial.dll | 35328 | `e8a92d18a34912d6cbdf6b812a24d562273e17b448cc5e7a06dfaf1a56cf0432` |
| x86 / test-wia-com.exe | 4608 | `c973fde4fa571c6f6ac5cacbe0530ba8ace977166103f9b21d6ca4628f155f84` |
| x64 / m1136_wia2_com_partial.dll | 39936 | `b960bee395956bdce140d1ca05af5950a6ed3c8025168188480f3ffec518d660` |
| x64 / test-wia-com.exe | 5120 | `a47ea112dffe91decddcf6d1417159b7981333506e72ad1cc402fcc238395a91` |

[m1136-wia-init-partial.zip](m1136-wia-init-partial.zip) 为 136,616 字节，SHA256 `fc4184364dd467b48caf615e012515a68061c7567cb515d997f9854cc3bc5202`，51 文件、32 个 source 文件（含说明与 GPL 全文）。独立 C 与 fixtures 为 GPL-2.0-or-later，功能标签/资源来自已取得契约，不含原厂可执行代码或二进制。[构建与使用约束](package/BUILD.md)随包提供。

[独立源码验证](independent-source-validation/result.json)仅从 ZIP 的 source 重建四个 PE 并逐字节比较，另运行包内优化/sanitizer 两项检查。客户端新增仅 NULL init-properties 及设备错误映射检查，不假造有效 Windows 服务上下文，也没有执行。最终结果见 [final-check.json](final-check.json)，源代码差异与旧摘要保留在本目录。

后续仍需 WIA 硬件初始化/采集接线、兼容 Windows 环境的真实运行与安装验收，并继续打印其余模式、TWAIN/UI、SDK、x86/x64 全包、取消/断连和长期恢复。独立真实图像采集继续等待非敏感/空白原稿状态；完整目标不缩减、不关闭。
