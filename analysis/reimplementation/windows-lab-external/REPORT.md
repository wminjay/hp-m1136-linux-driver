# 外置盘上的完整 Windows 验收环境

基线为 `fda418a`。Mac 系统数据卷只有 11 GiB 可用，项目所在外置卷有 552 GiB 可用。使用 UTM 4.7.5 的本地导出，将关机状态下的 `M1136 Driver Lab Fresh x64` 复制到项目的 `toolchain/windows-driver-lab/M1136 Driver Lab External x64.utm`。在首次注册前，为副本赋予新的配置名称和 UUID `A4835053-A6BF-4AE5-BF95-F5F609DBA7CC`。UTM 的 File → Open 将它注册为指向外置盘的快捷项。[UTM 导出和迁移说明](https://docs.getutm.app/basics/actions/)

UTM CLI 确认旧机 `BDC3CA04-069D-4028-8525-97170877F939` 仍暂停，来源测试机 `BB16D57D-EDD3-4CC4-BFEB-16CC5A46B71A` 仍关机。外置副本继承 x86-64 Q35、2 核、4 GiB 内存、64 GiB 虚拟盘和 UEFI。复制的磁盘文件初始占用 1.9 GiB。已读取副本配置，确认没有虚拟网卡、主机目录、剪贴板或主机 USB 共享。

首次从副本磁盘引导时进入 UEFI Shell。可见前次中断安装留下的 GPT 分区。随后仅为副本挂载此前核验过的微软 Windows 10 Enterprise LTSC 2021 x64 评估镜像，并从只读光驱启动 Windows Setup。镜像 SHA-256 为 `e4ab2e3535be5748252a8d5d57539a6e59be8d6726345ee10e7afd2cb89fefb5`。[来源镜像和既有机器记录](../windows-lab-fresh/REPORT.md)

副本安装程序已选定非 N 的 x64 LTSC 评估版，当前停在 2021 年 6 月版微软许可页，勾选框仍为空。先前确认针对来源测试机。外置副本拥有不同的虚拟机标识和磁盘副本，电脑操作工具要求在此处接受具法律约束力的条款前取得当次确认。

## 打印验收介质

在同一外置卷准备了 `print-spooler-native.27YtIK/m1136-spooler-validation.iso`。介质包含当前候选包、微软 WDK InfVerif 10.0.26100.6584 和用于查询 Spooler、stisvc 及检查打印 INF 的批处理。以 7-Zip 读回比对，ISO 内 10 个文件与输入逐字节一致。ISO SHA-256 为 `b338dac893f2a684fa068a2f19599eef9d40f8d42bf51f8b6d8da004a069349c`。介质和虚拟机留在本地忽略目录。[打印候选报告](../print-imf-halftone/REPORT.md) [WDK 工具来源](../windows-infverif/REPORT.md)

系统安装、来宾中的探测、队列注册和应用回调仍待验证。
