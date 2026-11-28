# STI 端口初始化、配置和资源生命周期

2026-11-26。**完整驱动未完成，S07 保持开放。** 本轮把 `IStiUSD::Initialize` 接入系统注册表、设备端口和事件 API，并使软件树的条件 Feeder 跟随 ADF 配置。此前该入口为 E_NOTIMPL。现在有真实 Win32 API 调用代码，但验证仍使用合成替身，没有运行 Windows PE、打开真实 Windows 设备端口或采集图像。

新增 [wia_hardware.h](../../../driver_reimplementation/native/wia_hardware.h)、[wia_hardware.c](../../../driver_reimplementation/native/wia_hardware.c)、[wia_hardware_win32.h](../../../driver_reimplementation/native/wia_hardware_win32.h) 和 [wia_hardware_win32.c](../../../driver_reimplementation/native/wia_hardware_win32.c)，接到 [默认 COM provider](../../../driver_reimplementation/native/wia_com_win32.c)的初始化/处置。既有属性、格式、能力、树和 item-properties 核心未修改。

## 来源和行为

[original-contract.json](original-contract.json)保存两种原包摘要、10 个函数区间、17 处指令字节、各 7 个字符串 RVA 和功能事实；[提取脚本](extract_original.py)只静态读取原始 PE。原 x86 SHA256 为 `84932a8593a78433b6e5abff40d1638b856d045de5612c657a71d589d0cab50b`，x64 为 `e80564189ec99135be09c0b68fb3044b6fb8c11890472eaa269c5c2c47821735`。

[x86 Initialize](x86-5650-sti-initialize.asm)、[x64 Initialize](x64-65f0-sti-initialize.asm)、[配置](x86-2be0-registry-config.asm)、[Yes 判断](x86-3eb0-registry-yes.asm)、[事件创建](x86-3a00-attach-port.asm)、[事件关闭](x86-3a60-close-events.asm)和 [Feeder 判断](x86-7d70-feeder-predicate.asm)均有原始字节依据。x86 反编译器误将返回型识别为 void；指令实际保留并返回 HRESULT，与 x64 对照相符。

| 环节 | 当前契约 |
|---|---|
| 输入 | control 与 registry key 非空；STI version 被原包忽略，保留该行为 |
| 首次 DeviceData | 只读打开，权限 `0x20019`；失败时忽略，StoragePath 保持空，不调用目录 fallback |
| StoragePath | 查询容量 520 字节；查询失败回退为 Windows 目录加 `ServiceProfiles\LocalService\Documents\WIADRIVER\STORAGE` |
| 设备名 | 同步调用 IStiDeviceControl 的第 10 槽 GetMyDevicePortName，容量 260 个 UTF-16 单元 |
| 端口 | CreateFileW：access `0xc0000000`、share 0、OPEN_EXISTING 3、flags `0x40000004`，设备端口保持独占打开 |
| 事件 | 三个未命名、自动复位、初始未触发的事件；每个实例独立拥有 |
| 第二次 DeviceData | 打开失败返回 E_FAIL；成功读取 ADF、ScrollFeederOnly、Resolutions |
| ADF / ScrollFeederOnly | REG_SZ 且忽略大小写等于 Yes 时为真；ADF 决定 Feeder 条目，ScrollFeederOnly 另存 |
| Resolutions | 空格/逗号分隔，最多 20 个 32 位无符号 base0 数值；支持十六进制、八进制、符号、数值前缀和溢出钳制 |
| 错误 | 端口名 HRESULT 原样返回；CreateFile 失败按 `GetLastError OR 0x80070000`，包括错误码 0 |

这是注册表元数据与端口资源初始化，没有调用 ReadFile、WriteFile 或 DeviceIoControl，也没有发送扫描协议命令。条件 Feeder 不等于 M1136 具有物理 ADF；尚未初始化时默认关闭，之后由读到的 ADF 值决定。

