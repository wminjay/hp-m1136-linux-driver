# KMDF 版本、驱动名与目录

原始 CAB 中的 x86 和 x64 KMDF 1.9 组件都把主版本转为至少两位、次版本转为三位的小写三十六进制。当前包编码为 `01009`，驱动文件名取主版本前两个 UTF‑16 码元，构成 `wdf01000.sys`。x64 从固定 260 码元的目录缓冲区构造路径，x86 辅助入口接收容量。独立 C 接口允许调用方提供容量，两种架构使用同一实现。[x86 版本证据](../wdf-version-encoder.asm) · [x86 路径证据](../wdf-path-helpers.asm) · [x64 路径证据](../../full-driver/decompiled/WdfCoInstaller01009.dll-8664-18487b4ff9/pseudocode.c#L3470)

Win32 适配器调用 `GetWindowsDirectoryW`，并传递该 API 的失败值。Windows 目录自身装不下时清空结果并返回 122，后缀截断时保留 UTF‑16 前缀。独立版本转换缓冲区可容纳任意 32 位主版本，并拒绝大于 46,655 的次版本。原 x86 对短目录查询缓冲区和过大的版本值存在未验证的边界行为，独立接口为这两种情况定义了结果。[路径实现](../../../driver_reimplementation/native/wdf_path.c) · [Win32 适配](../../../driver_reimplementation/native/wdf_path_win32.c) · [Microsoft 目录查询契约](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getwindowsdirectoryw)

x86 和 x64 WinPE 10.0.19041.1288 均直接运行对应 PE，退出码为 0。探针使用系统报告的 Windows 目录，逐一检查从零容量到恰好装下的全部边界、前缀和终止符。两个测试来宾均正常关机，原数据镜像已恢复。[控制台记录](../../../toolchain/windows-driver-lab/wdf-native.IROIAE/observed-console.txt) · [镜像恢复记录](../../../toolchain/windows-driver-lab/wdf-native.IROIAE/vm-restored.json)

Mac 通过 62 项相关回归，Pi ARMv6 32 位通过 39 项版本和路径测试。两平台的 C 与 Python 测试覆盖所有 46,656 个三位次版本、四种目录文本和各自的缓冲区边界。原始二进制用于静态核对，完整 Windows 上的安装、服务、注册表和回滚属于 W02，仍待验证。[主机测试](../../../toolchain/windows-driver-lab/wdf-native.IROIAE/host-tests.txt) · [Pi 测试](../../../toolchain/windows-driver-lab/wdf-native.IROIAE/pi-tests.txt)

可用 `tools/build_wdf_path_win32.py` 及 Clang、LLVM dlltool、lld-link 重建两种探针。把测试 ISO 挂载为来宾的附加数据盘后运行 `WDF-TEST.CMD`。ISO 读回与源目录一致，SHA‑256 为 `a583b2548689b1a2afb08df3f58bebaafe77aaef751e50c8f0a8992116adc6e8`。[构建脚本](../../../tools/build_wdf_path_win32.py) · [PE 与源码摘要](../../../toolchain/windows-driver-lab/wdf-native.IROIAE/final/build-result.json) · [测试 ISO](../../../toolchain/windows-driver-lab/wdf-native.IROIAE/wdf-path.iso)
