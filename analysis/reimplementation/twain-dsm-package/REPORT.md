# Windows TWAIN 数据源与 DSM 验收包

基线为 `2f4bfd8`。从当前生产绑定源码重建 x86 和 x64 数据源。各自核对 95 个源码摘要、PE 架构及 `DS_Entry` 导出。验收包同时包含对应源码、GPL 许可、两架构的应用端 DSM 探针及安装和移除入口。[构建与使用](BUILD.md)

安装脚本将相应架构的本项目数据源放到系统 DSM 的数据源目录，先核对摘要，再一次性发布专用子目录。移除前核对目标文件摘要与目录内容。应用探针使用系统 `TWAINDSM.dll`，要求枚举到唯一的独立数据源，再打开源、读取本候选当前的 `CAP_XFERCOUNT=-1`、释放能力容器并关闭源及 DSM。探针不会发送 ENABLEDS 或启动采集。[TWAIN DSM 源目录](https://github.com/twain/twain-dsm/blob/master/TWAIN_DSM/README.txt) [TWAIN 公共头文件](https://raw.githubusercontent.com/twain/twain-dsm/master/TWAIN_DSM/src/twain.h)

主机 C 模型通过正常读取、数据源缺失、重复及能力回报错误四种情况。PowerShell 在隔离目录验证双架构安装、重复安装、拒绝移除夹带其他文件的目录、移除及重复移除。初次链接因本机动态库版本错配中止，后续为链接器设置匹配依赖，保持编译器原有库环境。发布 ZIP 为 1162307 字节，内含 108 个清单项，SHA-256 为 `cf314ea917451d314d40bfcfc26417a4e900460d7bfcaf27f3eca51f3999d351`。[发布 ZIP](../../../toolchain/windows-driver-lab/twain-dsm-entry.04MLh8/release-a/m1136-twain-dsm-lab.zip)

两次发布构建一致。从 ZIP 解包后的源码重新编译，两个数据源及最终 ZIP 也逐字节一致。Windows 应用发现、USBSCAN、真实采集和卸载仍待进入隔离来宾验证。
