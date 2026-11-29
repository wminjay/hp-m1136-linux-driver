# Windows 安装镜像与驱动依赖核对

基线为 `3d4c13b`。从已核验的 Windows 10 Enterprise LTSC 2021 x64 评估 ISO 提取 `boot.wim` 和 `install.wim`，对照已打包 WIA 扫描 DLL 和三个打印 DLL 的实际 PE 导入表。7-Zip 对整份安装 WIM 报告引用计数警告，检查涉及的 52 份安装文件和 22 份 WinPE 文件均与各自 WIM 中记录的 SHA-1 相符。[安装介质记录](../windows-lab-external/REPORT.md)

| 对照目标 | WIA x64 | 打印 x64 |
| --- | --- | --- |
| 安装 WIM 的索引 1 和 2，分别检查 | 57/57 条导入有对应导出 | 56/56 条导入有对应导出 |
| 启动 WIM 的索引 1 和 2，分别检查 | 34/57，缺少 `wiaservc.dll` | 49/56，缺少 `spoolss.dll` |

完整系统映像还保有 WIA 候选引用的 `sti.inf` 安装节 `STI.USBSection` 与 `STI.USBSection.Services`。八条转发导入中，七条已核对 `ntdll.dll` 的目标导出。剩余的 `SleepConditionVariableSRW` 转到 `api-ms-win-core-synch-l1-2-0`。镜像的 API set 表在同一系列下记录了 `l1-2-1` 到 `kernelbase.dll` 的映射，目标 DLL 也有该导出。`l1-2-0` 的实际版本解析仍待 Windows 运行验证。[微软 API set 加载说明](https://learn.microsoft.com/en-us/windows/win32/apiindex/api-set-loader-operation)

对照 x64 安装 WIM 的 `SysWOW64` 时没有找到 32 位 `wiaservc.dll` 和 `spoolss.dll`。x86 驱动包要在 x86 系统映像和对应的服务进程里验收。调度器和 WIA 服务加载、签名安装、回滚及实体打印和扫描均仍开放。[逐模块结果](../../../toolchain/windows-driver-lab/wia-windows-dependencies.gnP1IQ/results.json) · [转发结果](../../../toolchain/windows-driver-lab/wia-windows-dependencies.gnP1IQ/forwarders.json)

| 来源 | SHA-256 |
| --- | --- |
| Windows 官方 ISO | `e4ab2e3535be5748252a8d5d57539a6e59be8d6726345ee10e7afd2cb89fefb5` |
| `boot.wim` | `fc7af822075a4ac1f6f15fc9cfed0261cafb26a60704c476705937a106740c0f` |
| `install.wim` | `cf70a938c1de621f3581a08f6c299d2ed9b7f97c132aa2a7c29ce52499390688` |