所用第 10 槽与 [IStiDeviceControl 头文件](https://raw.githubusercontent.com/microsoft/win32metadata/main/generation/WinSDK/RecompiledIdlHeaders/um/stiusd.h)及 [GetMyDevicePortName](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/stiusd/nf-stiusd-istidevicecontrol-getmydeviceportname)契约核对。它与树锁路径的 IStiDevice 是不同接口，不能把两种第 10 槽混用。[Initialize 文档](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/stiusd/nf-stiusd-istiusd-initialize)建议在保存 control 指针时 AddRef；本实现只在调用期间借用，不保存这个 control 指针，后续树所借用的 IStiDevice 仍走原有独立路径。没有复制微软示例实现，也没有使用已安装 SDK/WDK 头文件编译。

## 差异和限制

新的查询输入容量全部初始化。原 Resolutions 查询的容量变量未初始化；新的 UTF-16 缓冲区检查返回字节数、奇偶性和终止符，成功但为空/不终止的端口名被拒绝。StoragePath 保留原包不检查类型的行为，同时要求字符串有界终止。目录 fallback 使用 260 个单元，修正原包把 520 字节作为字符数传入的问题；fallback 失败后留下空元数据。

配置布尔比较和数值空白解析在 fixture 中验证 ASCII 范围；Windows locale/Unicode 边界行为尚未实测。缺失/非法 Resolutions 得空解析列表，独立 WIA 属性默认列表不变。

本实现检查每个事件创建结果；原包忽略创建失败。已知属于本实例的部分端口/事件在初始化失败后关闭，代替原包保留至最终析构的行为。已有端口的实例拒绝重复 Initialize，避免原包再次覆盖句柄造成泄漏。上述为明确实现差异，不宣称与原分配/失败图逐次等价。

正常关闭依次消费拥有的 key、三个事件和文件句柄；关闭失败保留未知资源和剩余状态，阻止后续调用并隔离 COM 处置，没有自动重试或恢复。控制接口与调用者的 registry key 不被关闭或 Release。初始化路径没有异步 I/O，因此当前没有待完成请求；后续采集必须使用这个已打开上下文并扩展其生命周期，不能再独占打开同一端口。

WIA acquisition、取消、属性写入和删除仍返回 E_NOTIMPL；完整图像传输、WIA1、GDI+/codec、Windows 服务与长期恢复均未完成。

## 验证和交付

[本机记录](validation-20261126-164428/result.json)中优化与 ASan/UBSan 两项检查通过。[新增 12 组硬件场景](../../../test_wia_hardware.c)验证调用顺序、StoragePath/fallback、首次/第二次 key 打开失败、空/不终止端口名、端口失败、三个事件失败位置、配置类型/长度、base0/20 项边界、四处 handle close 和两处 key close 失败、重复初始化、目录 fallback 失败及部分资源清理。

COM fixture 调用实际系统适配代码的替身 API，核对 access/share/flags、三事件、注册表权限及 buffer 参数；启用 ADF 后实际构出三项 Root/Flatbed/Feeder 树，关闭失败后对象被隔离并阻止卸载。既有 12 组 item-properties、12 组树/9 字符串故障、12 组能力/25 分配与 25 释放故障、12 组格式、12 组属性/180 次辅助层请求和 12 组 COM/33 方法路由/4,000 次并发引用循环也通过，均非真实 WIA 服务。

[Pi 输出](pi-validation/20261126-164428-9a2cc2/ssh.stdout)记录同套场景在 ARMv6/32 位通过，编译/fixture 均 wait0；[SSH 收据](pi-validation/20261126-164428-9a2cc2/ssh-result.json)为 wait0、141.75 秒。本轮只在普通用户目录构建/运行替身，没有 root、USB、服务修改、安装、注册或图像采集。编译等待上限从 180 秒改为 240 秒，测试执行等待上限仍为 90 秒。

[x86](windows-x86/static-verification.json)、[x64](windows-x64/static-verification.json)和 [布局探针](abi-layout-probe/result.json)检查通过；每架构 38 项 ABI 断言，包括 IStiDeviceControl 的使用前缀和端口槽偏移。DLL 仍有五个原名/序号导出，导入 WIASERVC 22、OLEAUT32 3、KERNEL32 10、USER32 2、ADVAPI32 3、SHLWAPI 1 项；无 CRT、厂商 DLL、TLS、延迟导入或可写可执行节。英文资源表与原包仍逐字节一致。直接 Windows 客户端只增加 NULL STI Initialize 参数检查，不打开真实设备。

| 文件 | 字节 | SHA256 |
|---|---:|---|
| x86 / m1136_wia2_com_partial.dll | 39424 | `5b68c5a71089263d2d5f8ba8ef3deb1d5fd43ada6ef88eddc81771b5d2a218c2` |
| x86 / test-wia-com.exe | 5120 | `f0d6faf76e9c3c2810c0c50f9977835a88adeb015f7e06ba48da1e2291686a0a` |
| x64 / m1136_wia2_com_partial.dll | 45056 | `ae185b20504e3662c5949a2e347105539e25456ae3ec9601dd26f2cf5d5cda60` |
| x64 / test-wia-com.exe | 5120 | `67ac4dce56fa7d3205bdc44d67f8598c11683639828aa45522d5411d7d0b39f2` |

[m1136-wia-hardware-partial.zip](m1136-wia-hardware-partial.zip)为 150,598 字节，SHA256 `66d7b6127592802b4ce6a0378b0d2aa193723b06591f0434cd1a000fd843d4c3`，56 文件、37 个 source 文件。独立 C/fixtures 为 GPL-2.0-or-later，含 GPL 全文与 [构建及生命周期说明](package/BUILD.md)，不包含原厂可执行代码/二进制。

[独立源码验证](independent-source-validation/result.json)仅用 ZIP 的 source 重建四个 PE，均逐字节一致，包内优化/sanitizer 检查通过。[最终核验](final-check.json)交叉核对当前源码摘要、旧版差异、原指令/字符串、资源、布局、包内文件和报告链接。没有执行 Windows PE 或进行真实采集。

下一步把扫描核心接到此已初始化端口和 WIA 回调/流，并继续 Windows 实际服务与安装验收。独立真实图像仍等待非敏感/空白原稿状态；打印其他模式、TWAIN/UI、SDK、x86/x64 全包、异常取消与长期恢复等原目标范围继续开放。
