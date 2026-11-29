# Pi CUPS 后端的 USB 申请占用

基线为 `5dc466d`。此前 CUPS 后端先申请 USB 接口，随后才写入设备占用记录。申请中断或申请失败后释放不明时，新的任务可能只有上一进程已退出这一事实。现在先持久化 `device.pending` 和跨入口的 `print` 占用，再申请 USB 接口。在发送前由同一个待核对文件链接出该 CUPS 作业的 `.attempt` 防重发记录。[CUPS USB 后端](../../../driver_reimplementation/print_cups_usb.py)

底层返回明确失败、无剩余接口所有权时可以清除占用。已取得接口后发生错误时，需要释放、关闭和退出的原生回执。中断或释放失败则保留占用。取消已经生效且尚未申请时无需打开接口。完成整次传输并关闭后，仍保留原作业的防重发记录。[USB 绑定](../../../driver_reimplementation/device_linux.py)

Mac 通过 33 项打印、USB 绑定和管理回归。Pi ARMv6 通过其中 19 项，覆盖确定的申请失败、释放返回错误、申请中断以及后续作业被拒绝。原生 USB 测试使用替身，设备端仍待重连。

在 Pi 上独立构建两次，得到逐字节相同的 ARMHF 安装包 `m1136-independent_0.1.0~lab7_armhf.deb`，大小 93,662 字节，SHA-256 为 `02b36fc42dc9f2668513afe0ccdc5f9f39dcd13271d0cd9b616ada3a395c7241`。在隔离安装根内以 `lp` 运行安装包的 CUPS 入口，已有扫描占用时返回 CUPS HOLD（3），未建立新的打印占用或作业记录。[安装包](../../../toolchain/windows-driver-lab/linux-print-claim-lab7.3g0Rvx/m1136-independent_0.1.0~lab7_armhf.deb) · [构建记录](../../../toolchain/windows-driver-lab/linux-print-claim-lab7.3g0Rvx/pi-build.txt)

Pi 生产安装从 lab6 升级到 lab7，安装包及 lab6 回滚包均已核对摘要。升级后 `dpkg --audit` 和 `dpkg -V m1136-independent` 均无异常。升级前后，扫描占用文件的 inode、权限与摘要，四个服务的状态与调用 ID，以及生产队列配置摘要均一致。USB 仍为故障前的地址 6，本次没有向打印队列提交作业。[生产安装记录](../../../toolchain/windows-driver-lab/linux-print-claim-lab7.3g0Rvx/pi-production-upgrade.txt)

已安装的 lab7 筛选器离线生成了同一份 A4 单面样张，输出的 3,079 字节与 lab6 的验收摘要一致。[样张复验](../../../toolchain/windows-driver-lab/linux-print-claim-lab7.3g0Rvx/pi-production-print-offline.txt)
