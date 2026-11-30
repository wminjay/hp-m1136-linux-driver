# KMDF 版本、驱动名与目录

## x86 WinPE 设备绑定与卸载探针

`ews-binding-x86.exe` 只在原生 x86 WinPE 运行。它为固定名称的测试根设备配置 M1136 EWS 的 `MI_01` 硬件 ID，在驱动存储暂存候选后按设备选择兼容驱动，再将所选项交给 `DiInstallDevice`。探针读取发布 INF、服务名、PnP 问题代码及可用的 NTSTATUS，使用 `DIF_REMOVE` 清理设备与本次暂存的驱动包，并核对 Windows 的服务删除状态。[探针源码](../../../test_ews_binding_win32.c) · [安装 API](https://learn.microsoft.com/en-us/windows/win32/api/newdev/nf-newdev-diinstalldevice) · [卸载 API](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/using-setupapi-to-uninstall-devices-and-driver-packages)

首轮使用 `DIF_INSTALLDEVICE` 返回 `0xE0000217`。第二轮使用 `DiInstallDevice`，同一未经修改的 INF 和 SYS 已绑定到测试根设备，发布 INF 和 `m1136ews` 服务回读一致。根设备启动返回 Code 10，底层为 `0xC0000010`。这个实例没有 USB 总线，尚需用实体 USB 验证启动和传输。移除设备和驱动包后，已确认服务禁用，镜像路径匹配，并保留 Windows 的两个删除标记。[首轮控制台](../../../toolchain/windows-driver-lab/ews-binding.rWDPHx/observed-r1.txt) · [第二轮控制台和服务回读](../../../toolchain/windows-driver-lab/ews-binding.rWDPHx/observed-r2.txt) · [微软 Code 10 说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/cm-prob-failed-start)

最终版在 x86 WinPE 10.0.19041.1288 复现绑定，确认测试节点、发布 INF 和驱动镜像消失。探针读到禁用服务和匹配的删除标记后报告 3010，进程退出码为 3，表示绑定已完成且服务清理仍待系统处理。安装 API 本身报告无需重启，3010 来自卸载后的独立核对。来宾已关机并恢复原数据盘。完整 Windows 上服务跨重启的清理和签名候选仍待验收。78 项主机回归通过，最终 ISO 四个文件读回一致。[最终控制台](../../../toolchain/windows-driver-lab/ews-binding.rWDPHx/observed-r3.txt) · [介质摘要](../../../toolchain/windows-driver-lab/ews-binding.rWDPHx/iso-r3.sha256) · [数据盘恢复](../../../toolchain/windows-driver-lab/ews-binding.rWDPHx/vm-restored.json) · [主机测试](../../../toolchain/windows-driver-lab/ews-binding.rWDPHx/host-tests.txt)

## 指定设备实例的 EWS 匹配

设备级入口在调用者的临时 SetupAPI 设备信息集中，将兼容驱动搜索限制到单个 INF。入口要求唯一兼容项，调用现有的所选驱动 KMDF 检查，并在版本不满足时清理兼容驱动列表。成功时，所选驱动留在指定设备元素上，供后续安装步骤使用。[独立实现](../../../driver_reimplementation/native/wdf_selected_win32.c) · [兼容驱动列表 API](https://learn.microsoft.com/en-us/windows/win32/api/setupapi/nf-setupapi-setupdibuilddriverinfolist) · [列表清理 API](https://learn.microsoft.com/en-us/windows/win32/api/setupapi/nf-setupapi-setupdidestroydriverinfolist)

x86 和 x64 WinPE 10.0.19041.1288 各创建两个未注册的设备实例，分别配置 M1136 的打印接口 `MI_00` 和 EWS 接口 `MI_01` 硬件 ID。独立 EWS 候选 INF 对 `MI_00` 无兼容项。对 `MI_01` 先拒绝 KMDF 1.14，再确认 1.15 候选可复用本机框架。重试后仅 `MI_01` 保留所选驱动，两台来宾均退出 0。78 项主机测试通过，ISO 的 16 个文件读回一致，两台来宾关机后原数据盘已恢复。实体 USB 枚举、签名安装和驱动加载仍待验证。[探针源码](../../../test_wdf_selected_win32.c) · [WinPE 控制台](../../../toolchain/windows-driver-lab/wdf-device.4zjVXW/observed-console.txt) · [测试介质摘要](../../../toolchain/windows-driver-lab/wdf-device.4zjVXW/iso.sha256) · [数据盘恢复](../../../toolchain/windows-driver-lab/wdf-device.4zjVXW/vm-restored.json) · [主机测试](../../../toolchain/windows-driver-lab/wdf-device.4zjVXW/host-tests.txt)

## 驱动存储暂存与回滚

`wdf-store-x86.exe` 和 `wdf-store-x64.exe` 使用 `SetupCopyOEMInfW` 的 `SP_COPY_NOOVERWRITE` 标志暂存单个驱动包。只有 SetupAPI 确认本次新增了发布条目，探针才定位驱动存储中的原名 INF，并逐字节核对调用者列出的包成员。清理前再次核对发布 INF，从本次调用取得的 `oemN.inf` 执行普通卸载，再确认发布文件及已核实的存储 INF 已消失。探针分别输出暂存、成员核对和回滚的 Win32 状态。[探针源码](../../../driver_reimplementation/native/wdf_store_win32.c) · [暂存 API](https://learn.microsoft.com/en-us/windows/win32/api/setupapi/nf-setupapi-setupcopyoeminfw) · [存储定位 API](https://learn.microsoft.com/en-us/windows/win32/api/setupapi/nf-setupapi-setupgetinfdriverstorelocationw) · [卸载 API](https://learn.microsoft.com/en-us/windows/win32/api/setupapi/nf-setupapi-setupuninstalloeminfw)

x86、x64 WinPE 10.0.19041.1288 均将原版签名 EWS 包暂存为 `oem0.inf`，逐字节核对 INF、CAT 和本机架构的三个二进制，再移除发布条目和存储副本，三个阶段均返回 0。两台来宾对缺失 INF 均返回 2。对无 CAT 的独立 Windows 10 候选，x86 成功暂存并回滚，x64 在暂存阶段返回 `0xE000022F`（`ERROR_NO_CATALOG_FOR_OEM_INF`）。测试仅涉及驱动存储。独立包的签名、完整 Windows 上的设备绑定及驱动加载仍待验证。两台来宾已关机并恢复原数据盘，ISO 的 15 个文件读回一致，78 项主机回归通过。[WinPE 控制台](../../../toolchain/windows-driver-lab/wdf-store.ChUofg/observed-console.txt) · [测试介质摘要](../../../toolchain/windows-driver-lab/wdf-store.ChUofg/iso.sha256) · [数据盘恢复](../../../toolchain/windows-driver-lab/wdf-store.ChUofg/vm-restored.json) · [主机测试](../../../toolchain/windows-driver-lab/wdf-store.ChUofg/host-tests.txt)

## 检查 SetupAPI 选中的驱动

安装前入口接收安装流程持有的设备信息集和设备信息元素，通过 `SetupDiGetSelectedDriverW` 与 `SetupDiGetDriverInfoDetailW` 取得所选驱动的 INF 绝对路径和未修饰的 `DDInstall` 节。SetupAPI 在硬件 ID 列表装不下时仍填好固定字段，入口在该错误下保留所需字段并继续检查。缺少所选驱动时返回 SetupAPI 错误，版本检查仍按选中 INF 的服务声明、磁盘资源和运行版本执行。[独立实现](../../../driver_reimplementation/native/wdf_selected_win32.c) · [原 x86 读取](../../full-driver/decompiled/WdfCoInstaller01009.dll-14c-7a6bf1f950/pseudocode.c#L288) · [原 x64 读取](../../full-driver/decompiled/WdfCoInstaller01009.dll-8664-18487b4ff9/pseudocode.c#L343) · [选中驱动 API](https://learn.microsoft.com/en-us/windows/win32/api/setupapi/nf-setupapi-setupdigetselecteddriverw) · [驱动详情 API](https://learn.microsoft.com/en-us/windows/win32/api/setupapi/nf-setupapi-setupdigetdriverinfodetailw)

探针构建需要 `--sdk-include` 指向含 `um`、`shared`、`ucrt` 的 Windows SDK 目录，`--crt-include` 指向提供 `excpt.h` 的 CRT 头文件目录。测试目录需要原版 `mvusbews.inf` 和分别命名为 `ews-win10-x86.inf`、`ews-win10-x64.inf` 的独立 Windows 10 目标 INF。探针在临时 USB 类驱动列表中按单个 INF 选中驱动，退出时释放该列表。[探针源码](../../../test_wdf_selected_win32.c) · [构建入口](../../../tools/build_wdf_path_win32.py) · [EWS 目标构建](../ews-kernel-legacy/BUILD.md)

x86 和 x64 WinPE 10.0.19041.1288 均在未选驱动时取得预期错误。选中原版和独立 EWS 驱动后，分别拒绝 KMDF 1.8 和 1.14 候选，并确认 1.9 与 1.15 候选可沿用本机框架。两台来宾退出码均为 0，正常关机并恢复原数据盘。16 个 ISO 文件读回一致，主机 78 项相关回归通过。实体设备绑定、驱动存储安装和卸载待验收。[WinPE 控制台](../../../toolchain/windows-driver-lab/wdf-selected.5VG287/observed-console.txt) · [介质和 INF 摘要](../../../toolchain/windows-driver-lab/wdf-selected.5VG287/iso.sha256) · [数据盘恢复](../../../toolchain/windows-driver-lab/wdf-selected.5VG287/vm-restored.json) · [主机测试](../../../toolchain/windows-driver-lab/wdf-selected.5VG287/host-tests.txt)

## 同版本框架复用条件

两架构原安装器在磁盘与候选的主版本、次版本和构建号完全相同时，检查 KMDF 服务能否打开。低于 Windows 6.0 的系统还要求存在候选版本的卸载登记，KMDF 1.9 对应 `HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Wdf01009`。独立实现复用运行版本检查取得的服务状态，再用 Windows 版本 API 判断是否查询登记。服务停止时仍可满足存在性条件。权限等读取错误原样返回并保留调用者的结果，安装与重启分别判断。[原 x86 版本与卸载登记](../../full-driver/decompiled/WdfCoInstaller01009.dll-14c-7a6bf1f950/pseudocode.c#L4450) · [原 x64 版本与服务检查](../../full-driver/decompiled/WdfCoInstaller01009.dll-8664-18487b4ff9/pseudocode.c#L4263) · [Windows 版本检查 API](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-verifyversioninfow)

x86、x64 WinPE 10.0.19041.1288 读取磁盘上框架的完整版本后，用该版本触发同版本分支。两台来宾均确认可复用、无需重启，原 EWS INF 回归也通过。Mac 通过 78 项相关测试，另用 ASan/UBSan 验证服务缺失、旧系统卸载登记存在及缺失、权限错误和构建号不全。低于 Windows 6.0 的分支已通过模拟，原生旧系统和实际安装仍待验收。两台来宾已关机并恢复原数据盘，14 个测试文件经 ISO 读回一致。[WinPE 控制台](../../../toolchain/windows-driver-lab/wdf-eligibility.UGseeI/observed-console.txt) · [主机测试](../../../toolchain/windows-driver-lab/wdf-eligibility.UGseeI/host-tests.txt) · [Sanitizer 回执](../../../toolchain/windows-driver-lab/wdf-eligibility.UGseeI/sanitizers.txt) · [数据盘恢复](../../../toolchain/windows-driver-lab/wdf-eligibility.UGseeI/vm-restored.json)

## 读取 INF 声明的 KMDF 版本

Win32 检查通过 SetupAPI 选择当前架构适用的 `DDInstall` 节，再从对应的 `.Wdf` 节按名称找到 `KmdfService`。该服务引用的节必须有一条 `KmdfLibraryVersion`，版本格式为十进制 `major.minor`。候选包必须满足同主版本且次版本不低于声明值，候选的构建号用于后续本机框架比较。[独立实现](../../../driver_reimplementation/native/wdf_inf_win32.c) · [原 x64 节解析](../../full-driver/decompiled/WdfCoInstaller01009.dll-8664-18487b4ff9/pseudocode.c#L390) · [实际安装节 API](https://learn.microsoft.com/en-us/windows/win32/api/setupapi/nf-setupapi-setupdigetactualsectiontoinstallw) · [微软 KMDF INF 文档](https://learn.microsoft.com/en-us/windows-hardware/drivers/wdf/installing-the-framework-s-co-installer)

x86、x64 WinPE 10.0.19041.1288 均从原版 `mvusbews.inf` 读出 KMDF 1.9。探针拒绝 1.8 候选并保留调用者的结果缓冲区，然后对 1.9.7600 候选继续查阅磁盘和正在运行的 1.31.0 框架，两台来宾均判定无需更新框架或因此重启。两架构还分别选中合成 INF 的 1.9 和 1.11，覆盖字符串展开、服务名大小写、重复声明、无效版本及服务缺失。两台来宾退出码均为 0，正常关机并恢复原数据盘。Mac 通过 64 项相关回归。实际设备安装、卸载及回滚仍待验收。[WinPE 控制台](../../../toolchain/windows-driver-lab/wdf-inf.6tZ7nW/observed-console.txt) · [测试介质摘要](../../../toolchain/windows-driver-lab/wdf-inf.6tZ7nW/iso.sha256) · [数据盘恢复](../../../toolchain/windows-driver-lab/wdf-inf.6tZ7nW/vm-restored.json) · [主机测试](../../../toolchain/windows-driver-lab/wdf-inf.6tZ7nW/host-tests.txt)

## 安装前的服务和运行版本检查

独立检查按包内 KMDF 主版本 1 的路径读取服务映射。映射缺失时使用 `Wdf01000`。通过 SCM 查询服务，运行时才读取服务参数下的三个 DWORD，并在读取后复查状态。缺少字段、权限错误或状态过渡返回原始错误或 `ERROR_BUSY`。与原安装器的更新和重启分支一致，磁盘上已有较新框架时，仍单独判断内存中有无较旧框架。[原 x86 判断](../../full-driver/decompiled/WdfCoInstaller01009.dll-14c-7a6bf1f950/pseudocode.c#L1033) · [原 x64 判断](../../full-driver/decompiled/WdfCoInstaller01009.dll-8664-18487b4ff9/pseudocode.c#L918) · [注册表 API](https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-reggetvaluew) · [SCM 状态 API](https://learn.microsoft.com/en-us/windows/win32/api/winsvc/nf-winsvc-queryservicestatusex)

x86、x64 WinPE 10.0.19041.1288 均通过实际注册表、SCM 和磁盘资源读取，报告 KMDF 1.31.0 正在运行，并判定无需为 1.9.7600 候选更新框架或因此重启。x64 用 `reg query` 复核三个字段。两台来宾正常关机，原数据镜像已恢复。Mac 通过 64 项相关测试，ASan/UBSan 模拟覆盖旧运行版本、服务与映射缺失、权限或读取错误及状态变化。完整安装、旧系统同版本条件和实际重启仍待验收。[WinPE 控制台](../../../toolchain/windows-driver-lab/wdf-preinstall.I1KS6w/observed-console.txt) · [来宾恢复](../../../toolchain/windows-driver-lab/wdf-preinstall.I1KS6w/vm-restored.json) · [主机测试](../../../toolchain/windows-driver-lab/wdf-preinstall.I1KS6w/host-tests.txt) · [测试 ISO](../../../toolchain/windows-driver-lab/wdf-preinstall.I1KS6w/wdf-preinstall.iso)

Pi ARMv6 32 位通过相同的服务及注册表模拟。实体打印机仍在 USB 地址 6，扫描占用仍在。[Pi 测试](../../../toolchain/windows-driver-lab/wdf-preinstall.I1KS6w/pi-tests.txt)

## 读取磁盘上的 KMDF 版本

两种原安装器都从构造出的驱动路径读取字符串资源 100，并能回退到名为 `KMDF_VERSION_RC` 的资源。独立 Win32 实现以数据文件方式映射 PE。有效字符串提供十进制主、次版本，12 字节二进制资源提供三个小端 32 位字段。只有文本时，构建号保留为未知。文本和二进制同时有效且彼此冲突时返回 `ERROR_INVALID_DATA`。构建号只有在主、次版本相同且双方的构建号已知时才参与判定。独立接口在相同主、次版本而缺少构建号时返回无法确定。[x86 资源读取](../../full-driver/decompiled/WdfCoInstaller01009.dll-14c-7a6bf1f950/pseudocode.c#L4714) · [x64 资源读取](../../full-driver/decompiled/WdfCoInstaller01009.dll-8664-18487b4ff9/pseudocode.c#L3531) · [Win32 数据文件映射](https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryexw)

二进制回退夹具的版本为 1.9.7600，12 字节与两架构原安装器中的版本资源一致。独立实现还区分文件不存在、资源不完整、互相冲突和缺少构建号。Mac 通过 63 项相关测试，Pi ARMv6 也通过资源解码和版本比较测试。W02 后续仍需读取正在运行的框架状态，并验证安装、升级、卸载和重启。[资源核对](../../../toolchain/windows-driver-lab/wdf-resource.dzU6QW/resource-pins.txt) · [C 解码器](../../../driver_reimplementation/native/wdf_version.c) · [Win32 读取](../../../driver_reimplementation/native/wdf_version_win32.c) · [主机测试](../../../toolchain/windows-driver-lab/wdf-resource.dzU6QW/host-tests.txt) · [Pi 测试](../../../toolchain/windows-driver-lab/wdf-resource.dzU6QW/pi-tests.txt)

首轮 x64 探针对缺失文件只接受 `ERROR_MOD_NOT_FOUND`，路径测试通过后资源测试退出。补充用例编号和状态，并接受 `ERROR_FILE_NOT_FOUND` 后，x86 和 x64 WinPE 10.0.19041.1288 均通过六种测试并返回 0。两台来宾正常关机并恢复原数据镜像。最终 ISO 读回八个文件，SHA‑256 为 `9cb11d01a74609ed526f83a2aa95e604fe63c99be190d875f1b4713a72e2fe57`。[首轮记录](../../../toolchain/windows-driver-lab/wdf-resource.dzU6QW/first-x64.txt) · [最终控制台](../../../toolchain/windows-driver-lab/wdf-resource.dzU6QW/observed-console.txt) · [镜像恢复](../../../toolchain/windows-driver-lab/wdf-resource.dzU6QW/vm-restored.json) · [测试 ISO](../../../toolchain/windows-driver-lab/wdf-resource.dzU6QW/wdf-version-final.iso)

## 版本编码与路径构造

原始 CAB 中的 x86 和 x64 KMDF 1.9 组件都把主版本转为至少两位、次版本转为三位的小写三十六进制。当前包编码为 `01009`，驱动文件名取主版本前两个 UTF‑16 码元，构成 `wdf01000.sys`。x64 从固定 260 码元的目录缓冲区构造路径，x86 辅助入口接收容量。独立 C 接口允许调用方提供容量，两种架构使用同一实现。[x86 版本证据](../wdf-version-encoder.asm) · [x86 路径证据](../wdf-path-helpers.asm) · [x64 路径证据](../../full-driver/decompiled/WdfCoInstaller01009.dll-8664-18487b4ff9/pseudocode.c#L3470)

Win32 适配器调用 `GetWindowsDirectoryW`，并传递该 API 的失败值。Windows 目录自身装不下时清空结果并返回 122，后缀截断时保留 UTF‑16 前缀。独立版本转换缓冲区可容纳任意 32 位主版本，并拒绝大于 46,655 的次版本。原 x86 对短目录查询缓冲区和过大的版本值存在未验证的边界行为，独立接口为这两种情况定义了结果。[路径实现](../../../driver_reimplementation/native/wdf_path.c) · [Win32 适配](../../../driver_reimplementation/native/wdf_path_win32.c) · [Microsoft 目录查询契约](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getwindowsdirectoryw)

x86 和 x64 WinPE 10.0.19041.1288 均直接运行对应 PE，退出码为 0。探针使用系统报告的 Windows 目录，逐一检查从零容量到恰好装下的全部边界、前缀和终止符。两个测试来宾均正常关机，原数据镜像已恢复。[控制台记录](../../../toolchain/windows-driver-lab/wdf-native.IROIAE/observed-console.txt) · [镜像恢复记录](../../../toolchain/windows-driver-lab/wdf-native.IROIAE/vm-restored.json)

Mac 通过 62 项相关回归，Pi ARMv6 32 位通过 39 项版本和路径测试。两平台的 C 与 Python 测试覆盖所有 46,656 个三位次版本、四种目录文本和各自的缓冲区边界。原始二进制用于静态核对，完整 Windows 上的安装、服务、注册表和回滚属于 W02，仍待验证。[主机测试](../../../toolchain/windows-driver-lab/wdf-native.IROIAE/host-tests.txt) · [Pi 测试](../../../toolchain/windows-driver-lab/wdf-native.IROIAE/pi-tests.txt)

可用 `tools/build_wdf_path_win32.py` 及 Clang、LLVM dlltool、lld-link 重建两种探针。把测试 ISO 挂载为来宾的附加数据盘后运行 `WDF-TEST.CMD`。ISO 读回与源目录一致，SHA‑256 为 `a583b2548689b1a2afb08df3f58bebaafe77aaef751e50c8f0a8992116adc6e8`。[构建脚本](../../../tools/build_wdf_path_win32.py) · [PE 与源码摘要](../../../toolchain/windows-driver-lab/wdf-native.IROIAE/final/build-result.json) · [测试 ISO](../../../toolchain/windows-driver-lab/wdf-native.IROIAE/wdf-path.iso)
