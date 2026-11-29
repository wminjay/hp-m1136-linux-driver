# Pi 独立驱动 lab6 部署

基线为 `a01dd33`。Pi 生产环境从 `0.1.0~lab5` 升级到已在隔离根验收的 `0.1.0~lab6`。安装从 root 私有目录中的副本进行，安装包与 lab5 回滚包分别核对 SHA-256。升级后 `dpkg --audit` 和 `dpkg -V m1136-independent` 无异常。[候选包记录](../linux-scan-cancel-after-settings/REPORT.md)

升级前后核对同一 USB 占用文件的设备号、inode、权限和内容摘要。四个生产服务的状态与调用 ID，以及 CUPS 队列配置摘要均一致。使用已安装的扫描入口，以普通用户验证 150 dpi `Gray8` 和 `RGB8` 计划，两个计划均没有装载 USB 库、打开设备或创建图像文件。[生产升级记录](../../../toolchain/windows-driver-lab/linux-scan-cancel-after-settings.by5rIs/pi-production-upgrade.txt)

使用已安装的 PPD 和筛选器离线重跑同一份 A4、单面、单份 PDF 样张。`cupsfilter` 输出与 lab5 已验收的 3,079 字节 ZJS 逐字节相同，SHA-256 为 `9838d32c97c3a51e88a5105c884e0d6215bd80c7a16d09af5358d959e25243a0`。没有提交到打印队列。[离线复验](../../../toolchain/windows-driver-lab/linux-scan-cancel-after-settings.by5rIs/pi-production-print-offline.txt) · [单页验收报告](../print-cups-single-sheet/REPORT.md)

原失败窗口的只读恢复检查仍拒绝故障前地址 6。实体打印和扫描继续等待设备重新枚举。
