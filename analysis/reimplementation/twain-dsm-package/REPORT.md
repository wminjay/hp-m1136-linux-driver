# Windows TWAIN 数据源与 DSM 验收包

基线为 `2f4bfd8`。从当前生产绑定源码重建 x86 和 x64 数据源。各自核对 95 个源码摘要、PE 架构及 `DS_Entry` 导出。验收包同时包含对应源码、GPL 许可、两架构的应用端 DSM 探针及安装和移除入口。[构建与使用](BUILD.md)

安装脚本将相应架构的本项目数据源放到系统 DSM 的数据源目录，先核对摘要，再一次性发布专用子目录。移除前核对目标文件摘要与目录内容。应用探针使用系统 `TWAINDSM.dll`，要求枚举到唯一的独立数据源，再打开源、读取本候选当前的 `CAP_XFERCOUNT=-1`、释放能力容器并关闭源及 DSM。探针不会发送 ENABLEDS 或启动采集。[TWAIN DSM 源目录](https://github.com/twain/twain-dsm/blob/master/TWAIN_DSM/README.txt) [TWAIN 公共头文件](https://raw.githubusercontent.com/twain/twain-dsm/master/TWAIN_DSM/src/twain.h)

主机 C 模型通过正常读取、数据源缺失、重复及能力回报错误四种情况。PowerShell 在隔离目录验证双架构安装、重复安装、拒绝移除夹带其他文件的目录、移除及重复移除。初次链接因本机动态库版本错配中止，后续为链接器设置匹配依赖，保持编译器原有库环境。发布 ZIP 为 1162307 字节，内含 108 个清单项，SHA-256 为 `cf314ea917451d314d40bfcfc26417a4e900460d7bfcaf27f3eca51f3999d351`。[发布 ZIP](../../../toolchain/windows-driver-lab/twain-dsm-entry.04MLh8/release-a/m1136-twain-dsm-lab.zip)

两次发布构建一致。从 ZIP 解包后的源码重新编译，两个数据源及最终 ZIP 也逐字节一致。Windows 应用发现、USBSCAN、真实采集和卸载仍待进入隔离来宾验证。

## 单页原生传输

新版探针在显式指定测试页输出后，使用本进程窗口接收 DSM 就绪消息，要求一次 RGB 原生传输，核对 `DAT_IMAGEINFO` 与 DIB 的尺寸、格式及像素范围。探针只写入新的 BMP 文件，并确认 `ENDXFER`、禁用数据源及关闭 DSM。未指定图像时仍执行原枚举流程。验收介质在 x64 来宾只对原生客户端启用取图，保留 x86 枚举回执。主机将 BMP 与原生探针、数据源、DSM 和清理回执关联，并检查像素完整性。[验收步骤](../print-signing/WINDOWS-LAB.md) · [TWAIN 2.4 规范](https://www.twain.org/wp-content/uploads/2017/03/TWAIN-2.4-Specification.pdf)

主机 C 模型覆盖默认枚举、单页传输、截断 DIB、取消、就绪前关闭及意外待传输计数。两种架构均已交叉构建，核对 PE 标识及导入。ZIP SHA-256 为 `e39b84569db24e8ae74d735f23facdc20dcbadd205aabc30d361374fec98d7a7`。新版 ISO 的 79 个文件读回一致，SHA-256 为 `68eb6327c1b96cafb8b6cc9f4a7ed80c1f13ea297440aa694d275bfa13db68d0`。[C 模型](../../../toolchain/windows-driver-lab/windows-twain-image.UTsCus/model.txt) · [双架构 ZIP](../../../toolchain/windows-driver-lab/windows-twain-image.UTsCus/release/m1136-twain-dsm-lab.zip) · [新版 ISO](../../../toolchain/windows-driver-lab/windows-twain-image.UTsCus/guest/m1136-windows-acceptance.iso)

PowerShell 用读回的介质脚本验证无采集的默认流程、仅原生 x64 模拟探针采集、两架构数据源移除及 BMP 导出。主机核对 2×2 合成图像。两种架构的新版探针均待在完整 Windows 来宾连接 DSM 和实体扫描仪运行。[PowerShell 模型](../../../toolchain/windows-driver-lab/windows-twain-image.UTsCus/runner-model-v2.txt) · [图像核验](../../../toolchain/windows-driver-lab/windows-twain-image.UTsCus/verified-image.json)
