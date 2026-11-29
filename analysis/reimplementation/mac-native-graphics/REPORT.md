# Mac 原生打印面板与整页彩色扫描

基线为 `5c8c53a`。在 Pi 从 lab14 安装包解出独立 CUPS 和 AirSane，使用临时 Bonjour 服务及合成扫描进程。测试副本的 USB 库已移除。macOS 27.2.1 的“预览”打开一页 A4 样张，原生打印弹出菜单显示 `HP LaserJet M1136 Independent (printpi)`。测试随后关闭打印面板，独立队列没有收到作业。没有更改系统打印配置。[Apple 打印面板说明](https://support.apple.com/guide/mac-help/prtct002/mac) · [Pi 服务与清理](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/pi-cleanup.txt)

“图像捕捉”在“共享”下发现独立扫描器。首次扫描没有保存文件。启用临时服务的请求日志后确认，Apple AirScan 客户端默认获取 US Letter、300 dpi、RGB8 整页。原独立 SANE 后端的 4 Mi 彩色像素限额使 `sane_start` 返回参数错误，eSCL 取图返回 503。新实现支持 300 dpi 名义 A4 和 Letter 整页彩色，仍核对设备回报尺寸、行和完整源数据。300 dpi 彩色的线包记录上限为 32 MiB，含原生入站记录、帧和图像的总证据上限为 96 MiB。独立验收按顺序复核两份原始字节流的摘要，并逐行对照成像像素，避免额外重建整幅图像。[失败与复验日志](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/pi-full-ui-outcome.txt)

修正后的 SANE 适配器接收相同的 Mac 请求，模拟源给出 2550×3294 彩色像素。eSCL 记录首份文档 200、第二次取图 404。Mac 图像捕捉保存了 2550×3294、300 dpi 的 JPEG，四区取样符合已知颜色，最大通道偏差为 1。扫描输出位置随后恢复为原来的 Pictures。[JPEG](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/Scan.jpeg) · [尺寸与 DPI](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/mac-image-metadata.txt) · [颜色复核](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/mac-pixel-verification.txt)

Mac 通过 62 项扫描回归。Pi ARMv6 通过 14 项回归，含 2478×3507 的 A4 彩色原始源行、PPM 像素、独立摘要和 300 dpi CLI 参数。Pi 测试进程的峰值常驻内存为 175072 KiB。ARMv6 两次构建生成逐字节相同的 lab15 安装包，大小 105700 字节，SHA-256 为 `00f1f235fe01e01700fb0f571f2f0a68c6796aa9f0cc5af6deca9e49317e8484`。从该包解出的 CLI 生成了 A4 整页彩色计划，报告 USB 设备及原生库未打开，也未创建采集目录。[Pi 回归日志](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/pi-full-rgb-regression.txt) · [软件包构建](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/pi-full-rgb-build.txt)

临时 CUPS 和 AirSane 服务已停止。生产版本仍为 lab9，硬件仍在故障时的 USB 地址 6，扫描占用与原服务状态在测试前后相符。本轮耗纸为零。实体打印、完整实扫和生产部署待恢复连接后验收。[Pi 清理与生产快照核对](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/pi-cleanup.txt)

后续已安装 lab15，保留原扫描占用和服务状态。[Pi 系统升级](../linux-deb-deploy/REPORT.md)

在 Pi 的独立 `dpkg` 根中，实测 lab9 升级到 lab15、重装 lab15、降回 lab9，再卸载。每次安装都通过包内文件校验。原模拟扫描占用文件保留同一 inode、权限和内容，模拟打印记录的摘要也保持一致。安装只提供独立服务单元，默认没有启用单元或写入 LAN 配置。生产 USB 枚举、版本、服务状态、队列与占用摘要在演练前后一致。[升级与回滚记录](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/pi-upgrade-check.txt)

从同一 lab15 安装包解出的 SANE worker 在 Pi 发送了合成 A4 整页的 26071038 个 RGB 字节，SANE 头、尺寸和流摘要全部匹配。错误的图像摘要及少一字节的 PPM 均在发送 SANE 头前被拒绝。[安装包 SANE worker 验证](../../../toolchain/windows-driver-lab/mac-native-graphics.WoNEZP/pi-packaged-worker-check.txt)
